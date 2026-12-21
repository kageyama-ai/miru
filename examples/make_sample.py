# Builds a small sample .blend from Blender's own primitives, to try miru3D end to end.
#
#   blender -b --factory-startup --python examples/make_sample.py -- examples/sample/suzanne_blink.blend
#
# Contents:
#   Head    Suzanne with a packed, generated texture, a Subdivision modifier and a "Blink" shape key
#   Eye_L/R small spheres whose own "Blink" key is driven by the Head's "Blink" (a common rig pattern)
#   Hair    a flattened torus with a plain material named "Hair" (hidden by the Hair button)
import bpy, bmesh, os, sys
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(os.path.dirname(__file__), "sample", "suzanne_blink.blend")
out = os.path.abspath(out)
os.makedirs(os.path.dirname(out), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---- head ----
bpy.ops.mesh.primitive_monkey_add(size=0.2, location=(0, 0, 1.5))
head = bpy.context.active_object
head.name = "Head"
bpy.ops.object.shade_smooth()

img = bpy.data.images.new("SkinTex", 128, 128, alpha=False)
px = []
for y in range(128):
    for x in range(128):
        c = 0.85 if ((x // 16) + (y // 16)) % 2 == 0 else 0.7
        px += [c, c * 0.82, c * 0.75, 1.0]
img.pixels = px
img.pack()

mat = bpy.data.materials.new("Skin")
mat.use_nodes = True
nt = mat.node_tree
bsdf = nt.nodes["Principled BSDF"]
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
head.data.materials.append(mat)

head.modifiers.new("Subdivision", "SUBSURF").levels = 1

# Blink: pull the verts around each eye socket toward the socket's centre height.
head.shape_key_add(name="Basis")
blink = head.shape_key_add(name="Blink")
M = head.matrix_world
for side in (1, -1):
    c = Vector((0.045 * side, -0.06, 1.525))
    for i, v in enumerate(head.data.vertices):
        w = M @ v.co
        d = Vector((w.x - c.x, w.z - c.z)).length
        if w.y < -0.05 and d < 0.028:
            k = 1.0 - d / 0.028
            nw = w.copy()
            nw.z = w.z + (c.z - w.z) * k
            blink.data[i].co = M.inverted() @ nw

# ---- eyes ----
eye_mat = bpy.data.materials.new("Eye")
eye_mat.use_nodes = True
eye_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.1, 0.2, 0.6, 1)
for side, name in ((1, "Eye_L"), (-1, "Eye_R")):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.017, location=(0.045 * side, -0.063, 1.525), segments=16, ring_count=8)
    e = bpy.context.active_object
    e.name = name
    e.data.materials.append(eye_mat)
    e.shape_key_add(name="Basis")
    kb = e.shape_key_add(name="Blink")
    for i, v in enumerate(e.data.vertices):
        kb.data[i].co = Vector((v.co.x, v.co.y, v.co.z * 0.15))
    fc = kb.driver_add("value")
    var = fc.driver.variables.new()
    var.name = "b"
    var.targets[0].id_type = "KEY"
    var.targets[0].id = head.data.shape_keys
    var.targets[0].data_path = 'key_blocks["Blink"].value'
    fc.driver.expression = "b"

# ---- hair ----
bpy.ops.mesh.primitive_torus_add(major_radius=0.1, minor_radius=0.035, location=(0, 0.01, 1.58))
hair = bpy.context.active_object
hair.name = "Hair"
hair.scale = (1.0, 1.0, 0.45)
hm = bpy.data.materials.new("Hair")
hm.use_nodes = True
hm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.18, 0.08, 1)
hair.data.materials.append(hm)

bpy.ops.wm.save_as_mainfile(filepath=out)
print("SAMPLE saved", out)
