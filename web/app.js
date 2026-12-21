// miru3D viewer: turn the exported model, compare versions, overlay references, click to leave marks.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { t, applyStatic, switchLang } from './i18n.js';

applyStatic();
const $ = (id) => document.getElementById(id);
document.querySelectorAll('#angles button[data-side]').forEach((b) => { b.textContent = t(b.dataset.side) + b.textContent; });
$('bLang').onclick = switchLang;

const canvas = $('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;

const loader = new GLTFLoader();
const texLoader = new THREE.TextureLoader();
const D2R = Math.PI / 180;

// ---------- state ----------
const S = {
  versions: [], mainId: null, cmpMode: 'none', cmpId: null,
  ortho: false, hair: true, gray: false, mark: true, blink: 0,
  over: false, refPin: 'auto', refs: [], frame: null,
  marks: [], pending: null, bg: '#3a3a3a', lastLatest: null, info: {},
};
const templates = new Map(); // version id -> Promise<{root, matInfo, box, size}>
let needRender = true;
function requestRender() { needRender = true; }

// ---------- camera ----------
// az: yaw in degrees, 0 = looking at the Blender front (from -Y), + = toward the model's left (+X).
const YOSE = { px: 0, py: 0, t: -1e9, h: null, busy: false };
const persp = new THREE.PerspectiveCamera(28, 1, 0.005, 50);
const ORTHO_H0 = 0.2;
const ortho = new THREE.OrthographicCamera(-ORTHO_H0, ORTHO_H0, ORTHO_H0, -ORTHO_H0, -50, 50);
let camera = persp;
let controls = null;
persp.position.set(0, 1, 3);
ortho.position.copy(persp.position);

function makeControls(target) {
  if (controls) controls.dispose();
  controls = new OrbitControls(camera, canvas);
  controls.target.copy(target);
  controls.enableDamping = false;
  controls.screenSpacePanning = true;
  controls.rotateSpeed = 0.7;
  controls.zoomSpeed = 1.1;
  controls.minDistance = S.scale ? S.scale * 0.02 : 0.01;
  controls.maxDistance = S.scale ? S.scale * 20 : 100;
  controls.minZoom = 0.01;
  controls.maxZoom = 1000;
  controls.touches = { ONE: THREE.TOUCH.ROTATE, TWO: THREE.TOUCH.DOLLY_PAN };
  controls.addEventListener('change', () => { if (S.over && !S.overSnapping) setOverlay(false); yoseNaosu(); requestRender(); });
  controls.update();
}
makeControls(new THREE.Vector3(0, 1, 0));

function viewHalfHeightAtTarget() {
  if (camera === persp) return persp.position.distanceTo(controls.target) * Math.tan(persp.fov * D2R / 2);
  return ORTHO_H0 / ortho.zoom;
}

function setOrtho(on) {
  if (on === S.ortho) return;
  const h = viewHalfHeightAtTarget();
  const tgt = controls.target.clone();
  const dir = camera.position.clone().sub(tgt);
  const dist = dir.length();
  if (on) {
    ortho.position.copy(camera.position);
    ortho.up.copy(camera.up);
    ortho.zoom = ORTHO_H0 / h;
    camera = ortho;
  } else {
    const d = h / Math.tan(persp.fov * D2R / 2);
    persp.position.copy(tgt).add(dir.normalize().multiplyScalar(d || dist));
    camera = persp;
  }
  S.ortho = on;
  $('bOrtho').classList.toggle('on', on);
  resize();
  camera.updateProjectionMatrix();
  makeControls(tgt);
  requestRender();
}

function getView() {
  const v = camera.position.clone().sub(controls.target);
  const r = v.length();
  return {
    az: +(Math.atan2(v.x, v.z) / D2R).toFixed(1),
    el: +(Math.asin(THREE.MathUtils.clamp(v.y / r, -1, 1)) / D2R).toFixed(1),
    ortho: S.ortho,
    half_h_m: +viewHalfHeightAtTarget().toFixed(4),
    target_gl: controls.target.toArray().map((x) => +x.toFixed(4)),
    dist: +r.toFixed(4),
  };
}

function setView(az, el, opts = {}) {
  const tgt = opts.target ? new THREE.Vector3().fromArray(opts.target) : controls.target.clone();
  const keepH = opts.half_h_m || viewHalfHeightAtTarget();
  if (opts.ortho !== undefined) setOrtho(opts.ortho);
  const dist = S.ortho ? Math.max(1, (S.scale || 1) * 2) : keepH / Math.tan(persp.fov * D2R / 2);
  const p = new THREE.Vector3(Math.sin(az * D2R) * Math.cos(el * D2R), Math.sin(el * D2R), Math.cos(az * D2R) * Math.cos(el * D2R)).multiplyScalar(dist).add(tgt);
  camera.position.copy(p);
  camera.up.set(0, 1, 0);
  if (S.ortho) { ortho.zoom = ORTHO_H0 / keepH; ortho.updateProjectionMatrix(); }
  controls.target.copy(tgt);
  camera.lookAt(tgt);
  controls.update();
  requestRender();
}

// Near/far planes follow the model size so tiny and huge models both work.
function fitClipping(size) {
  S.scale = size;
  persp.near = Math.max(1e-4, size * 0.002); persp.far = size * 100; persp.updateProjectionMatrix();
  ortho.near = -size * 50; ortho.far = size * 50; ortho.updateProjectionMatrix();
  makeControls(controls.target.clone());
}

// ---------- scenes (main / compare) ----------
function makeScene() {
  const sc = new THREE.Scene();
  const amb = new THREE.AmbientLight(0xffffff, 0.55);
  const key = new THREE.DirectionalLight(0xffffff, 1.9);
  const fill = new THREE.DirectionalLight(0xffffff, 0.35);
  sc.add(amb, key, key.target, fill, fill.target);
  const marks = new THREE.Group(); marks.name = 'marks';
  sc.add(marks);
  return { sc, key, fill, marks, root: null, id: null };
}
const MAIN = makeScene();
const CMP = makeScene();

// ---------- materials ----------
// alphaMap normally reads the green channel; our alpha lives in the A channel.
function patchAlphaFromA(mat) {
  mat.onBeforeCompile = (sh) => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <alphamap_fragment>',
      '#ifdef USE_ALPHAMAP\n diffuseColor.a *= texture2D( alphaMap, vAlphaMapUv ).a;\n#endif');
  };
  mat.customProgramCacheKey = () => 'alphaA';
}

function buildMaterials(gm, geom, baseUrl) {
  const ex = gm.userData || {};
  const kind = ex.kind || 'tex';
  const side = ex.backSide ? THREE.BackSide : (gm.side === THREE.DoubleSide ? THREE.DoubleSide : THREE.FrontSide);
  const alphaTest = gm.alphaTest || 0;
  const blend = gm.transparent && !alphaTest;
  let tex, gray;
  if (kind === 'outline') {
    tex = new THREE.MeshBasicMaterial({ color: gm.color.clone(), side });
    gray = null; // outlines are hidden in clay mode
  } else {
    const vc = !!ex.vc && !!geom.attributes.color;
    let alphaMap = null;
    if (vc && gm.map) alphaMap = gm.map;               // baked colours: texture only carries alpha
    if (ex.alphaUri) {                                  // alpha in a separate image
      alphaMap = texLoader.load(new URL(ex.alphaUri, baseUrl).href, () => requestRender());
      alphaMap.flipY = false;
    }
    const map = vc ? null : (gm.map || null);
    const common = { side, alphaMap, alphaTest: alphaMap ? 0.5 : alphaTest, transparent: blend, opacity: gm.opacity };
    tex = new THREE.MeshBasicMaterial({ ...common, map, vertexColors: vc, color: vc || map ? 0xffffff : gm.color.clone() });
    // Clay keeps the cut-out alpha so hair cards still look like hair.
    gray = new THREE.MeshStandardMaterial({ ...common, map: null, color: ex.group === 'eye' ? 0xcfcac4 : 0xc4c0bb, roughness: 0.88, metalness: 0 });
    if (!alphaMap && map && alphaTest) { gray.alphaMap = map; gray.alphaTest = alphaTest; patchAlphaFromA(gray); }
    if (alphaMap) { patchAlphaFromA(tex); if (gray.alphaMap) patchAlphaFromA(gray); }
  }
  return { tex, gray, kind, group: ex.group, material: ex.blender };
}

async function loadTemplate(id) {
  if (templates.has(id)) return templates.get(id);
  const p = (async () => {
    const url = `/versions/${encodeURIComponent(id)}/model.gltf`;
    const baseUrl = new URL(url, location.href).href;
    const g = await loader.loadAsync(url);
    const root = g.scene;
    const matInfo = new Map(); // geometry -> info
    const faceBox = new THREE.Box3(), allBox = new THREE.Box3();
    root.updateMatrixWorld(true);
    root.traverse((o) => {
      if (!o.isMesh) return;
      let n = o; while (n && !(n.userData && n.userData.blender)) n = n.parent;
      const ud = n ? n.userData : {};
      const info = buildMaterials(o.material, o.geometry, baseUrl);
      info.part = ud.blender || o.name;
      info.vertexIsOriginal = ud.vertexIsOriginal !== false;
      info.variant = ud.blinkVariant;
      info.variantSamples = ud.blinkSamples;
      info.hasMorph = !!(o.morphTargetInfluences && o.morphTargetInfluences.length);
      let m = o; let smp = null;
      while (m && !smp) { smp = m.userData && m.userData.blinkSamples; m = m.parent; }
      info.samples = smp || null;
      matInfo.set(o.geometry, info);
      o.frustumCulled = false;
      if (info.kind === 'outline' || (info.variant !== undefined && info.variant !== 0)) return;
      o.geometry.computeBoundingBox();
      const b = o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld);
      allBox.union(b);
      if (info.group === 'face') faceBox.union(b);
    });
    const box = faceBox.isEmpty() ? allBox : faceBox;
    const size = allBox.isEmpty() ? 1 : allBox.getSize(new THREE.Vector3()).length();
    return { root, matInfo, box, size, all: allBox, hasFace: !faceBox.isEmpty() };
  })();
  templates.set(id, p);
  p.catch(() => templates.delete(id));
  if (templates.size > 5) {
    const keep = new Set([S.mainId, S.cmpId, id]);
    for (const k of templates.keys()) { if (!keep.has(k) && templates.size > 5) templates.delete(k); }
  }
  return p;
}

async function putVersion(slot, id) {
  if (slot.id === id && slot.root) return;
  if (slot.root) { slot.sc.remove(slot.root); slot.root = null; }
  slot.id = id;
  if (!id) { requestRender(); return; }
  setStatus(t('loading'));
  const tm = await loadTemplate(id);
  if (slot.id !== id) return;
  const inst = tm.root.clone(true);
  inst.userData.matInfo = tm.matInfo;
  slot.root = inst;
  slot.tbox = tm.box;
  slot.size = tm.size;
  slot.sc.add(inst);
  applyLook(slot);
  drawMarks();
  setStatus('');
  requestRender();
}

function nearest(list, b) { let best = list[0]; for (const s of list) if (Math.abs(s - b) < Math.abs(best - b)) best = s; return best; }

function applyLook(slot) {
  if (!slot.root) return;
  const mi = slot.root.userData.matInfo;
  const b = S.blink;
  slot.root.traverse((o) => {
    if (!o.isMesh) return;
    const info = mi.get(o.geometry);
    if (!info) return;
    let vis = true;
    if (info.group === 'hair' && !S.hair) vis = false;
    if (S.gray && !info.gray) vis = false;
    if (info.variant !== undefined) {
      // Meshes whose vertex count changes with blink: show only the closest exported step.
      vis = vis && Math.abs(info.variant - nearest([0, ...(info.variantSamples || [])], b)) < 1e-6;
    }
    o.visible = vis;
    const m = S.gray ? info.gray : info.tex;
    if (m) o.material = m;
    if (info.hasMorph) {
      const smp = [0, ...(info.samples || [])];
      const inf = o.morphTargetInfluences; inf.fill(0);
      let i = 0; while (i < smp.length - 2 && b > smp[i + 1]) i++;
      const f = THREE.MathUtils.clamp((b - smp[i]) / (smp[i + 1] - smp[i]), 0, 1);
      if (i > 0) inf[i - 1] = 1 - f;
      inf[i] = f;
    }
  });
}

// ---------- drawing ----------
function placeLights(slot, cam = camera, tgt = controls.target) {
  const fwd = cam.position.clone().sub(tgt).normalize();
  const right = new THREE.Vector3().crossVectors(cam.up, fwd).normalize();
  const up = new THREE.Vector3().crossVectors(fwd, right).normalize();
  slot.key.position.copy(tgt).add(fwd.clone().add(right.clone().multiplyScalar(-0.9)).add(up.clone().multiplyScalar(0.7)));
  slot.key.target.position.copy(tgt);
  slot.fill.position.copy(tgt).add(fwd.clone().add(right.clone().multiplyScalar(0.8)).add(up.clone().multiplyScalar(-0.3)));
  slot.fill.target.position.copy(tgt);
}
function halves() {
  const W = canvas.clientWidth, H = canvas.clientHeight;
  if (S.cmpId) return { W, H, main: { x: W / 2, w: W / 2 }, cmp: { x: 0, w: W / 2 } };
  return { W, H, main: { x: 0, w: W }, cmp: null };
}
function resize() {
  const W = canvas.clientWidth, H = canvas.clientHeight;
  renderer.setSize(W, H, false);
  const hv = halves();
  const aspect = hv.main.w / Math.max(1, H);
  persp.aspect = aspect; persp.updateProjectionMatrix();
  ortho.left = -ORTHO_H0 * aspect; ortho.right = ORTHO_H0 * aspect; ortho.top = ORTHO_H0; ortho.bottom = -ORTHO_H0; ortho.updateProjectionMatrix();
  $('lblL').style.display = S.cmpId ? '' : 'none';
  $('lblR').style.left = (hv.main.x + 8) + 'px';
  if (S.over) layoutOverlay();
  requestRender();
}
window.addEventListener('resize', resize);

let READY = false, saveT = 0;
function saveState() {
  if (!READY) return;
  clearTimeout(saveT);
  saveT = setTimeout(() => saveNow(getView()), 400);
}
setInterval(() => { if (READY) saveNow(getView()); }, 1500);
function saveNow(v) {
  const o = { cmp: S.cmpMode, hair: S.hair ? '1' : '0', gray: S.gray ? '1' : '0', ortho: S.ortho ? '1' : '0', blink: String(S.blink), az: String(v.az), el: String(v.el), h: String(v.half_h_m) };
  try { localStorage.setItem('miru_view', JSON.stringify(o)); } catch (e) { /* still works without it */ }
}
function renderNow() {
  // Keep mark sprites the same size on screen in ortho mode.
  const ms = S.ortho ? (ORTHO_H0 / ortho.zoom) * 2 * 0.12 : 0.05;
  for (const g of [MAIN.marks, CMP.marks]) g.children.forEach((s) => s.scale.set(ms, ms, 1));
  const hv = halves();
  renderer.setScissorTest(true);
  const bg = new THREE.Color(S.bg);
  for (const [slot, r] of [[MAIN, hv.main], [CMP, hv.cmp]]) {
    if (!r) continue;
    placeLights(slot);
    renderer.setViewport(r.x, 0, r.w, hv.H);
    renderer.setScissor(r.x, 0, r.w, hv.H);
    renderer.setClearColor(bg, 1);
    renderer.render(slot.sc, camera);
  }
  renderer.setScissorTest(false);
  const v = getView();
  $('hud').textContent = t('hud', { az: v.az, el: v.el, proj: S.ortho ? t('ortho') : t('persp'), cm: (v.half_h_m * 200).toFixed(1) });
  saveState();
}
function loop() {
  if (needRender) { needRender = false; renderNow(); updateRefAuto(); }
  requestAnimationFrame(loop);
}

// ---------- versions ----------
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function vlabel(v) {
  const d = new Date(v.src_mtime * 1000);
  const tt = `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}:${String(d.getSeconds()).padStart(2, '0')}`;
  return `${v.name}  (${v.label} ${tt})`;
}
function fillSelects() {
  const vs = [...S.versions].reverse();
  $('selVer').innerHTML = vs.map((v) => `<option value="${esc(v.id)}">${esc(vlabel(v))}</option>`).join('');
  if (S.mainId) $('selVer').value = S.mainId;
  $('selCmp').innerHTML = `<option value="none">${t('none')}</option><option value="prev">${t('prev')}</option>` + vs.map((v) => `<option value="${esc(v.id)}">${esc(vlabel(v))}</option>`).join('');
  $('selCmp').value = S.cmpMode;
}
function prevOf(id) {
  const i = S.versions.findIndex((v) => v.id === id);
  return i > 0 ? S.versions[i - 1].id : null;
}
async function syncCompare() {
  let id = null;
  if (S.cmpMode === 'prev') id = prevOf(S.mainId);
  else if (S.cmpMode !== 'none') id = S.cmpMode;
  if (id === S.mainId) id = null;
  S.cmpId = id;
  const v = S.versions.find((x) => x.id === id);
  $('lblL').textContent = v ? `${t('compare')}: ${vlabel(v)}` : '';
  resize();
  await putVersion(CMP, id);
}
async function showMain(id) {
  S.mainId = id;
  const v = S.versions.find((x) => x.id === id);
  $('lblR').textContent = v ? vlabel(v) : '';
  $('selVer').value = id;
  $('blinkGrp').style.display = v && v.blink && v.blink.has ? '' : 'none';
  await putVersion(MAIN, id);
  if (!S.fitted && MAIN.tbox && !MAIN.tbox.isEmpty()) {
    S.fitted = true;
    fitClipping(MAIN.size || 1);
    const c = MAIN.tbox.getCenter(new THREE.Vector3());
    const sz = MAIN.tbox.getSize(new THREE.Vector3());
    const aspect = halves().main.w / Math.max(1, halves().H);
    const half = Math.max(sz.y / 2, sz.x / 2 / aspect) * 1.25;
    setView(0, 0, { target: c.toArray(), half_h_m: half });
  }
  await syncCompare();
  renderMarks();
}

async function poll() {
  try {
    const r = await fetch('/api/versions').then((x) => x.json());
    const before = S.versions.map((v) => v.id).join(',');
    S.versions = r.versions;
    if (before !== S.versions.map((v) => v.id).join(',')) fillSelects();
    const latest = S.versions.length ? S.versions[S.versions.length - 1].id : null;
    if (latest && (!S.mainId || ($('auto').checked && latest !== S.lastLatest && latest !== S.mainId))) {
      S.lastLatest = latest;
      await showMain(latest);
    }
    S.lastLatest = latest;
    let st = '';
    if (r.current) st = t('exporting', { name: r.current });
    if (r.queue && r.queue.length) st += '  ' + t('waiting', { n: r.queue.length });
    if (r.last_error && Date.now() / 1000 - r.last_error.at < 600) st += '  ' + t('failed', { name: r.last_error.src.split(/[\\/]/).pop() });
    if (!S.versions.length && !st) st = t('noVersions');
    setStatus(st, true);
  } catch (e) { setStatus(t('noServer'), true); }
}
// Short messages (copied, saved...) stay for a few seconds even when the poll updates the status.
let statusBase = '', flash = { s: '', until: 0 };
function setStatus(s, fromPoll) {
  if (fromPoll) statusBase = s; else flash = { s, until: s ? Date.now() + 3500 : 0 };
  $('status').textContent = Date.now() < flash.until ? flash.s : statusBase;
  $('status').style.display = $('status').textContent ? '' : 'none';
}

// ---------- reference pictures (optional, from config "references") ----------
async function loadRefs() {
  const r = await fetch('/api/refs').then((x) => x.json());
  S.refs = r.refs; S.frame = r.frame;
  if (!S.refs.length) return;
  $('refWrap').style.display = '';
  if (S.frame) $('overGrp').style.display = '';
  const bx = $('refbtns');
  bx.innerHTML = `<button data-k="auto" class="on">${t('auto')}</button>` + S.refs.map((f) => `<button data-k="${esc(f.key)}">${esc(f.label || f.key)}</button>`).join('');
  bx.querySelectorAll('button').forEach((b) => b.onclick = () => {
    S.refPin = b.dataset.k;
    bx.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
    updateRefAuto(true);
  });
  updateRefAuto(true);
}
function angDiff(a, b) { const d = ((a - b) % 360 + 540) % 360 - 180; return Math.abs(d); }
function currentRef() {
  if (!S.refs.length) return null;
  if (S.refPin !== 'auto') return S.refs.find((r) => r.key === S.refPin);
  const az = getView().az;
  let best = null; for (const r of S.refs) if (!best || angDiff(az, r.az || 0) < angDiff(az, best.az || 0)) best = r;
  return best;
}
let shownRef = null;
function updateRefAuto(force) {
  const r = currentRef();
  if (!r || (!force && shownRef === r.key)) return;
  shownRef = r.key;
  $('refimg').src = `/api/ref/${encodeURIComponent(r.key)}`;
  $('reflabel').textContent = `${r.label || r.key} (${r.az || 0}°)`;
}
$('refimg').onclick = () => { $('modalImg').src = $('refimg').src; $('modal').style.display = 'block'; };
$('modal').onclick = () => { $('modal').style.display = 'none'; };

// Overlay: put the reference picture on top, in an orthographic view whose frame
// matches the picture (reference_frame: width_m across the picture, centred at center_height_m).
function overlayBox() {
  const hv = halves(); const H = hv.H; const fr = S.frame;
  const ar = fr.px[0] / fr.px[1];
  let bw = hv.main.w, bh = bw / ar; if (bh > H) { bh = H; bw = bh * ar; }
  return { x: hv.main.x + (hv.main.w - bw) / 2, y: (H - bh) / 2, w: bw, h: bh, H };
}
function layoutOverlay() {
  const b = overlayBox(); const el = $('overlay');
  el.style.left = b.x + 'px'; el.style.top = b.y + 'px'; el.style.width = b.w + 'px'; el.style.height = b.h + 'px';
}
function setOverlay(on) {
  S.over = on; $('bOver').classList.toggle('on', on);
  $('overlay').style.display = on ? 'block' : 'none';
  if (!on) return;
  const r = currentRef(); if (!r || !S.frame) return;
  const b = overlayBox();
  const halfH = (S.frame.width_m / 2) / (b.w / b.h) * (b.H / b.h);
  S.overSnapping = true;
  setOrtho(true);
  setView(r.az || 0, 0, { target: [S.frame.center_x_m || 0, S.frame.center_height_m, 0], half_h_m: halfH, ortho: true });
  S.overSnapping = false;
  $('overlay').src = `/api/ref/${encodeURIComponent(r.key)}`;
  $('overlay').style.opacity = $('overOp').value / 100;
  layoutOverlay();
}
$('bOver').onclick = () => setOverlay(!S.over);
$('overOp').oninput = () => { $('overlay').style.opacity = $('overOp').value / 100; };

// ---------- marks ----------
const MARK_COL = '#00e5ff', PEND_COL = '#ffd400';
function numSprite(text, col) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d');
  g.beginPath(); g.arc(64, 64, 22, 0, Math.PI * 2); g.fillStyle = col; g.fill();
  g.lineWidth = 6; g.strokeStyle = '#000'; g.stroke();
  g.font = 'bold 44px sans-serif'; g.fillStyle = '#fff'; g.strokeStyle = '#000'; g.lineWidth = 8; g.textAlign = 'left'; g.textBaseline = 'middle';
  g.strokeText(text, 88, 64); g.fillText(text, 88, 64);
  const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tx, depthTest: false, depthWrite: false, sizeAttenuation: false }));
  s.scale.set(0.05, 0.05, 1); s.center.set(0.5, 0.5); s.renderOrder = 999;
  return s;
}
function clearGroup(g) { while (g.children.length) { const c = g.children.pop(); if (c.material.map) c.material.map.dispose(); c.material.dispose(); } }
function drawMarks() {
  clearGroup(MAIN.marks); clearGroup(CMP.marks);
  S.marks.forEach((m, i) => {
    for (const slot of [MAIN, CMP]) {
      if (!slot.id || m.version !== slot.id || !m.point_gl) continue;
      const s = numSprite(String(i + 1), MARK_COL); s.position.fromArray(m.point_gl); slot.marks.add(s);
    }
  });
  if (S.pending) { const s = numSprite('?', PEND_COL); s.position.fromArray(S.pending.point_gl); S.pending.slot.marks.add(s); }
  requestRender();
}
async function loadMarks() {
  const r = await fetch('/api/marks').then((x) => x.json());
  S.marks = r.rows; renderMarks(); drawMarks();
}
function joinPath(dir, relPath) {
  const sep = dir.includes('\\') ? '\\' : '/';
  return dir.replace(/[\\/]+$/, '') + sep + relPath.split('/').join(sep);
}
// The text that goes to the clipboard: a short instruction, the mark as JSON, and the screenshot path.
function markForAI(m) {
  const o = { ...m }; delete o.point_gl;
  const img = o.image && S.info.data_dir ? joinPath(S.info.data_dir, o.image) : o.image;
  if (img) o.image = img;
  return `${t('copyHead')}\n\n\`\`\`json\n${JSON.stringify(o, null, 1)}\n\`\`\`\n${img ? t('copyImg', { path: img }) + '\n' : ''}`;
}
async function copyText(s) {
  // The async clipboard API can hang without focus/permission; give it a second, then fall back.
  try {
    const ok = await Promise.race([navigator.clipboard.writeText(s).then(() => true), new Promise((r) => setTimeout(() => r(false), 1000))]);
    if (ok) return true;
  } catch (e) { /* fall through */ }
  const ta = document.createElement('textarea'); ta.value = s; document.body.appendChild(ta); ta.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  ta.remove(); return ok;
}
function renderMarks() {
  const all = $('allMarks').checked;
  const box = $('marks');
  const rows = S.marks.map((m, i) => ({ m, i })).filter(({ m }) => all || m.version === S.mainId || m.version === S.cmpId).reverse();
  if (!rows.length) { box.innerHTML = `<div class="m" style="padding:6px 0">${t('noMarks')}</div>`; return; }
  box.innerHTML = rows.map(({ m, i }) => `
    <div class="mk">
      ${m.image ? `<img src="/${esc(m.image)}" data-big="/${esc(m.image)}">` : ''}
      <div class="t">
        <div><span class="n">${i + 1}</span> ${m.note ? esc(m.note) : `<span class="m">${t('noNote')}</span>`}</div>
        <div class="p">${esc(m.part || '')}${m.vertex !== undefined && m.vertex !== null ? ' · ' + (m.vertex_is_original === false ? t('vertexEval') : t('vertex')) + ' ' + m.vertex : ''}</div>
        <div class="p">${esc((m.time || '').replace('T', ' '))} · ${m.view ? m.view.az : '?'}° / ${m.view ? m.view.el : '?'}°</div>
        <div class="p">${esc(m.version_name || m.version || '')}</div>
        <div class="row"><button data-go="${esc(m.id)}">${t('goView')}</button><button data-copy="${esc(m.id)}">${t('copy')}</button><button data-del="${esc(m.id)}">${t('del')}</button></div>
      </div>
    </div>`).join('');
  box.querySelectorAll('img[data-big]').forEach((im) => im.onclick = () => { $('modalImg').src = im.dataset.big; $('modal').style.display = 'block'; });
  box.querySelectorAll('button[data-go]').forEach((b) => b.onclick = async () => {
    const m = S.marks.find((x) => x.id === b.dataset.go); if (!m) return;
    if (m.version !== S.mainId && S.versions.find((v) => v.id === m.version)) { $('auto').checked = false; await showMain(m.version); }
    if (m.blink !== undefined) setBlink(m.blink);
    if (m.view) setView(m.view.az, m.view.el, { target: m.view.target_gl, half_h_m: m.view.half_h_m, ortho: m.view.ortho });
  });
  box.querySelectorAll('button[data-copy]').forEach((b) => b.onclick = async () => {
    const m = S.marks.find((x) => x.id === b.dataset.copy); if (!m) return;
    const ok = await copyText(markForAI(m));
    setStatus(ok ? t('copied') : 'clipboard error');
  });
  box.querySelectorAll('button[data-del]').forEach((b) => b.onclick = async () => {
    if (!confirm(t('delConfirm'))) return;
    await fetch('/api/marks/delete', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: b.dataset.del }) });
    await loadMarks();
  });
}
$('allMarks').onchange = renderMarks;

const ray = new THREE.Raycaster();
function pick(clientX, clientY) {
  const rect = canvas.getBoundingClientRect();
  const x = clientX - rect.left, y = clientY - rect.top;
  const hv = halves();
  let slot = MAIN, r = hv.main;
  if (hv.cmp && x < hv.cmp.x + hv.cmp.w) { slot = CMP; r = hv.cmp; }
  if (!slot.root) return null;
  const ndc = new THREE.Vector2(((x - r.x) / r.w) * 2 - 1, -(y / hv.H) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hits = ray.intersectObject(slot.root, true);
  const mi = slot.root.userData.matInfo;
  for (const h of hits) {
    const o = h.object; if (!o.visible) continue;
    const info = mi.get(o.geometry);
    if (!info || info.kind === 'outline') continue;
    const am = o.material.alphaMap || (o.material.alphaTest ? o.material.map : null);
    if (am && h.uv && am.image && alphaAt(am.image, h.uv) < 0.5) continue; // click through cut-out pixels
    let vertex = null;
    const vi = o.geometry.attributes._vi;
    if (vi && h.face) {
      const ids = [h.face.a, h.face.b, h.face.c];
      const pos = o.geometry.attributes.position; const lp = o.worldToLocal(h.point.clone());
      let best = null, bd = 1e9;
      for (const id of ids) { const d = new THREE.Vector3().fromBufferAttribute(pos, id).distanceTo(lp); if (d < bd) { bd = d; best = id; } }
      vertex = Math.round(vi.getX(best));
    }
    const p = h.point;
    return {
      slot, part: info.part, material: info.material, group: info.group, vertex, vertex_is_original: info.vertexIsOriginal,
      point_gl: p.toArray().map((v) => +v.toFixed(5)),
      point_blender: [+p.x.toFixed(5), +(-p.z).toFixed(5), +p.y.toFixed(5)],
      normal_blender: h.face ? (() => { const n = h.face.normal.clone().transformDirection(o.matrixWorld); return [+n.x.toFixed(4), +(-n.z).toFixed(4), +n.y.toFixed(4)]; })() : null,
      sx: x, sy: y,
    };
  }
  return null;
}
const alphaCache = new WeakMap();
function alphaAt(img, uv) {
  let c = alphaCache.get(img);
  if (!c) {
    const cv = document.createElement('canvas'); const w = Math.min(img.width, 2048), h = Math.min(img.height, 2048);
    cv.width = w; cv.height = h; const g = cv.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0, w, h);
    c = { g, w, h }; alphaCache.set(img, c);
  }
  const u = ((uv.x % 1) + 1) % 1, v = ((uv.y % 1) + 1) % 1;
  const px = Math.min(c.w - 1, Math.floor(u * c.w)), py = Math.min(c.h - 1, Math.floor(v * c.h));
  return c.g.getImageData(px, py, 1, 1).data[3] / 255;
}

let down = null;
canvas.addEventListener('pointerdown', (e) => { if (e.isPrimary) down = { x: e.clientX, y: e.clientY, t: performance.now(), n: 1 }; else if (down) down.n++; });
canvas.addEventListener('pointerup', (e) => {
  if (!down || !e.isPrimary) return;
  const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y);
  const dt = performance.now() - down.t; const n = down.n; down = null;
  if (!S.mark || moved > 6 || dt > 600 || n > 1 || e.button !== 0) return; // a drag is a rotation, not a mark
  const hit = pick(e.clientX, e.clientY);
  if (!hit) return;
  S.pending = hit; drawMarks(); openPop(hit);
});
function openPop(hit) {
  const pop = $('pop'); const wrap = $('viewwrap').getBoundingClientRect();
  $('popWho').textContent = `${hit.part}${hit.vertex !== null ? ' · ' + t('vertex') + ' ' + hit.vertex : ''}  [${hit.point_blender.join(', ')}]`;
  $('popNote').value = '';
  pop.style.display = 'block';
  pop.style.left = Math.min(wrap.width - 310, hit.sx + 14) + 'px';
  pop.style.top = Math.min(wrap.height - 120, hit.sy + 14) + 'px';
  setTimeout(() => $('popNote').focus(), 0);
}
function closePop() { $('pop').style.display = 'none'; S.pending = null; drawMarks(); }
$('popCancel').onclick = closePop;
$('popNote').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('popOk').click(); if (e.key === 'Escape') closePop(); });
$('popOk').onclick = async () => {
  const h = S.pending; if (!h) return;
  renderNow();
  const image = canvas.toDataURL('image/jpeg', 0.9);
  const v = S.versions.find((x) => x.id === h.slot.id);
  const row = {
    version: h.slot.id, version_name: v ? v.name : null, version_src: v ? v.src : null,
    side: h.slot === CMP ? 'compare' : 'main',
    part: h.part, material: h.material, group: h.group, vertex: h.vertex, vertex_is_original: h.vertex_is_original,
    point_blender: h.point_blender, normal_blender: h.normal_blender, point_gl: h.point_gl,
    view: getView(), blink: +S.blink.toFixed(3), hair: S.hair, gray: S.gray,
    note: $('popNote').value.trim(), image,
  };
  $('pop').style.display = 'none';
  S.pending = null;
  const res = await fetch('/api/marks', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(row) });
  if (!res.ok) alert(t('saveFail'));
  await loadMarks();
};

// ---------- buttons ----------
function setBlink(b) { $('blink').value = Math.round(b * 1000); $('blink').dispatchEvent(new Event('input')); }
$('angles').querySelectorAll('button').forEach((b) => b.onclick = () => setView(+b.dataset.az, +(b.dataset.el || 0)));
$('bOrtho').onclick = () => setOrtho(!S.ortho);
$('bHair').onclick = () => { S.hair = !S.hair; $('bHair').classList.toggle('on', S.hair); applyLook(MAIN); applyLook(CMP); requestRender(); };
$('bGray').onclick = () => { S.gray = !S.gray; $('bGray').classList.toggle('on', S.gray); applyLook(MAIN); applyLook(CMP); requestRender(); };
$('bSnap').onclick = async () => {
  renderNow();
  const r = await fetch('/api/snap', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: canvas.toDataURL('image/png') }) }).then((x) => x.json());
  setStatus(r.image ? t('snapped', { path: r.image }) : t('snapFail'));
};
$('bMark').onclick = () => { S.mark = !S.mark; $('bMark').classList.toggle('on', S.mark); };
$('blink').oninput = () => { S.blink = $('blink').value / 1000; $('blinkv').textContent = S.blink.toFixed(2); applyLook(MAIN); applyLook(CMP); requestRender(); };
$('selVer').onchange = async () => { $('auto').checked = false; await showMain($('selVer').value); };
$('auto').onchange = async () => { if ($('auto').checked && S.versions.length) await showMain(S.versions[S.versions.length - 1].id); };
$('selCmp').onchange = async () => { S.cmpMode = $('selCmp').value; await syncCompare(); renderMarks(); drawMarks(); };
$('selBg').onchange = () => { S.bg = $('selBg').value; requestRender(); };
S.bg = $('selBg').value;

// Handle for automated checks.
window.miru = { S, setView, setOrtho, pick, getView, MAIN, CMP, renderNow, showMain, markForAI, aiViews, aiShoot };

resize();
loop();
try { S.info = await fetch('/api/info').then((x) => x.json()); } catch (e) { /* copy falls back to relative paths */ }
await loadRefs();
await poll();
await loadMarks();
// Initial view from the URL (e.g. /?az=-30&el=5&h=0.13&cmp=prev&hair=0&gray=1&blink=0.5&ortho=1),
// otherwise from the last session.
{
  let q = new URLSearchParams(location.search); q.delete('lang');
  if (![...q.keys()].length) { try { q = new URLSearchParams(JSON.parse(localStorage.getItem('miru_view') || '{}')); } catch (e) { /* first run */ } }
  READY = true;
  if (q.has('cmp')) { S.cmpMode = q.get('cmp'); fillSelects(); await syncCompare(); renderMarks(); drawMarks(); }
  if (q.get('hair') === '0') $('bHair').click();
  if (q.get('gray') === '1') $('bGray').click();
  if (q.has('blink')) setBlink(+q.get('blink'));
  if (q.has('az')) setView(+q.get('az'), +(q.get('el') || 0), { ...(q.has('h') ? { half_h_m: +q.get('h') } : {}), ...(q.has('ortho') ? { ortho: q.get('ortho') === '1' } : {}) });
}
setInterval(poll, 3000);

// ---------- side panels written by cli.py: "please look here" and "running tasks" ----------
const hm = (s) => new Date(s * 1000).toTimeString().slice(0, 5);
const dur = (sec) => (sec < 90 ? t('sec', { n: Math.round(sec) }) : t('min', { n: Math.round(sec / 60) }));
let LOOK = [];
const seenSet = () => { try { return new Set(JSON.parse(localStorage.getItem('miru_seen') || '[]')); } catch (e) { return new Set(); } };
const versionOf = (txt) => (txt ? [...S.versions].reverse().find((v) => v.name.includes(txt) || v.id.includes(txt)) : null);

function renderTasks(rows) {
  const now = Date.now() / 1000;
  // Everything running, plus the three most recent finished ones (for 15 minutes).
  const running = rows.filter((r) => !r.end).reverse();
  const finished = rows.filter((r) => r.end && now - r.end < 900).reverse().slice(0, 3);
  rows = running.concat(finished);
  $('tasksH').style.display = rows.length ? '' : 'none';
  const box = $('tasks');
  if (!rows.length) { box.innerHTML = ''; return; }
  const openIds = new Set([...box.querySelectorAll('details[open]')].map((d) => d.dataset.id));
  box.innerHTML = rows.map((r) => {
    if (r.end) {
      return `<details class="sg" data-id="${esc(r.id)}"${openIds.has(r.id) ? ' open' : ''}><summary><span class="m">${t('done')} ${hm(r.end)}</span> ${esc(r.who)} — ${esc(r.result || r.what)}</summary>
      <div>${esc(r.what)}</div>${r.goal ? `<div>${t('goal')}: ${esc(r.goal)}</div>` : ''}
      <div class="m">${t('since', { t: hm(r.start), d: dur(r.end - r.start) })}</div></details>`;
    }
    return `<div class="sg running"><b>● ${esc(r.who)}</b>  ${esc(r.what)}
      ${r.goal ? `<div>${t('goal')}: ${esc(r.goal)}</div>` : ''}
      <div class="m">${t('since', { t: hm(r.start), d: dur(now - r.start) })}</div>
      ${r.now ? `<div>${t('now')}: ${esc(r.now)}</div>` : ''}</div>`;
  }).join('');
}
function renderLook() {
  const seen = seenSet();
  $('lookH').style.display = LOOK.length ? '' : 'none';
  const html = LOOK.map((r, i) => `<div class="mr${seen.has(r.id) ? ' seen' : ''}"><b>${i + 1}. ${esc(r.version)}</b>${r.compare ? ' <span class="m">(' + esc(t('cmpWith', { v: r.compare })) + ')</span>' : ''}<div>${esc(r.what)}</div>
    <div class="row"><button data-go="${esc(r.id)}" class="on">${t('goLook')}</button><button data-seen="${esc(r.id)}">${seen.has(r.id) ? t('seenOk') : t('seen')}</button><span class="m">${hm(r.t)}${versionOf(r.version) ? '' : ' · ' + t('notYet')}</span></div></div>`).join('');
  if ($('look').dataset.h !== html) { $('look').innerHTML = html; $('look').dataset.h = html; }
}
async function loadBoard() {
  let b;
  try { b = await fetch('/api/board').then((x) => x.json()); } catch (e) { return; }
  LOOK = b.look || [];
  renderLook();
  renderTasks(b.tasks || []);
}
$('look').addEventListener('click', async (e) => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.seen) {
    const m = seenSet(); if (m.has(b.dataset.seen)) m.delete(b.dataset.seen); else m.add(b.dataset.seen);
    localStorage.setItem('miru_seen', JSON.stringify([...m])); $('look').dataset.h = ''; renderLook(); return;
  }
  const r = LOOK.find((x) => x.id === b.dataset.go); if (!r) return;
  const v = versionOf(r.version); if (!v) { setStatus(t('notExported')); return; }
  const c = versionOf(r.compare);
  if (c) { S.cmpMode = c.id; $('selCmp').value = c.id; }
  $('auto').checked = false;
  await showMain(v.id);
  if (r.blink !== null && r.blink !== undefined) setBlink(r.blink);
  let tgt = null;
  if (r.focus && MAIN.root) {
    // Centre on the objects whose Blender name contains the focus text.
    const bx = new THREE.Box3(); const mi = MAIN.root.userData.matInfo;
    MAIN.root.updateMatrixWorld(true);
    MAIN.root.traverse((o) => { if (o.isMesh && o.visible && mi.get(o.geometry) && mi.get(o.geometry).part.includes(r.focus)) bx.expandByObject(o); });
    if (!bx.isEmpty()) tgt = bx.getCenter(new THREE.Vector3()).toArray();
  }
  if (r.az !== null && r.az !== undefined) setView(r.az, r.el || 0, { ortho: true, ...(r.cm ? { half_h_m: r.cm / 200 } : {}), ...(tgt ? { target: tgt } : {}) });
  else if (tgt) setView(getView().az, getView().el, { target: tgt, ...(r.cm ? { half_h_m: r.cm / 200 } : {}) });
});
loadBoard(); setInterval(loadBoard, 3000);

// ---------- zoom toward the pointer (wheel, pinch or drag-zoom; in compare mode, in the half under the pointer) ----------
function yoseMiru(e) { const rc = canvas.getBoundingClientRect(); YOSE.px = e.clientX - rc.left; YOSE.py = e.clientY - rc.top; }
canvas.addEventListener('pointermove', (e) => { yoseMiru(e); if (e.buttons) YOSE.t = performance.now(); }, { capture: true, passive: true });
canvas.addEventListener('pointerdown', (e) => { yoseMiru(e); YOSE.t = performance.now(); YOSE.h = viewHalfHeightAtTarget(); }, { capture: true, passive: true });
canvas.addEventListener('wheel', (e) => { yoseMiru(e); YOSE.t = performance.now(); if (YOSE.h === null) YOSE.h = viewHalfHeightAtTarget(); }, { capture: true, passive: true });
function yoseNaosu() {
  const h1 = viewHalfHeightAtTarget();
  if (YOSE.busy || YOSE.h === null || performance.now() - YOSE.t > 400) { YOSE.h = h1; return; }
  const d = YOSE.h - h1; YOSE.h = h1;
  if (Math.abs(d) < 1e-7) return;
  const hv = halves();
  const pane = hv.cmp && YOSE.px < hv.cmp.x + hv.cmp.w ? hv.cmp : hv.main;
  const nx = ((YOSE.px - pane.x) / pane.w) * 2 - 1, ny = -((YOSE.py / hv.H) * 2 - 1);
  const asp = pane.w / Math.max(1, hv.H);
  const fwd = camera.position.clone().sub(controls.target).normalize();
  const right = new THREE.Vector3().crossVectors(camera.up, fwd).normalize();
  const up = new THREE.Vector3().crossVectors(fwd, right).normalize();
  const mv = right.multiplyScalar(nx * asp * d).add(up.multiplyScalar(ny * d));
  YOSE.busy = true; camera.position.add(mv); controls.target.add(mv); controls.update(); YOSE.busy = false;
  YOSE.h = viewHalfHeightAtTarget(); requestRender();
}

// ---------- AI check (optional; shown only when the server has an API key) ----------
// The viewer renders the shown version from a few angles; the server asks Gemini Decision 2
// yes/no questions about each picture and keeps the pictures where something looks broken.
const AI = { st: null, res: null, busy: false, autoDone: new Set(), timer: 0 };
const AI_BG = '#808080'; // neutral grey: holes show on dark parts and on light parts

// Angles come from the model's own bounding boxes. Order = priority (the call limit cuts from the end).
async function aiViews(id) {
  const tm = await loadTemplate(id);
  const all = tm.all.isEmpty() ? tm.box : tm.all;
  const c = all.getCenter(new THREE.Vector3()).toArray(), sz = all.getSize(new THREE.Vector3());
  const wh = Math.max(sz.x, sz.y, sz.z) / 2 * 1.12;
  const W = (name, az, el, tags, ja, en) => ({ name, tags: ['whole', ...tags], label: en, label_ja: ja, view: { az, el, ortho: true, half_h_m: +wh.toFixed(5), target_gl: c } });
  const whole = [
    W('whole_front', 0, 0, ['front'], '全体・正面', 'whole model, front'),
    W('whole_l35', 35, 10, ['three_quarter'], '全体・左ななめ', 'whole model, three-quarter from its left'),
    W('whole_r35', -35, 10, ['three_quarter'], '全体・右ななめ', 'whole model, three-quarter from its right'),
    W('whole_l90', 90, 0, ['side'], '全体・左', 'whole model, left side'),
    W('whole_r90', -90, 0, ['side'], '全体・右', 'whole model, right side'),
    W('whole_back', 180, 0, ['back'], '全体・後ろ', 'whole model, back'),
    W('whole_above', 0, 55, ['above'], '全体・上から', 'whole model, from above'),
    W('whole_below', 0, -40, ['below'], '全体・下から', 'whole model, from below'),
  ];
  const fb = tm.box;
  const fsz = fb.getSize(new THREE.Vector3());
  // A close-up only when a face/head group exists and is clearly smaller than the whole model.
  if (!tm.hasFace || Math.max(fsz.x, fsz.y) > 0.7 * Math.max(sz.x, sz.y)) {
    // No separate face: add closer views of the middle of the face group (or of the whole model).
    const dc = (tm.hasFace ? fb : all).getCenter(new THREE.Vector3()).toArray();
    const D = (name, az, el, tags, ja, en) => ({ name, tags: ['detail', ...tags], label: en, label_ja: ja, view: { az, el, ortho: true, half_h_m: +(wh * 0.5).toFixed(5), target_gl: dc } });
    const det = [
      D('detail_front', 0, 0, ['front'], '寄り・正面', 'closer view of the middle, front'),
      D('detail_l35', 35, 5, ['three_quarter'], '寄り・左ななめ', 'closer view of the middle, three-quarter from its left'),
      D('detail_r35', -35, 5, ['three_quarter'], '寄り・右ななめ', 'closer view of the middle, three-quarter from its right'),
    ];
    return [whole[0], det[0], whole[1], whole[2], whole[3], whole[4], whole[5], whole[7], det[1], det[2], whole[6]];
  }
  const fc = fb.getCenter(new THREE.Vector3()).toArray();
  const fh = Math.max(fsz.x, fsz.y, fsz.z) / 2 * 1.15;
  const F = (name, az, el, tags, ja, en) => ({ name, tags: ['face', ...tags], label: en, label_ja: ja, view: { az, el, ortho: true, half_h_m: +fh.toFixed(5), target_gl: fc } });
  const face = [
    F('face_front', 0, 0, ['front'], '顔・正面', 'close-up of the face, front'),
    F('face_l35', 35, 5, ['three_quarter'], '顔・左ななめ', 'close-up of the face, three-quarter from its left'),
    F('face_r35', -35, 5, ['three_quarter'], '顔・右ななめ', 'close-up of the face, three-quarter from its right'),
    F('face_l90', 90, 0, ['side'], '顔・左', 'close-up of the head, left side'),
    F('face_r90', -90, 0, ['side'], '顔・右', 'close-up of the head, right side'),
    F('face_below', 0, -30, ['below'], '顔・下から', 'close-up of the face, from below'),
  ];
  return [face[0], whole[0], face[1], face[2], face[3], face[4], whole[5], face[5], whole[1], whole[2], whole[3], whole[4], whole[6], whole[7]];
}

// Render one view of the main model into a square picture, off the user's own camera.
function aiShoot(v, size) {
  const pr = renderer.getPixelRatio();
  const css = Math.floor(Math.min(size / pr, canvas.clientWidth, canvas.clientHeight));
  const h = v.view.half_h_m, tgt = new THREE.Vector3().fromArray(v.view.target_gl), sc = S.scale || 1;
  const cam = new THREE.OrthographicCamera(-h, h, h, -h, -sc * 50, sc * 50);
  const az = v.view.az * D2R, el = v.view.el * D2R;
  cam.position.set(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)).multiplyScalar(Math.max(1, sc * 2)).add(tgt);
  cam.up.set(0, 1, 0); cam.lookAt(tgt); cam.updateProjectionMatrix();
  placeLights(MAIN, cam, tgt);
  renderer.setScissorTest(true);
  renderer.setViewport(0, 0, css, css); renderer.setScissor(0, 0, css, css);
  renderer.setClearColor(new THREE.Color(AI_BG), 1);
  renderer.render(MAIN.sc, cam);
  renderer.setScissorTest(false);
  const px = Math.round(css * pr);
  const out = document.createElement('canvas'); out.width = out.height = px;
  out.getContext('2d').drawImage(canvas, 0, canvas.height - px, px, px, 0, 0, px, px);
  return out.toDataURL('image/jpeg', 0.9);
}

async function aiRun() {
  if (!AI.st || !AI.st.enabled || AI.busy || !MAIN.root || !MAIN.id) return;
  AI.busy = true; aiRender();
  const id = MAIN.id;
  try {
    const views = (await aiViews(id)).slice(0, Math.max(1, AI.st.max_calls));
    const keep = { hair: S.hair, gray: S.gray, blink: S.blink };
    S.hair = true; S.gray = false; S.blink = 0; applyLook(MAIN);
    MAIN.marks.visible = false;
    const shots = views.map((v) => ({ ...v, label: v.label, image: aiShoot(v, AI.st.image_size) }));
    MAIN.marks.visible = true;
    Object.assign(S, keep); applyLook(MAIN); requestRender();
    const r = await fetch('/api/ai/check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ version: id, shots }) }).then((x) => x.json());
    if (r.error === 'day_limit') setStatus(t('aiStop_day_limit'));
    else if (r.error && r.error !== 'running') setStatus(t('aiFail'));
  } catch (e) { setStatus(t('aiFail')); }
  AI.busy = false;
  await aiLoad();
}

async function aiLoad() {
  clearTimeout(AI.timer);
  if (!AI.st || !AI.st.enabled || !S.mainId) { aiRender(); return; }
  const id = S.mainId;
  try { AI.res = (await fetch('/api/ai/result?v=' + encodeURIComponent(id)).then((x) => x.json())).result; } catch (e) { AI.res = null; }
  if (id !== S.mainId) return;
  aiRender();
  if (AI.res && AI.res.state === 'running') AI.timer = setTimeout(aiLoad, 2500);
  else if (!AI.res && AI.st.auto && !AI.autoDone.has(id) && MAIN.id === id && MAIN.root) { AI.autoDone.add(id); aiRun(); }
}

const aiQ = (k) => { const q = AI.st.questions.find((x) => x.key === k); return q ? (q[LANG_AI] || q.en || k) : k; };
const LANG_AI = document.documentElement.lang === 'ja' ? 'ja' : 'en';
function aiRender() {
  const on = !!(AI.st && AI.st.enabled);
  $('aiH').style.display = on ? '' : 'none';
  $('ai').style.display = on ? '' : 'none';
  if (!on) return;
  const r = AI.res && AI.res.version === S.mainId ? AI.res : null;
  let head = `<div class="row"><button id="aiGo"${AI.busy || (r && r.state === 'running') ? ' disabled' : ''}>${r ? t('aiAgain') : t('aiRun')}</button>`;
  let body = '';
  if (AI.busy) head += `<span class="m">${t('aiShooting')}</span>`;
  else if (r && r.state === 'running') head += `<span class="m">${t('aiRunning', { n: r.calls, m: r.planned })}</span>`;
  else if (r) {
    const flagged = r.shots.filter((s) => s.hits.length);
    head += `<span class="m">${t('aiSummary', { n: r.shots.length, k: flagged.length })}</span>`;
    body = flagged.map((s) => `<div class="mk ai-row"><img src="/ai/${encodeURIComponent(r.dir)}/${encodeURIComponent(s.image)}" data-big="1" alt="">
      <div class="t"><div class="n">${esc(LANG_AI === 'ja' ? (aiLabelJa(s.name) || s.label) : s.label)}</div>
      <div>${s.hits.map((h) => `${esc(aiQ(h.key))} <span class="m">${Math.round(h.p * 100)}%</span>`).join('<br>')}</div>
      <div class="row"><button data-ai="${esc(s.name)}" class="on">${t('goView')}</button></div></div></div>`).join('');
    if (!flagged.length && r.shots.length) body = `<div class="m">${t('aiNone')}</div>`;
  } else head += `<span class="m">${t('aiIdle')}</span>`;
  if (r && r.stop) body = `<div class="aistop">${esc(t('aiStop_' + r.stop.kind) || r.stop.kind)}</div>` + body;
  const html = head + '</div>' + body;
  if ($('ai').dataset.h !== html) { $('ai').innerHTML = html; $('ai').dataset.h = html; }
}
const AI_JA = { whole_front: '全体・正面', whole_l35: '全体・左ななめ', whole_r35: '全体・右ななめ', whole_l90: '全体・左', whole_r90: '全体・右', whole_back: '全体・後ろ', whole_above: '全体・上から', whole_below: '全体・下から', face_front: '顔・正面', face_l35: '顔・左ななめ', face_r35: '顔・右ななめ', face_l90: '顔・左', face_r90: '顔・右', face_below: '顔・下から', detail_front: '寄り・正面', detail_l35: '寄り・左ななめ', detail_r35: '寄り・右ななめ' };
function aiLabelJa(n) { return AI_JA[n]; }

$('ai').addEventListener('click', async (e) => {
  if (e.target.id === 'aiGo') { aiRun(); return; }
  const im = e.target.closest('img[data-big]'); if (im) { $('modalImg').src = im.src; $('modal').style.display = 'block'; return; }
  const b = e.target.closest('button[data-ai]'); if (!b || !AI.res) return;
  const s = AI.res.shots.find((x) => x.name === b.dataset.ai); if (!s) return;
  if (AI.res.version !== MAIN.id) { $('auto').checked = false; await showMain(AI.res.version); }
  if (!S.hair) $('bHair').click();
  if (S.gray) $('bGray').click();
  if (S.blink) setBlink(0);
  setView(s.view.az, s.view.el, { ortho: true, half_h_m: s.view.half_h_m, target: s.view.target_gl });
});

try { AI.st = await fetch('/api/ai/status').then((x) => x.json()); } catch (e) { AI.st = null; }
{
  let lastId = null;
  const tick = () => { if (S.mainId !== lastId && MAIN.id === S.mainId && MAIN.root) { lastId = S.mainId; aiLoad(); } };
  if (AI.st && AI.st.enabled) setInterval(tick, 1000);
  aiRender();
}
