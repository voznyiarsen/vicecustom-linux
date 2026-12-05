"""Tests for PS5-only Side Missions, 1st-Place Races & 100% Checklist (engine/sidemissions.py)."""
import json
import os
import pathlib
import struct
import sys
import tempfile
import unittest

TESTS = pathlib.Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(ROOT / 'engine'))

import activities2
import app
import checklist
import featurelib as fl
import savedit
import sidemissions
import sidemissionsdata as SMD
import synth
import xboxsave

REAL_PS5_SAVE_ENV = os.environ.get('SAVEGARAGE_TEST_PS5_SAVE', '')
REAL_SARC0000 = pathlib.Path(REAL_PS5_SAVE_ENV) if REAL_PS5_SAVE_ENV else None


def _make_fake_asav(version):
    # Minimal 64-byte ASAV header with magic + version uint32 at offset 4
    buf = bytearray(64)
    buf[0:4] = b'ASAV'
    struct.pack_into('<I', buf, 4, version)
    return bytes(buf)


def _synth_ps5_save():
    """Build a synthetic PS5 JSAV save with ScriptGameCompletion (including story Type 1),
    ScriptAmbientObjective (including active State=2 & State=0 entries), Discovery,
    ContentPools (including dnf/failed & non-first pairs), ScriptContentPersistent
    (including non-first race ints), ScriptFlow, ContentTags, Challenges, and Stats."""
    # Stats rows: (kind, base, qual, owner, value)
    rows = [
        ('float', 'totalprogressmade', 0, 'story000', 50.0),
        ('int32', 'sidetaskscompleted', 0, 'story000', 2),
        ('u32', 'uniqueraceswon', 0, 'story000', 1),
        ('int32', 'numgoldmedals', 'racechallenges', 'story000', 0),
        ('u8', 'droneracesfound', 0, 'story000', 0),
        ('int32', 'droneracesroutescompleted', 0, 'story000', 0),
        # Sample side-mission highestmedal row starting at 0
        ('u8', 'highestmedal', 0, fl.h('css_mmgmp'), 0),
    ]
    for ln in checklist.LINES:
        rows.append(('float', 'totalprogressmade', ln['qual'], 'story000', 100.0 if ln['key'] == 'story' else 0.0))
    for r in activities2.RACES:
        rows.append(('u32', 'raceswon', r, 'story000', 0))
        rows.append(('u32', 'racesplayed', r, 'story000', 0))
        rows.append(('u32', 'racescompleted', r, 'story000', 0))
    for g, _, _, _ in activities2.RACE_GROUPS:
        for base in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'racesplayed', 'racescompleted', 'firstplacereached'):
            rows.append(('u32', base, g, 'story000', 0))
    for c, _ in activities2.RACE_CHALLENGES:
        rows.append(('u8', 'highestmedal', c, 'story000', 0))
    for v in activities2.DRONE_VENUES:
        rows.append(('bool', 'found', 0, v, False))
        rows.append(('u8', 'routescompleted', 0, v, 0))
        for rt in activities2.DRONE_ROUTES:
            rows.append(('u8', 'completionstate', rt, v, 0))
            rows.append(('u32', 'attempts', rt, v, 0))

    stats_txt = synth.stats_section(rows)

    story_hash = next(iter(sorted(SMD.STORY_ONLY_EXCLUSIONS)))
    dual_hash = next(iter(sorted(SMD.DUAL_COMPLETION_IDS)))
    opt_hash_1 = int(SMD.OPTIONAL_99[0]['hash'], 16)
    opt_hash_2 = int(SMD.OPTIONAL_99[1]['hash'], 16)

    sgc_recs = sorted(
        [(story_hash, 1), (dual_hash, 1), (opt_hash_1, 2)],
        key=lambda x: sidemissions._s32(x[0]),
    )
    sgc_txt = json.dumps({
        '$0x24d043f2': {
            '$0x5299e475': {
                '$0x45a134ec': {
                    '$0x7ed0c5af': [
                        {'$0xea0ddfb4': {'$data': '0x%08x' % h}, '$0x56a4ee91': t}
                        for h, t in sgc_recs
                    ]
                }
            }
        }
    }, separators=(',', ':')).encode('utf-8')

    ao_named_0 = int(SMD.NAMED_AMBIENT_OBJECTIVES[0]['hash'], 16)
    ao_txt = json.dumps({
        '$0x24d043f2': {
            '$0x86572177': {
                '$0x45a134ec': {
                    '$0xf0bdb803': 0,
                    '$0xaf556d70': [
                        {'$0xe30a73b2': {'$data': '0x%08x' % opt_hash_2}, '$0xa7840733': 1234, '$0x4b621302': 0, '$0x53261866': 2},
                        {'$0xe30a73b2': {'$data': '0x%08x' % ao_named_0}, '$0xa7840733': 2000, '$0x4b621302': 16384, '$0x53261866': 0},
                    ],
                    '$0x94a3467d': [
                        {'$0xe30a73b2': {'$data': '0x%08x' % opt_hash_2}, '$0xbf79dde4': 0},
                    ],
                }
            }
        }
    }, separators=(',', ':')).encode('utf-8')

    disc_txt = json.dumps({
        fl.CODE: {
            '$0x940e954d': {
                fl.key('FlagState'): [
                    {fl.key('Name'): {'$data': '0x%08x' % opt_hash_2}, fl.key('StateFlags'): 0x40},
                ]
            }
        }
    }, separators=(',', ':')).encode('utf-8')

    pools_txt = json.dumps({
        fl.CODE: {
            fl.key(activities2.POOLS): {
                fl.key(activities2.K_POOL_STATES): [
                    {
                        '$key': '0x84f50707',
                        '$0x9147ec30': [],
                        fl.key(activities2.K_CONTENT_UNLOCKS): [],
                    },
                    {
                        '$key': '0x9ec1083f',
                        '$0x9147ec30': [],
                        fl.key(activities2.K_CONTENT_UNLOCKS): [
                            {fl.key(activities2.K_CONTENT_ID): 2039622518256011525, fl.key(activities2.K_UNLOCK): {'$data': '0x%08x' % activities2.SECOND}},
                            {fl.key(activities2.K_CONTENT_ID): 2039622518256011525, fl.key(activities2.K_UNLOCK): {'$data': '0x%08x' % sidemissions.RACE_DNF}},
                            {fl.key(activities2.K_CONTENT_ID): 2039622518256011525, fl.key(activities2.K_UNLOCK): {'$data': '0x%08x' % sidemissions.RACE_FAILED}},
                        ],
                    },
                ]
            }
        }
    }, separators=(',', ':')).encode('utf-8')

    sp_txt = json.dumps({
        '$0x24d043f2': {
            fl.key(activities2.SCRIPT_PERSISTENT): {
                '$0x45a134ec': {
                    '$0x0924889d': [
                        {'$0x6098a50e': {'$data': '0x19875667'}, '$0xf4e53011': activities2.SECOND},
                        {'$0x6098a50e': {'$data': '0x%08x' % activities2.VC_BEST[0]}, '$0xf4e53011': activities2.THIRD},
                    ]
                }
            }
        }
    }, separators=(',', ':')).encode('utf-8')

    chal_txt = synth.empty_challenges()

    flow_txt = b'{"$0x24d043f2":{"$0xd9851844":{"$0x45a134ec":{"$0x00000001":"untouched_story_flow"}}}}'
    tags_txt = b'{"$0x7a47cb05":{"$0x8496351d":{"$0x00000001":"untouched_chapter_locks"}}}'

    return synth.container([
        (fl.STATS, stats_txt),
        (sidemissions.SEC_COMPLETION, sgc_txt),
        (sidemissions.SEC_AMBIENT, ao_txt),
        (sidemissions.SEC_DISCOVERY, disc_txt),
        (sidemissions.SEC_POOLS, pools_txt),
        (sidemissions.SEC_PERSISTENT, sp_txt),
        (0x3000010d, chal_txt),
        (sidemissions.SEC_SCRIPT_FLOW, flow_txt),
        (sidemissions.SEC_CONTENT_TAGS, tags_txt),
    ]), story_hash, dual_hash, opt_hash_1, opt_hash_2


class ManifestIntegrityTests(unittest.TestCase):
    def test_exact_99_optional_and_285_total_unique_hashes(self):
        self.assertEqual(len(SMD.OPTIONAL_99), 99)
        self.assertEqual(len(SMD.SUB_TASKS), 186)
        self.assertEqual(len(SMD.NAMED_AMBIENT_OBJECTIVES), 10)
        all_hashes = [int(x['hash'], 16) for x in SMD.OPTIONAL_99 + SMD.SUB_TASKS]
        self.assertEqual(len(all_hashes), 285)
        self.assertEqual(len(set(all_hashes)), 285, 'Every side mission must have a unique 32-bit hash')
        self.assertFalse(set(all_hashes) & SMD.STORY_ONLY_EXCLUSIONS, 'Zero story-only collisions allowed')

    def test_joaat_hashes_match_all_named_internal_keys(self):
        for entry in SMD.OPTIONAL_99 + SMD.SUB_TASKS + SMD.NAMED_AMBIENT_OBJECTIVES:
            k = entry['internal_key']
            if not k.startswith('recorded_optional_'):
                self.assertEqual(fl.joaat(k), int(entry['hash'], 16), k)

    def test_required_missables_present_and_flagged(self):
        by_key = {x['internal_key']: x for x in SMD.OPTIONAL_99}
        for key in ('ft_bbncru', 'ft_bbncsc', 'up_fridrink', 'csc_srs_race', 'ie_pracq', 'com_rob_kill', 'ie_polcc'):
            self.assertIn(key, by_key, f'Missing missable {key}')
            self.assertTrue(by_key[key]['time_sensitive'], f'{key} must be flagged time_sensitive')

    def test_manifest_json_in_sync_with_engine_data(self):
        manifest_path = ROOT / 'all_side_missions_manifest.json'
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text('utf-8'))
        self.assertEqual(len(data['optional_side_missions']), 99)
        self.assertEqual(len(data['sub_tasks_and_recorded_optional']), 186)
        self.assertEqual(len(data['ambient_objectives']), 10)
        self.assertEqual(
            [x['hash'] for x in data['optional_side_missions']],
            [x['hash'] for x in SMD.OPTIONAL_99],
        )


class PS5OnlyGuardTests(unittest.TestCase):
    def test_rejects_xbox_victory_whiplash_platform_info(self):
        raw, *_ = _synth_ps5_save()
        self.assertTrue(sidemissions.is_ps5_save(raw, None))
        self.assertTrue(sidemissions.is_ps5_save(raw, {'source': 'ps5'}))
        for src in ('xbox', 'victory', 'whiplash'):
            self.assertFalse(sidemissions.is_ps5_save(raw, {'source': src}))
            with self.assertRaises(fl.FeatureError) as ctx:
                sidemissions.apply(raw, {'mode': 'races'}, platform_info={'source': src})
            self.assertEqual(str(ctx.exception), 'ps5_only')

    def test_rejects_asav_v2_and_non_jsav(self):
        xbox_asav = _make_fake_asav(xboxsave.XBOX)
        self.assertFalse(sidemissions.is_ps5_save(xbox_asav))
        with self.assertRaises(fl.FeatureError) as ctx:
            sidemissions.require_ps5(xbox_asav)
        self.assertEqual(str(ctx.exception), 'ps5_only')

        with self.assertRaises(fl.FeatureError) as ctx2:
            sidemissions.require_ps5(b'NOT_JSAV_BYTES')
        self.assertEqual(str(ctx2.exception), 'ps5_only')

    def test_app_completion_readers_hide_sidemissions_on_non_ps5(self):
        raw, *_ = _synth_ps5_save()
        old_plat = app.STATE.get('platform')
        try:
            app.STATE['platform'] = {'source': 'ps5'}
            keys_ps5 = [k for k, _ in app.completion_readers(raw)]
            self.assertIn('sidemissions', keys_ps5)

            for src in ('xbox', 'victory', 'whiplash'):
                app.STATE['platform'] = {'source': src}
                keys_other = [k for k, _ in app.completion_readers(raw)]
                self.assertNotIn('sidemissions', keys_other)
        finally:
            app.STATE['platform'] = old_plat


class SyntheticApplyAndAuditTests(unittest.TestCase):
    def test_missions99_and_races_strict_completed_and_first_place(self):
        raw, story_hash, dual_hash, opt1, opt2 = _synth_ps5_save()
        out, log = sidemissions.apply(raw, {
            'mode': 'missions99',
            'include_subtasks': True,
            'include_races': True,
            'include_checklist': False,
        })
        self.assertTrue(log)
        r = sidemissions.read(out)
        self.assertEqual(r['summary']['optional99Done'], 99)
        self.assertEqual(r['summary']['subTasksDone'], 186)
        self.assertEqual(r['summary']['ambientObjectivesDone'], 10)
        self.assertTrue(r['summary']['racesAllFirstPlace'])
        self.assertEqual(r['summary']['raceChallengesGold'], 13)
        self.assertEqual(r['summary']['droneRoutesDone'], 42)

        # Verify story Type 1 preserved, dual Type 1 -> 3, AO State=3 + Flags|=0x41, active pruned
        s_out = fl.Save(out)
        sgc = sidemissions._read_sgc(s_out)
        self.assertEqual(sgc[story_hash], 1)
        self.assertEqual(sgc[dual_hash], 3)
        ao_map, ao_active = sidemissions._read_ao(s_out)
        self.assertEqual(ao_map[opt2]['state'], 3)
        self.assertTrue(ao_map[opt2]['flags'] & 0x41)
        self.assertNotIn(opt2, ao_active)
        ao0 = int(SMD.NAMED_AMBIENT_OBJECTIVES[0]['hash'], 16)
        self.assertEqual(ao_map[ao0]['state'], 3)
        self.assertEqual(ao_map[ao0]['flags'], 16384 | 0x41)

        # Verify ContentPools stripped dnf/failed and added first (0x6d65fff1)
        ptxt = s_out.text(sidemissions.SEC_POOLS)
        have = activities2._pool_states(ptxt)
        off_pairs, _ = activities2._pool_pairs(ptxt, have[0x9ec1083f])
        self.assertFalse(any(u in sidemissions.RACE_BAD_UNLOCKS for _, u in off_pairs))
        for u in activities2.PLACES:
            self.assertIn((2039622518256011525, u), off_pairs)

        # Verify ScriptContentPersistent upgraded 0x19875667 and all 7 VC_BEST to FIRST
        sp_rows = json.loads(s_out.text(sidemissions.SEC_PERSISTENT))['$0x24d043f2'][fl.key(activities2.SCRIPT_PERSISTENT)]['$0x45a134ec']['$0x0924889d']
        sp_map = {int(x['$0x6098a50e']['$data'], 16): int(x['$0xf4e53011']) & fl.M32 for x in sp_rows}
        self.assertEqual(sp_map[0x19875667], sidemissions.RACE_FIRST)
        for k in activities2.VC_BEST:
            self.assertEqual(sp_map[k], sidemissions.RACE_FIRST)

        # Verify ScriptFlow & ContentTags untouched byte-for-byte
        s_orig = fl.Save(raw)
        self.assertEqual(s_orig.text(sidemissions.SEC_SCRIPT_FLOW), s_out.text(sidemissions.SEC_SCRIPT_FLOW))
        self.assertEqual(s_orig.text(sidemissions.SEC_CONTENT_TAGS), s_out.text(sidemissions.SEC_CONTENT_TAGS))

        # Idempotent on second run
        out2, log2 = sidemissions.apply(out, {
            'mode': 'missions99',
            'include_subtasks': True,
            'include_races': True,
            'include_checklist': False,
        })
        self.assertEqual((out2, log2), (out, []))

    def test_selected_mode_and_story_hash_rejection(self):
        raw, story_hash, _, _, _ = _synth_ps5_save()
        with self.assertRaises(fl.FeatureError) as ctx:
            sidemissions.apply(raw, {'mode': 'selected', 'hashes': ['0x%08x' % story_hash]})
        self.assertEqual(str(ctx.exception), 'story_hash_protected')

        # Selected mode writes only the chosen unique hashes
        pick_hashes = ['0x0eb9c7e8', '0xc1eead1f']  # Shirley's Rum + Steal the Scooter
        out, log = sidemissions.apply(raw, {'mode': 'selected', 'hashes': pick_hashes, 'include_races': False, 'include_checklist': False})
        sgc = sidemissions._read_sgc(fl.Save(out))
        self.assertEqual(sgc[0x0eb9c7e8], 2)
        self.assertEqual(sgc[0xc1eead1f], 2)
        self.assertNotIn(int(SMD.OPTIONAL_99[5]['hash'], 16), sgc)

    def test_savedit_integration_and_patch_jsav_file_backup_audit(self):
        self.assertIn('sidemissions', savedit.COMPLETION_PARTS)
        self.assertIn('sidemissions', savedit.COMPLETION_KEYS)
        raw, *_ = _synth_ps5_save()
        out, log = savedit.apply(raw, {'completion': {'sidemissions': {'mode': 'races'}}})
        self.assertTrue(log)
        self.assertTrue(sidemissions.read(out)['summary']['racesAllFirstPlace'])

        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / 'SARC0009'
            p.write_bytes(raw)
            res = sidemissions.patch_jsav_file(p, {'mode': 'missions99', 'include_subtasks': True, 'include_races': True, 'include_checklist': False})
            self.assertTrue(pathlib.Path(res['backup_path']).is_file())
            self.assertEqual(pathlib.Path(res['backup_path']).read_bytes(), raw)
            self.assertTrue(res['audit']['ok'])
            self.assertEqual(res['audit']['sgcPassed'], 285)
            self.assertEqual(res['audit']['aoPassed'], 10)
            self.assertEqual(res['audit']['racesPassed'], 41)

    def test_encrypt_and_import_cow_finalize_fallback(self):
        """If GarlicSaves fails with 'Cannot finalize the populated CoW image' after
        normalize_allocation / make_room mutated param.sfo/chives.json/chives.dat,
        encrypt_and_import retries cleanly with the original allocation/template."""
        import encsave
        import garlic
        import zipfile
        from unittest import mock

        # Build a minimal valid param.sfo with SAVEDATA_BLOCKS=35, SYSTEM_BLOCKS=64
        def make_sfo(savedata, system):
            keys = b'SAVEDATA_BLOCKS\0SYSTEM_BLOCKS\0'
            k_off_sys = keys.index(b'SYSTEM_BLOCKS')
            data = struct.pack('<QQ', savedata, system)
            key_tbl_off = 20 + 16 * 2
            data_tbl_off = key_tbl_off + len(keys)
            hdr = struct.pack('<4sIIII', b'\0PSF', 0x101, key_tbl_off, data_tbl_off, 2)
            e0 = struct.pack('<HHIII', 0, encsave.SFO_BINARY, 8, 8, 0)
            e1 = struct.pack('<HHIII', k_off_sys, encsave.SFO_BINARY, 8, 8, 8)
            return hdr + e0 + e1 + keys + data

        def make_pfs(blocks):
            buf = bytearray(blocks * encsave.PFS_BLOCK)
            buf[8:12] = encsave.PFS_MAGIC
            struct.pack_into('<Q', buf, encsave.PFS_HDR_BLOCKS, blocks)
            return bytes(buf)

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            sess = root / 'sess'
            mod = sess / 'dec' / 'sdimg_SAVEDATASARC0009'
            (mod / 'sce_sys').mkdir(parents=True)
            (sess / 'lib').mkdir(parents=True)
            (mod / 'SARC0009').write_bytes(b'JSAV' + b'\x00' * 128)
            (mod / 'sce_sys' / 'param.sfo').write_bytes(make_sfo(35, 64))
            (mod / 'sce_sys' / 'keystone').write_bytes(b'K' * encsave.KEYSTONE_SIZE)
            layout = {
                'platform': 'PS5',
                'original_image_size_bytes': 163 * encsave.PFS_BLOCK,
                'pfs': {'version': 2, 'block_size_bytes': encsave.PFS_BLOCK, 'block_count': 163, 'mode_raw': 13, 'fs_ext': 64},
                'sfo': {'savedata_blocks': 35, 'system_blocks': 64},
            }
            (mod / 'chives.json').write_text(json.dumps(layout), 'utf-8')

            seen_blocks = []

            def fake_encrypt(zpath, acct, outpath, on_status=None):
                with zipfile.ZipFile(zpath) as zf:
                    sfo = zf.read('sdimg_SAVEDATASARC0009/sce_sys/param.sfo')
                    cj = json.loads(zf.read('sdimg_SAVEDATASARC0009/chives.json').decode('utf-8'))
                sb, _ = encsave.sfo_blocks(sfo)
                bc = cj['pfs']['block_count']
                seen_blocks.append((sb, bc))
                if bc != 128 or sb != 64:
                    raise garlic.JobFailed('Cannot finalize the populated CoW image')
                pathlib.Path(outpath).write_bytes(make_pfs(128))
                return outpath

            slot = {'file': 'sdimg_SAVEDATASARC0009', 'inner': 'SARC0009', 'account': '0011223344556677'}
            old_state = dict(app.STATE)
            try:
                app.STATE.update({'user': {'id': '10000001'}, 'title': 'PPSA01547', 'entryId': '1'})
                with mock.patch.object(app, 'console_dir', return_value=root / 'console'), \
                     mock.patch.object(app, 'run_tool', return_value=''), \
                     mock.patch.object(app.W, 'encrypt', side_effect=fake_encrypt):
                    out = app.encrypt_and_import(sess, slot, mod)
                self.assertEqual(seen_blocks, [(99, 163), (64, 128)])
                self.assertFalse(slot.get('cloudRisk'))
                self.assertTrue(out.is_file())
            finally:
                app.STATE.clear()
                app.STATE.update(old_state)


@unittest.skipUnless(REAL_SARC0000 is not None and REAL_SARC0000.is_file(), 'Set SAVEGARAGE_TEST_PS5_SAVE to a decrypted PS5 JSAV save to run')
class RealPS5SaveRoundTripTests(unittest.TestCase):
    def test_real_ps5_save_full_all_mode_and_story_preservation(self):
        raw = REAL_SARC0000.read_bytes()
        r0 = sidemissions.read(raw)
        self.assertEqual(r0['summary']['sgcStoryRecords'], 105)
        out, log = sidemissions.apply(raw, {'mode': 'all'})
        r1 = sidemissions.read(out)
        self.assertEqual(r1['summary']['optional99Done'], 99)
        self.assertEqual(r1['summary']['subTasksDone'], 186)
        self.assertEqual(r1['summary']['ambientObjectivesDone'], 10)
        self.assertEqual(r1['summary']['sgcStoryRecords'], 105)
        self.assertTrue(r1['summary']['racesAllFirstPlace'])
        audit = next(x for x in log if x.get('what') == 'audit')
        self.assertEqual(audit['passed'], audit['total'])
        self.assertEqual(audit['sgcPassed'], 285)


if __name__ == '__main__':
    unittest.main()
