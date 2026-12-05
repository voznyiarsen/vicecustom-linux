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
  ui/map/ground.bin.gz  the 8 m ground grid both the page and engine/teleport.py read (see GROUND below)
  ui/map/world.bin.gz   the terrain heights, the coastline and the major roads for the 3D map (see WORLD below)
  ui/map/relief.webp    the shaded relief, cropped to the land, for the 2D map shown when WebGL is unavailable
  ui/map/leonida.json   the boxes, the areas and the file sizes

GROUND (gzip of: 'SGGR', u16 version 2, u16 cell metres (8), u16 width, u16 height, i32 x_min, i32 y_max, then three
width x height u16 arrays, each as two byte planes (all low bytes, then all high bytes); rows north to south):
  * STREET: 0 where no walkable navmesh, 1 for water, else the street-level surface's code (see streets());
  * DOWN: how far the cell's lowest walkable surface is under STREET, in 0.1 m (0: street level is the lowest);
  * UP: on land, how far the highest walkable surface is above STREET in 0.1 m, when that is UPPER_MIN or more (else
    0); on water, the code of a pier, a deck or a bridge over it (0 if none). Bit 15 (ROAD_BIT) is set when there is
    such a surface and a motorway or a main road runs through the cell: the upper surface is then probably that road
    on a bridge or an overpass (the owner's PS5 test, 5 Dec 2026: a marker on an elevated highway at x -1048,
    y -552, 29.4 m, loaded Jason in at the car park under it).
  A code v >= 2 is z = (v - 4000) / 10 metres. Water: a cell whose centre is water on the relief (the water mask) and
  whose lowest surface is at about sea level (z <= WATER_Z); its highest surface is kept only when it is
  HIGH_ABOVE_WATER m above that and above WATER_Z itself. engine/teleport.py puts the player LIFT (1.5 m) above the
  surface chosen: a save's z is the player's root, about 1 m above the floor, and a short drop is safer than a spawn in
  the ground.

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
MULTI_M = 3.0               # a cell whose walkable surfaces span more than this has several levels
NEAR_CELLS = 3              # the neighbourhood for street level: 7 x 7 cells of 8 m
STREET_M = 2.0              # a surface this close to the neighbourhood's typical ground is street level
UPPER_MIN = 2.0             # a highest surface less than this above street level isn't an upper floor (stored as none)
ROAD_BIT = 0x8000           # set in UP where a motorway or a main road runs through the cell (road_cells)
DECK_CLASSES = ('Expressway', 'Highway', 'A')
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


def planes(a):
    """u16 values as two byte planes (every low byte, then every high byte): they compress better than interleaved."""
    a = np.ascontiguousarray(a, np.uint16).ravel()
    return (a & 0xff).astype(np.uint8).tobytes() + (a >> 8).astype(np.uint8).tobytes()


def ground(derived, shaded):
    meta = json.load(open(derived / 'heights' / 'heights.json'))
    g8 = meta['grid_8m']
    assert g8['cell_m'] == 8
    lo = load_png(derived / 'heights' / 'nav_lowest_8m.png')
    hi = load_png(derived / 'heights' / 'nav_highest_8m.png')
    H, W = lo.shape
    assert (W, H) == (g8['width'], g8['height'])
    xs = g8['x_min'] + (np.arange(W) + 0.5) * 8
    ys = g8['y_max'] - (np.arange(H) + 0.5) * 8
    mask = water_mask(shaded, xs, ys)
    z = (lo - 4000) / 10.0
    water = (lo > 0) & mask & (z <= WATER_Z)
    land = (lo > 0) & ~water
    low = np.where(land, lo, 0)
    high = np.where(land, hi, np.where(water & (hi - lo >= HIGH_ABOVE_WATER * 10) & ((hi - 4000) / 10.0 > WATER_Z), hi, 0))
    # crop to the land (walkable ground that isn't water) and a margin, on the 16 m lines the earlier grid used
    r, c = np.nonzero(land)
    m = MARGIN // 8
    r0, r1 = max(0, (r.min() - m) // 2 * 2), min(H, r.max() + 1 + m)
    c0, c1 = max(0, (c.min() - m) // 2 * 2), min(W, c.max() + 1 + m)
    low, high, water, land = (a[r0:r1, c0:c1] for a in (low, high, water, land))
    street = streets(low, high, land)
    code = np.where(land, street, np.where(water, 1, 0))
    down = np.where(land, street - low, 0)
    up = np.where(land, np.where((high > 0) & (high - street >= UPPER_MIN * 10), high - street, 0), high)
    assert down.min() >= 0 and up.min() >= 0 and code.max() < 65536 and up.max() < ROAD_BIT
    x_min, y_max = int(g8['x_min'] + c0 * 8), int(g8['y_max'] - r0 * 8)
    roads_here = road_cells(derived, x_min, y_max, *code.shape)
    up = np.where((up > 0) & roads_here, up | ROAD_BIT, up)
    h, w = code.shape
    head = b'SGGR' + struct.pack('<HHHHii', 2, 8, w, h, x_min, y_max)
    body = head + planes(code) + planes(down) + planes(up)
    info = {'cell': 8, 'width': w, 'height': h, 'xMin': x_min, 'yMax': y_max, 'xMax': x_min + w * 8, 'yMin': y_max - h * 8,
            'ground': int(land.sum()), 'water': int((code == 1).sum()), 'streetNotLowest': int((land & (down > 0)).sum()),
            'upper': int((land & (up > 0)).sum()), 'piers': int(((code == 1) & (up > 0)).sum()),
            'upperOnRoad': int(((up & ROAD_BIT) > 0).sum())}
    return body, info, code


def road_cells(derived, x_min, y_max, h, w):
    """Cells a motorway or a main road (DECK_CLASSES) runs through, within one cell: where a cell's upper surface is
    most likely that road on a bridge or an overpass, not a roof. The road graph has no heights here, so a road at
    ground level marks its cells too; that only matters where the cell also has a surface well above street level."""
    g = json.load(open(derived / 'map' / 'roads_global.geojson'))
    mark = np.zeros((h, w), bool)
    for f in g['features']:
        if f['properties'].get('c') not in DECK_CLASSES:
            continue
        (ax, ay), (bx, by) = f['geometry']['coordinates'][:2]
        n = max(1, int(np.hypot(bx - ax, by - ay) / 2))
        t = np.linspace(0, 1, n + 1)
        c = np.floor((ax + (bx - ax) * t - x_min) / 8).astype(int)
        r = np.floor((y_max - (ay + (by - ay) * t)) / 8).astype(int)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                ok = (r + dr >= 0) & (r + dr < h) & (c + dc >= 0) & (c + dc < w)
                mark[r[ok] + dr, c[ok] + dc] = True
    return mark


def streets(low, high, land):
    """Each cell's street-level surface (a code like low's). A cell whose surfaces span MULTI_M or less is one level:
    its lowest. In a cell with several levels the lowest may be a canal path, an underpass or a basement, so the
    neighbourhood's typical ground decides: the median lowest surface of the cells within NEAR_CELLS (t). The cell's
    lowest stays when it is within STREET_M of t; else its highest when that is within STREET_M of t (a sunken cell
    whose top is the street); else t itself, kept between the two (a level the cell's extremes don't show)."""
    out = low.copy()
    rr, cc = np.nonzero(land & (high - low > MULTI_M * 10))
    R = NEAR_CELLS
    Zf = np.where(land, low, 0).astype(np.float32)
    Zf[~land] = np.nan
    P = np.pad(Zf, R, constant_values=np.nan)
    t = np.empty(len(rr), np.float32)
    with np.errstate(all='ignore'):
        for k in range(0, len(rr), 100000):
            r, c = rr[k:k + 100000], cc[k:k + 100000]
            t[k:k + 100000] = np.nanmedian(np.stack([P[r + dr, c + dc] for dr in range(2 * R + 1) for dc in range(2 * R + 1)], 1), 1)
    t = np.round(t)
    lo, hi = low[rr, cc].astype(np.float32), high[rr, cc].astype(np.float32)
    s = STREET_M * 10
    out[rr, cc] = np.where(lo >= t - s, lo, np.where(hi <= t + s, hi, np.clip(t, lo, hi))).astype(np.int32)
    return out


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


def areas(code, info, teleportdata):
    r, c = np.nonzero(code > 1)
    cell = info['cell']
    xs, ys = info['xMin'] + (c[::29] + 0.5) * cell, info['yMax'] - (r[::29] + 0.5) * cell
    names = np.array([teleportdata.area_of(x, y) for x, y in zip(xs, ys)])
    out = []
    for a in teleportdata.AREA_ORDER:
        m = names == a
        if m.any():
            out.append({'name': a, 'x': int(np.median(xs[m])), 'y': int(np.median(ys[m]))})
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
    gbin, ginfo, gcode = ground(derived, shaded)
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
            'lift': 1.5, 'waterZ': WATER_Z, 'files': files, 'areas': areas(gcode, ginfo, teleportdata)}
    (out / 'leonida.json').write_text(json.dumps(meta, indent=1) + '\n', encoding='utf-8')
    total = sum(files.values()) + (out / 'leonida.json').stat().st_size
    print(json.dumps(meta, indent=1))
    print('total bytes', total)


if __name__ == '__main__':
    main()
