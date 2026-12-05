# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds the Teleport tab's map data (ui/map/) from map data derived from the game's files. Do not edit the output.

    python3 tools/gen_teleportmap.py [--derived DIR] [--out DIR]

--derived (or SG_GAMEFILES_DERIVED) is a folder holding, from the owner's game-file tools (never committed here):
  heights/nav_lowest_8m.png, heights/nav_highest_8m.png, heights/heights.json
      the lowest and the highest walkable navmesh surface in each 8 m cell, 16-bit grey, row 0 north,
      z = (v - 4000) / 10, v = 0 where there is no navmesh; x_min -13312, y_max 11264 (world metres: x east, y north,
      z up, the same as a save's positions). Water surfaces are walkable navmesh too, at about z 0.
  map/terrain_40m.glb   the world height map as a 39 m height-field mesh (glTF: x = world x, y = height, z = -world y),
                        the open sea's triangles left out
  map/shaded_2048.png   a shaded relief, 2048 x 2048 px over x -13000..7000, y -9000..11000, water painted (38, 70, 110)
  map/coastline.geojson the land / water edge, world metres
  map/roads_global.geojson the game's road graph, one link per feature, 'c' its road class

It writes (only numbers and pictures made here; nothing is copied out of the game files as it is):
  ui/map/ground.bin.gz  the 16 m ground grid both the page and engine/teleport.py read (see GROUND below)
  ui/map/world.bin.gz   the terrain heights, the coastline and the major roads for the 3D map (see WORLD below)
  ui/map/relief.webp    the shaded relief, cropped to the land, for the 2D map shown when WebGL is unavailable
  ui/map/leonida.json   the boxes, the areas and the file sizes

GROUND (gzip of: 'SGGR', u16 version 1, u16 cell metres, u16 width, u16 height, i32 x_min, i32 y_max, then width x
height u16 LOW codes, then width x height u16 HIGH codes; rows north to south, little-endian):
  * 8 m cells first: a cell whose centre is water on the relief (the water mask) and whose lowest surface is at about
    sea level (z <= WATER_Z) is WATER; its highest surface is kept only when it is HIGH_ABOVE_WATER m above that and
    above WATER_Z itself (a pier, a deck or a bridge over the water).
  * 16 m cells from 2 x 2 of them: LOW is the lowest of the cells that are walkable ground (WATER left out), 1 if all of
    them are water, 0 if none has walkable navmesh; HIGH is the highest of the highest surfaces kept, 0 if none.
  * a code v >= 2 is z = (v - 4000) / 10 metres. The player is put LIFT (1 m) above the surface: a save's z is the
    player's root, about 1 m above the floor.

WORLD (gzip of: 'SGWD', u16 version 1, then three parts):
  * terrain: u16 width, u16 height, f32 x0, f32 y0 (north-west vertex), f32 step, then width x height u16: 0 where the
    mesh has no vertex (open sea), else bit 15 set when the vertex is water, and bits 0..14 = round((z + 100) * 20);
  * then three sets of lines, the coastline, the motorways (Expressway, Highway) and the main roads (A): each
    i32 ox, oy, u32 line count, u16 points per line, then per point i16 dx, dy in metres from the previous point (the
    first from ox, oy).
The areas are teleportdata's rough area names, each placed at the median of the ground cells area_of() gives it.
"""
import argparse
import gzip
import io
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
WATER_Z = 1.5               # a water cell whose lowest surface is at most this high is the water itself
HIGH_ABOVE_WATER = 2.0      # a water cell's highest surface this far above its lowest is a pier, a deck or a bridge
MARGIN = 256                # metres of the grid kept around the land
WATER_RGB = (38, 70, 110)   # the relief's water colour
SHADED_BOX = (-13000.0, 7000.0, -9000.0, 11000.0)
MOTORWAYS, MAIN = ('Expressway', 'Highway'), ('A',)     # road classes drawn
ROAD_TOL, COAST_TOL = 10.0, 6.0             # Douglas-Peucker tolerances, metres


def load_png(p):
    return np.array(Image.open(p)).astype(np.int32)


def water_mask(shaded, xs, ys):
    """True where the relief shows water at world x (columns) and y (rows); outside the picture counts as water."""
    x0, x1, y0, y1 = SHADED_BOX
    n = shaded.shape[0]
    mpp = (x1 - x0) / n
    wet = (shaded[..., 0] == WATER_RGB[0]) & (shaded[..., 1] == WATER_RGB[1]) & (shaded[..., 2] == WATER_RGB[2])
    pc = np.floor((xs - x0) / mpp).astype(int)
    pr = np.floor((y1 - ys) / mpp).astype(int)
    okc, okr = (pc >= 0) & (pc < n), (pr >= 0) & (pr < n)
    sub = wet[np.clip(pr, 0, n - 1)][:, np.clip(pc, 0, n - 1)]
    return np.where(okr[:, None] & okc[None, :], sub, True)


def ground(derived, shaded):
    meta = json.load(open(derived / 'heights' / 'heights.json'))
    g8 = meta['grid_8m']
    assert g8['cell_m'] == 8
    lo = load_png(derived / 'heights' / 'nav_lowest_8m.png')
    hi = load_png(derived / 'heights' / 'nav_highest_8m.png')
    H, W = lo.shape
    assert (W, H) == (g8['width'], g8['height']) and W % 2 == 0 and H % 2 == 0
    xs = g8['x_min'] + (np.arange(W) + 0.5) * 8
    ys = g8['y_max'] - (np.arange(H) + 0.5) * 8
    mask = water_mask(shaded, xs, ys)
    z = (lo - 4000) / 10.0
    water = (lo > 0) & mask & (z <= WATER_Z)
    land = (lo > 0) & ~water
    low = np.where(land, lo, 0)
    high = np.where(land, hi, np.where(water & (hi - lo >= HIGH_ABOVE_WATER * 10) & ((hi - 4000) / 10.0 > WATER_Z), hi, 0))
    big = 1 << 20

    def pool(a, f):
        return f(f(a.reshape(H // 2, 2, W // 2, 2), axis=3), axis=1)
    low16 = pool(np.where(low > 0, low, big), np.min)
    low16 = np.where(low16 == big, 0, low16)
    low16 = np.where((low16 == 0) & (pool(water.astype(np.int32), np.max) > 0), 1, low16)
    high16 = pool(high, np.max)
    # crop to the land (walkable ground that isn't water) and a margin
    r, c = np.nonzero(low16 > 1)
    m = MARGIN // 16
    r0, r1 = max(0, r.min() - m), min(low16.shape[0], r.max() + 1 + m)
    c0, c1 = max(0, c.min() - m), min(low16.shape[1], c.max() + 1 + m)
    low16, high16 = low16[r0:r1, c0:c1], high16[r0:r1, c0:c1]
    x_min, y_max = int(g8['x_min'] + c0 * 16), int(g8['y_max'] - r0 * 16)
    h, w = low16.shape
    head = b'SGGR' + struct.pack('<HHHHii', 1, 16, w, h, x_min, y_max)
    body = head + low16.astype('<u2').tobytes() + high16.astype('<u2').tobytes()
    info = {'cell': 16, 'width': w, 'height': h, 'xMin': x_min, 'yMax': y_max, 'xMax': x_min + w * 16, 'yMin': y_max - h * 16,
            'ground': int((low16 > 1).sum()), 'water': int((low16 == 1).sum()), 'upper': int(((high16 > 0) & (high16 - low16 >= 20)).sum())}
    return body, info


def read_glb(p):
    b = p.read_bytes()
    n = struct.unpack('<I', b[12:16])[0]
    g = json.loads(b[20:20 + n])
    binoff = 20 + n + 8
    acc, bv = g['accessors'][0], g['bufferViews'][g['accessors'][0]['bufferView']]
    pos = np.frombuffer(b, '<f4', acc['count'] * 3, binoff + bv.get('byteOffset', 0)).reshape(-1, 3)
    return pos


def terrain(derived, shaded):
    pos = read_glb(derived / 'map' / 'terrain_40m.glb')
    wx, wz, wy = pos[:, 0].astype(np.float64), pos[:, 1].astype(np.float64), -pos[:, 2].astype(np.float64)
    ux, uy = np.unique(np.round(wx, 3)), np.unique(np.round(wy, 3))
    step = float(np.median(np.diff(ux)))
    x0, y1 = ux.min(), uy.max()
    step = (ux.max() - x0) / round((ux.max() - x0) / step)          # the exact spacing (the floats are 32-bit)
    col = np.round((wx - x0) / step).astype(int)
    row = np.round((y1 - wy) / step).astype(int)
    assert np.allclose(x0 + col * step, wx, atol=0.05) and np.allclose(y1 - row * step, wy, atol=0.05)
    w, h = col.max() + 1, row.max() + 1
    grid = np.zeros((h, w), np.int32)
    q = np.clip(np.round((wz + 100) * 20), 1, 0x7fff).astype(np.int32)
    wet = water_mask(shaded, x0 + np.arange(w) * step, y1 - np.arange(h) * step)[row, col]
    grid[row, col] = q | np.where(wet, 0x8000, 0)
    head = struct.pack('<HHfff', w, h, x0, y1, step)
    info = {'width': int(w), 'height': int(h), 'x0': round(float(x0), 3), 'y0': round(float(y1), 3), 'step': round(step, 4),
            'vertices': int(len(pos))}
    return head + grid.astype('<u2').tobytes(), info


def simplify(pts, tol):
    """Douglas-Peucker, iterative."""
    if len(pts) < 3:
        return pts
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = pts[i], pts[j]
        ab = b - a
        n = np.hypot(*ab)
        seg = pts[i + 1:j]
        d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / n if n > 1e-9 else np.hypot(*(seg - a).T)
        k = int(np.argmax(d))
        if d[k] > tol:
            keep[i + 1 + k] = True
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return pts[keep]


def chains(segs):
    """Two-point segments joined into polylines through the points where exactly two meet."""
    adj = {}
    for a, b in segs:
        if a == b:
            continue
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    seen, out = set(), []

    def walk(a, b):
        line = [a, b]
        seen.add((min(a, b), max(a, b)))
        while len(adj[b]) == 2:
            nxt = next(iter(adj[b] - {a})) if len(adj[b] - {a}) == 1 else None
            if nxt is None or (min(b, nxt), max(b, nxt)) in seen:
                break
            seen.add((min(b, nxt), max(b, nxt)))
            a, b = b, nxt
            line.append(b)
        return line
    for a in sorted(adj):
        if len(adj[a]) != 2:
            for b in sorted(adj[a]):
                if (min(a, b), max(a, b)) not in seen:
                    out.append(walk(a, b))
    for a in sorted(adj):                               # loops with no end
        for b in sorted(adj[a]):
            if (min(a, b), max(a, b)) not in seen:
                out.append(walk(a, b))
    return out


def pack_lines(lines, ox, oy):
    lines = [l for l in lines if len(l) >= 2]
    out = io.BytesIO()
    out.write(struct.pack('<iiI', ox, oy, len(lines)))
    out.write(np.array([len(l) for l in lines], '<u2').tobytes())
    pts = 0
    for l in lines:
        p = np.round(np.asarray(l, np.float64)).astype(np.int64)
        d = np.diff(np.vstack([[ox, oy], p]), axis=0)
        # a jump too long for i16 is split by repeating a point: not needed for this map (checked)
        assert np.abs(d).max() < 32767
        out.write(d.astype('<i2').tobytes())
        pts += len(l)
    return out.getvalue(), len(lines), pts


def coast(derived, ox, oy):
    g = json.load(open(derived / 'map' / 'coastline.geojson'))
    lines = [simplify(np.asarray(f['geometry']['coordinates'], np.float64), COAST_TOL) for f in g['features']]
    return pack_lines(lines, ox, oy)


def roads(derived, ox, oy, classes):
    g = json.load(open(derived / 'map' / 'roads_global.geojson'))
    segs = []
    for f in g['features']:
        if f['properties'].get('c') in classes:
            (ax, ay), (bx, by) = f['geometry']['coordinates'][:2]
            segs.append(((int(ax), int(ay)), (int(bx), int(by))))
    lines = [simplify(np.asarray(l, np.float64), ROAD_TOL) for l in chains(segs)]
    return pack_lines(lines, ox, oy)


def relief(derived, box, out):
    """The shaded relief cropped to the ground grid's box, as WebP (the 2D map)."""
    im = Image.open(derived / 'map' / 'shaded_2048.png').convert('RGB')
    x0, x1, y0, y1 = SHADED_BOX
    mpp = (x1 - x0) / im.width
    l, t = (box['xMin'] - x0) / mpp, (y1 - box['yMax']) / mpp
    r, b = (box['xMax'] - x0) / mpp, (y1 - box['yMin']) / mpp
    crop = im.crop((round(l), round(t), round(r), round(b)))
    crop.save(out, 'WEBP', quality=78, method=6)
    return {'width': crop.width, 'height': crop.height, 'xMin': round(x0 + round(l) * mpp, 3), 'xMax': round(x0 + round(r) * mpp, 3),
            'yMax': round(y1 - round(t) * mpp, 3), 'yMin': round(y1 - round(b) * mpp, 3)}


def areas(gbin, info, teleportdata):
    w, h = info['width'], info['height']
    low = np.frombuffer(gbin, '<u2', w * h, 20).reshape(h, w)
    r, c = np.nonzero(low > 1)
    xs, ys = info['xMin'] + (c + 0.5) * 16, info['yMax'] - (r + 0.5) * 16
    names = np.array([teleportdata.area_of(x, y) for x, y in zip(xs[::7], ys[::7])])
    out = []
    for a in teleportdata.AREA_ORDER:
        m = names == a
        if m.any():
            out.append({'name': a, 'x': int(np.median(xs[::7][m])), 'y': int(np.median(ys[::7][m]))})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--derived', default=os.environ.get('SG_GAMEFILES_DERIVED', '/home/helm/sandbox/gamefiles/derived'),
                    help='the folder with heights/ and map/ (default: $SG_GAMEFILES_DERIVED)')
    ap.add_argument('--out', default=str(ROOT / 'ui' / 'map'))
    a = ap.parse_args()
    derived, out = Path(a.derived), Path(a.out)
    for need in ('heights/heights.json', 'heights/nav_lowest_8m.png', 'heights/nav_highest_8m.png', 'map/terrain_40m.glb',
                 'map/shaded_2048.png', 'map/coastline.geojson', 'map/roads_global.geojson'):
        if not (derived / need).is_file():
            sys.exit('missing %s' % (derived / need))
    out.mkdir(parents=True, exist_ok=True)
    shaded = np.array(Image.open(derived / 'map' / 'shaded_2048.png').convert('RGB'))
    gbin, ginfo = ground(derived, shaded)
    (out / 'ground.bin.gz').write_bytes(gzip.compress(gbin, 9, mtime=0))
    tbin, tinfo = terrain(derived, shaded)
    ox, oy = int(ginfo['xMin'] + ginfo['xMax']) // 2, int(ginfo['yMin'] + ginfo['yMax']) // 2
    cbin, cn, cp = coast(derived, ox, oy)
    mbin, mn, mp = roads(derived, ox, oy, MOTORWAYS)
    rbin, rn, rp = roads(derived, ox, oy, MAIN)
    wbin = b'SGWD' + struct.pack('<H', 1) + tbin + cbin + mbin + rbin
    (out / 'world.bin.gz').write_bytes(gzip.compress(wbin, 9, mtime=0))
    rinfo = relief(derived, ginfo, out / 'relief.webp')
    sys.path.insert(0, str(ROOT / 'engine'))
    import teleportdata
    files = {f: (out / f).stat().st_size for f in ('ground.bin.gz', 'world.bin.gz', 'relief.webp')}
    meta = {'note': 'Generated by tools/gen_teleportmap.py from map data derived from the game files (navmesh heights, the '
                    'world height map, the coastline and the road graph). Do not edit.',
            'version': 1, 'ground': ginfo, 'terrain': tinfo, 'relief': rinfo,
            'coast': {'lines': cn, 'points': cp}, 'motorways': {'lines': mn, 'points': mp, 'classes': list(MOTORWAYS)},
            'roads': {'lines': rn, 'points': rp, 'classes': list(MAIN)},
            'lift': 1.0, 'waterZ': WATER_Z, 'files': files, 'areas': areas(gbin, ginfo, teleportdata)}
    (out / 'leonida.json').write_text(json.dumps(meta, indent=1) + '\n', encoding='utf-8')
    total = sum(files.values()) + (out / 'leonida.json').stat().st_size
    print(json.dumps(meta, indent=1))
    print('total bytes', total)


if __name__ == '__main__':
    main()
