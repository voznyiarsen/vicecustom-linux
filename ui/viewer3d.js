// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The 3D viewer behind View in 3D, and the core the 3D wardrobe and garage editors build on. app.js imports it only
// when the dialog first opens. It uses three.js 0.170.0 (ui/vendor/three, MIT, unmodified) through the page's import map.
//
// SOURCES. A model is {url, size} (or an ArrayBuffer). Only two kinds of address are ever fetched: this server's
// /api/models3d/file (GTA VI Explorer's files, which the engine fetches and checks, engine/models3d.py) and files of
// the Save Garage assets base the player set (the page's Content-Security-Policy allows that one origin and no other).
// Every file is checked before it is parsed (checkGlb, the same check as models3d.check_glb): a glTF 2.0 binary with
// all its buffers and images inside it, and no extension that needs a decoder. The loader's URL modifier refuses any
// other address on top, so a model can't make the page load anything from anywhere else.
//
// API (one Viewer per dialog):
//   show(src)                       one model on its own (a garment, a vehicle), framed
//   loadBase(src)                   a character's skinned body: garments then attach to its skeleton
//   setSlot(slot, src, {tint})      add or replace the piece in a slot (skinned pieces are bound to the base's bones)
//   removeSlot(slot)                take a slot's piece off
//   setTint(slot, rgb | null)       a garment's colour, multiplied into its material (the preset's RGB)
//   hideBase(test)                  hide the base's meshes whose material name test(name) is true (a piece it wears)
//   loadVehicle(src, {paint})       a vehicle; paint: material-name parts that are its paint
//   setConfig(src)                  another configuration of the vehicle (its paint stays)
//   setPart(name, src | null)       add, replace or remove a part model
//   setPaint(rgb | null)            the paint colour, where the materials allow
//   rotate(dx, dy), zoom(f), reset(), resize(), dispose()
// new Viewer(host, {view}): view is the direction the camera looks from
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';

export const MAX_BYTES = 64 << 20;
const OK_REQUIRED = new Set(['EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform',
  'KHR_materials_emissive_strength', 'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit',
  'KHR_materials_clearcoat', 'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume',
  'KHR_materials_iridescence', 'KHR_materials_anisotropy', 'KHR_materials_dispersion',
  'KHR_materials_diffuse_transmission', 'KHR_materials_variants']);
const NEEDS_DECODER = ['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
  'KHR_texture_basisu', 'EXT_texture_avif'];

const MESHOPT = 'EXT_meshopt_compression';
// meshoptimizer's decoder (ui/vendor/meshoptimizer, MIT, npm meshoptimizer 1.1.1 unmodified), loaded the first time a
// meshopt-compressed file of the Save Garage assets is opened. No workers: it decodes on the page's own thread.
let MESHOPT_DECODER = null;
function meshoptDecoder() {
  MESHOPT_DECODER ||= import('./vendor/meshoptimizer/meshopt_decoder.mjs')
    .then(async m => { await m.MeshoptDecoder.ready; return m.MeshoptDecoder; })
    .catch(e => { MESHOPT_DECODER = null; throw new ModelError('module', String(e?.message || e)); });
  return MESHOPT_DECODER;
}
const usesMeshopt = buf => {
  try {
    const len = new DataView(buf).getUint32(12, true);
    return new TextDecoder().decode(new Uint8Array(buf, 20, len)).includes(MESHOPT);
  } catch { return false; }
};

export class ModelError extends Error {
  constructor(code, detail) { super(detail || code); this.code = code; }
}

// a glTF binary Save Garage may show: throws ModelError('bad') if not. meshopt: true lets EXT_meshopt_compression
// through, for the Save Garage assets only (the web3d export is meshopt-compressed; the decoder is bundled, below)
export function checkGlb(buf, {meshopt = false} = {}) {
  const bad = why => { throw new ModelError('bad', why); };
  if (!(buf instanceof ArrayBuffer) || buf.byteLength < 28) bad('too short');
  const v = new DataView(buf);
  if (v.getUint32(0, true) !== 0x46546c67 || v.getUint32(4, true) !== 2 || v.getUint32(8, true) !== buf.byteLength) bad('not glTF 2.0');
  const len = v.getUint32(12, true);
  if (v.getUint32(16, true) !== 0x4e4f534a || 20 + len > buf.byteLength) bad('no JSON chunk');
  let j;
  try { j = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(new Uint8Array(buf, 20, len))); } catch { bad('JSON chunk'); }
  if (!j || typeof j !== 'object' || !String(j.asset?.version || '').startsWith('2.')) bad('asset version');
  const used = new Set([...(j.extensionsUsed || []), ...(j.extensionsRequired || [])]);
  const decoded = x => meshopt && x === MESHOPT;
  if (NEEDS_DECODER.some(x => used.has(x) && !decoded(x))) bad('needs a decoder');
  if ((j.extensionsRequired || []).some(x => !OK_REQUIRED.has(x) && !decoded(x))) bad('required extension');
  for (const k of ['buffers', 'images']) for (const x of j[k] || []) if (!x || typeof x !== 'object' || 'uri' in x) bad(`${k} with a URI`);
  for (const x of j.images || []) if (!('bufferView' in x)) bad('image outside the file');
  return true;
}

// the bytes of a model, with progress (got, total); credentials only for this server's own address
export async function fetchModel(src, {onProgress, signal} = {}) {
  if (src instanceof ArrayBuffer) return src;
  const url = new URL(src.url, location.href);
  const same = url.origin === location.origin;
  let r;
  try {
    r = await fetch(url.href, {credentials: same ? 'same-origin' : 'omit', referrerPolicy: 'no-referrer', mode: same ? 'same-origin' : 'cors', signal});
  } catch (e) {
    if (e?.name === 'AbortError') throw e;
    throw new ModelError('offline', String(e?.message || e));
  }
  if (!r.ok) {
    let code = '';
    try { code = (await r.json()).error || ''; } catch { /* a file host's own error page */ }
    throw new ModelError(code === 'models3d_off' ? 'off' : r.status === 404 || code === 'models3d_unknown' ? 'none'
      : code === 'models3d_bad' ? 'bad' : code === 'models3d_too_large' ? 'large' : 'offline', `HTTP ${r.status}`);
  }
  const total = Number(r.headers.get('Content-Length')) || src.size || 0;
  if (total > MAX_BYTES) throw new ModelError('large');
  if (!r.body || !onProgress) return r.arrayBuffer();
  const reader = r.body.getReader(), parts = [];
  let got = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    got += value.byteLength;
    if (got > MAX_BYTES) { reader.cancel(); throw new ModelError('large'); }
    parts.push(value);
    onProgress(got, total);
  }
  const out = new Uint8Array(got);
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.byteLength; }
  return out.buffer;
}

const disposeTree = root => root?.traverse(o => {
  if (o.geometry) o.geometry.dispose();
  for (const m of [].concat(o.material || [])) {
    for (const v of Object.values(m)) if (v && v.isTexture) v.dispose();
    m.dispose();
  }
});
const meshesOf = root => { const out = []; root?.traverse(o => { if (o.isMesh) out.push(o); }); return out; };
const matName = m => String(m?.name || '');
// each mesh its own materials, so a tint or a paint never reaches another piece that shared one
function ownMaterials(root) {
  for (const o of meshesOf(root)) {
    if (o.userData.sgOwn) continue;
    o.material = Array.isArray(o.material) ? o.material.map(m => m.clone()) : o.material.clone();
    for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
    o.userData.sgOwn = true;
  }
}
function colourOf(rgb) {
  if (rgb == null || rgb === '') return null;
  const c = new THREE.Color();
  if (Array.isArray(rgb)) c.setRGB(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, THREE.SRGBColorSpace);
  else if (/^#[0-9a-f]{6}$/i.test(String(rgb))) c.set(String(rgb));
  else throw new ModelError('bad', 'colour');
  return c;
}
function tintTree(root, rgb, test = () => true) {
  const c = colourOf(rgb);
  ownMaterials(root);
  for (const o of meshesOf(root)) for (const m of [].concat(o.material)) {
    if (!m.color || !test(matName(m))) continue;
    m.color.copy(c || m.userData.sgBase || new THREE.Color(1, 1, 1));
    m.needsUpdate = true;
  }
}

export class Viewer {
  // host: the element the canvas goes in. onChange(): after anything is drawn differently (for the page's status)
  // view: the direction the camera looks from, [x, y, z] (vehicles face -z, so they are looked at from the front)
  constructor(host, {onChange, view = [0.55, 0.28, 1]} = {}) {
    this.host = host;
    this.view = new THREE.Vector3(...view).normalize();
    this.onChange = onChange || (() => {});
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, powerPreference: 'low-power'});
    } catch (e) { throw new ModelError('webgl', String(e?.message || e)); }
    if (!renderer.getContext()) throw new ModelError('webgl');
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.domElement.setAttribute('aria-hidden', 'true');
    renderer.domElement.tabIndex = -1;
    host.append(renderer.domElement);
    this.renderer = renderer;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(35, 1, 0.01, 1000);
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x404050, 2.2));
    const key = new THREE.DirectionalLight(0xffffff, 2.4); key.position.set(3, 5, 4); this.scene.add(key);
    const rim = new THREE.DirectionalLight(0xb8c8ff, 1.1); rim.position.set(-4, 2, -3); this.scene.add(rim);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.controls = new OrbitControls(this.camera, renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.enablePan = false;
    this.controls.addEventListener('change', () => this.render());
    // a model's file holds every resource; anything else it might name is refused here as well
    const manager = new THREE.LoadingManager();
    manager.setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'));
    this.loader = new GLTFLoader(manager);
    this.slots = new Map();               // slot -> {root, tint}
    this.base = null;                     // {root, bones: Map name -> Bone}
    this.vehicle = null;                  // {root, paint: [name parts], colour}
    this.parts = new Map();               // vehicle part name -> root
    this.home = null;                     // the framed view, for reset()
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
  }

  // ---- loading. meshopt: the file is one of the Save Garage assets (fetched from the assets address, never from GTA VI
  // Explorer), so a meshopt-compressed one is decoded
  async parse(buf, {meshopt = false} = {}) {
    checkGlb(buf, {meshopt});
    if (meshopt && usesMeshopt(buf)) this.loader.setMeshoptDecoder(await meshoptDecoder());
    const gltf = await new Promise((res, rej) => this.loader.parse(buf, '', res, e => rej(new ModelError('bad', String(e?.message || e)))));
    return gltf.scene;
  }
  async open(src, opts) { return this.parse(await fetchModel(src, opts), {meshopt: !!src?.meshopt}); }

  clear() {
    for (const c of [...this.root.children]) { this.root.remove(c); disposeTree(c); }
    this.slots.clear(); this.parts.clear();
    this.base = null; this.vehicle = null;
  }

  async show(src, opts) {
    const obj = await this.open(src, opts);
    this.clear();
    this.root.add(obj);
    this.frame();
    return obj;
  }

  // ---- characters
  async loadBase(src, opts) {
    const obj = await this.open(src, opts);
    this.clear();
    const bones = new Map();
    obj.traverse(o => { if (o.isBone && !bones.has(o.name)) bones.set(o.name, o); });
    this.root.add(obj);
    this.base = {root: obj, bones};
    this.frame();
    return obj;
  }
  hideBase(test) {
    if (!this.base) return 0;
    let n = 0;
    for (const o of meshesOf(this.base.root)) {
      const hide = [].concat(o.material).some(m => test(matName(m)));
      o.visible = !hide;
      n += hide ? 1 : 0;
    }
    this.render();
    return n;
  }
  // a skinned piece's meshes take the base's bones of the same names; false when the base lacks one
  bindToBase(obj) {
    if (!this.base) return false;
    const skinned = meshesOf(obj).filter(o => o.isSkinnedMesh);
    if (!skinned.length) return false;
    for (const o of skinned) if (o.skeleton.bones.some(b => !this.base.bones.has(b.name))) return false;
    for (const o of skinned) {
      const bones = o.skeleton.bones.map(b => this.base.bones.get(b.name));
      o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses.map(m => m.clone())), o.bindMatrix);
    }
    return true;
  }
  async setSlot(slot, src, {tint = null, ...opts} = {}) {
    const obj = await this.open(src, opts);
    const bound = this.bindToBase(obj);
    this.removeSlot(slot, false);
    (bound ? this.base.root : this.root).add(obj);
    this.slots.set(slot, {root: obj, tint: null, bound});
    if (tint != null) this.setTint(slot, tint, false);
    if (!this.base && this.slots.size === 1) this.frame(); else this.render();
    return obj;
  }
  removeSlot(slot, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    s.root.parent?.remove(s.root);
    disposeTree(s.root);
    this.slots.delete(slot);
    if (draw) this.render();
    return true;
  }
  setTint(slot, rgb, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    tintTree(s.root, rgb);
    s.tint = rgb ?? null;
    if (draw) this.render();
    return true;
  }

  // ---- vehicles
  async loadVehicle(src, {paint = [], ...opts} = {}) {
    const obj = await this.open(src, opts);
    const keep = this.vehicle?.colour ?? null;
    this.clear();
    this.root.add(obj);
    this.vehicle = {root: obj, paint: paint.filter(p => typeof p === 'string' && p), colour: null};
    if (keep != null) this.setPaint(keep, false);
    this.frame();
    return obj;
  }
  async setConfig(src, opts) {
    if (!this.vehicle) throw new ModelError('none');
    const {paint, colour} = this.vehicle, parts = [...this.parts.keys()];
    const obj = await this.open(src, opts);
    this.root.remove(this.vehicle.root); disposeTree(this.vehicle.root);
    for (const k of parts) this.setPart(k, null);
    this.root.add(obj);
    this.vehicle = {root: obj, paint, colour: null};
    if (colour != null) this.setPaint(colour, false);
    this.render();
    return obj;
  }
  async setPart(name, src, opts) {
    const old = this.parts.get(name);
    if (old) { old.parent?.remove(old); disposeTree(old); this.parts.delete(name); }
    if (src == null) { this.render(); return null; }
    const obj = await this.open(src, opts);
    (this.vehicle?.root || this.root).add(obj);
    this.parts.set(name, obj);
    if (this.vehicle?.colour != null) tintTree(obj, this.vehicle.colour, n => this.vehicle.paint.some(p => n.includes(p)));
    this.render();
    return obj;
  }
  setPaint(rgb, draw = true) {
    if (!this.vehicle || !this.vehicle.paint.length) return false;
    const test = n => this.vehicle.paint.some(p => n.includes(p));
    tintTree(this.vehicle.root, rgb, test);
    for (const p of this.parts.values()) tintTree(p, rgb, test);
    this.vehicle.colour = rgb ?? null;
    if (draw) this.render();
    return true;
  }

  // ---- view
  frame() {
    const box = new THREE.Box3().setFromObject(this.root, true);
    if (box.isEmpty()) { this.render(); return; }
    const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    const r = Math.max(size.length() / 2, 0.05);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    const dist = r / Math.sin(Math.min(fov, fov * this.camera.aspect) / 2) * 1.05;
    this.controls.target.copy(centre);
    this.camera.near = Math.max(dist / 200, 0.005);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.camera.position.copy(centre).addScaledVector(this.view, dist);
    this.controls.minDistance = dist * 0.25;
    this.controls.maxDistance = dist * 4;
    this.controls.update();
    this.home = {target: centre.clone(), position: this.camera.position.clone()};
    this.render();
  }
  reset() {
    if (!this.home) return;
    this.controls.target.copy(this.home.target);
    this.camera.position.copy(this.home.position);
    this.controls.update();
  }
  // turn around the target: dx left/right, dy up/down, in radians
  rotate(dx, dy = 0) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const s = new THREE.Spherical().setFromVector3(off);
    s.theta -= dx;
    s.phi = THREE.MathUtils.clamp(s.phi - dy, 0.05, Math.PI - 0.05);
    off.setFromSpherical(s);
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
  }
  // f < 1 comes closer, f > 1 moves away, within the distances frame() set
  zoom(f) {
    const off = this.camera.position.clone().sub(this.controls.target);
    const d = THREE.MathUtils.clamp(off.length() * f, this.controls.minDistance, this.controls.maxDistance);
    this.camera.position.copy(this.controls.target).add(off.setLength(d));
    this.controls.update();
  }
  resize() {
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.render();
  }
  render() {
    if (!this.renderer) return;
    this.renderer.render(this.scene, this.camera);
    this.onChange();
  }
  dispose() {
    this.ro?.disconnect();
    this.controls?.dispose();
    this.clear();
    if (this.renderer) {
      this.renderer.dispose();
      this.renderer.forceContextLoss();
      this.renderer.domElement.remove();
    }
    this.renderer = null;
  }
}

// ---- the showroom (1.51.0): the Garage's 3D editor, and View in 3D for a vehicle. A Viewer with a studio look: an
// environment map made here from a lit room (no file, nothing fetched), ACES tone mapping, a soft contact shadow under
// the car, on the high-detail setting a real shadow and a faded mirror image on a glossy floor, clear-coated paint,
// tinted glass, chrome, a slow turntable and, on police and emergency cars, flashing light bars.
//   loadAssembly({files, siren, hidden, paint}, opts)   a car from several files (body and parts) as one model
//   setQuality('hd' | 'web')    pixel ratio, shadows and mirror image (the files are the caller's choice)
//   setSpin(on), setSirens(on)  the turntable; the light bars (steady when the system asks for reduced motion)
//   setPaint(rgb)               the body paint (materials named '#paint', the web3d export's convention)
const REDUCED = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const GLASS = /glass|window|windscreen|screen_[fr]/i;
const SIREN = /siren|lightbar|light_bar|beacon|#siren|#light|emissive/i;

// a lit room for the environment map: grey walls, one wide softbox overhead, two strip lights and a low fill
function studio() {
  const room = new THREE.Scene();
  const box = new THREE.BoxGeometry(1, 1, 1);
  const walls = new THREE.Mesh(box, new THREE.MeshStandardMaterial({color: 0x5a5d63, side: THREE.BackSide, roughness: 0.9}));
  walls.scale.set(24, 12, 24); walls.position.y = 5;
  room.add(walls);
  room.add(new THREE.AmbientLight(0xffffff, 0.6));
  const panel = (w, h, d, x, y, z, k) => {
    const m = new THREE.Mesh(box, new THREE.MeshBasicMaterial({color: new THREE.Color(k, k, k)}));
    m.scale.set(w, h, d); m.position.set(x, y, z); room.add(m);
  };
  panel(10, 0.1, 6, 0, 10.9, 0, 7);          // the softbox
  panel(0.1, 3, 14, -11.9, 6, 0, 4);         // the strips, left and right
  panel(0.1, 3, 14, 11.9, 6, 0, 3);
  panel(14, 1.5, 0.1, 0, 2.5, -11.9, 1.6);   // a low fill behind
  return room;
}
// a soft round shadow, and the floor's fade at its edge, each drawn once on a canvas
function radial(stops) {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [at, col] of stops) r.addColorStop(at, col);
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
const contactShadow = () => Object.assign(radial([[0, 'rgba(0,0,0,0.62)'], [0.55, 'rgba(0,0,0,0.3)'], [1, 'rgba(0,0,0,0)']]), {colorSpace: THREE.SRGBColorSpace});
const floorFade = () => radial([[0, '#fff'], [0.45, '#fff'], [1, '#000']]);

export class Showroom extends Viewer {
  constructor(host, {quality = 'web', ...o} = {}) {
    super(host, {view: [-0.62, 0.28, -1], ...o});
    const r = this.renderer;
    r.toneMapping = THREE.ACESFilmicToneMapping;
    r.toneMappingExposure = 1.05;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    const pm = new THREE.PMREMGenerator(r);
    const room = studio();
    this.env = pm.fromScene(room, 0.04).texture;
    pm.dispose();
    room.traverse(x => { x.geometry?.dispose(); x.material?.dispose(); });
    this.scene.environment = this.env;
    // the Viewer's lights stay, dimmer: the environment does most of the lighting; the key light casts the shadow
    for (const l of this.scene.children) if (l.isLight) l.intensity *= l.isHemisphereLight ? 0.25 : 0.7;
    this.key = this.scene.children.find(l => l.isDirectionalLight);
    this.floor = new THREE.Group();
    this.scene.add(this.floor);
    this.shadowTex = contactShadow();
    this.fadeTex = floorFade();
    this.quality = quality === 'hd' ? 'hd' : 'web';
    this.spin = !REDUCED();
    this.sirens = {on: false, meshes: [], lights: [], t0: 0};
    this.mirror = null;
    this.raf = 0;
    this.controls.autoRotateSpeed = 1.2;
    this.controls.addEventListener('start', () => { if (this.spin) this.setSpin(false, true); });
    this.vis = () => this.tick();
    document.addEventListener('visibilitychange', this.vis);
    this.setQuality(this.quality);
  }

  setQuality(q) {
    this.quality = q === 'hd' ? 'hd' : 'web';
    const phone = typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.quality === 'hd' && !phone ? 2 : 1.5));
    this.renderer.shadowMap.enabled = this.quality === 'hd';
    if (this.key) {
      this.key.castShadow = this.quality === 'hd';
      this.key.shadow.mapSize.set(1024, 1024);
      this.key.shadow.bias = -0.0004;
    }
    this.renderer.shadowMap.needsUpdate = true;
    this.stage();
    this.resize();
  }

  // a car from several files: files [{src, siren}] (the body first), hidden: body nodes this configuration leaves out
  // (their names as the export wrote them), paint: '#rrggbb' or [r, g, b] in linear RGB. Files are fetched four at a
  // time; the previous car is disposed of only once the new one is ready, so a failed load leaves it on show.
  async loadAssembly({files = [], hidden = [], paint = null} = {}, {onProgress, signal} = {}) {
    if (!files.length) throw new ModelError('none');
    const got = new Array(files.length).fill(0), size = files.map(f => f.src.size || 0), total = size.reduce((a, b) => a + b, 0);
    const prog = () => onProgress?.(got.reduce((a, b) => a + b, 0), total);
    const objs = new Array(files.length);
    let next = 0;
    const worker = async () => {
      while (next < files.length) {
        const i = next++;
        objs[i] = await this.open(files[i].src, {signal, onProgress: g => { got[i] = g; prog(); }});
        if (signal?.aborted) throw new DOMException('aborted', 'AbortError');
      }
    };
    try { await Promise.all(Array.from({length: Math.min(4, files.length)}, worker)); }
    catch (e) { for (const o of objs) if (o) disposeTree(o); throw e; }
    const car = new THREE.Group();
    car.name = 'vehicle';
    objs.forEach((o, i) => { o.userData.sgSiren = !!files[i].siren; car.add(o); });
    // body geometry this configuration leaves out (three.js names a node without [ ] . : /)
    const hide = new Set(hidden.map(n => THREE.PropertyBinding.sanitizeNodeName(String(n))));
    if (hide.size) car.traverse(o => { if (hide.has(o.name)) o.visible = false; });
    const keep = this.vehicle?.colour ?? null;
    this.setSirens(false);
    this.clear();
    this.root.add(car);
    this.vehicle = {root: car, paint: ['#paint'], colour: null};
    this.dress(car);
    if (keep != null) this.setPaint(keep, false);
    else if (paint != null) this.setPaint(Array.isArray(paint) ? '#' + new THREE.Color().setRGB(...paint, THREE.LinearSRGBColorSpace).getHexString() : paint, false);
    this.frame();
    this.stage();
    this.findSirens();
    this.tick();
    return car;
  }
  // a car fills more of a wide stage than a garment does: frame on its box, not its bounding sphere
  frame() {
    super.frame();
    const box = new THREE.Box3().setFromObject(this.root, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), fov = THREE.MathUtils.degToRad(this.camera.fov);
    const need = Math.max(size.y * 0.5 / Math.tan(fov / 2), Math.max(size.x, size.z) * 0.5 / Math.tan(Math.atan(Math.tan(fov / 2) * this.camera.aspect))) * 1.45;
    const off = this.camera.position.clone().sub(this.controls.target).setLength(Math.max(need, size.length() * 0.6));
    this.camera.position.copy(this.controls.target).add(off);
    this.controls.update();
    this.home = {target: this.controls.target.clone(), position: this.camera.position.clone()};
    this.render();
  }
  // a single-file vehicle (GTA VI Explorer's) gets the same treatment; show() is for vehicles here
  async show(src, o) { return this.loadVehicle(src, o); }
  // a single-file vehicle (GTA VI Explorer's) gets the same treatment
  async loadVehicle(src, o) { const r = await super.loadVehicle(src, o); this.dress(this.vehicle.root); this.stage(); this.findSirens(); this.tick(); return r; }

  // the showroom materials: clear-coated paint, tinted glass, polished metal; every mesh its own material
  dress(root) {
    for (const o of meshesOf(root)) {
      const glassy = GLASS.test(o.name);
      const swap = m => {
        if (!m || !m.isMeshStandardMaterial) return m;
        const n = matName(m);
        if (n.endsWith('#paint')) {
          const p = new THREE.MeshPhysicalMaterial();
          THREE.MeshStandardMaterial.prototype.copy.call(p, m);
          Object.assign(p, {metalness: Math.max(0.35, Math.min(m.metalness, 0.6)), roughness: Math.min(m.roughness, 0.38),
            clearcoat: 1, clearcoatRoughness: 0.04, envMapIntensity: 1.25});
          m.dispose();
          return p;
        }
        const c = m.clone();
        if (glassy || (m.transparent && /glass/i.test(n))) {
          Object.assign(c, {transparent: true, opacity: Math.min(c.opacity, glassy ? 0.42 : 0.6), roughness: 0.03, metalness: 0,
            envMapIntensity: 1.6, depthWrite: false});
          if (glassy && !c.map) c.color.set(0x1b2229);
        } else if (c.metalness >= 0.75) Object.assign(c, {roughness: Math.min(c.roughness, 0.22), envMapIntensity: 1.35});
        else c.envMapIntensity = 1;
        m.dispose();
        return c;
      };
      o.material = Array.isArray(o.material) ? o.material.map(swap) : swap(o.material);
      for (const m of [].concat(o.material)) if (m.color) m.userData.sgBase = m.color.clone();
      o.userData.sgOwn = true;
      o.castShadow = true;
      o.receiveShadow = false;
    }
  }

  // the floor: a contact shadow always; on the high-detail setting a shadow-catching glossy floor and the car's mirror image
  stage() {
    for (const c of [...this.floor.children]) { this.floor.remove(c); if (c !== this.mirror) { c.geometry?.dispose(); if (c.material !== this.shadowMat) c.material?.dispose(); } }
    this.mirror = null;
    const car = this.vehicle?.root;
    if (!car) { this.render(); return; }
    car.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(car, true);
    if (box.isEmpty()) return;
    const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3()), y = box.min.y;
    const blob = new THREE.Mesh(new THREE.PlaneGeometry(size.x * 1.5, size.z * 1.25),
      new THREE.MeshBasicMaterial({map: this.shadowTex, transparent: true, depthWrite: false, toneMapped: false}));
    blob.rotation.x = -Math.PI / 2; blob.position.set(c.x, y + 0.004, c.z); blob.renderOrder = 1;
    this.floor.add(blob);
    if (this.quality === 'hd') {
      const r = Math.max(size.x, size.z) * 2.2;
      // the mirror image under a glossy, partly see-through floor: geometry and materials shared with the car
      const m = car.clone(true);
      m.scale.y = -1; m.position.y = 2 * y - m.position.y;
      m.traverse(o => { o.castShadow = false; });
      this.mirror = m;
      this.floor.add(m);
      const floor = new THREE.Mesh(new THREE.CircleGeometry(r, 64), new THREE.MeshStandardMaterial({color: 0x0d0e11, roughness: 0.5,
        metalness: 0, envMapIntensity: 0.25, transparent: true, opacity: 0.88, alphaMap: this.fadeTex, depthWrite: false}));
      floor.rotation.x = -Math.PI / 2; floor.position.set(c.x, y, c.z); floor.receiveShadow = true;
      this.floor.add(floor);
      if (this.key) {
        this.key.position.set(c.x + size.z * 0.6, y + size.z * 1.6, c.z + size.z * 0.9);
        this.key.target.position.copy(c);
        this.key.target.updateMatrixWorld();
        const s = this.key.shadow.camera, e = Math.max(size.x, size.z) * 0.9;
        Object.assign(s, {left: -e, right: e, top: e, bottom: -e, near: 0.1, far: size.z * 6});
        s.updateProjectionMatrix();
      }
    }
    this.render();
  }

  // light bar lamps: the meshes of the files marked siren (the parts only this police or emergency configuration has)
  // that are lamps (see-through, emissive or named so), and any mesh or material named siren or light bar. Each takes
  // red or blue by its side of the car.
  findSirens() {
    const car = this.vehicle?.root, S = this.sirens;
    for (const l of S.lights) { l.parent?.remove(l); l.dispose?.(); }
    S.meshes = []; S.lights = [];
    if (!car) return;
    car.updateMatrixWorld(true);
    const cbox = new THREE.Box3().setFromObject(car, true), cx = cbox.getCenter(new THREE.Vector3()).x;
    car.traverse(o => {
      if (!o.isMesh) return;
      let fileSiren = false;
      for (let p = o; p && p !== car; p = p.parent) if (p.userData.sgSiren) fileSiren = true;
      const mats = [].concat(o.material);
      const lamp = mats.some(m => m.transparent || (m.emissive && m.emissive.getHex() !== 0) || SIREN.test(matName(m))) || SIREN.test(o.name);
      if (!(fileSiren && lamp) && !SIREN.test(o.name) && !mats.some(m => SIREN.test(matName(m)))) return;
      const b = new THREE.Box3().setFromObject(o, true), x = b.getCenter(new THREE.Vector3()).x;
      for (const m of mats) if (m.emissive) m.userData.sgEmissive = {c: m.emissive.clone(), i: m.emissiveIntensity};
      S.meshes.push({o, side: x < cx ? 0 : 1});
    });
    if (S.meshes.length) {
      const top = cbox.max.y + 0.15, c = cbox.getCenter(new THREE.Vector3()), w = (cbox.max.x - cbox.min.x) * 0.3;
      for (const [col, dx] of [[0xff2020, -w], [0x2050ff, w]]) {
        const l = new THREE.PointLight(col, 0, (cbox.max.z - cbox.min.z) * 1.4, 2);
        l.position.set(c.x + dx, top, c.z);
        this.root.add(l); S.lights.push(l);
      }
    }
    if (S.on) this.setSirens(true);
  }
  get hasSirens() { return this.sirens.meshes.length > 0; }
  setSirens(on) {
    const S = this.sirens;
    S.on = !!on && S.meshes.length > 0;
    S.t0 = performance.now();
    this.lightUp(S.on ? 0 : -1);
    this.tick();
    return S.on;
  }
  // phase -1: off (the lamps as the file has them); otherwise red side on in even phases, blue in odd ones, both when
  // the system asks for reduced motion (no flashing)
  lightUp(phase) {
    const S = this.sirens, steady = REDUCED();
    for (const {o, side} of S.meshes) for (const m of [].concat(o.material)) {
      if (!m.emissive) continue;
      if (phase < 0) { const e = m.userData.sgEmissive; if (e) { m.emissive.copy(e.c); m.emissiveIntensity = e.i; } continue; }
      const lit = steady || (phase % 2) === side;
      m.emissive.set(side ? 0x2050ff : 0xff2020);
      m.emissiveIntensity = lit ? 6 : 0.15;
    }
    S.lights.forEach((l, i) => { l.intensity = phase < 0 ? 0 : (steady || (phase % 2) === i) ? 4 : 0; });
  }
  setSpin(on, byUser = false) {
    this.spin = !!on;
    this.controls.autoRotate = this.spin;
    if (byUser) this.host.dispatchEvent(new CustomEvent('sg-spin', {detail: this.spin}));
    this.tick();
  }
  // the frame loop runs only while something moves (the turntable, flashing lamps) and the page is visible
  tick() {
    const moving = this.renderer && (this.spin || (this.sirens.on && !REDUCED())) && document.visibilityState !== 'hidden';
    this.controls.autoRotate = !!this.spin;
    if (!moving) { if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; this.render(); return; }
    if (this.raf) return;
    const step = () => {
      this.raf = 0;
      if (!this.renderer) return;
      if (this.sirens.on && !REDUCED()) this.lightUp(Math.floor((performance.now() - this.sirens.t0) / 160) % 4 < 2 ? 0 : 1);
      this.controls.update();
      this.render();
      if ((this.spin || (this.sirens.on && !REDUCED())) && document.visibilityState !== 'hidden') this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }
  setPaint(rgb, draw = true) {
    const r = super.setPaint(rgb, false);
    if (draw) this.render();
    return r;
  }
  clear() {
    if (this.mirror) { this.floor.remove(this.mirror); this.mirror = null; }
    for (const l of this.sirens?.lights || []) l.parent?.remove(l);
    if (this.sirens) { this.sirens.meshes = []; this.sirens.lights = []; }
    super.clear();
  }
  dispose() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    document.removeEventListener('visibilitychange', this.vis);
    this.clear();
    for (const c of [...this.floor.children]) { this.floor.remove(c); c.geometry?.dispose(); c.material?.dispose(); }
    this.shadowTex?.dispose(); this.fadeTex?.dispose();
    this.env?.dispose();
    super.dispose();
  }
}
