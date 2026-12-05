// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Garage's 3D editor (1.51.0): what to load for a car of the Save Garage 3D assets, read from their manifest.json
// (format "save-garage-web3d/1", made by the web3d export from the game's own files). No three.js here: app.js reads the
// manifest with readGarage() and hands assemble()'s answer to the Showroom (viewer3d.js), which loads the files.
//
// THE FORMAT (vehicles, keyed by the model hash):
//   body: [{file, bytes}]          the car's body, always shown
//   pieces: {key: {file, bytes, role, part}}   wheels, brakes, switchable parts; role is part, switch, wheel or brake
//   palettes: [[#rrggbb, ...]]     the game's colour lists for the model
//   configurations: {n: {colour_rgb, paint_linear, pieces: [key], body_hidden: [node], emergency, exact}}
//                                  the game's configurations (carvariations): which pieces, which body nodes to hide,
//                                  the paint; emergency: a police or emergency configuration (lamps with siren patterns)
// THE HIGH-DETAIL TIER: the export is adding one (LOD0, every part, full PBR materials, 1024 to 2048 px textures). Its
// shape isn't final: this reads a vehicle's "hd" (or "tiers.hd") as the same body and pieces with other files, the
// configuration keys staying the same, and falls back to the web tier for any piece it doesn't have.

export const HEX = /^[0-9a-f]{8}$/;
const FILE = /^(?!.*\.\.)[A-Za-z0-9_-][A-Za-z0-9_./@-]{0,200}\.glb$/;
const RGB = /^#[0-9a-fA-F]{6}$/;
const MAX_CONFIGS = 200, MAX_PIECES = 400;

// a file of the manifest as a model source under the assets address, or null: no other address is ever made
export function srcOf(x, base) {
  if (!x || typeof x.file !== 'string' || !FILE.test(x.file)) return null;
  const url = new URL(x.file, base).href;
  if (!url.startsWith(base)) return null;
  const n = Number.isFinite(x.bytes) ? x.bytes : x.size;
  return {url, size: Number.isFinite(n) && n > 0 ? n : 0, meshopt: true};
}
function tierOf(t, base) {
  if (!t || typeof t !== 'object') return null;
  const body = (Array.isArray(t.body) ? t.body : []).map(b => srcOf(b, base)).filter(Boolean).slice(0, 8);
  if (!body.length) return null;
  const pieces = {};
  for (const [k, p] of Object.entries(t.pieces || {}).slice(0, MAX_PIECES)) {
    const s = srcOf(p, base);
    if (s && /^[0-9a-z_@-]{1,60}$/i.test(k)) pieces[k] = {src: s, role: typeof p.role === 'string' ? p.role.slice(0, 20) : ''};
  }
  return {body, pieces};
}

// the vehicles of a web3d manifest, checked: {hash: {name, make, tiers: {web, hd?}, palettes, configs}}
export function readGarage(j, base) {
  const out = {};
  if (!j || typeof j !== 'object' || !String(j.format || '').startsWith('save-garage-web3d/')) return out;
  for (const [h, x] of Object.entries(j.vehicles || {})) {
    if (!HEX.test(h) || !x || typeof x !== 'object') continue;
    const web = tierOf(x, base);
    if (!web) continue;
    const hd = tierOf(x.tiers?.hd || x.hd, base);
    const configs = {};
    for (const [n, c] of Object.entries(x.configurations || {}).slice(0, MAX_CONFIGS)) {
      if (!/^\d{1,3}$/.test(n) || !c || typeof c !== 'object') continue;
      const lin = Array.isArray(c.paint_linear) && c.paint_linear.length === 3 && c.paint_linear.every(v => Number.isFinite(v) && v >= 0 && v <= 1) ? c.paint_linear : null;
      configs[n] = {pieces: (Array.isArray(c.pieces) ? c.pieces : []).filter(k => typeof k === 'string' && (web.pieces[k] || hd?.pieces[k])).slice(0, MAX_PIECES),
        hidden: (Array.isArray(c.body_hidden) ? c.body_hidden : []).filter(k => typeof k === 'string').map(k => k.slice(0, 120)).slice(0, 400),
        paint: RGB.test(c.colour_rgb || '') ? c.colour_rgb.toLowerCase() : null, paintLinear: lin,
        emergency: c.emergency === true, exact: c.exact !== false};
    }
    const palettes = (Array.isArray(x.palettes) ? x.palettes : []).slice(0, 8)
      .map(p => (Array.isArray(p) ? p : []).filter(c => RGB.test(c)).map(c => c.toLowerCase()).slice(0, 160));
    out[h] = {name: typeof x.display_name === 'string' ? x.display_name.slice(0, 60) : '', make: typeof x.make === 'string' ? x.make.slice(0, 40) : '',
      tiers: hd ? {web, hd} : {web}, palettes, configs};
  }
  return out;
}

// the pieces only a police or emergency configuration has (no civilian configuration of the model has them): its light
// bar, lamps and push bar. The viewer looks for the lamps among them.
export function sirenPieces(v, n) {
  const c = v?.configs?.[n];
  if (!c?.emergency) return new Set();
  const civil = new Set();
  for (const x of Object.values(v.configs)) if (!x.emergency) for (const k of x.pieces) civil.add(k);
  return new Set(c.pieces.filter(k => !civil.has(k)));
}

// what the Showroom loads for configuration n at a tier: {files: [{src, siren}], hidden, paint, tier, bytes, exact}, or
// null when the configuration isn't in the manifest
export function assemble(v, n, tier = 'web') {
  const c = v?.configs?.[String(n)];
  if (!c) return null;
  const t = tier === 'hd' && v.tiers.hd ? 'hd' : 'web', T = v.tiers[t], W = v.tiers.web, siren = sirenPieces(v, String(n));
  const files = T.body.map(src => ({src, siren: false}));
  for (const k of c.pieces) {
    const p = T.pieces[k] || W.pieces[k];
    if (p) files.push({src: p.src, siren: siren.has(k)});
  }
  return {files, hidden: c.hidden, paint: c.paintLinear || c.paint, tier: t, exact: c.exact,
    bytes: files.reduce((a, f) => a + (f.src.size || 0), 0)};
}

// the colours a car can be painted, from the game's palettes for the model: the configuration's own first, no repeats
export function swatches(v, n, max = 24) {
  const out = [], seen = new Set();
  const add = c => { if (c && !seen.has(c)) { seen.add(c); out.push(c); } };
  add(v?.configs?.[String(n)]?.paint);
  for (const p of v?.palettes || []) for (const c of p) { if (out.length >= max) break; add(c); }
  return out;
}

// the tier to start on: high detail on a desktop with a fast connection, the web tier on phones, with Save-Data or on a
// slow connection
export function defaultTier(env = globalThis) {
  const c = env.navigator?.connection;
  if (c && (c.saveData || /(^|-)2g|3g/.test(String(c.effectiveType || '')))) return 'web';
  const mm = q => typeof env.matchMedia === 'function' && env.matchMedia(q).matches;
  if (mm('(pointer: coarse)') || !mm('(min-width: 900px)')) return 'web';
  return 'hd';
}
