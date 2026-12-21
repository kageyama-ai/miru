# miru3D exporter: open a .blend read-only in Blender (background) and write the
# visible meshes as glTF (model.gltf + model.bin + shared textures) for the viewer.
#
#   blender -b --factory-startup <src.blend> --python export_blend.py -- <out_dir> <tex_dir> [config.json]
#
# The source .blend is never saved.
# Each exported vertex carries its Blender vertex index (_VI) so a click in the
# browser can be reported as "object X, vertex N".
import bpy, sys, os, re, json, hashlib, time, traceback
import numpy as np

T0 = time.time()
argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TEXDIR = argv[0], argv[1]
CFG = {}
if len(argv) > 2 and os.path.exists(argv[2]):
    with open(argv[2], encoding="utf-8") as f:
        CFG = json.load(f).get("export", {})
os.makedirs(OUT, exist_ok=True)
os.makedirs(TEXDIR, exist_ok=True)


def rx(key, default):
    s = CFG.get(key, default)
    return re.compile(s) if s else None


INCLUDE_RE = rx("include_re", "")
EXCLUDE_RE = rx("exclude_re", "")
FACE_RE = rx("face_re", r"(?i)head|face")
EYE_RE = rx("eye_re", r"(?i)eye|iris|pupil|lash|brow")
HAIR_RE = rx("hair_re", r"(?i)hair")
BLINK_SAMPLES = [float(x) for x in CFG.get("blink_samples", [0.25, 0.5, 0.75, 1.0])]
BLINK_KEYS = CFG.get("blink_shape_keys", [["Blink"], ["blink"], ["Fcl_EYE_Close"], ["eyeBlinkLeft", "eyeBlinkRight"],
                                          ["EyeBlink_L", "EyeBlink_R"], ["Eye_Blink_L", "Eye_Blink_R"]])
DISABLE_MODS = set(CFG.get("disable_modifier_types", ["SUBSURF", "MULTIRES"]))
BAKE = CFG.get("bake_vertex_colors", {}) or {}
BAKE_GROUPS = set(BAKE.get("groups", []))

warnings = []
scene = bpy.context.scene
vl = bpy.context.view_layer


def hit(r, *names):
    return bool(r) and any(n and r.search(n) for n in names)


def visible_mesh(o):
    if o.type != "MESH" or o.hide_render:
        return False
    try:
        if not o.visible_get(view_layer=vl):
            return False
    except Exception:
        pass
    if INCLUDE_RE and not INCLUDE_RE.search(o.name):
        return False
    if EXCLUDE_RE and EXCLUDE_RE.search(o.name):
        return False
    return True


def group_for(o, mat):
    """Group of one (object, material) pair: hair / eye / face / other.
    Hair is checked per material, so a combined mesh still gets its hair toggled."""
    mname = mat.name if mat else ""
    uvs = [u.name for u in o.data.uv_layers]
    if hit(HAIR_RE, o.name, mname, *uvs):
        return "hair"
    if hit(EYE_RE, o.name, mname) or any(hit(EYE_RE, c.name) for c in o.users_collection):
        return "eye"
    if hit(FACE_RE, o.name, mname):
        return "face"
    return "other"


objs = [o for o in scene.objects if visible_mesh(o)]
skipped = [o.name for o in scene.objects if o.type == "MESH" and o not in objs]
print("MIRU objects", [o.name for o in objs], "skipped", skipped)

# Switch off modifiers that change the vertex count, so clicked vertex numbers
# match the mesh the user edits in Blender.
disabled = []
for o in objs:
    for m in o.modifiers:
        if m.type in DISABLE_MODS and (m.show_viewport or m.show_render):
            disabled.append(f"{o.name}:{m.name}")
            m.show_viewport = False
            m.show_render = False

# ---- blink: first entry of blink_shape_keys whose names exist on some mesh ----
blink_names = []
for entry in BLINK_KEYS:
    names = [entry] if isinstance(entry, str) else list(entry)
    if any(o.type == "MESH" and o.data.shape_keys and any(n in o.data.shape_keys.key_blocks for n in names)
           for o in bpy.data.objects):
        blink_names = names
        break

blink_blocks = []   # key blocks we set directly
muted = []
for key in bpy.data.shape_keys:
    for n in blink_names:
        kb = key.key_blocks.get(n)
        if kb is None:
            continue
        path = f'key_blocks["{n}"].value'
        drv = None
        if key.animation_data:
            drv = next((d for d in key.animation_data.drivers if d.data_path == path), None)
        if drv is not None:
            # Driven by another blink key: leave it, it follows that key (keeps custom curves).
            follows = any(t.id is not None and t.id.bl_rna.identifier == "Key" and any(bn in (t.data_path or "") for bn in blink_names)
                          and t.id != key
                          for v in drv.driver.variables for t in v.targets)
            if follows:
                continue
            drv.mute = True
            muted.append(f"{key.name}:{n}")
        blink_blocks.append(kb)
has_blink = bool(blink_blocks)
print("MIRU blink keys", blink_names, "set", len(blink_blocks), "muted drivers", muted)


def set_blink(v):
    for kb in blink_blocks:
        kb.value = v
    scene.frame_set(scene.frame_current)
    vl.update()


if has_blink:
    set_blink(0.0)


# ---- read materials ----
def uv_of(img_node):
    v = img_node.inputs.get("Vector")
    if v is not None and v.is_linked:
        fn = v.links[0].from_node
        if fn.type == "UVMAP" and fn.uv_map:
            return fn.uv_map
        if fn.type != "UVMAP":
            return "?"  # projection etc.: fall back to the render UV
    return None


def find_surface(mat):
    """Best-effort: base colour image/colour, alpha image, outline detection."""
    info = {"image": None, "uv": None, "color": [0.8, 0.8, 0.8], "alpha_image": None, "alpha_uv": None,
            "outline": False, "alpha": 1.0}
    if not mat:
        return info
    if not mat.use_nodes:
        info["color"] = list(mat.diffuse_color)[:3]
        return info
    nt = mat.node_tree
    out = None
    for n in nt.nodes:
        if n.type == "OUTPUT_MATERIAL" and (n.is_active_output or out is None):
            out = n
    if out is None or not out.inputs["Surface"].is_linked:
        return info
    # One-sided via Backfacing -> Mix Shader(Transparent): typical inverted-hull outline.
    for n in nt.nodes:
        if n.type == "NEW_GEOMETRY" and n.outputs["Backfacing"].is_linked:
            for l in n.outputs["Backfacing"].links:
                ms = l.to_node
                if ms.type == "MIX_SHADER":
                    a = ms.inputs[1].links[0].from_node.type if ms.inputs[1].is_linked else None
                    b = ms.inputs[2].links[0].from_node.type if ms.inputs[2].is_linked else None
                    if b == "BSDF_TRANSPARENT":
                        info["side"] = "front"
                    elif a == "BSDF_TRANSPARENT":
                        info["side"] = "back"
            if "side" in info and not any(x.type == "TEX_IMAGE" for x in nt.nodes):
                info["outline"] = True
    for n in nt.nodes:
        if n.type == "TEX_IMAGE" and n.image and n.outputs["Alpha"].is_linked:
            info["alpha_image"] = n.image
            info["alpha_uv"] = uv_of(n)
    seen = set()

    def shader_color(sock):
        n = sock.links[0].from_node if sock.is_linked else None
        if n is None:
            return None
        if n.type in ("EMISSION", "BACKGROUND", "BSDF_DIFFUSE", "BSDF_TOON"):
            return n.inputs["Color"]
        if n.type == "BSDF_PRINCIPLED":
            a = n.inputs.get("Alpha")
            if a is not None and not a.is_linked:
                info["alpha"] = float(a.default_value)
            return n.inputs["Base Color"]
        if n.type in ("MIX_SHADER", "ADD_SHADER"):
            for s in n.inputs:
                if s.type == "SHADER" and s.is_linked:
                    if s.links[0].from_node.type in ("BSDF_TRANSPARENT", "HOLDOUT"):
                        continue
                    r = shader_color(s)
                    if r is not None:
                        return r
        return None

    def trace(sock, depth=0):
        if depth > 40 or sock is None or not sock.is_linked:
            return None
        n = sock.links[0].from_node
        if n.name in seen:
            return None
        seen.add(n.name)
        if n.type == "TEX_IMAGE" and n.image:
            return n
        if n.type == "MIX":
            order = [s for s in n.inputs if s.name == "A" and s.enabled] + [s for s in n.inputs if s.name == "B" and s.enabled]
        elif n.type == "MIX_RGB":
            order = [n.inputs["Color1"], n.inputs["Color2"]]
        else:
            order = list(n.inputs)
        for s in order:
            if s.type in ("RGBA", "VECTOR", "VALUE") and s.is_linked:
                r = trace(s, depth + 1)
                if r is not None:
                    return r
        return None

    csock = shader_color(out.inputs["Surface"])
    if csock is None:
        return info
    if not csock.is_linked:
        info["color"] = list(csock.default_value)[:3]
        return info
    img_node = trace(csock)
    if img_node is not None:
        info["image"] = img_node.image
        info["uv"] = uv_of(img_node)
    else:
        info["procedural"] = True
        warnings.append(f"material {mat.name}: no base colour image found (shown grey unless baked; see bake_vertex_colors)")
    return info


# ---- images go to one shared folder, named by content hash ----
tex_cache = {}


def write_image(img):
    if img is None:
        return None
    if img.name in tex_cache:
        return tex_cache[img.name]
    data = None
    if img.packed_file:
        data = bytes(img.packed_file.data)
    else:
        p = bpy.path.abspath(img.filepath)
        if os.path.exists(p):
            with open(p, "rb") as f:
                data = f.read()
    if data is None or not (data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff"):
        tmp = os.path.join(OUT, "_tmp_img.png")
        try:
            img.save_render(tmp, scene=scene)
            with open(tmp, "rb") as f:
                data = f.read()
            os.remove(tmp)
        except Exception as e:
            warnings.append(f"image {img.name}: cannot write ({e})")
            tex_cache[img.name] = None
            return None
    ext = "jpg" if data[:3] == b"\xff\xd8\xff" else "png"
    fn = f"{hashlib.sha1(data).hexdigest()[:20]}.{ext}"
    fp = os.path.join(TEXDIR, fn)
    if not os.path.exists(fp):
        with open(fp + ".part", "wb") as f:
            f.write(data)
        os.replace(fp + ".part", fp)
    tex_cache[img.name] = fn
    return fn


# ---- freeze evaluated meshes (modifiers, pose, blink 0) ----
dg = bpy.context.evaluated_depsgraph_get()
frozen = {}
for o in objs:
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    fo = bpy.data.objects.new(o.name + "__miru", me)
    fo.matrix_world = o.matrix_world.copy()
    scene.collection.objects.link(fo)
    frozen[o.name] = fo

# ---- optional: bake procedural colours to vertex colours (Cycles, CPU) ----
baked = set()
bake_objs = [frozen[o.name] for o in objs
             if BAKE_GROUPS and any(group_for(o, m) in BAKE_GROUPS for m in (list(o.data.materials) or [None]))]
if bake_objs:
    try:
        tb = time.time()
        for o in scene.objects:
            if not o.name.endswith("__miru"):
                o.hide_render = True
        btype = BAKE.get("type", "DIFFUSE")
        for fo in bake_objs:
            if btype == "EMIT":
                # Toon setups often put the visible colour on an Emission node: route it to the output.
                for i, slot in enumerate(fo.material_slots):
                    m = slot.material
                    if not m or not m.use_nodes:
                        continue
                    mc = m.copy()
                    nt = mc.node_tree
                    em = [n for n in nt.nodes if n.type == "EMISSION"]
                    if em:
                        for o_ in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
                            nt.links.new(em[0].outputs[0], o_.inputs["Surface"])
                    fo.data.materials[i] = mc
            ca = fo.data.color_attributes.new("MiruCol", "FLOAT_COLOR", "CORNER")
            fo.data.color_attributes.active_color = ca
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = 1
        scene.render.bake.target = "VERTEX_COLORS"
        bpy.ops.object.select_all(action="DESELECT")
        for fo in bake_objs:
            fo.select_set(True)
        vl.objects.active = bake_objs[0]
        if btype == "EMIT":
            bpy.ops.object.bake(type="EMIT", target="VERTEX_COLORS")
        else:
            bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, target="VERTEX_COLORS")
        baked = {fo.name for fo in bake_objs}
        print("MIRU bake", btype, round(time.time() - tb, 1), "s")
    except Exception as e:
        warnings.append(f"bake failed ({e})")
        traceback.print_exc()

# ---- glTF ----
bin_chunks = []
bin_len = 0
accessors, bufferViews, meshes, nodes, materials, textures, images = [], [], [], [], [], [], []
img_index = {}


def add_view(arr, target=None):
    global bin_len
    b = arr.tobytes()
    pad = (-bin_len) % 4
    if pad:
        bin_chunks.append(b"\x00" * pad)
        bin_len += pad
    bv = {"buffer": 0, "byteOffset": bin_len, "byteLength": len(b)}
    if target:
        bv["target"] = target
    bin_chunks.append(b)
    bin_len += len(b)
    bufferViews.append(bv)
    return len(bufferViews) - 1


def add_acc(arr, typ, comp, target=None, minmax=False):
    a = {"bufferView": add_view(arr, target), "componentType": comp, "count": int(arr.shape[0]), "type": typ}
    if minmax:
        a["min"] = [float(x) for x in arr.min(axis=0)]
        a["max"] = [float(x) for x in arr.max(axis=0)]
    accessors.append(a)
    return len(accessors) - 1


def tex_index(fn):
    if fn is None:
        return None
    if fn not in img_index:
        images.append({"uri": "../../tex/" + fn})
        textures.append({"source": len(images) - 1, "sampler": 0})
        img_index[fn] = len(textures) - 1
    return img_index[fn]


mat_index = {}


def material_for(mat, group, vc):
    key = (mat.name if mat else "_none", group, vc)
    if key in mat_index:
        return mat_index[key]
    info = find_surface(mat)
    bname = mat.name if mat else None
    extras = {"group": group, "blender": bname, "kind": "outline" if info["outline"] else "tex", "vc": vc}
    m = {"name": bname or "none", "extensions": {"KHR_materials_unlit": {}},
         "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 1.0}}
    m["doubleSided"] = not (mat and mat.use_backface_culling)
    if info.get("side") in ("front", "back"):
        m["doubleSided"] = False
        if info["side"] == "back":
            extras["backSide"] = True
    pbr = m["pbrMetallicRoughness"]
    alpha_img = info["alpha_image"]
    if info["outline"]:
        pbr["baseColorFactor"] = info["color"] + [1.0]
    elif vc:
        # Colour comes from baked vertex colours; the texture slot (if any) only carries alpha.
        if alpha_img is not None:
            ti = tex_index(write_image(alpha_img))
            if ti is not None:
                pbr["baseColorTexture"] = {"index": ti}
                extras["alphaFromMap"] = True
    else:
        ti = tex_index(write_image(info["image"])) if info["image"] is not None else None
        if ti is not None:
            pbr["baseColorTexture"] = {"index": ti}
        else:
            pbr["baseColorFactor"] = info["color"] + [1.0]
        if alpha_img is not None and alpha_img != info["image"]:
            fn = write_image(alpha_img)
            if fn:
                extras["alphaUri"] = "../../tex/" + fn
    if alpha_img is not None:
        m["alphaMode"] = "MASK"
        m["alphaCutoff"] = 0.5
    elif info["alpha"] < 0.999:
        m["alphaMode"] = "BLEND"
        pbr["baseColorFactor"] = pbr.get("baseColorFactor", [1, 1, 1, 1])[:3] + [info["alpha"]]
    m["extras"] = extras
    materials.append(m)
    mat_index[key] = (len(materials) - 1, info)
    return mat_index[key]


def world_np(o, co):
    M = np.array(o.matrix_world, dtype=np.float64)
    return co @ M[:3, :3].T + M[:3, 3]


def to_gl(p):
    # Blender (x, y, z) -> glTF (x, z, -y)
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1)


def read_positions(mesh):
    n = len(mesh.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", co)
    return co.reshape(n, 3)


# Blink shapes: positions at each sample. Meshes whose vertex count changes with
# blink (e.g. geometry nodes) are exported once per sample instead.
blink_pos, blink_frozen = {}, {}
if has_blink:
    for s in BLINK_SAMPLES:
        set_blink(s)
        dg = bpy.context.evaluated_depsgraph_get()
        for o in objs:
            me_ = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
            fo_ = bpy.data.objects.new(o.name + f"__miru_b{s}", me_)
            fo_.matrix_world = o.matrix_world.copy()
            blink_frozen.setdefault(o.name, []).append((s, fo_))
            blink_pos.setdefault(o.name, []).append(read_positions(me_))
    set_blink(0.0)

stats = []


def export_obj(src, fo, node_name, node_extras, blink_arrs):
    me = fo.data
    me.calc_loop_triangles()
    co = read_positions(me)
    nl = len(me.loops)
    vidx = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", vidx)
    ntri = len(me.loop_triangles)
    if ntri == 0:
        return False
    tri = np.empty(ntri * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("loops", tri)
    tri = tri.reshape(ntri, 3)
    tmat = np.empty(ntri, dtype=np.int64)
    me.loop_triangles.foreach_get("material_index", tmat)
    cn = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get("vector", cn)
    cn = cn.reshape(nl, 3)
    uv_cache = {}

    def uv_layer(name):
        if name in (None, "?") or name not in me.uv_layers:
            lay = next((u for u in me.uv_layers if u.active_render), None)
            lay = lay or (me.uv_layers[0] if len(me.uv_layers) else None)
        else:
            lay = me.uv_layers[name]
        if lay is None:
            return None
        if lay.name not in uv_cache:
            a = np.empty(nl * 2, dtype=np.float32)
            lay.uv.foreach_get("vector", a)
            uv_cache[lay.name] = a.reshape(nl, 2)
        return uv_cache[lay.name]

    col = None
    vc = fo.name in baked and "MiruCol" in me.color_attributes
    if vc:
        c = np.empty(nl * 4, dtype=np.float32)
        me.color_attributes["MiruCol"].data.foreach_get("color", c)
        col = c.reshape(nl, 4)[:, :3]

    pw = to_gl(world_np(fo, co)).astype(np.float32)
    nm = np.array(fo.matrix_world.to_3x3().inverted_safe().transposed(), dtype=np.float64)
    nw = cn.astype(np.float64) @ nm.T
    nw /= np.maximum(np.linalg.norm(nw, axis=1, keepdims=True), 1e-12)
    nw = to_gl(nw).astype(np.float32)

    deltas = None
    if blink_arrs:
        ds = [to_gl(world_np(fo, a)).astype(np.float32) - pw for a in blink_arrs]
        if any(np.abs(d).max() > 1e-7 for d in ds):
            deltas = ds

    prims = []
    for mi in sorted(set(tmat.tolist())):
        mat = me.materials[mi] if mi < len(me.materials) else None
        g = group_for(src, mat)
        midx, info = material_for(mat, g, vc)
        sel = tri[tmat == mi]
        loops_used = sel.reshape(-1)
        uv = uv_layer(info.get("uv") if info.get("image") is not None else info.get("alpha_uv"))
        keycols = [vidx[loops_used].astype(np.float64)[:, None], np.round(cn[loops_used] * 1000)]
        if uv is not None:
            keycols.append(np.round(uv[loops_used] * 100000))
        key = np.concatenate(keycols, axis=1)
        _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.reshape(-1)
        L = loops_used[first]
        V = vidx[L]
        attrs = {"POSITION": add_acc(pw[V], "VEC3", 5126, 34962, True), "NORMAL": add_acc(nw[L], "VEC3", 5126, 34962)}
        if uv is not None:
            u = uv[L].copy()
            u[:, 1] = 1.0 - u[:, 1]
            attrs["TEXCOORD_0"] = add_acc(u.astype(np.float32), "VEC2", 5126, 34962)
        if col is not None:
            attrs["COLOR_0"] = add_acc(np.ascontiguousarray(col[L]).astype(np.float32), "VEC3", 5126, 34962)
        attrs["_VI"] = add_acc(V.astype(np.float32), "SCALAR", 5126, 34962)
        p = {"attributes": attrs, "indices": add_acc(inv.astype(np.uint32), "SCALAR", 5125, 34963), "material": midx, "mode": 4}
        if deltas is not None:
            p["targets"] = [{"POSITION": add_acc(np.ascontiguousarray(d[V]), "VEC3", 5126, 34962, True)} for d in deltas]
        prims.append(p)
        stats.append({"part": node_name, "material": mat.name if mat else None, "group": g, "verts": int(len(L)), "tris": int(len(sel))})
    mesh = {"name": node_name, "primitives": prims}
    if deltas is not None:
        mesh["weights"] = [0.0] * len(deltas)
        mesh["extras"] = {"blinkSamples": BLINK_SAMPLES}
    meshes.append(mesh)
    nodes.append({"name": node_name, "mesh": len(meshes) - 1, "extras": node_extras})
    return True


stepped = []
for o in objs:
    fo = frozen[o.name]
    nv = len(fo.data.vertices)
    ex = {"blender": o.name, "vertsOriginal": len(o.data.vertices), "vertsExported": nv,
          "vertexIsOriginal": nv == len(o.data.vertices)}
    arrs = blink_pos.get(o.name)
    if arrs and not all(a.shape[0] == nv for a in arrs):
        stepped.append(o.name)
        ex["blinkVariant"] = 0.0
        ex["blinkSamples"] = BLINK_SAMPLES
        export_obj(o, fo, o.name, ex, None)
        for s, fo_ in blink_frozen[o.name]:
            ex2 = dict(ex, blinkVariant=s, vertsExported=len(fo_.data.vertices),
                       vertexIsOriginal=len(fo_.data.vertices) == len(o.data.vertices))
            export_obj(o, fo_, f"{o.name}@{s}", ex2, None)
    else:
        export_obj(o, fo, o.name, ex, arrs)
    if not ex["vertexIsOriginal"]:
        warnings.append(f"{o.name}: modifiers change the vertex count ({len(o.data.vertices)} -> {nv}); "
                        "clicked vertex numbers refer to the evaluated mesh")

gltf = {
    "asset": {"version": "2.0", "generator": "miru3D 0.2.0 export_blend.py"},
    "extensionsUsed": ["KHR_materials_unlit"],
    "scene": 0,
    "scenes": [{"nodes": list(range(len(nodes)))}],
    "nodes": nodes, "meshes": meshes, "materials": materials,
    "accessors": accessors, "bufferViews": bufferViews,
    "buffers": [{"uri": "model.bin", "byteLength": bin_len}],
    "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
}
if textures:
    gltf["textures"] = textures
    gltf["images"] = images

with open(os.path.join(OUT, "model.bin"), "wb") as f:
    for c in bin_chunks:
        f.write(c)
with open(os.path.join(OUT, "model.gltf"), "w", encoding="utf-8") as f:
    json.dump(gltf, f, ensure_ascii=False)

meta = {
    "src": bpy.data.filepath,
    "parts": [o.name for o in objs],
    "skipped": skipped,
    "blink": {"has": has_blink and any("targets" in p for m in meshes for p in m["primitives"]) or bool(stepped),
              "keys": blink_names, "samples": BLINK_SAMPLES, "stepped": stepped},
    "disabled_modifiers": disabled,
    "baked": sorted(n.replace("__miru", "") for n in baked),
    "warnings": warnings,
    "stats": stats,
    "seconds": round(time.time() - T0, 1),
}
with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=1)
print("MIRU done", meta["seconds"], "s", "warnings", warnings)
