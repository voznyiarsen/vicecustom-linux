# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Lucia's and Jason's strength, cardio and focus levels (Save Garage feature module, shown on the World tab).

The names are the game's own: its text has "Strength Leveled Up", "Cardio Leveled Up" and "Focus Leveled Up".

WHY TWO PLACES
  The game keeps each of these levels twice. A level changed only in the stats comes back as it was once the save
  loads, because the game takes the copy in ScriptCharacterPhysique (reported by ShujiJaeger in
  HelloMoon-1/save-garage#4). So both copies are set together.

WHAT IT CHANGES (each value is replaced in place after its old token is checked; everything else stays as written)
  * ScriptCharacterPhysique, script section 46f14889, at ScriptSaveBlock $0x24d043f2 / $0x46f14889 / $0x45a134ec: one
    record per character, $0x149f1b42 Lucia and $0x6e3c5198 Jason. Each holds three level/points pairs as plain ints:
    strength $0x2c4379f2 / $0x6d5fdcac, cardio $0x381bd0ae / $0xbbacaf36 and focus $0xd3de8c6b / $0x168792d9. The
    chosen level is written, and when it changes its points go to 0, the start of the level, as after a level-up in
    the game. Leaving them would keep progress made toward a different level (focus points reach 156 within level
    1), which could move the level again as soon as the game counts them. The floats, timestamps and lists beside
    them stay as the game wrote them.
  * The same record's $0x98a91935, strength progress in quarter levels: the strength level is floor(value / 4) in every
    game-written record (0, 4, 8, 16, and 1 at level 0). When strength is set and the value is outside the new level,
    it becomes 4 x the level, the start of it (an older Save Garage edit left 0 at level 4).
  * Stats section 0635cbd9: currentlevel.muscle, currentlevel.cardio and currentlevel.focus for charlucia and charjason.
    For cardio and focus numlevelups is set too, so that currentlevel = numlevelups - numleveldowns, as it is in every
    save of the owner's two playthroughs. The game doesn't keep that as a rule (in the 100% save cardio went up 5 and 4
    times and down 4 times to reach 3), so this only keeps the counters plausible. Strength is set straight by the
    story in places, so its counters are left alone.

EVIDENCE (dev_scratch/check_levels_module.py: the 22 distinct game saves of the research set, 44 character records)
  * Cardio and focus agree between the two copies in all 44 records, strength in 40. The other four are Jason's
    strength (physique 1 or 2 where the stats say 3 or 0); which copy the game shows there isn't known, so both are
    set alike here.
  * The level/points pairs: the points fall back when a level goes up (Lucia's cardio 1 with 55 points, then 2 with
    0) and are always 0 for strength.
  * Levels count from 0. The reporter of HelloMoon-1/save-garage#4 checked the menus: five strength levels, four of
    cardio and focus, so the highest values are 4, 3 and 3 (Lucia's story-set strength 4 shows as full). Game saves
    hold strength 0 to 4, cardio and focus 0 to 2.
  * $0x149f1b42 is Lucia and $0x6e3c5198 Jason: the levels line up with charlucia's and charjason's stats that way
    round in every save. Strength and cardio go down: numleveldowns for cardio is 4 for each character in the 100% save
    (and 0 in all of the owner's saves); focus has never gone down in a save.
  * $0x98a91935: floor(value / 4) = the strength level in 93 of the 96 records of the 48 saves checked; the three
    others are edits (the mega save's two at 12 for level 4, and Save Garage's own level edit before it wrote this).

JASON'S STRENGTH STOPS AT 3 (level 4 on the page)
  A player who set Jason's strength to 4 (level 5) with Save Garage reported it stuck there in the game: low muscle on
  the body, small bugs at the gym, and no way back down to level 4 (Discord, Jonaaa20). No game-written save shows
  Jason reaching 4 through the gym, so the rest of what the game writes with it isn't known: the record's other
  fields ($0x9e5680ec, $0x62d12a89, the float $0xd8540c1f) follow no pattern with the level across the research saves,
  and the only Jason records at 4 are edits (the mega save and a Discord save at progress 12, Save Garage's own at 16).
  Lucia's 4 is written by the story itself (progress 16, and the game later took her down to 2 with progress 8), so
  hers stays. So Jason's strength is offered up to 3, the last level a game save shows with a consistent set, and the
  game's own gym work takes him to the top (the Personal Best trophy then comes from the game too).

LUCIA'S MUSCLE LOOK (research only, 1.50.0; nothing here writes it)
  Report: strength maxed with Save Garage, Jason looks muscular, Lucia doesn't. No Lucia-only muscle or weight value was
  found: her ScriptCharacterPhysique record has the same fields as Jason's and this module writes the same ones for
  both; $0xd8540c1f (-50 to 53, often equal for both) doesn't follow strength and is most likely the Fitness app's
  calorie balance; PlayerAppearance (base record 3db5f65a) holds only kits; the stats keep only the level counters.
  PlayerCharacter (22a87829) attributeSet $0x749dbb9e slot 29, one copy per character, follows strength, and this
  module never writes it. By floor($0x98a91935 / 4): 0 -> 40, 1 -> 60, 2 -> 80, 3 -> 90 and 4 -> 100 for Lucia, 3 -> 100
  for Jason (each reaches 100 at the top of its own scale), and it goes down with it (Lucia's story-set 4 at 100, then
  80 when the game took her down to 2). That holds in 129 of the 134 records of the 67 distinct research saves, the
  level rule in 122; the misses are edits. The user's edited save that matches the report holds Lucia at 4 with
  $0x98a91935 12 and slot 29 at 90, Jason at 4 with 12 and 100: Jason at the top of his scale, Lucia at her level 3's.
  Follow-up (1.50.0, docs/physique-notes.md has the tables and the PS5 test plan):
  * In the one unedited playthrough where Lucia's strength went 0 -> 4 -> 2, the only values that rise and fall with it
    are the level, $0x98a91935, currentlevel.muscle, slot 29 and her health capacity (slots 0/30, set by the story
    too). Nothing in PlayerAppearance does. No body-shape preset id or muscle control hash is in any save, in any form.
  * someasshole's TwistIt notes (read as data): on a PS5 the stats page shows $0x98a91935 as Body Shape and Muscle (0
    Lean/Low, 8 Ripped/High, 12 Shredded/Max), and slots 28 and 29 written by hand (160 in 29, out of range) changed
    nothing and were written back by the game on its next save. So slot 29 is most likely derived, and writing it
    alone would be undone; this module already moves $0x98a91935 with the strength level.
  * Game data: none of the presets on Lucia's 272 outfits gives her any back, shoulder, chest or arm muscle; Jason's
    base on 226 outfits is muscular (biceps 1.0, back 0.9). The preset table has graded Jason-shaped presets no outfit
    uses, and nothing like them for Lucia. No data file maps strength to a preset or a control.
  So nothing is written for the look: which value the body follows, if any, waits for the PS5 test in the notes. If
  Lucia looks the same at every value while Jason changes, her look is the game's art and no save edit changes it.

REPAIR (repair(), and the World tab's fix): a save that holds Jason's strength above 3 in either copy, or progress
  past level 3, gets the consistent level 3 state, the one a game save holds at that level: level 3 in both copies,
  points 0 when the level moves, progress 12 (4 x 3). That is the same write as choosing level 3, so running it
  again changes nothing. Everything else in the record and the strength counters stay as written.

REFUSED (FeatureError, nothing written): levels_layout (a record, level or stat isn't where or what this module
  expects), out_of_range (also Jason's strength above 3), bad_request, verify_failed.

RISK: experimental. Not tested on a PS5 yet.
"""
import json
import re

import featurelib as fl

FEATURE = 'levels'
SEC = 0x46f14889                                     # ScriptCharacterPhysique
PATH = ('$0x24d043f2', fl.key(SEC), '$0x45a134ec')   # ScriptSaveBlock / the section / the per-character records
RECORD = {'lucia': '$0x149f1b42', 'jason': '$0x6e3c5198'}
OWNER = {'lucia': 'charlucia', 'jason': 'charjason'}
NAME = {'lucia': 'Lucia', 'jason': 'Jason'}
ATTRS = ('muscle', 'cardio', 'focus')
LEVEL = {'muscle': '$0x2c4379f2', 'cardio': '$0x381bd0ae', 'focus': '$0xd3de8c6b'}
POINTS = {'muscle': '$0x6d5fdcac', 'cardio': '$0xbbacaf36', 'focus': '$0x168792d9'}
PROGRESS = '$0x98a91935'                             # strength progress in quarter levels (level = floor(value / 4))
LEVEL_MAX = {'muscle': 4, 'cardio': 3, 'focus': 3}   # counted from 0: five strength levels, four of cardio and focus
# what Save Garage writes, per character: Jason's strength stops at 3 (JASON'S STRENGTH STOPS AT 3 above)
CHAR_MAX = {'lucia': dict(LEVEL_MAX), 'jason': dict(LEVEL_MAX, muscle=3)}
LABEL = {'muscle': 'Strength', 'cardio': 'Cardio', 'focus': 'Focus'}
KEEP_COUNTS = ('cardio', 'focus')                    # currentlevel = numlevelups - numleveldowns
_INT = re.compile(rb'-?(?:0|[1-9][0-9]*)')


def _token(t, who, k):
    try:
        s, e = fl.walk(t, *PATH, RECORD[who], k)
    except (fl.FeatureError, IndexError):
        raise fl.FeatureError('levels_layout')
    if not _INT.fullmatch(t[s:e]):
        raise fl.FeatureError('levels_layout')
    return (s, e), int(t[s:e])


def _physique(t):
    """{character: {attribute: {'level': (span, value), 'points': (span, value)}}}, strength also with 'progress', or
    levels_layout."""
    out = {who: {a: {'level': _token(t, who, LEVEL[a]), 'points': _token(t, who, POINTS[a])} for a in ATTRS}
           for who in RECORD}
    for who in RECORD:
        out[who]['muscle']['progress'] = _token(t, who, PROGRESS)
    return out


def _load(b):
    """(Save, physique tokens, Stats) or levels_layout."""
    s = fl.Save(b)
    try:
        t = s.text(SEC)
    except fl.money.SaveError:                       # no ScriptCharacterPhysique section
        raise fl.FeatureError('levels_layout')
    ph = _physique(t)
    st = fl.Stats(s.text(fl.STATS))
    if any(st.row('currentlevel', a, o) is None for a in ATTRS for o in OWNER.values()):
        raise fl.FeatureError('levels_layout')
    return s, ph, st


def read(b):
    try:
        _, ph, st = _load(b)
        problem = None
    except fl.FeatureError as e:
        ph, st, problem = None, None, str(e)
    chars = []
    for who in RECORD:
        lv = {}
        if not problem:
            for a in ATTRS:
                lv[a] = {'value': ph[who][a]['level'][1], 'stat': st.value('currentlevel', a, OWNER[who]),
                         'max': CHAR_MAX[who][a]}
            prog = ph[who]['muscle']['progress'][1]
            lv['muscle'].update(progress=prog, progressConsistent=prog // 4 == lv['muscle']['value'])
            for a in ATTRS:                               # past what Save Garage writes: the repair takes it back
                top, x = CHAR_MAX[who][a], lv[a]
                x['stuck'] = x['value'] > top or (x['stat'] or 0) > top or (a == 'muscle' and prog // 4 > top)
        chars.append({'key': who, 'name': NAME[who], 'levels': lv})
    return {'feature': FEATURE, 'characters': chars, 'max': LEVEL_MAX, 'charMax': CHAR_MAX, 'problem': problem,
            'repair': _repair_choice(chars), 'risk': 'experimental'}


def _repair_choice(chars):
    """The choice that takes every level past what Save Garage writes back to its top, or None."""
    out = {}
    for ch in chars:
        for a, x in ch['levels'].items():
            if x.get('stuck'):
                out.setdefault(ch['key'], {})[a] = CHAR_MAX[ch['key']][a]
    return out or None


def _checked(choice):
    """choice: {'lucia': {'muscle': 0-4, 'cardio': 0-3, 'focus': 0-3}, 'jason': {'muscle': 0-3, ...}}; any part may be
    left out."""
    if not isinstance(choice, dict) or not choice or set(choice) - set(RECORD):
        raise fl.FeatureError('bad_request')
    out = {}
    for who, c in choice.items():
        if not isinstance(c, dict) or set(c) - set(ATTRS):
            raise fl.FeatureError('bad_request')
        for a, v in c.items():
            if isinstance(v, bool) or not isinstance(v, int):
                raise fl.FeatureError('bad_request')
            if not 0 <= v <= CHAR_MAX[who][a]:
                raise fl.FeatureError('out_of_range')
            out.setdefault(who, {})[a] = v
    return out


def apply(b, choice):
    """choice as _checked takes it -> (new bytes, log). Both copies of each chosen level are set; a level that already
    holds the chosen value in both is left alone, so applying the same choice again changes nothing."""
    want = _checked(choice)
    s, ph, st = _load(b)
    t = s.text(SEC)
    edits, log = [], []
    for who, c in want.items():
        o = OWNER[who]
        for a, v in c.items():
            (span, now), (pspan, points) = ph[who][a]['level'], ph[who][a]['points']
            label = '%s level (%s)' % (LABEL[a], NAME[who])
            stat_now = st.value('currentlevel', a, o)
            if now != v:
                edits.append((span, v))
                if points:
                    edits.append((pspan, 0))
            moved = False
            if a == 'muscle':                             # progress outside the level: the level's start, 4 x level
                prog_span, prog = ph[who][a]['progress']
                if prog // 4 != v:
                    edits.append((prog_span, 4 * v))
                    moved = True
            st.set('currentlevel', a, v, label, owner=o)
            if a in KEEP_COUNTS:
                ups, downs = st.value('numlevelups', a, o), st.value('numleveldowns', a, o)
                if ups is not None and downs is not None and ups - downs != v:
                    st.set('numlevelups', a, v + downs, label, owner=o)
            if now != v or stat_now != v or moved:
                log.append({'what': 'world', 'label': label, 'from': now + 1, 'to': v + 1})
    if not log:
        return b, []
    for (vs, ve), v in sorted(edits, reverse=True):      # from the end, so the earlier spans stay valid
        t = fl.splice(t, vs, ve, b'%d' % v)
    json.loads(t)
    s.set_text(SEC, t)
    txt, _ = st.apply()
    s.set_text(fl.STATS, txt)
    out = s.build()
    after = read(out)                                     # read back: both copies hold the chosen levels
    if after['problem']:
        raise fl.FeatureError('verify_failed')
    for ch in after['characters']:
        for a, v in want.get(ch['key'], {}).items():
            if ch['levels'][a]['value'] != v or ch['levels'][a]['stat'] != v:
                raise fl.FeatureError('verify_failed')
            if a == 'muscle' and not ch['levels'][a]['progressConsistent']:
                raise fl.FeatureError('verify_failed')
    return out, log


def repair(b):
    """-> (new bytes, log): a level past what Save Garage writes (Jason's strength above 3, in either copy or in the
    progress) goes back to the top it writes, as choosing that level does. A save with nothing to repair comes back
    as it was, with an empty log, so a second run changes nothing."""
    choice = read(b)
    if choice['problem']:
        raise fl.FeatureError(choice['problem'])
    return apply(b, choice['repair']) if choice['repair'] else (b, [])
