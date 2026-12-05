// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The 3D viewer behind View in 3D, the Wardrobe's 3D outfit editor and the garage. app.js imports it only when a 3D
// view first opens. It uses three.js 0.170.0 (ui/vendor/three, MIT, unmodified) through the page's import map, and
// meshoptimizer's reference decoder (ui/vendor/meshoptimizer, MIT, unmodified: plain JavaScript, no WASM and no worker,
// so the page's Content-Security-Policy stays as it is) for the Save Garage assets' EXT_meshopt_compression.
//
// SOURCES. A model is {url, size} (or an ArrayBuffer). Only two kinds of address are ever fetched: this server's
// /api/models3d/file (GTA VI Explorer's files, which the engine fetches and checks, engine/models3d.py) and files of
// the Save Garage assets base the player set (the page's Content-Security-Policy allows that one origin and no other).
// Every file is checked before it is parsed (checkGlb, the same check as models3d.check_glb, plus meshopt, which this
// viewer decodes itself): a glTF 2.0 binary with all its buffers and images inside it. The loader's URL modifier
// refuses any other address on top, so a model can't make the page load anything from anywhere else. Pictures inside a
// model are read as <img> from blob: URLs (img-src), never fetched, so the demo's connect-src 'self' is enough.
//
// LOOK. Physically based materials as the files have them (normal maps, specular), image-based lighting from three.js's
// RoomEnvironment (made here, nothing downloaded), ACES tone mapping, sRGB output, a soft shadow on a floor, and
// either studio lights (key, fill, rim) or the room light alone. Phones get a lower pixel ratio.
//
// API (one Viewer per 3D view):
//   show(src)                       one model on its own (a garment, a vehicle), framed
//   loadBase(src, {meshLayers})     a character's skinned body: garments then attach to its skeleton
//   setSlot(slot, src, {tint, layer, hides, defer})  add or replace a piece (skinned pieces are bound to the base's
//                                   bones by name; bones the base lacks are grafted under their parent)
//   removeSlot(slot)                take a slot's piece off
//   cull()                          hide the triangles other worn pieces cover (the game's layer masks)
//   setTint(slot, rgb | null)       a garment's colour, multiplied into its material (the preset's RGB)
//   setPose(pose | null)            a body shape: {bones: {name: {t, r, s}}} over the base skeleton's rest pose
//   highlight(slot | null)          make one piece stand out
//   hideBase(test)                  hide the base's meshes whose material name test(name) is true (a piece it wears)
//   loadVehicle(src, {paint})       a vehicle; paint: material-name parts that are its paint
//   setConfig(src)                  another configuration of the vehicle (its paint stays)
//   setPart(name, src | null)       add, replace or remove a part model
//   setPaint(rgb | null)            the paint colour, where the materials allow
//   setLights('studio' | 'room'), setSpin(on), rotate(dx, dy), zoom(f), reset(), resize(), dispose()
// new Viewer(host, {view, quality, spin}): view is the direction the camera looks from; quality 'hd' or 'web'
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {LineSegments2} from 'three/addons/lines/LineSegments2.js';
import {LineSegmentsGeometry} from 'three/addons/lines/LineSegmentsGeometry.js';
import {LineMaterial} from 'three/addons/lines/LineMaterial.js';
import {MeshoptDecoder} from './vendor/meshoptimizer/meshopt_decoder_reference.js';

export const MAX_BYTES = 64 << 20;
const OK_REQUIRED = new Set(['EXT_texture_webp', 'KHR_mesh_quantization', 'KHR_texture_transform',
  'KHR_materials_emissive_strength', 'KHR_materials_specular', 'KHR_materials_ior', 'KHR_materials_unlit',
  'KHR_materials_clearcoat', 'KHR_materials_sheen', 'KHR_materials_transmission', 'KHR_materials_volume',
  'KHR_materials_iridescence', 'KHR_materials_anisotropy', 'KHR_materials_dispersion',
  'KHR_materials_diffuse_transmission', 'KHR_materials_variants']);
const NEEDS_DECODER = ['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_meshopt_compression',
  'KHR_texture_basisu', 'EXT_texture_avif'];
const DECODED = new Set(['EXT_meshopt_compression']);   // the bundled meshopt decoder reads these

export class ModelError extends Error {
  constructor(code, detail) { super(detail || code); this.code = code; }
}

// a glTF binary Save Garage may show: throws ModelError('bad') if not
export function checkGlb(buf) {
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
  if (NEEDS_DECODER.some(x => used.has(x) && !DECODED.has(x))) bad('needs a decoder');
  if ((j.extensionsRequired || []).some(x => !OK_REQUIRED.has(x) && !DECODED.has(x))) bad('required extension');
  for (const k of ['buffers', 'images']) for (const x of j[k] || []) if (!x || typeof x !== 'object' || 'uri' in x) bad(`${k} with a URI`);
  for (const x of j.images || []) if (!('bufferView' in x)) bad('image outside the file');
  return true;
}

// the files read lately, newest last, up to CACHE_BYTES: putting a garment back on (or opening the same outfit again)
// doesn't fetch it again. The bytes only: every use parses its own copy of the model
const CACHE_BYTES = 48 << 20, cache = new Map();
let cached = 0;
function remember(key, buf) {
  if (buf.byteLength > CACHE_BYTES / 4) return;
  if (cache.has(key)) { cached -= cache.get(key).byteLength; cache.delete(key); }
  cache.set(key, buf); cached += buf.byteLength;
  for (const [k, b] of cache) { if (cached <= CACHE_BYTES) break; cache.delete(k); cached -= b.byteLength; }
}
export function forget() { cache.clear(); cached = 0; }

// the bytes of a model, with progress (got, total); credentials only for this server's own address
export async function fetchModel(src, opts = {}) {
  if (src instanceof ArrayBuffer) return src;
  const key = new URL(src.url, location.href).href, hit = cache.get(key);
  if (hit) { cache.delete(key); cache.set(key, hit); opts.onProgress?.(hit.byteLength, hit.byteLength); return hit; }
  const buf = await download(src, opts);
  remember(key, buf);
  return buf;
}
async function download(src, {onProgress, signal} = {}) {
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

// a phone, a small screen or a connection the browser says is slow or metered: the light settings
export function lowEnd() {
  const c = typeof navigator !== 'undefined' ? navigator.connection : null;
  return !!(c && (c.saveData || /(?:^|-)(?:2g|3g)$/.test(String(c.effectiveType || ''))))
    || (typeof matchMedia === 'function' && matchMedia('(max-width: 720px), (pointer: coarse)').matches);
}

// a body mesh's or a garment's layer mask: 64 hex digits, bit n-1 for region n, highest digit first
function maskBits(mask) {
  const out = new Uint8Array(256);
  if (typeof mask !== 'string' || !/^[0-9a-f]{1,64}$/i.test(mask)) return out;
  for (let n = 1; n < 256; n++) {
    const bit = n - 1, i = bit >> 2;
    if (i < mask.length && (parseInt(mask[mask.length - 1 - i], 16) >> (bit & 3)) & 1) out[n] = 1;
  }
  return out;
}
const sameRest = (a, b) => a.position.distanceTo(b.position) < 1e-3 && a.scale.distanceTo(b.scale) < 1e-3
  && Math.abs(a.quaternion.dot(b.quaternion)) > 0.99999;
const HIGHLIGHT = new THREE.Color(0.22, 0.42, 1);

export class Viewer {
  // host: the element the canvas goes in. onChange(): after anything is drawn differently (for the page's status)
  // view: the direction the camera looks from, [x, y, z] (vehicles face -z, so they are looked at from the front)
  // quality: 'hd' (full pixel ratio, sharper shadows) or 'web' (phones). spin: turn slowly on its own (a turntable)
  constructor(host, {onChange, view = [0.55, 0.28, 1], quality, spin = false, lights = 'studio', floor = true} = {}) {
    this.host = host;
    this.view = new THREE.Vector3(...view).normalize();
    this.onChange = onChange || (() => {});
    this.quality = quality === 'web' || (quality !== 'hd' && lowEnd()) ? 'web' : 'hd';
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, powerPreference: this.quality === 'hd' ? 'default' : 'low-power'});
    } catch (e) { throw new ModelError('webgl', String(e?.message || e)); }
    if (!renderer.getContext()) throw new ModelError('webgl');
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, this.quality === 'hd' && !lowEnd() ? 2 : 1.5));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.0;
    renderer.shadowMap.enabled = floor;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.domElement.setAttribute('aria-hidden', 'true');
    renderer.domElement.tabIndex = -1;
    host.append(renderer.domElement);
    this.renderer = renderer;
    this.anisotropy = Math.min(renderer.capabilities.getMaxAnisotropy?.() || 1, this.quality === 'hd' ? 8 : 4);
    this.scene = new THREE.Scene();
    // image-based light: three.js's room, made here (no picture downloaded), prefiltered once per viewer
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    this.envMap = pmrem.fromScene(room, 0.04).texture;
    room.traverse(o => { o.geometry?.dispose(); o.material?.dispose?.(); });
    pmrem.dispose();
    this.scene.environment = this.envMap;
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
    // three-point studio lights; the key casts the floor's shadow
    this.lights = new THREE.Group();
    this.key = new THREE.DirectionalLight(0xfff4e8, 2.2);
    this.key.position.set(2.2, 4.2, 3.2);
    this.key.castShadow = floor;
    this.key.shadow.mapSize.set(this.quality === 'hd' ? 2048 : 1024, this.quality === 'hd' ? 2048 : 1024);
    this.key.shadow.bias = -0.0004;
    this.key.shadow.normalBias = 0.02;
    this.key.shadow.radius = 4;
    this.fill = new THREE.DirectionalLight(0xdfe8ff, 0.7); this.fill.position.set(-3.5, 1.6, 2);
    this.rim = new THREE.DirectionalLight(0xc8d6ff, 1.4); this.rim.position.set(-1.5, 3, -4);
    this.lights.add(this.key, this.key.target, this.fill, this.rim);
    this.scene.add(this.lights);
    this.floor = null;
    if (floor) {
      this.floor = new THREE.Mesh(new THREE.CircleGeometry(1, 64), new THREE.ShadowMaterial({opacity: 0.32}));
      this.floor.rotation.x = -Math.PI / 2;
      this.floor.receiveShadow = true;
      this.floor.visible = false;
      this.scene.add(this.floor);
    }
    this.setLights(lights, false);
    this.root = new THREE.Group();
    this.scene.add(this.root);
    this.controls = new OrbitControls(this.camera, renderer.domElement);
    this.controls.enableDamping = false;
    this.controls.enablePan = false;
    this.controls.autoRotateSpeed = 1.6;
    this.controls.addEventListener('change', () => this.render());
    // a model's file holds every resource; anything else it might name is refused here as well
    const manager = new THREE.LoadingManager();
    manager.setURLModifier(u => (/^(blob|data):/.test(u) ? u : 'data:,'));
    this.loader = new GLTFLoader(manager);
    this.loader.setMeshoptDecoder(MeshoptDecoder);
    // pictures as <img> (img-src blob:) rather than fetch() + createImageBitmap, which needs connect-src blob:
    this.loader.register(parser => { parser.textureLoader = new THREE.TextureLoader(parser.options.manager); return {name: 'sg_img'}; });
    this.slots = new Map();               // slot -> {root, tint, bound, layer, hides}
    this.base = null;                     // {root, bones: Map name -> Bone, rest: Map name -> [p, q, s], layers}
    this.vehicle = null;                  // {root, paint: [name parts], colour}
    this.parts = new Map();               // vehicle part name -> root
    this.lit = null;                      // the highlighted slot
    this.home = null;                     // the framed view, for reset()
    this.raf = 0;
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    if (spin) this.setSpin(true);
  }

  // ---- loading
  async parse(buf) {
    checkGlb(buf);
    const gltf = await new Promise((res, rej) => this.loader.parse(buf, '', res, e => rej(new ModelError('bad', String(e?.message || e)))));
    return this.prepare(gltf.scene);
  }
  async open(src, opts) { return this.parse(await fetchModel(src, opts)); }
  // shadows, sharper textures at an angle, and the room's light on every material. Strand hair (line segments, one
  // pixel wide in WebGL) becomes strands of a real width, with the file's own colours
  prepare(obj) {
    const lines = [];
    obj.traverse(o => { if ((o.isLineSegments || o.isLine) && !o.isLineSegments2) lines.push(o); });
    for (const o of lines) {
      const g = o.geometry, pos = g.getAttribute('position'), col = g.getAttribute('color');
      if (!pos) continue;
      const idx = g.index ? g.index.array : null, n = idx ? idx.length : pos.count;
      const seg = o.isLineSegments ? n - (n % 2) : Math.max(0, (n - 1) * 2);
      const at = k => (idx ? idx[k] : k), order = i => (o.isLineSegments ? at(i) : at((i >> 1) + (i & 1)));
      const P = new Float32Array(seg * 3), C = new Float32Array(seg * 3);
      for (let i = 0; i < seg; i++) {
        const v = order(i);
        P[i * 3] = pos.getX(v); P[i * 3 + 1] = pos.getY(v); P[i * 3 + 2] = pos.getZ(v);
        if (col) { C[i * 3] = col.getX(v); C[i * 3 + 1] = col.getY(v); C[i * 3 + 2] = col.getZ(v); }
      }
      let len = 0;
      for (let i = 0; i + 1 < seg; i += 2) len += Math.hypot(P[i * 3 + 3] - P[i * 3], P[i * 3 + 4] - P[i * 3 + 1], P[i * 3 + 5] - P[i * 3 + 2]);
      len /= Math.max(1, seg / 2);                 // brows and lashes have short segments: thinner strands
      const lg = new LineSegmentsGeometry();
      lg.setPositions(P);
      if (col) lg.setColors(C);
      const mat = new LineMaterial({color: col ? 0xffffff : 0x2a1a10, vertexColors: !!col, worldUnits: true,
        linewidth: /lash/i.test(o.name) ? 0.00025 : /brow/i.test(o.name) ? 0.0004
          : Math.max(0.00025, Math.min(this.quality === 'hd' ? 0.0011 : 0.0016, len * 0.12)), alphaToCoverage: false});
      mat.resolution.set(Math.max(1, this.host.clientWidth), Math.max(1, this.host.clientHeight));
      const ribbon = new LineSegments2(lg, mat);
      ribbon.name = o.name;
      ribbon.position.copy(o.position); ribbon.quaternion.copy(o.quaternion); ribbon.scale.copy(o.scale);
      o.parent.add(ribbon);
      o.parent.remove(o);
      g.dispose(); [].concat(o.material || []).forEach(m => m.dispose());
    }
    obj.traverse(o => {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
        for (const m of [].concat(o.material || [])) {
          for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'specularIntensityMap', 'specularColorMap']) if (m[k]) m[k].anisotropy = this.anisotropy;
          if ('envMapIntensity' in m) m.envMapIntensity = 1;
        }
      }
    });
    return obj;
  }

  clear() {
    for (const c of [...this.root.children]) { this.root.remove(c); disposeTree(c); }
    this.slots.clear(); this.parts.clear();
    this.base = null; this.vehicle = null; this.lit = null;
  }

  async show(src, opts) {
    const obj = await this.open(src, opts);
    this.clear();
    this.root.add(obj);
    this.frame();
    return obj;
  }

  // ---- characters
  // meshLayers: {mesh name prefix (the drawable's GUID): layer hash}, which of the other pieces' masks cover each mesh
  async loadBase(src, {meshLayers = {}, ...opts} = {}) {
    const obj = await this.open(src, opts);
    this.clear();
    const bones = new Map(), rest = new Map();
    obj.traverse(o => {
      if (!o.isBone || bones.has(o.name)) return;
      bones.set(o.name, o);
      rest.set(o.name, [o.position.clone(), o.quaternion.clone(), o.scale.clone()]);
    });
    for (const o of meshesOf(obj)) {
      const k = Object.keys(meshLayers).find(g => o.name.startsWith(g));
      if (k) o.userData.sgLayer = meshLayers[k];
    }
    this.root.add(obj);
    this.base = {root: obj, bones, rest, pose: null};
    this.frame();
    return obj;
  }
  hideBase(test) {
    if (!this.base) return 0;
    let n = 0;
    for (const o of meshesOf(this.base.root)) {
      const hide = [].concat(o.material).some(m => test(matName(m)));
      o.userData.sgHidden = hide;
      o.visible = !hide;
      n += hide ? 1 : 0;
    }
    this.render();
    return n;
  }
  // a skinned piece's meshes take the base's bones of the same names. A bone the base lacks, or one whose rest pose
  // differs (a garment's own rig bones), is copied under the matching parent, so it follows the body. false: no base,
  // or nothing skinned
  bindToBase(obj) {
    if (!this.base) return false;
    const skinned = meshesOf(obj).filter(o => o.isSkinnedMesh);
    if (!skinned.length) return false;
    const B = this.base.bones, root = B.get('SKEL_ROOT') || this.base.root, mine = new Map(), grafted = [];
    // b: a joint, or a node above one (a parent the file keeps as a plain node because no vertex uses it)
    const pick = b => {
      if (mine.has(b)) return mine.get(b);
      const shared = B.get(b.name);
      if (b.name === 'SKEL_ROOT' && shared) { mine.set(b, shared); return shared; }
      const up = b.parent && !b.parent.isScene && b.parent !== obj && b.parent.parent ? b.parent : null;
      const par = up ? pick(up) : null;
      if (shared && (!par || (sameRest(shared, b) && par === shared.parent))) { mine.set(b, shared); return shared; }
      const nb = new THREE.Bone();
      nb.name = b.name;
      nb.position.copy(b.position); nb.quaternion.copy(b.quaternion); nb.scale.copy(b.scale);
      nb.userData.sgRest = [nb.position.clone(), nb.quaternion.clone(), nb.scale.clone()];
      (par || root).add(nb);
      grafted.push(nb);
      mine.set(b, nb);
      return nb;
    };
    for (const o of skinned) {
      const bones = o.skeleton.bones.map(pick);
      o.bind(new THREE.Skeleton(bones, o.skeleton.boneInverses.map(m => m.clone())), o.bindMatrix);
    }
    obj.userData.sgGrafted = grafted;
    if (this.base.pose) this.poseGrafted(grafted, this.base.pose.bones || {});
    return true;
  }
  // a piece's own copies of body bones (same name, another rest pose) take the body shape's change of that bone
  poseGrafted(list, pose) {
    const rest = this.base.rest, q = new THREE.Quaternion();
    for (const b of list) {
      const [p0, q0, s0] = b.userData.sgRest || [];
      if (!p0) continue;
      b.position.copy(p0); b.quaternion.copy(q0); b.scale.copy(s0);
      const x = pose[b.name], r = rest.get(b.name);
      if (!x || !r) continue;
      if (Array.isArray(x.t) && x.t.length === 3) b.position.add(new THREE.Vector3().fromArray(x.t).sub(r[0]));
      if (Array.isArray(x.r) && x.r.length === 4) b.quaternion.premultiply(q.fromArray(x.r).normalize().multiply(r[1].clone().invert()));
      if (Array.isArray(x.s) && x.s.length === 3) b.scale.multiply(new THREE.Vector3().fromArray(x.s).divide(r[2]));
    }
  }
  async setSlot(slot, src, {tint = null, layer = '', hides = [], defer = false, ...opts} = {}) {
    const obj = await this.open(src, opts);
    if (opts.signal?.aborted) { disposeTree(obj); throw new DOMException('aborted', 'AbortError'); }
    return this.putSlot(slot, obj, {tint, layer, hides, defer});
  }
  // a parsed piece into a slot (setSlot, or the page's own loading of several at once)
  putSlot(slot, obj, {tint = null, layer = '', hides = [], defer = false} = {}) {
    this.removeSlot(slot, false);
    const bound = this.bindToBase(obj);
    (bound ? this.base.root : this.root).add(obj);
    for (const o of meshesOf(obj)) o.userData.sgLayer = typeof layer === 'string' ? layer : '';
    this.slots.set(slot, {root: obj, tint: null, bound, layer, hides: Array.isArray(hides) ? hides : []});
    if (tint != null) this.setTint(slot, tint, false);
    if (this.lit === slot) this.highlight(slot, false);
    if (defer) return obj;
    if (this.base) this.cull();
    if (!this.base && this.slots.size === 1) this.frame(); else this.render();
    return obj;
  }
  removeSlot(slot, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    s.root.parent?.remove(s.root);
    for (const b of s.root.userData.sgGrafted || []) b.parent?.remove(b);
    disposeTree(s.root);
    this.slots.delete(slot);
    if (draw) { if (this.base) this.cull(); this.render(); }
    return true;
  }
  // the game's layer rule: a triangle of a mesh on layer L is hidden when its three vertices' regions (COLOR_1's first
  // byte) are all in the masks other worn pieces give for L. An inner garment the outer ones cover mostly goes whole,
  // so it can't poke through
  cull(draw = true) {
    const owners = [{root: this.base?.root, base: true}, ...[...this.slots.entries()].map(([k, s]) => ({...s, key: k}))];
    for (const own of owners) {
      if (!own.root) continue;
      for (const o of meshesOf(own.root)) {
        const g = o.geometry, layer = o.userData.sgLayer;
        if (!g.index) continue;
        if (!o.userData.sgIndex) o.userData.sgIndex = g.index.array.slice();
        const all = o.userData.sgIndex, reg = g.getAttribute('color_1');
        const masks = layer && reg ? owners.filter(x => x !== own).flatMap(x => (x.hides || []).filter(h => Array.isArray(h) && h[0] === layer).map(h => h[1])) : [];
        o.visible = o.userData.sgHidden !== true;
        if (!masks.length) { if (g.index.count !== all.length) g.setIndex(new THREE.BufferAttribute(all, 1)); continue; }
        const hide = new Uint8Array(256);
        for (const m of masks) { const b = maskBits(m); for (let n = 1; n < 256; n++) hide[n] |= b[n]; }
        const r = i => Math.round(reg.getX(i) * 255), keep = new (all.constructor)(all.length);
        let k = 0;
        for (let t = 0; t < all.length; t += 3) {
          const a = all[t], b = all[t + 1], c = all[t + 2];
          if (hide[r(a)] && hide[r(b)] && hide[r(c)]) continue;
          keep[k++] = a; keep[k++] = b; keep[k++] = c;
        }
        g.setIndex(new THREE.BufferAttribute(keep.slice(0, k), 1));
        if (!own.base && k < all.length * 0.5) o.visible = false;
      }
    }
    if (draw) this.render();
  }
  setTint(slot, rgb, draw = true) {
    const s = this.slots.get(slot);
    if (!s) return false;
    tintTree(s.root, rgb);
    s.tint = rgb ?? null;
    if (draw) this.render();
    return true;
  }
  // a body shape: per bone glTF TRS (absolute) over the rest pose; null goes back to the base's own shape
  setPose(pose, draw = true) {
    if (!this.base) return false;
    const {bones, rest} = this.base, list = pose && typeof pose.bones === 'object' ? pose.bones : {};
    for (const [name, b] of bones) { const r = rest.get(name); b.position.copy(r[0]); b.quaternion.copy(r[1]); b.scale.copy(r[2]); }
    const num = v => Array.isArray(v) && v.every(Number.isFinite);
    for (const [name, x] of Object.entries(list)) {
      const b = bones.get(name);
      if (!b || !x) continue;
      if (num(x.t) && x.t.length === 3) b.position.fromArray(x.t);
      if (num(x.r) && x.r.length === 4) b.quaternion.fromArray(x.r).normalize();
      if (num(x.s) && x.s.length === 3) b.scale.fromArray(x.s);
    }
    this.base.pose = pose || null;
    for (const sl of this.slots.values()) this.poseGrafted(sl.root.userData.sgGrafted || [], list);
    if (draw) this.render();
    return true;
  }
  // one piece glows faintly in the page's accent colour; null: none
  highlight(slot, draw = true) {
    for (const [k, s] of this.slots) {
      const on = k === slot;
      ownMaterials(s.root);
      for (const o of meshesOf(s.root)) for (const m of [].concat(o.material)) {
        if (!m.emissive) continue;
        if (!m.userData.sgEmissive) m.userData.sgEmissive = [m.emissive.clone(), m.emissiveIntensity];
        if (on) { m.emissive.copy(HIGHLIGHT); m.emissiveIntensity = 0.7; }
        else { m.emissive.copy(m.userData.sgEmissive[0]); m.emissiveIntensity = m.userData.sgEmissive[1]; }
      }
    }
    this.lit = this.slots.has(slot) ? slot : null;
    if (draw) this.render();
    return this.lit != null;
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
  // studio: key, fill and rim lights over the room's light; room: the room's light alone (softer, flatter)
  setLights(mode, draw = true) {
    this.lightMode = mode === 'room' ? 'room' : 'studio';
    const studio = this.lightMode === 'studio';
    this.fill.visible = this.rim.visible = studio;
    this.key.intensity = studio ? 2.2 : 0.9;
    this.scene.environmentIntensity = studio ? 0.7 : 1.15;
    if (draw) this.render();
  }
  // a slow turn, for a piece on its own; stops for good with dispose()
  setSpin(on) {
    this.controls.autoRotate = !!on;
    cancelAnimationFrame(this.raf);
    this.raf = 0;
    if (!on) return;
    let last = performance.now();
    const tick = now => {
      if (!this.renderer || !this.controls.autoRotate) return;
      this.controls.update((now - last) / 1000);
      last = now;
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }
  frame() {
    this.root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.base?.root || this.root, true);
    if (box.isEmpty()) { this.render(); return; }
    const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
    const r = Math.max(size.length() / 2, 0.05);
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    // a standing character (arms out, so not much taller than wide): its height and width fit the view with a margin;
    // anything else its bounding sphere
    const tall = size.y > Math.max(size.x, size.z) * 1.2;
    const t = Math.tan(fov / 2);
    const dist = tall ? Math.max(size.y * 0.54 / t, size.x * 0.54 / (t * this.camera.aspect)) + size.z / 2
      : r / Math.sin(Math.min(fov, fov * this.camera.aspect) / 2) * 1.05;
    this.controls.target.copy(centre);
    this.camera.near = Math.max(dist / 200, 0.005);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();
    this.camera.position.copy(centre).addScaledVector(this.view, dist);
    this.controls.minDistance = dist * 0.2;
    this.controls.maxDistance = dist * 4;
    this.controls.update();
    this.home = {target: centre.clone(), position: this.camera.position.clone()};
    // the floor under it, the key light's shadow fitted around it
    if (this.floor) {
      this.floor.position.set(centre.x, box.min.y - 0.002, centre.z);
      this.floor.scale.setScalar(Math.max(size.x, size.z) * 1.6 + 0.4);
      this.floor.visible = true;
      const k = this.key, sc = k.shadow.camera, ext = Math.max(size.x, size.y, size.z) * 0.75;
      k.target.position.copy(centre);
      k.position.copy(centre).add(new THREE.Vector3(2.2, 4.2, 3.2).normalize().multiplyScalar(ext * 4));
      sc.left = sc.bottom = -ext; sc.right = sc.top = ext;
      sc.near = ext * 0.5; sc.far = ext * 8;
      sc.updateProjectionMatrix();
    }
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
    if (!this.renderer) return;
    const w = Math.max(1, this.host.clientWidth), h = Math.max(1, this.host.clientHeight);
    this.renderer.setSize(w, h, false);
    this.root.traverse(o => { if (o.isLineSegments2) o.material.resolution.set(w, h); });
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
    cancelAnimationFrame(this.raf);
    this.ro?.disconnect();
    this.controls?.dispose();
    this.clear();
    this.envMap?.dispose();
    if (this.floor) { this.floor.geometry.dispose(); this.floor.material.dispose(); }
    this.key?.shadow?.map?.dispose();
    if (this.renderer) {
      this.renderer.dispose();
      this.renderer.forceContextLoss();
      this.renderer.domElement.remove();
    }
    this.renderer = null;
  }
}
