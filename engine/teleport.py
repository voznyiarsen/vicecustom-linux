# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Teleport: choose where the player loads in (Save Garage feature module, experimental).

WHERE THE GAME KEEPS THE PLAYER'S POSITION (82 different saves, 80 with a player, at 37 different places)
  Twice, as x/y/z floats written '%.6f', with no heading:
    * PlayerPed section e528fe31 (code block): {$0x4e97df33: ped model (joaat 'player_lucia' or 'player_jason',
      unsigned), Position: {$x, $y, $z}, fHealth, ...};
    * ScriptInitialSpawn section ec2a7ce9 (script block): $0x45a134ec / InitialSpawnSaveData / LastSavePosition
      {$x, $y, $z}, next to LastPlayerCharacter (the same model hash, signed) and LastTimeOfDay.
  The two are within 1.82 m of each other in every save (the ped's spot and where the spawn script last placed it).
  Only the character the save was made as has a position: the other one is placed by the story.

WHAT IT CHANGES
  Both positions are set to the same x/y/z, each number replaced in place (jsonedit, '%.6f'), nothing else. A save
  that is already at that spot (both copies, to the written digits) is left as it is.
  The places offered are teleportdata.SPOTS: where the game itself loaded a player in (save spots) and the ground at
  places the game recorded crimes at (1 m above the floor, as a ped stands). A custom x/y/z is limited to
  x -7000..2000 and y -7400..5800 (the map), z -20..1000, and 1 m is added to the z given, so a point read off the
  ground puts the player on it rather than in it.

REFUSED (FeatureError, nothing written): teleport_no_player (PlayerPed is zeroed: no character and position 0,0,0,
  as in 2 of the saves); teleport_character (PlayerPed's model isn't Lucia or Jason, or isn't
  LastPlayerCharacter); bad_request (an unknown spot, or a custom position that isn't three numbers);
  out_of_range (a custom position outside the limits above); layout_changed (the sections aren't shaped as above);
  verify_failed (the read-back differs).

RISK: experimental. A wrong height can drop the player or put them under the map; an interior or a mission-only area
may be closed when the game loads; a save made during a mission may put the player back where the mission needs them;
the car the player parked stays where it was.

HELD BACK FROM 1.49.0 (savedit.TELEPORT is False): the owner is redesigning how it works, so the page doesn't show it
and the API refuses it; this module and tests/test_teleport.py stay for the redesign.

PS5 TEST (owner, 4 Dec 2026, End of the Road, saved as Lucia; the spot asked for was "Save spot: Slam Dunk", x -6237.4,
y 5785.4, z 0.6): Lucia loaded at a roadside spot in Kelly County, and Jason, on switching, at his own position in Vice
City. FOR THE REDESIGN: only the active character's position is saved (the two copies above, both for
LastPlayerCharacter), so a teleport moves that character alone and the other one keeps wherever the story or the game
last put them; there is no per-character position here to write. Where Lucia ended up against the spot asked for
still has to be checked (the spot's own name and area come from teleportdata's rough areas).
"""
import json
import math

import featurelib as fl
import jsonedit as je
import teleportdata

FEATURE = 'teleport'
PED, SPAWN = 0xe528fe31, 0xec2a7ce9
SCRIPT = '$0x24d043f2'
K_MODEL, K_POS = '$0x4e97df33', '$0x0c928991'
K_SPAWN_DATA, K_LAST_POS, K_LAST_CHAR = '$0xdee94c27', '$0x2118c848', '$0x72f469e2'
AXES = ('$x', '$y', '$z')
CHARACTERS = {fl.joaat('player_lucia'): 'lucia', fl.joaat('player_jason'): 'jason'}
BOUNDS = {'x': (-7000.0, 2000.0), 'y': (-7400.0, 5800.0), 'z': (-20.0, 1000.0)}
LIFT = 1.0                     # added to a custom z
HIGH = 30.0                    # a save spot this high up is likely inside a building
SPOTS = {s[0]: s for s in teleportdata.SPOTS}


def _ped_path():
    return [fl.CODE, fl.key(PED)]


def _spawn_path():
    return [SCRIPT, fl.key(SPAWN), '$0x45a134ec', K_SPAWN_DATA]


def _num(tok):
    try:
        return float(tok)
    except ValueError:
        raise fl.FeatureError('layout_changed')


def _pos(t, path):
    """(x, y, z) floats and their raw tokens at path (an object {$x, $y, $z})."""
    try:
        if set(k for k, _ in je.members(t, path)) != set(AXES):
            raise fl.FeatureError('layout_changed')
        toks = tuple(je.get(t, path + [a]) for a in AXES)
    except je.PathError as e:
        raise fl.FeatureError('layout_changed') from e
    return tuple(_num(x) for x in toks), toks


def _state(s):
    """Both positions and the character, after the checks under REFUSED; raises FeatureError."""
    ped, spawn = s.text(PED), s.text(SPAWN)
    try:
        model = int(je.get(ped, _ped_path() + [K_MODEL])) & fl.M32
        last = int(je.get(spawn, _spawn_path() + [K_LAST_CHAR])) & fl.M32
    except (je.PathError, ValueError) as e:
        raise fl.FeatureError('layout_changed') from e
    pos, ptok = _pos(ped, _ped_path() + [K_POS])
    sp, stok = _pos(spawn, _spawn_path() + [K_LAST_POS])
    if not model or not any(pos):
        raise fl.FeatureError('teleport_no_player')
    if model not in CHARACTERS or model != last:
        raise fl.FeatureError('teleport_character')
    return {'character': CHARACTERS[model], 'ped': pos, 'spawn': sp, 'tokens': (ptok, stok)}


def label(spot):
    """A spot's English name: 'Save spot: <mission> 2', 'Bank 3'."""
    _, _, what, n, kind = spot[:5]
    name = ('Save spot: ' + what if what else 'Save spot') if kind == 'save' else what
    return '%s %d' % (name, n) if n else name


def _spot_dict(x):
    sid, area, what, n, kind, px, py, pz = x
    return {'id': sid, 'area': area, 'what': what, 'n': n, 'kind': kind, 'label': label(x), 'x': px, 'y': py, 'z': pz,
            'high': kind == 'save' and pz > HIGH}


def nearest(x, y):
    """(spot, metres on the map) of the offered spot nearest to x, y."""
    best = min(teleportdata.SPOTS, key=lambda p: math.hypot(p[5] - x, p[6] - y))
    return best, math.hypot(best[5] - x, best[6] - y)


def read(b):
    out = {'feature': FEATURE, 'risk': 'experimental', 'spots': [_spot_dict(x) for x in teleportdata.SPOTS],
           'areas': list(teleportdata.AREA_ORDER), 'bounds': BOUNDS, 'lift': LIFT, 'problem': None}
    try:
        st = _state(fl.Save(b))
    except fl.FeatureError as e:
        out['problem'] = str(e)
        return out
    x, y, z = st['spawn']
    spot, dist = nearest(x, y)
    out.update(character=st['character'], position={'x': x, 'y': y, 'z': z},
               ped={'x': st['ped'][0], 'y': st['ped'][1], 'z': st['ped'][2]},
               apart=round(math.dist(st['ped'], st['spawn']), 2), area=teleportdata.area_of(x, y),
               nearest=dict(_spot_dict(spot), distance=round(dist, 1)))
    return out


def _target(choice):
    """((x, y, z), label) for a choice; raises FeatureError."""
    if not isinstance(choice, dict) or len(choice) != 1:
        raise fl.FeatureError('bad_request')
    if 'spot' in choice:
        x = SPOTS.get(choice['spot']) if isinstance(choice['spot'], str) else None
        if not x:
            raise fl.FeatureError('bad_request')
        return (x[5], x[6], x[7]), '%s, %s' % (x[1], label(x))
    c = choice.get('custom')
    if not isinstance(c, dict) or set(c) != {'x', 'y', 'z'}:
        raise fl.FeatureError('bad_request')
    v = []
    for a in ('x', 'y', 'z'):
        n = c[a]
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n):
            raise fl.FeatureError('bad_request')
        lo, hi = BOUNDS[a]
        if not lo <= n <= hi:
            raise fl.FeatureError('out_of_range')
        v.append(float(n))
    v[2] += LIFT
    return tuple(v), 'Custom position'


def apply(b, choice):
    """choice: {'spot': id} (one of teleportdata.SPOTS) or {'custom': {'x', 'y', 'z'}} -> (new bytes, log).
    A second run finds both positions there already and changes nothing."""
    target, label = _target(choice)
    s = fl.Save(b)
    st = _state(s)
    toks = tuple(je.fmt_float(v + 0.0) for v in target)
    if st['tokens'] == (toks, toks):
        return b, []
    for h, path in ((PED, _ped_path() + [K_POS]), (SPAWN, _spawn_path() + [K_LAST_POS])):
        t = s.text(h)
        for a, tok in zip(AXES, toks):
            t = je.put(t, path + [a], tok)
        s.set_text(h, t)
    out = s.build()
    after = _state(fl.Save(out))                   # read back: both copies at the spot, the character as it was
    want = tuple(float(x) for x in toks)
    if after['ped'] != want or after['spawn'] != want or after['character'] != st['character']:
        raise fl.FeatureError('verify_failed')
    p = json.loads(fl.Save(out).text(PED))[fl.CODE][fl.key(PED)][K_POS]
    if (p['$x'], p['$y'], p['$z']) != want:
        raise fl.FeatureError('verify_failed')
    fmt = lambda v: '%.1f, %.1f, %.1f' % v
    return out, [{'what': 'world', 'label': 'Load-in position', 'from': fmt(st['spawn']), 'to': '%s (%s)' % (label, fmt(want))}]
