# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""PS5-only Side Missions, 1st-Place Races & 100% Checklist completion module.

Strictly targets PlayStation 5 saves (decrypted JSAV and PS5 ASAV v1 containers).
Xbox Series, VIctory, and Whiplash format branches (ASAV v2 / XGameSave) are
explicitly refused with FeatureError('ps5_only').

WHAT THIS MODULE WRITES (EMPIRICALLY VERIFIED ON REAL PS5 JSAV SAVES)
  1. ScriptGameCompletion (0x5299e475, ScriptSaveBlock):
     - Upserts every target optional side mission & sub-task by its own unique
       32-bit joaat hash into $0x7ed0c5af, sorted strictly by signed int32 with
       zero duplicates.
     - CompletionType: 2 (Optional Completed), or 3 (Story + Optional Completed)
       for verified dual-type IDs (mtl_mud, com_dlr_cook, com_show_trailer,
       csc_drt_cnvy).
     - Existing story-only records (CompletionType == 1) and STORY_ONLY_EXCLUSIONS
       are NEVER overwritten, removed, or downgraded.
  2. ScriptAmbientObjective (0x86572177, ScriptSaveBlock):
     - Any matching ambient objective in $0xaf556d70 with State != 3 (0/1/2:
       not started, active, in-progress, or missed) is set to State = 3
       (Completed) and Flags |= 0x41 (65).
     - Named ambient objectives missing from $0xaf556d70 are appended at State = 3,
       Flags = 65.
     - Removes all State == 3 IDs from the active list $0x94a3467d so the
       PS5 invariant ids($0x94a3467d) == {id | State == 2} holds strictly.
  3. Discovery (0x940e954d, CodeSaveBlock):
     - Sets FlagState bit 0x80 (done) for every target optional hash, appending
       {"$0xacec22be":{"$data":"0x..."},"$0x56df0684":128} when absent.
  4. Stats (0x0635cbd9):
     - Raises mission highestmedal.<owner> from 0 -> 1 where an owner row exists.
     - Updates sidetaskscompleted/story000 to max(current, optional_records, 102)
       when completing the full optional pool (or max(current, optional_records)
       for partial picks) and recalculates totalprogressmade.optionaltasks.
  5. 1st-Place Races & Time Trials:
     - All 41 individual races (activities2.RACES): raceswon >= 1,
       racesplayed >= raceswon, racescompleted >= 1.
     - All 6 race series groups (activities2.RACE_GROUPS): uniqueraceswon,
       uniqueracesplayed, raceswon, racesplayed, racescompleted, AND
       firstplacereached ALL >= series_size.
     - Story-wide uniqueraceswon >= 41 and totalprogressmade.uniqueraceswon = 100.0.
     - ContentPools (0xba7a26ca): strips dnf (0xd56f86b2) and failed (0xff6220a6)
       and writes all 4 cumulative PLACES unlocks (finished, first 0x6d65fff1,
       second, third) for every known and existing ContentId in present racing pools.
     - ScriptContentPersistent (0xc5c89169): upserts all 7 VC_BEST keys to
       FIRST (0x6d65fff1 = 1835401201) and upgrades any existing non-first race
       placement int (finished/second/third/dnf/failed) to FIRST.
     - All 13 race challenges -> highestmedal = 4 (GOLD), numgoldmedals >= 13.
     - All 42 drone time trials (14 venues x 3 routes) -> found = True,
       completionstate = 1, attempts >= 1, routescompleted = 3.
     - Activity unlock lists -> raises all 32 safe activity unlocks (state | 2).
  6. 100% Checklist (when include_checklist=True):
     - Runs meditation, remaining activities2 lines (videogames, shootingranges,
       pool, minigolf, bret), hoops, robberies, fencing, gang counter, challenges,
       stunts + stunt discovery, compendium (animals + weapons), vehicle compendium,
       collectibles2 (everything), and recomputes overall 100% completion.
  7. Guardrails:
     - ScriptFlow (0xd9851844) and ContentTags (0x8496351d) are NEVER touched
       and are verified byte-for-byte unchanged in post-write audit.
     - Every apply() immediately runs verify() on the rebuilt JSAV bytes.
"""
import datetime
import json
import os
import shutil
from pathlib import Path

import activities
import activities2
import challenges
import checklist
import collectibles2
import compendium
import discovery
import featurelib as fl
import fencing
import gangs
import hoops
import money
import robberies
import savedit
import sidemissionsdata as SMD
import tasks
import vehicles_compendium
import xboxsave

FEATURE = 'sidemissions'

# Untouched story-flow & chapter-lock sections (verified byte-for-byte unchanged)
SEC_SCRIPT_FLOW = 0xd9851844
SEC_CONTENT_TAGS = 0x8496351d

# Edited sections
SEC_COMPLETION = tasks.SEC_COMPLETION        # 0x5299e475 ScriptGameCompletion
SEC_DISCOVERY = tasks.SEC_DISCOVERY          # 0x940e954d Discovery
SEC_AMBIENT = tasks.SEC_AMBIENT              # 0x86572177 ScriptAmbientObjective
SEC_POOLS = activities2.POOLS                # 0xba7a26ca ContentPools
SEC_PERSISTENT = activities2.SCRIPT_PERSISTENT  # 0xc5c89169 ScriptContentPersistent

SCRIPT_WRAP = '$0x24d043f2'
SCRIPT_INNER = '$0x45a134ec'

K_SGC_RECORDS = '$0x7ed0c5af'
K_SGC_ID = '$0xea0ddfb4'
K_SGC_TYPE = '$0x56a4ee91'

K_AO_LIST = '$0xaf556d70'                    # AmbientObjectiveSaveData
K_AO_ACTIVE = '$0x94a3467d'                  # Active/in-progress list (== {State == 2})
K_AO_ID = '$0xe30a73b2'
K_AO_TIME = '$0xa7840733'
K_AO_FLAGS = '$0x4b621302'
K_AO_STATE = '$0x53261866'
AO_STATE_COMPLETED = 3
AO_FLAG_DONE_MASK = 0x41                     # 65 (verified across completed PS5 AOs)

K_DISC_FLAGSTATE = fl.key('FlagState')       # $0xc612dc38
K_DISC_NAME = fl.key('Name')                 # $0xacec22be
K_DISC_FLAGS = fl.key('StateFlags')          # $0x56df0684
DISC_FLAG_DONE = 0x80                        # 128

# Race placement hashes (verified joaat)
RACE_FINISHED = activities2.FINISHED         # 0x5bf7f75e
RACE_FIRST = activities2.FIRST               # 0x6d65fff1 (1835401201)
RACE_SECOND = activities2.SECOND             # 0x7437b693
RACE_THIRD = activities2.THIRD               # 0xafe8c284
RACE_DNF = fl.joaat('dnf')                   # 0xd56f86b2
RACE_FAILED = fl.joaat('failed')             # 0xff6220a6
RACE_BAD_UNLOCKS = frozenset((RACE_DNF, RACE_FAILED))
RACE_NON_FIRST_INTS = frozenset((RACE_FINISHED, RACE_SECOND, RACE_THIRD, RACE_DNF, RACE_FAILED))

# Racing ContentPools IDs
RACING_POOL_IDS = frozenset((
    0x84f50707,  # streetracingvicecity (Hit 'n' Run VC)
    0x9ec1083f,  # offroadracing (Thrillbilly Mud Club)
    0x5817eb3f,  # ambrosiaracing
    0x1db1d389,  # hamletracing
    0xbaa70621,  # uncracked racing pool
))
DRONE_POOL_ID = 0x49400941                   # droneracing (results live in Stats; only strip dnf/failed)

NON_PS5_SOURCES = frozenset(('xbox', 'victory', 'whiplash'))
VALID_MODES = frozenset(('all', 'missions99', 'races', 'selected'))

# Pre-indexed manifest lookups (all hashes normalized to uint32)
ALL_SGC_ITEMS = SMD.OPTIONAL_99 + SMD.SUB_TASKS
OPTIONAL_99_HASHES = tuple(int(x['hash'], 16) for x in SMD.OPTIONAL_99)
SUB_TASK_HASHES = tuple(int(x['hash'], 16) for x in SMD.SUB_TASKS)
ALL_OPTIONAL_SGC_HASHES = OPTIONAL_99_HASHES + SUB_TASK_HASHES
NAMED_AO_HASHES = tuple(int(x['hash'], 16) for x in SMD.NAMED_AMBIENT_OBJECTIVES)

ITEM_BY_HASH = {int(x['hash'], 16): x for x in ALL_SGC_ITEMS}
AO_ITEM_BY_HASH = {int(x['hash'], 16): x for x in SMD.NAMED_AMBIENT_OBJECTIVES}

RACE_CONTENT_BY_POOL = {pool: tuple(contents) for pool, _, _, contents in activities2.RACE_CONTENT}


def _s32(h):
    """Signed 32-bit sort key matching GTA VI's ScriptGameCompletion ordering."""
    h &= fl.M32
    return h - (1 << 32) if h & 0x80000000 else h


def _parse_hash(val):
    if isinstance(val, int) and not isinstance(val, bool):
        return val & fl.M32
    if isinstance(val, str):
        s = val.strip().lower()
        if s.startswith('0x'):
            return int(s, 16) & fl.M32
        if len(s) == 8 and all(c in '0123456789abcdef' for c in s):
            return int(s, 16) & fl.M32
    raise fl.FeatureError('bad_request', 'Invalid 32-bit hash: %r' % (val,))


def is_ps5_save(b, platform_info=None):
    """Return True iff b + platform_info represent a PS5 save (JSAV or ASAV v1)."""
    if isinstance(platform_info, dict):
        src = (platform_info.get('source') or '').lower()
        if src in NON_PS5_SOURCES:
            return False
    if not isinstance(b, (bytes, bytearray)) or len(b) < 8:
        return False
    magic = bytes(b[:4])
    if magic == b'JSAV':
        return True
    if magic == b'ASAV':
        try:
            hdr = xboxsave.parse_header(bytes(b))
            return hdr.version == xboxsave.PS5
        except Exception:
            return False
    return False


def require_ps5(b, platform_info=None):
    """Enforce strictly PS5-only operation; refuse Xbox, VIctory, and Whiplash."""
    if isinstance(platform_info, dict):
        src = (platform_info.get('source') or '').lower()
        if src in NON_PS5_SOURCES:
            raise fl.FeatureError(
                'ps5_only',
                'This feature is strictly PS5-only (JSAV/ASAV v1); %s saves are ignored.' % src,
            )
    if not isinstance(b, (bytes, bytearray)) or len(b) < 8:
        raise fl.FeatureError('ps5_only', 'Input is not a valid decrypted PS5 JSAV save.')
    magic = bytes(b[:4])
    if magic == b'ASAV':
        try:
            hdr = xboxsave.parse_header(bytes(b))
        except Exception as e:
            raise fl.FeatureError('ps5_only', 'Unreadable ASAV container.') from e
        if hdr.version != xboxsave.PS5:
            raise fl.FeatureError(
                'ps5_only',
                'ASAV version %d (Xbox/VIctory/Whiplash) is not supported; strictly PS5 JSAV/ASAV v1 only.'
                % hdr.version,
            )
        raise fl.FeatureError('ps5_only', 'Decrypt the PS5 ASAV container to JSAV before editing.')
    if magic != b'JSAV':
        raise fl.FeatureError('ps5_only', 'Expected decrypted PS5 JSAV save header.')


def _try_section_text(s, sec_hash):
    try:
        return s.text(sec_hash)
    except Exception:
        return None


# ---------------------------------------------------------------- reader helpers
def _read_sgc(s):
    txt = _try_section_text(s, SEC_COMPLETION)
    if txt is None:
        return {}
    rows = json.loads(txt)[SCRIPT_WRAP][fl.key(SEC_COMPLETION)][SCRIPT_INNER][K_SGC_RECORDS]
    return {int(r[K_SGC_ID]['$data'], 16): int(r[K_SGC_TYPE]) for r in rows}


def _read_ao(s):
    txt = _try_section_text(s, SEC_AMBIENT)
    if txt is None:
        return {}, set()
    inner = json.loads(txt)[SCRIPT_WRAP][fl.key(SEC_AMBIENT)][SCRIPT_INNER]
    ao_map = {}
    for r in inner.get(K_AO_LIST, []):
        h = int(r[K_AO_ID]['$data'], 16)
        ao_map[h] = {
            'state': int(r[K_AO_STATE]),
            'flags': int(r[K_AO_FLAGS]),
            'time': int(r[K_AO_TIME]),
        }
    active = {int(r[K_AO_ID]['$data'], 16) for r in inner.get(K_AO_ACTIVE, [])}
    return ao_map, active


def _read_discovery_flags(s):
    txt = _try_section_text(s, SEC_DISCOVERY)
    if txt is None:
        return {}
    doc = json.loads(txt)[fl.CODE][fl.key(SEC_DISCOVERY)]
    return {int(r[K_DISC_NAME]['$data'], 16): int(r[K_DISC_FLAGS]) for r in doc.get(K_DISC_FLAGSTATE, [])}


def _read_race_status(s, st):
    # Per-race wins
    races_won = sum(1 for r in activities2.RACES if (st.value('raceswon', r) or 0) >= 1)
    races_completed_rows = sum(1 for r in activities2.RACES if (st.value('racescompleted', r) or 0) >= 1)
    groups = []
    for g, lab, size, _ in activities2.RACE_GROUPS:
        fp = st.value('firstplacereached', g) or 0
        uw = st.value('uniqueraceswon', g) or 0
        up = st.value('uniqueracesplayed', g) or 0
        rw = st.value('raceswon', g) or 0
        rp = st.value('racesplayed', g) or 0
        rc = st.value('racescompleted', g) or 0
        full_first = all(v >= size for v in (fp, uw, up, rw, rp, rc))
        groups.append({
            'id': g, 'label': lab, 'size': size,
            'firstPlaceReached': fp, 'uniqueWon': uw, 'uniquePlayed': up,
            'won': rw, 'played': rp, 'completed': rc, 'firstPlaceComplete': full_first,
        })

    # ContentPools 1st-place status
    pools_info = []
    ptxt = _try_section_text(s, SEC_POOLS)
    if ptxt is not None:
        have = activities2._pool_states(ptxt)
        for pool_id in sorted(RACING_POOL_IDS):
            if pool_id not in have:
                continue
            pairs, _ = activities2._pool_pairs(ptxt, have[pool_id])
            pair_set = set(pairs)
            known = set(RACE_CONTENT_BY_POOL.get(pool_id, ()))
            present_cids = {c for c, _ in pairs}
            all_cids = known | present_cids
            bad = sum(1 for _, u in pairs if u in RACE_BAD_UNLOCKS)
            won_first = sum(1 for c in all_cids if all((c, u) in pair_set for u in activities2.PLACES))
            pools_info.append({
                'pool': '0x%08x' % pool_id,
                'name': activities2.POOL_NAME.get(pool_id, '0x%08x' % pool_id),
                'contentIds': len(all_cids),
                'firstPlaceCount': won_first,
                'badUnlocks': bad,
                'complete': len(all_cids) == won_first and bad == 0,
            })

    # ScriptContentPersistent VC_BEST ints
    vc_first = 0
    non_first_ints = 0
    sptxt = _try_section_text(s, SEC_PERSISTENT)
    if sptxt is not None:
        try:
            sp_rows = json.loads(sptxt)[SCRIPT_WRAP][fl.key(SEC_PERSISTENT)][SCRIPT_INNER]['$0x0924889d']
            sp_map = {int(r['$0x6098a50e']['$data'], 16): int(r['$0xf4e53011']) & fl.M32 for r in sp_rows}
            vc_first = sum(1 for k in activities2.VC_BEST if sp_map.get(k) == RACE_FIRST)
            non_first_ints = sum(1 for v in sp_map.values() if v in RACE_NON_FIRST_INTS)
        except Exception:
            pass

    # Race challenges gold & Drone time trials
    rc_gold = sum(1 for c, _ in activities2.RACE_CHALLENGES if (st.value('highestmedal', c) or 0) >= activities2.GOLD)
    drone_done = sum(
        1 for v in activities2.DRONE_VENUES for r in activities2.DRONE_ROUTES
        if (st.value('completionstate', r, v) or 0) >= activities2.DRONE_DONE
    )
    return {
        'racesWon': races_won,
        'racesCompletedRows': races_completed_rows,
        'racesTotal': len(activities2.RACES),
        'storyUniqueWon': st.value('uniqueraceswon') or 0,
        'groups': groups,
        'groupsFirstPlaceComplete': sum(1 for g in groups if g['firstPlaceComplete']),
        'groupsTotal': len(groups),
        'pools': pools_info,
        'vcBestFirst': vc_first,
        'vcBestTotal': len(activities2.VC_BEST),
        'nonFirstPersistentInts': non_first_ints,
        'raceChallengesGold': rc_gold,
        'raceChallengesTotal': len(activities2.RACE_CHALLENGES),
        'droneRoutesDone': drone_done,
        'droneRoutesTotal': len(activities2.DRONE_VENUES) * len(activities2.DRONE_ROUTES),
    }


def _enrich_item(item, sgc_map, ao_map, ao_active, disc_map, st):
    h = int(item['hash'], 16)
    sgc_type = sgc_map.get(h)
    ao = ao_map.get(h)
    disc = disc_map.get(h)
    medal = st.value('highestmedal', 0, h)
    sgc_ok = sgc_type in (2, 3)
    ao_ok = ao is None or (ao['state'] == AO_STATE_COMPLETED and h not in ao_active)
    disc_ok = disc is not None and bool(disc & DISC_FLAG_DONE)
    medal_ok = medal is None or medal >= 1
    done = bool(sgc_ok and ao_ok and disc_ok and medal_ok)
    if done:
        status = 'completed'
    elif ao is not None and ao['state'] == 2:
        status = 'in_progress'
    elif ao is not None and ao['state'] == 1:
        status = 'active'
    elif sgc_ok:
        status = 'partial'
    else:
        status = 'not_started'
    return {
        'hash': item['hash'],
        'title': item['title'],
        'internalKey': item['internal_key'],
        'category': item['category'],
        'giver': item['giver'],
        'chapter': item['chapter'],
        'protagonist': item['protagonist'],
        'timeSensitive': bool(item['time_sensitive']),
        'missableNote': item.get('missable_note'),
        'requirementType': item['requirement_type'],
        'trophy': item.get('trophy'),
        'stageOrder': item['stage_order'],
        'done': done,
        'status': status,
        'sgcType': sgc_type,
        'aoState': ao['state'] if ao else None,
        'aoFlags': ao['flags'] if ao else None,
        'discoveryDone': disc_ok,
        'medal': medal,
    }


def read(b, platform_info=None):
    """Read live PS5 status of all 99 optional side missions, 186 sub-tasks,
    10 named ambient objectives, 1st-place races/time trials, and 100% checklist."""
    require_ps5(b, platform_info)
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    sgc_map = _read_sgc(s)
    ao_map, ao_active = _read_ao(s)
    disc_map = _read_discovery_flags(s)

    missions_99 = [_enrich_item(x, sgc_map, ao_map, ao_active, disc_map, st) for x in SMD.OPTIONAL_99]
    sub_tasks = [_enrich_item(x, sgc_map, ao_map, ao_active, disc_map, st) for x in SMD.SUB_TASKS]

    named_aos = []
    for item in SMD.NAMED_AMBIENT_OBJECTIVES:
        h = int(item['hash'], 16)
        ao = ao_map.get(h)
        done = ao is not None and ao['state'] == AO_STATE_COMPLETED and h not in ao_active
        named_aos.append({
            'hash': item['hash'],
            'title': item['title'],
            'internalKey': item['internal_key'],
            'giver': item['giver'],
            'chapter': item['chapter'],
            'protagonist': item['protagonist'],
            'done': done,
            'aoState': ao['state'] if ao else None,
            'aoFlags': ao['flags'] if ao else None,
        })

    race_status = _read_race_status(s, st)
    cl = checklist.read(b, items=False)
    cl_done = sum(1 for ln in cl['lines'] if ln.get('done'))

    opt99_done = sum(1 for m in missions_99 if m['done'])
    sub_done = sum(1 for m in sub_tasks if m['done'])
    ao_done = sum(1 for a in named_aos if a['done'])

    chapter_order = ('Chapter 1', 'Chapter 2', 'Chapter 3', 'Chapter 4', 'Chapter 5', 'Chapters 1-5', 'Chapters 3-5', 'Post-Story')
    chapters_present = {m['chapter'] for m in missions_99}
    chapters_sorted = [c for c in chapter_order if c in chapters_present] + sorted(chapters_present - set(chapter_order))

    all_races_first = (
        race_status['racesWon'] == race_status['racesTotal']
        and race_status['groupsFirstPlaceComplete'] == race_status['groupsTotal']
        and all(p['complete'] for p in race_status['pools'])
        and race_status['vcBestFirst'] == race_status['vcBestTotal']
        and race_status['nonFirstPersistentInts'] == 0
        and race_status['raceChallengesGold'] == race_status['raceChallengesTotal']
        and race_status['droneRoutesDone'] == race_status['droneRoutesTotal']
    )

    return {
        'feature': FEATURE,
        'ps5Only': True,
        'summary': {
            'optional99Done': opt99_done,
            'optional99Total': len(missions_99),
            'subTasksDone': sub_done,
            'subTasksTotal': len(sub_tasks),
            'totalOptionalDone': opt99_done + sub_done,
            'totalOptionalTotal': len(missions_99) + len(sub_tasks),
            'timeSensitiveDone': sum(1 for m in missions_99 if m['timeSensitive'] and m['done']),
            'timeSensitiveTotal': sum(1 for m in missions_99 if m['timeSensitive']),
            'ambientObjectivesDone': ao_done,
            'ambientObjectivesTotal': len(named_aos),
            'sidetasksCounter': st.value('sidetaskscompleted') or 0,
            'sgcOptionalRecords': sum(1 for v in sgc_map.values() if v in (2, 3)),
            'sgcStoryRecords': sum(1 for v in sgc_map.values() if v in (1, 3)),
            'racesWon': race_status['racesWon'],
            'racesTotal': race_status['racesTotal'],
            'racesAllFirstPlace': all_races_first,
            'raceChallengesGold': race_status['raceChallengesGold'],
            'raceChallengesTotal': race_status['raceChallengesTotal'],
            'droneRoutesDone': race_status['droneRoutesDone'],
            'droneRoutesTotal': race_status['droneRoutesTotal'],
            'checklistDoneLines': cl_done,
            'checklistTotalLines': len(cl['lines']),
            'overall': cl['overall'].get('stored'),
        },
        'filters': {
            'givers': sorted({m['giver'] for m in missions_99}),
            'chapters': chapters_sorted,
            'protagonists': sorted({m['protagonist'] for m in missions_99}),
            'categories': sorted({m['category'] for m in missions_99}),
            'requirementTypes': sorted({m['requirementType'] for m in missions_99}),
            'trophies': sorted({m['trophy'] for m in missions_99 if m.get('trophy')}),
        },
        'missions': missions_99,
        'subTasks': sub_tasks,
        'ambientObjectives': named_aos,
        'races': race_status,
        'manifestCounts': dict(SMD.MANIFEST_COUNTS),
    }


# ---------------------------------------------------------------- low-level section editors
def _edit_sgc(txt, target_hashes):
    """Upsert every target hash individually into ScriptGameCompletion sorted by signed int32.
    Preserves all existing CompletionType == 1 story records and raw bytes of untouched entries."""
    arr_s, arr_e = fl.walk(txt, SCRIPT_WRAP, fl.key(SEC_COMPLETION), SCRIPT_INNER, K_SGC_RECORDS)
    existing = {}
    for es, ee in fl.elements(txt, arr_s):
        raw = txt[es:ee]
        obj = json.loads(raw)
        h = int(obj[K_SGC_ID]['$data'], 16)
        ctype = int(obj[K_SGC_TYPE])
        existing[h] = (ctype, raw)

    added = 0
    upgraded = 0
    for h in target_hashes:
        if h in SMD.STORY_ONLY_EXCLUSIONS:
            raise fl.FeatureError('story_hash_protected', 'Refused to write story-only hash 0x%08x' % h)
        want_type = 3 if h in SMD.DUAL_COMPLETION_IDS else 2
        if h in existing:
            cur_type, _ = existing[h]
            if cur_type == 1 and h not in SMD.DUAL_COMPLETION_IDS:
                # Never overwrite a story-only record!
                continue
            final_type = 3 if (cur_type == 3 or (cur_type == 1 and h in SMD.DUAL_COMPLETION_IDS)) else want_type
            if final_type != cur_type:
                raw_new = (b'{"%s":{"$data":"0x%08x"},"%s":%d}' % (K_SGC_ID.encode(), h, K_SGC_TYPE.encode(), final_type))
                existing[h] = (final_type, raw_new)
                upgraded += 1
        else:
            raw_new = (b'{"%s":{"$data":"0x%08x"},"%s":%d}' % (K_SGC_ID.encode(), h, K_SGC_TYPE.encode(), want_type))
            existing[h] = (want_type, raw_new)
            added += 1

    opt_count = sum(1 for ctype, _ in existing.values() if ctype in (2, 3))
    if not added and not upgraded:
        return txt, 0, 0, opt_count

    ordered = [existing[h][1] for h in sorted(existing, key=_s32)]
    new_arr = b'[' + b','.join(ordered) + b']'
    return fl.splice(txt, arr_s, arr_e, new_arr), added, upgraded, opt_count


def _edit_ambient_objectives(txt, target_sgc_hashes, target_ao_hashes):
    """Set matching AO records to State=3, Flags|=0x41; append missing named AOs;
    remove any State==3 IDs from active list $0x94a3467d."""
    ao_set = set(target_sgc_hashes) | set(target_ao_hashes)
    append_if_missing = set(target_ao_hashes)

    # First pass: edit $0xaf556d70 (AmbientObjectiveSaveData)
    list_s, list_e = fl.walk(txt, SCRIPT_WRAP, fl.key(SEC_AMBIENT), SCRIPT_INNER, K_AO_LIST)
    entries = []
    seen = set()
    max_time = 1
    completed_ids = set()
    upgraded = 0
    appended = 0

    for es, ee in fl.elements(txt, list_s):
        raw = txt[es:ee]
        obj = json.loads(raw)
        h = int(obj[K_AO_ID]['$data'], 16)
        state = int(obj[K_AO_STATE])
        flags = int(obj[K_AO_FLAGS])
        tval = int(obj[K_AO_TIME])
        if tval > max_time:
            max_time = tval
        seen.add(h)
        if h in ao_set:
            new_flags = flags | AO_FLAG_DONE_MASK
            if state != AO_STATE_COMPLETED or new_flags != flags:
                raw = (
                    b'{"%s":{"$data":"0x%08x"},"%s":%d,"%s":%d,"%s":%d}'
                    % (K_AO_ID.encode(), h, K_AO_TIME.encode(), tval, K_AO_FLAGS.encode(), new_flags,
                       K_AO_STATE.encode(), AO_STATE_COMPLETED)
                )
                upgraded += 1
            completed_ids.add(h)
        elif state == AO_STATE_COMPLETED:
            completed_ids.add(h)
        entries.append(raw)

    for h in sorted(append_if_missing - seen):
        raw = (
            b'{"%s":{"$data":"0x%08x"},"%s":%d,"%s":%d,"%s":%d}'
            % (K_AO_ID.encode(), h, K_AO_TIME.encode(), max_time, K_AO_FLAGS.encode(), AO_FLAG_DONE_MASK,
               K_AO_STATE.encode(), AO_STATE_COMPLETED)
        )
        entries.append(raw)
        completed_ids.add(h)
        appended += 1

    if upgraded or appended:
        txt = fl.splice(txt, list_s, list_e, b'[' + b','.join(entries) + b']')

    # Second pass: prune any completed_ids from $0x94a3467d so active list == {State == 2}
    act_s, act_e = fl.walk(txt, SCRIPT_WRAP, fl.key(SEC_AMBIENT), SCRIPT_INNER, K_AO_ACTIVE)
    kept_active = []
    removed_active = 0
    for es, ee in fl.elements(txt, act_s):
        raw = txt[es:ee]
        obj = json.loads(raw)
        h = int(obj[K_AO_ID]['$data'], 16)
        if h in completed_ids:
            removed_active += 1
        else:
            kept_active.append(raw)

    if removed_active:
        txt = fl.splice(txt, act_s, act_e, b'[' + b','.join(kept_active) + b']')

    return txt, upgraded, appended, removed_active


def _edit_discovery_flags(txt, target_hashes):
    """Ensure Discovery FlagState bit 0x80 (done) is set for every target hash."""
    fs_s, fs_e = fl.walk(txt, fl.CODE, fl.key(SEC_DISCOVERY), K_DISC_FLAGSTATE)
    target_set = set(target_hashes)
    entries = []
    seen = set()
    updated = 0
    appended = 0

    for es, ee in fl.elements(txt, fs_s):
        raw = txt[es:ee]
        obj = json.loads(raw)
        h = int(obj[K_DISC_NAME]['$data'], 16)
        flags = int(obj[K_DISC_FLAGS])
        seen.add(h)
        if h in target_set and not (flags & DISC_FLAG_DONE):
            new_flags = flags | DISC_FLAG_DONE
            raw = (b'{"%s":{"$data":"0x%08x"},"%s":%d}' % (K_DISC_NAME.encode(), h, K_DISC_FLAGS.encode(), new_flags))
            updated += 1
        entries.append(raw)

    for h in target_hashes:
        if h not in seen:
            seen.add(h)
            raw = (b'{"%s":{"$data":"0x%08x"},"%s":%d}' % (K_DISC_NAME.encode(), h, K_DISC_FLAGS.encode(), DISC_FLAG_DONE))
            entries.append(raw)
            appended += 1

    if not updated and not appended:
        return txt, 0, 0
    return fl.splice(txt, fs_s, fs_e, b'[' + b','.join(entries) + b']'), updated, appended


def _edit_race_content_pools(txt):
    """For every racing pool present in ContentPools:
    - Strip dnf (0xd56f86b2) and failed (0xff6220a6) unlocks.
    - Ensure every known + existing ContentId has all 4 PLACES unlocks including first (0x6d65fff1).
    - For droneracing pool, strip dnf/failed if any exist without inventing pairs."""
    have = activities2._pool_states(txt)
    added_total = 0
    stripped_total = 0

    # Rebuild each touched pool's contentUnlocks array in reverse offset order
    # so earlier offsets stay valid; refresh _pool_states after each splice.
    for pool_id in sorted(RACING_POOL_IDS | {DRONE_POOL_ID}):
        have = activities2._pool_states(txt)
        if pool_id not in have:
            continue
        try:
            pairs, arr_s = activities2._pool_pairs(txt, have[pool_id])
        except fl.FeatureError:
            continue
        arr_e = fl.value_end(txt, arr_s)
        clean_pairs = [(c, u) for c, u in pairs if u not in RACE_BAD_UNLOCKS]
        stripped = len(pairs) - len(clean_pairs)
        held = set(clean_pairs)

        new_pairs = []
        if pool_id in RACING_POOL_IDS:
            known = list(RACE_CONTENT_BY_POOL.get(pool_id, ()))
            existing_cids = list(dict.fromkeys(c for c, _ in clean_pairs))
            all_cids = list(dict.fromkeys(known + existing_cids))
            for cid in all_cids:
                for u in activities2.PLACES:
                    if (cid, u) not in held:
                        new_pairs.append((cid, u))
                        held.add((cid, u))

        if stripped or new_pairs:
            final_pairs = clean_pairs + new_pairs
            new_arr = b'[' + b','.join(activities2._pair_json(c, u) for c, u in final_pairs) + b']'
            txt = fl.splice(txt, arr_s, arr_e, new_arr)
            stripped_total += stripped
            added_total += len(new_pairs)

    return txt, added_total, stripped_total


def _edit_script_persistent_races(txt):
    """Upsert all 7 VC_BEST keys to FIRST (0x6d65fff1 = 1835401201) and upgrade
    any existing non-first race placement int (finished/second/third/dnf/failed) to FIRST."""
    arr_s, arr_e = fl.walk(txt, SCRIPT_WRAP, fl.key(SEC_PERSISTENT), SCRIPT_INNER, '$0x0924889d')
    entries = []
    seen = set()
    upgraded = 0
    added = 0

    for es, ee in fl.elements(txt, arr_s):
        raw = txt[es:ee]
        obj = json.loads(raw)
        k = int(obj['$0x6098a50e']['$data'], 16)
        v = int(obj['$0xf4e53011']) & fl.M32
        seen.add(k)
        if (k in activities2.VC_BEST and v != RACE_FIRST) or v in RACE_NON_FIRST_INTS:
            raw = b'{"$0x6098a50e":{"$data":"0x%08x"},"$0xf4e53011":%d}' % (k, RACE_FIRST)
            upgraded += 1
        entries.append(raw)

    for k in activities2.VC_BEST:
        if k not in seen:
            entries.append(b'{"$0x6098a50e":{"$data":"0x%08x"},"$0xf4e53011":%d}' % (k, RACE_FIRST))
            added += 1

    if not upgraded and not added:
        return txt, 0, 0
    return fl.splice(txt, arr_s, arr_e, b'[' + b','.join(entries) + b']'), added, upgraded


def _apply_races_first_place(b):
    """Enforce strict Completed + Victory + 1st Place (Rank = 1 / first = 0x6d65fff1)
    across all 41 races, all 6 race series groups, ContentPools, ScriptContentPersistent,
    all 13 race challenges (GOLD = 4), all 42 drone time trials, and safe activity unlocks."""
    s = fl.Save(b)
    st = fl.Stats(s.text(fl.STATS))
    ed = activities2.Edit(st)
    log = []
    changed_non_stats = False

    # 1. Per-race stats (41 races)
    race_edits = 0
    for r in activities2.RACES:
        won = ed.get('raceswon', r)
        if won < 1:
            ed.put('raceswon', r, fl.STORY, 1, 'Race %s: 1st place win' % fl.hexid(r))
            won = 1
            race_edits += 1
        played = ed.get('racesplayed', r)
        if played < won:
            ed.put('racesplayed', r, fl.STORY, won, 'Race %s: races played' % fl.hexid(r))
            race_edits += 1
        if st.row('racescompleted', r) is not None and ed.get('racescompleted', r) < 1:
            ed.put('racescompleted', r, fl.STORY, 1, 'Race %s: completed' % fl.hexid(r))
            race_edits += 1

    # 2. All 6 series groups: explicitly raise EVERY counter including firstplacereached >= size
    group_edits = 0
    for g, lab, size, _ in activities2.RACE_GROUPS:
        for base, what in (
            ('uniqueraceswon', 'unique races won'),
            ('uniqueracesplayed', 'unique races entered'),
            ('raceswon', 'races won'),
            ('racesplayed', 'races entered'),
            ('racescompleted', 'races completed'),
            ('firstplacereached', '1st place finishes'),
        ):
            if st.row(base, g) is not None and ed.get(base, g) < size:
                ed.put(base, g, fl.STORY, size, '%s: %s' % (lab, what))
                group_edits += 1

    # Story-wide race recount
    won_total = sum(1 for r in activities2.RACES if ed.get('raceswon', r) >= 1)
    if ed.get('uniqueraceswon') < won_total:
        ed.put('uniqueraceswon', 0, fl.STORY, won_total, 'Unique races won')
    activities2._percent(ed, 'races', ed.get('uniqueraceswon'))

    # 3. All 13 race challenges -> GOLD (4)
    rc_new = 0
    for c, lab in activities2.RACE_CHALLENGES:
        if ed.get('highestmedal', c) < activities2.GOLD:
            ed.put('highestmedal', c, fl.STORY, activities2.GOLD,
                   'Race challenge %s: gold medal' % (lab or fl.hexid(c)))
            rc_new += 1
    if ed.get('numgoldmedals', 'racechallenges') < len(activities2.RACE_CHALLENGES):
        ed.put('numgoldmedals', 'racechallenges', fl.STORY, len(activities2.RACE_CHALLENGES),
               'Race challenge gold medals')
    activities2._percent(ed, 'racechallenges', ed.get('numgoldmedals', 'racechallenges'))

    # 4. All 42 drone time trials (14 venues x 3 routes)
    drone_new = 0
    for v in activities2.DRONE_VENUES:
        if not ed.get('found', 0, v):
            ed.put('found', 0, v, True, 'Top Fun Drones %s: unlocked' % v)
        for r in activities2.DRONE_ROUTES:
            if ed.get('completionstate', r, v) < activities2.DRONE_DONE:
                ed.put('completionstate', r, v, activities2.DRONE_DONE,
                       'Drone time trial %s %s: completed' % (v, r))
                drone_new += 1
            if ed.get('attempts', r, v) < 1:
                ed.put('attempts', r, v, 1, 'Drone time trial %s %s: attempts' % (v, r))
        if ed.get('routescompleted', 0, v) < len(activities2.DRONE_ROUTES):
            ed.put('routescompleted', 0, v, len(activities2.DRONE_ROUTES),
                   'Top Fun Drones %s: routes completed' % v)
    if ed.get('droneracesfound') < len(activities2.DRONE_VENUES):
        ed.put('droneracesfound', 0, fl.STORY, len(activities2.DRONE_VENUES), 'Top Fun Drones unlocked')
    total_drones = len(activities2.DRONE_VENUES) * len(activities2.DRONE_ROUTES)
    if ed.get('droneracesroutescompleted') < total_drones:
        ed.put('droneracesroutescompleted', 0, fl.STORY, total_drones, 'Drone time trials completed')
    activities2._percent(ed, 'drones', ed.get('droneracesroutescompleted'))

    # 5. ContentPools (0xba7a26ca): strip dnf/failed + ensure first (0x6d65fff1) on all race ContentIds
    ptxt = _try_section_text(s, SEC_POOLS)
    if ptxt is not None:
        ptxt2, p_added, p_stripped = _edit_race_content_pools(ptxt)
        if ptxt2 != ptxt:
            s.set_text(SEC_POOLS, ptxt2)
            changed_non_stats = True
            log.append({
                'what': 'race_pools',
                'label': '1st-place race ContentPools unlocks',
                'from': '',
                'to': '+%d unlocks%s' % (p_added, (', -%d dnf/failed' % p_stripped) if p_stripped else ''),
                'added': p_added,
                'stripped': p_stripped,
            })

    # 6. ScriptContentPersistent (0xc5c89169): VC_BEST & any race placement int -> FIRST (0x6d65fff1)
    sptxt = _try_section_text(s, SEC_PERSISTENT)
    if sptxt is not None:
        try:
            sptxt2, sp_added, sp_upgraded = _edit_script_persistent_races(sptxt)
            if sptxt2 != sptxt:
                s.set_text(SEC_PERSISTENT, sptxt2)
                changed_non_stats = True
                log.append({
                    'what': 'race_persistent',
                    'label': '1st-place race persistent records',
                    'from': '',
                    'to': '+%d added, %d upgraded to 1st' % (sp_added, sp_upgraded),
                })
        except fl.FeatureError:
            pass

    if race_edits or group_edits:
        log.append({
            'what': 'races_first_place',
            'label': '1st-place races & series counters',
            'from': '',
            'to': '%d / %d races (all 6 series 1st place)' % (won_total, len(activities2.RACES)),
        })
    if rc_new:
        log.append({
            'what': 'race_challenges',
            'label': 'Race challenges gold medals',
            'from': '',
            'to': '%d / %d gold' % (len(activities2.RACE_CHALLENGES), len(activities2.RACE_CHALLENGES)),
        })
    if drone_new:
        log.append({
            'what': 'drones',
            'label': 'Drone time trials completed',
            'from': '',
            'to': '%d / %d routes' % (total_drones, total_drones),
        })

    out = b
    if ed.moved or changed_non_stats:
        out, log = activities2.finish(s, st, ed.moved, log, keep=changed_non_stats)

    # 7. Safe activity unlock lists (all 32 safe entries)
    unlock_ids = [fl.h(n) for n, _ in activities2.UNLOCKS]
    try:
        out, ulog = activities2._raise_unlocks(out, unlock_ids)
        log += ulog
    except fl.FeatureError as e:
        if str(e) != 'unlock_layout':
            raise

    return out, log


def _apply_full_checklist(b):
    """Complete every PS5 100% checklist subsystem cleanly (skipping already-full steps)."""
    out = b
    log = []

    def run_step(label, fn, arg):
        nonlocal out
        try:
            nb, step_log = fn(out, arg)
            if step_log:
                out = nb
                log.append({'what': 'checklist_step', 'label': label, 'from': '', 'to': 'completed (%d updates)' % len(step_log)})
        except fl.FeatureError as e:
            if str(e) not in ('no_change', 'already_done', 'nothing_to_do'):
                raise

    run_step('Meditation spots (18/18)', activities.apply, {'spots': 'all'})
    run_step(
        'Activities (video games, shooting ranges gold, pool, mini golf, Bret)',
        activities2.apply,
        {'lines': ['videogames', 'shootingranges', 'pool', 'minigolf', 'bret'],
         'level': 'full', 'unverified_ok': True, 'extras': ['unlocks']},
    )
    run_step('Basketball hoops (100/100)', hoops.apply, {'hoops': 'all'})
    run_step('Robberies & vaults (banks, payday loans, smash n grabs, stick ups)', robberies.apply, {'lines': 'all'})
    run_step('Fencing thresholds (narcotics, jewelry, marked bills, vehicles)', fencing.apply, {'lines': 'all'})
    run_step('Gang operations checklist counter (39/39)', gangs.apply, {'counter_only': True})
    run_step('Challenges (80/80)', challenges.apply, {'categories': 'all'})

    # All 397 stunts + stunt Discovery categories
    stunt_stat_edits = savedit.stunt_edits(savedit.section(out, money.SEC_STAT), ['jumps', 'base', 'bridges'])
    if stunt_stat_edits:
        out, slog = savedit._apply_section(out, money.SEC_STAT, savedit._apply_stats, stunt_stat_edits)
        log.append({'what': 'checklist_step', 'label': 'Stunts (397/397)', 'from': '', 'to': '%d stat rows updated' % len(slog)})
    run_step(
        'Stunts map discovery',
        discovery.apply,
        {'categories': [savedit.STUNT_DISCOVERY[k] for k in ('jumps', 'base', 'bridges', 'knife')], 'allow_stunt': True},
    )

    run_step('Compendium (animals & standard-issue weapons)', compendium.apply, {'groups': ['animals', 'weapons']})
    run_step('Vehicle compendium (all base models)', vehicles_compendium.apply, {'count': 'all'})
    run_step(
        'Collectibles (cards, magazines, styles, flamingos, underwater, WAiNK, Kenton, extras)',
        collectibles2.apply,
        {'categories': ['everything'], 'card_items': 'skip', 'watch_items': 'skip'},
    )

    # Ensure every non-story 100% checklist line percentage is at 100.0 and recompute overall
    nb, clog = checklist.apply(out, {'overall': 'recompute'})
    if clog:
        out = nb
        log.append({'what': 'checklist_overall', 'label': '100% checklist overall recomputed', 'from': '', 'to': '100.0%'})
    return out, log


# ---------------------------------------------------------------- post-write audit & verification
def verify(orig_bytes, out_bytes, target_sgc_hashes=None, target_ao_hashes=None, check_races=True, check_checklist=False):
    """Re-parse the patched PS5 JSAV save from bytes and run exhaustive pass/fail assertions.
    Returns an audit dictionary with explicit passed/total counts ('X / X Completed')."""
    require_ps5(orig_bytes)
    require_ps5(out_bytes)
    s0 = fl.Save(orig_bytes)
    s1 = fl.Save(out_bytes)
    st1 = fl.Stats(s1.text(fl.STATS))

    failures = []
    passed = 0
    total = 0

    def check(cond, msg):
        nonlocal passed, total
        total += 1
        if cond:
            passed += 1
        else:
            failures.append(msg)

    # 1. ScriptFlow & ContentTags byte-for-byte preservation
    for sec_hash, sec_name in ((SEC_SCRIPT_FLOW, 'ScriptFlow'), (SEC_CONTENT_TAGS, 'ContentTags')):
        t0 = _try_section_text(s0, sec_hash)
        t1 = _try_section_text(s1, sec_hash)
        check(t0 == t1, '%s (0x%08x) was modified!' % (sec_name, sec_hash))

    # 2. ScriptGameCompletion ordering, uniqueness, and story-record preservation
    sgc0 = _read_sgc(s0)
    sgc1_txt = s1.text(SEC_COMPLETION)
    sgc1_rows = json.loads(sgc1_txt)[SCRIPT_WRAP][fl.key(SEC_COMPLETION)][SCRIPT_INNER][K_SGC_RECORDS]
    sgc1_ids = [int(r[K_SGC_ID]['$data'], 16) for r in sgc1_rows]
    sgc1_map = {int(r[K_SGC_ID]['$data'], 16): int(r[K_SGC_TYPE]) for r in sgc1_rows}

    check(len(sgc1_ids) == len(set(sgc1_ids)), 'ScriptGameCompletion contains duplicate hashes')
    check(sgc1_ids == sorted(sgc1_ids, key=_s32), 'ScriptGameCompletion is not strictly signed-int32 sorted')

    story0 = {h for h, t in sgc0.items() if t == 1}
    story_lost = [
        '0x%08x' % h for h in story0
        if sgc1_map.get(h) not in ((1, 3) if h in SMD.DUAL_COMPLETION_IDS else (1,))
    ]
    check(not story_lost, 'Story CompletionType==1 records modified/lost: %s' % story_lost[:10])

    # 3. Every individual target side mission / sub-task hash verified Completed + Victory
    ao1_map, ao1_active = _read_ao(s1)
    disc1_map = _read_discovery_flags(s1)

    # Active list invariant: ids($0x94a3467d) must have ZERO intersection with State==3 AOs
    state3_in_active = [h for h in ao1_active if ao1_map.get(h, {}).get('state') == AO_STATE_COMPLETED]
    check(not state3_in_active, 'Completed AO IDs still in $0x94a3467d active list: %d' % len(state3_in_active))

    sgc_targets = tuple(target_sgc_hashes or ())
    ao_targets = tuple(target_ao_hashes or ())

    sgc_passed = 0
    for h in sgc_targets:
        want_types = (3,) if h in SMD.DUAL_COMPLETION_IDS else (2, 3)
        ok_sgc = sgc1_map.get(h) in want_types
        ok_disc = bool((disc1_map.get(h) or 0) & DISC_FLAG_DONE)
        ao = ao1_map.get(h)
        ok_ao = ao is None or (ao['state'] == AO_STATE_COMPLETED and bool(ao['flags'] & AO_FLAG_DONE_MASK) and h not in ao1_active)
        medal = st1.value('highestmedal', 0, h)
        ok_medal = medal is None or medal >= 1
        ok = ok_sgc and ok_disc and ok_ao and ok_medal
        if ok:
            sgc_passed += 1
        check(
            ok,
            'Hash 0x%08x incomplete (sgc=%r, disc=%r, ao=%r, medal=%r)' % (h, sgc1_map.get(h), disc1_map.get(h), ao, medal),
        )

    ao_passed = 0
    for h in ao_targets:
        ao = ao1_map.get(h)
        ok = ao is not None and ao['state'] == AO_STATE_COMPLETED and bool(ao['flags'] & AO_FLAG_DONE_MASK) and h not in ao1_active
        if ok:
            ao_passed += 1
        check(ok, 'Named AmbientObjective 0x%08x incomplete (ao=%r, in_active=%r)' % (h, ao, h in ao1_active))

    if sgc_targets:
        opt_count = sum(1 for v in sgc1_map.values() if v in (2, 3))
        st_cnt = st1.value('sidetaskscompleted') or 0
        check(st_cnt >= opt_count, 'sidetaskscompleted (%d) < SGC optional count (%d)' % (st_cnt, opt_count))
        if len(sgc_targets) >= len(OPTIONAL_99_HASHES):
            check(st_cnt >= tasks.THRESHOLD, 'sidetaskscompleted (%d) < threshold (%d)' % (st_cnt, tasks.THRESHOLD))
            pct = st1.value('totalprogressmade', 'optionaltasks') or 0.0
            check(pct >= 100.0 - 1e-4, 'totalprogressmade.optionaltasks (%.4f) < 100.0' % pct)

    # 4. 1st-place race & time-trial checks
    races_passed = 0
    races_checked = 0
    if check_races:
        for r in activities2.RACES:
            races_checked += 1
            won = st1.value('raceswon', r) or 0
            played = st1.value('racesplayed', r) or 0
            comp_r = st1.value('racescompleted', r)
            ok = won >= 1 and played >= won and (comp_r is None or comp_r >= 1)
            if ok:
                races_passed += 1
            check(ok, 'Race 0x%08x not 1st-place won (won=%r, played=%r, completed=%r)' % (r, won, played, comp_r))

        for g, lab, size, _ in activities2.RACE_GROUPS:
            fp = st1.value('firstplacereached', g) or 0
            uw = st1.value('uniqueraceswon', g) or 0
            up = st1.value('uniqueracesplayed', g) or 0
            rw = st1.value('raceswon', g) or 0
            rp = st1.value('racesplayed', g) or 0
            rc = st1.value('racescompleted', g) or 0
            ok = all(v >= size for v in (fp, uw, up, rw, rp, rc))
            check(ok, 'Race series %s (%s) < %d (fp=%d, uw=%d, up=%d, rw=%d, rp=%d, rc=%d)'
                  % (g, lab, size, fp, uw, up, rw, rp, rc))

        ptxt1 = _try_section_text(s1, SEC_POOLS)
        if ptxt1 is not None:
            have1 = activities2._pool_states(ptxt1)
            for pool_id in sorted(RACING_POOL_IDS):
                if pool_id not in have1:
                    continue
                pairs1, _ = activities2._pool_pairs(ptxt1, have1[pool_id])
                pair_set1 = set(pairs1)
                bad1 = [u for _, u in pairs1 if u in RACE_BAD_UNLOCKS]
                check(not bad1, 'ContentPool 0x%08x still has dnf/failed unlocks' % pool_id)
                cids = set(RACE_CONTENT_BY_POOL.get(pool_id, ())) | {c for c, _ in pairs1}
                for cid in sorted(cids):
                    ok = all((cid, u) in pair_set1 for u in activities2.PLACES)
                    check(ok, 'ContentPool 0x%08x cid %d missing 1st-place PLACES unlocks' % (pool_id, cid))

        sptxt1 = _try_section_text(s1, SEC_PERSISTENT)
        if sptxt1 is not None:
            sp_rows1 = json.loads(sptxt1)[SCRIPT_WRAP][fl.key(SEC_PERSISTENT)][SCRIPT_INNER]['$0x0924889d']
            sp_map1 = {int(r['$0x6098a50e']['$data'], 16): int(r['$0xf4e53011']) & fl.M32 for r in sp_rows1}
            for k in activities2.VC_BEST:
                check(sp_map1.get(k) == RACE_FIRST, 'ScriptContentPersistent VC_BEST 0x%08x != first (got %r)' % (k, sp_map1.get(k)))
            bad_sp = [hex(k) for k, v in sp_map1.items() if v in RACE_NON_FIRST_INTS]
            check(not bad_sp, 'ScriptContentPersistent still has non-first race ints: %s' % bad_sp)

        for c, lab in activities2.RACE_CHALLENGES:
            m = st1.value('highestmedal', c) or 0
            check(m >= activities2.GOLD, 'Race challenge %s highestmedal=%d < 4 (GOLD)' % (lab or fl.hexid(c), m))

        for v in activities2.DRONE_VENUES:
            check(bool(st1.value('found', 0, v)), 'Drone venue %s not found' % v)
            for r in activities2.DRONE_ROUTES:
                cs = st1.value('completionstate', r, v) or 0
                check(cs >= activities2.DRONE_DONE, 'Drone trial %s/%s completionstate=%d' % (v, r, cs))

    # 5. Checklist verification (all non-story lines at 100%)
    if check_checklist:
        cl1 = checklist.read(out_bytes, items=False)
        for ln in cl1['lines']:
            if ln['key'] == 'story':
                continue
            pct = ln.get('percent') or 0.0
            check(pct >= 100.0 - 1e-4, 'Checklist line %s percent=%.4f < 100.0' % (ln['key'], pct))

    return {
        'ok': len(failures) == 0,
        'passed': passed,
        'total': total,
        'summary': '%d / %d Completed' % (passed, total),
        'sgcPassed': sgc_passed,
        'sgcTotal': len(sgc_targets),
        'aoPassed': ao_passed,
        'aoTotal': len(ao_targets),
        'racesPassed': races_passed,
        'racesTotal': races_checked,
        'failures': failures,
    }


# ---------------------------------------------------------------- apply
def apply(b, choice=None, platform_info=None):
    """Apply PS5-only side-mission, 1st-place race, and 100% checklist completions.

    choice:
      {
        'mode': 'all' | 'missions99' | 'races' | 'selected',
        'hashes': ['0x...', ...],          # used when mode == 'selected'
        'include_subtasks': bool,          # default True for 'all' / 'missions99'
        'include_races': bool,             # default True for 'all' / 'races'
        'include_checklist': bool,         # default True for 'all'
      }
    """
    require_ps5(b, platform_info)
    choice = choice or {}
    if not isinstance(choice, dict):
        raise fl.FeatureError('bad_request')

    mode = choice.get('mode', 'all')
    if mode not in VALID_MODES:
        raise fl.FeatureError('bad_request', 'Unknown mode: %r' % (mode,))

    include_subtasks = choice.get('include_subtasks', mode in ('all', 'missions99'))
    include_races = choice.get('include_races', mode in ('all', 'races'))
    include_checklist = choice.get('include_checklist', mode == 'all')
    if not all(isinstance(x, bool) for x in (include_subtasks, include_races, include_checklist)):
        raise fl.FeatureError('bad_request')

    # Build unique individual target hash list (zero template reuse)
    target_sgc = []
    target_ao = []
    if mode in ('all', 'missions99'):
        target_sgc.extend(OPTIONAL_99_HASHES)
        if include_subtasks:
            target_sgc.extend(SUB_TASK_HASHES)
        target_ao.extend(NAMED_AO_HASHES)
    elif mode == 'selected':
        raw_hashes = choice.get('hashes')
        if not isinstance(raw_hashes, (list, tuple)):
            raise fl.FeatureError('bad_request', 'hashes list required for selected mode')
        for item in raw_hashes:
            h = _parse_hash(item)
            if h in SMD.STORY_ONLY_EXCLUSIONS:
                raise fl.FeatureError('story_hash_protected', 'Cannot edit story-only hash 0x%08x' % h)
            if h in AO_ITEM_BY_HASH and h not in ITEM_BY_HASH:
                target_ao.append(h)
            else:
                target_sgc.append(h)
        if not target_sgc and not target_ao and not include_races and not include_checklist:
            raise fl.FeatureError('bad_request', 'No side missions, races, or checklist actions selected')

    target_sgc = list(dict.fromkeys(target_sgc))
    target_ao = list(dict.fromkeys(target_ao))

    out = b
    log = []

    # Step 1: Side missions & sub-tasks (ScriptGameCompletion + ScriptAmbientObjective + Discovery + Stats)
    if target_sgc or target_ao:
        s = fl.Save(out)
        changed = False

        opt_count = None
        if target_sgc:
            sgc_txt = s.text(SEC_COMPLETION)
            sgc_new, sgc_added, sgc_upgraded, opt_count = _edit_sgc(sgc_txt, target_sgc)
            if sgc_new != sgc_txt:
                s.set_text(SEC_COMPLETION, sgc_new)
                changed = True
                log.append({
                    'what': 'side_missions_sgc',
                    'label': 'PS5 optional side missions completed (ScriptGameCompletion)',
                    'from': opt_count - sgc_added,
                    'to': opt_count,
                    'added': sgc_added,
                    'upgraded': sgc_upgraded,
                })

            disc_txt = s.text(SEC_DISCOVERY)
            disc_new, disc_upd, disc_app = _edit_discovery_flags(disc_txt, target_sgc)
            if disc_new != disc_txt:
                s.set_text(SEC_DISCOVERY, disc_new)
                changed = True
                log.append({
                    'what': 'side_missions_discovery',
                    'label': 'Side mission map discovery flags (0x80)',
                    'from': '',
                    'to': '+%d added, %d updated' % (disc_app, disc_upd),
                })

        ao_txt = _try_section_text(s, SEC_AMBIENT)
        if ao_txt is not None:
            ao_new, ao_upd, ao_app, ao_pruned = _edit_ambient_objectives(ao_txt, target_sgc, target_ao)
            if ao_new != ao_txt:
                s.set_text(SEC_AMBIENT, ao_new)
                changed = True
                log.append({
                    'what': 'side_missions_ao',
                    'label': 'Ambient objectives completed (State = 3, Flags |= 0x41)',
                    'from': '',
                    'to': '%d upgraded, %d added, %d cleared from active list' % (ao_upd, ao_app, ao_pruned),
                })

        st = fl.Stats(s.text(fl.STATS))
        medals_raised = 0
        for h in target_sgc:
            cur_m = st.value('highestmedal', 0, h)
            if cur_m is not None and cur_m < 1:
                st.set('highestmedal', 0, 1, 'Side mission 0x%08x passed' % h, h)
                medals_raised += 1

        if opt_count is not None:
            cur_cnt = st.value('sidetaskscompleted') or 0
            min_cnt = max(opt_count, tasks.THRESHOLD) if len(target_sgc) >= len(OPTIONAL_99_HASHES) else opt_count
            new_cnt = max(cur_cnt, min_cnt)
            if new_cnt != cur_cnt:
                st.set('sidetaskscompleted', 0, new_cnt, 'Optional tasks completed')
            want_pct = tasks.percent_for(new_cnt)
            cur_pct = st.value('totalprogressmade', 'optionaltasks')
            if cur_pct is None or abs(cur_pct - want_pct) > 1e-5:
                st.set('totalprogressmade', 'optionaltasks', want_pct, 'Optional tasks, part of 100% completion')
            checklist.refresh_overall(st)

        st_txt, slog = st.apply()
        if slog:
            s.set_text(fl.STATS, st_txt)
            changed = True
            if medals_raised:
                log.append({
                    'what': 'side_missions_medals',
                    'label': 'Side mission highestmedal raised to passed (1)',
                    'from': '',
                    'to': '%d missions' % medals_raised,
                })
            log += slog

        if changed:
            out = s.build()

    # Step 2: 1st-Place Races, Series, Pools, Persistent Ints, Race Challenges & Drone Time Trials
    if include_races:
        out, rlog = _apply_races_first_place(out)
        log += rlog

    # Step 3: Full 100% Checklist
    if include_checklist:
        out, cllog = _apply_full_checklist(out)
        log += cllog

    # Step 4: Mandatory post-write read-back audit on rebuilt JSAV bytes
    audit = verify(
        b, out,
        target_sgc_hashes=target_sgc,
        target_ao_hashes=target_ao,
        check_races=include_races,
        check_checklist=include_checklist,
    )
    if not audit['ok']:
        raise fl.FeatureError('verify_failed', '; '.join(audit['failures'][:5]))

    if log:
        log.append({
            'what': 'audit',
            'label': 'PS5 Post-Write Verification Audit',
            'from': '',
            'to': audit['summary'],
            'passed': audit['passed'],
            'total': audit['total'],
            'sgcPassed': audit['sgcPassed'],
            'sgcTotal': audit['sgcTotal'],
            'aoPassed': audit['aoPassed'],
            'aoTotal': audit['aoTotal'],
            'racesPassed': audit['racesPassed'],
            'racesTotal': audit['racesTotal'],
        })

    return out, log


# ---------------------------------------------------------------- standalone file patcher with .bak + disk read-back audit
def patch_jsav_file(path, choice=None, repad=True):
    """Back up a decrypted PS5 JSAV save to a timestamped .bak file beside it,
    apply completions, write atomically, immediately re-read from disk, and
    run full post-write verification assertions."""
    src = Path(path)
    orig = src.read_bytes()
    require_ps5(orig)

    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    bak = src.with_name('%s.%s.bak' % (src.name, stamp))
    idx = 1
    while bak.exists():
        bak = src.with_name('%s.%s.%d.bak' % (src.name, stamp, idx))
        idx += 1
    shutil.copy2(str(src), str(bak))

    choice = dict(choice or {'mode': 'all'})
    out, log = apply(orig, choice)
    if repad:
        out = money.repad(out)

    tmp = src.with_name('%s.tmp' % src.name)
    tmp.write_bytes(out)
    os.replace(str(tmp), str(src))

    # Immediately re-read from disk and run independent verification
    disk_bytes = src.read_bytes()
    mode = choice.get('mode', 'all')
    include_subtasks = choice.get('include_subtasks', mode in ('all', 'missions99'))
    include_races = choice.get('include_races', mode in ('all', 'races'))
    include_checklist = choice.get('include_checklist', mode == 'all')
    if mode in ('all', 'missions99'):
        target_sgc = list(OPTIONAL_99_HASHES) + (list(SUB_TASK_HASHES) if include_subtasks else [])
        target_ao = list(NAMED_AO_HASHES)
    elif mode == 'selected':
        hs = [_parse_hash(x) for x in choice.get('hashes', ())]
        target_sgc = [h for h in hs if not (h in AO_ITEM_BY_HASH and h not in ITEM_BY_HASH)]
        target_ao = [h for h in hs if h in AO_ITEM_BY_HASH and h not in ITEM_BY_HASH]
    else:
        target_sgc, target_ao = [], []

    audit = verify(
        orig, disk_bytes,
        target_sgc_hashes=target_sgc,
        target_ao_hashes=target_ao,
        check_races=include_races,
        check_checklist=include_checklist,
    )
    if not audit['ok']:
        raise fl.FeatureError('verify_failed', '; '.join(audit['failures'][:5]))

    return {
        'backup_path': str(bak),
        'output_path': str(src),
        'bytes_before': len(orig),
        'bytes_after': len(disk_bytes),
        'log': log,
        'audit': audit,
    }
