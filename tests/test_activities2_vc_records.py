"""activities2: the 'races' line also completes the Hit 'n' Run VC best finishes (ContentPools pool 84f50707 and the
ScriptContentPersistent ints). Missing pairs and ints are added, a lower finish is raised, everything else is kept, a
second run changes nothing, and a save without the pool or those sections gets only the stats."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import activities2 as A
import challenges
import featurelib as fl

ST = 'story000'
CODES = (A.FINISHED, A.FIRST, A.SECOND, A.THIRD)
ALL_PAIRS = {(c, u) for c in A.VC_CONTENT for u in CODES}
UNATTRIBUTED = (566092368577751366, 5011198388505251623, 6317117338289436623)     # first places the save held before the VC races
FOREIGN_PAIR = (1234567890123456789, A.FIRST)
FOREIGN_INT = (0x11223344, 7)
RACES_ONLY = {'lines': ['races'], 'level': 'full', 'unverified_ok': True}
PAIRS_KEY, INTS_KEY = '$0xee18971a', '$0x0924889d'


def stats(won):
    n = 1 if won else 0
    rows = [('u32', b, r, ST, n) for r in A.RACES for b in ('raceswon', 'racesplayed')]
    for g, _, size, _ in A.RACE_GROUPS:
        k = size if won else 0
        rows += [('u32', b, g, ST, k) for b in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'racesplayed',
                                                'racescompleted', 'firstplacereached')]
    rows += [('u32', 'uniqueraceswon', 0, ST, len(A.RACES) * n), ('float', 'totalprogressmade', 'uniqueraceswon', ST, 100.0 * n),
             ('float', 'totalprogressmade', 0, ST, 1.0 * n)]
    return synth.stats_section(rows)


def pool(pairs, array=True):
    """ContentPools with an empty pool and the VC pool holding the (ContentId, unlock) pairs."""
    vc = {'$key': '0x84f50707', '$0x9147ec30': [{'$data': '0x03c08e80'}]}
    if array:
        vc[PAIRS_KEY] = [{'$0x7ba4461c': c, '$0x98bab591': {'$data': '0x%08x' % u}} for c, u in pairs]
    return synth.code_section(A.POOLS, {'$0x86ed7191': [{'$key': '0x1db1d389', '$0x9147ec30': [], PAIRS_KEY: []}, vc]})


def persistent(ints, array=True):
    rows = [{'$0x6098a50e': {'$data': '0x%08x' % k}, '$0xf4e53011': v} for k, v in ints]
    return json.dumps({'$0x24d043f2': {'$0xc5c89169': {'$0x45a134ec': {INTS_KEY: rows} if array else {}}}}, separators=(',', ':')).encode()


def save(won=False, pairs=(), ints=(), pools=None, scripts=None, leave_out=()):
    secs = [(fl.STATS, stats(won)), (challenges.SEC, synth.empty_challenges()), (A.POOLS, pools or pool(pairs)),
            (A.SCRIPT_PERSISTENT, scripts or persistent(ints))]
    return synth.container([x for x in secs if x[0] not in leave_out])


def records(b):
    secs = synth.sections(b)
    states = json.loads(secs[A.POOLS])[fl.CODE][fl.key(A.POOLS)]['$0x86ed7191']
    pairs = [(x['$0x7ba4461c'], int(x['$0x98bab591']['$data'], 16)) for x in states[1][PAIRS_KEY]]
    rows = json.loads(secs[A.SCRIPT_PERSISTENT])['$0x24d043f2']['$0xc5c89169']['$0x45a134ec'][INTS_KEY]
    return pairs, [(int(r['$0x6098a50e']['$data'], 16), r['$0xf4e53011']) for r in rows]


class Records(unittest.TestCase):
    def test_empty_save_gets_every_pair_and_int(self):
        out, log = A.apply(save(pairs=[FOREIGN_PAIR], ints=[FOREIGN_INT]), RACES_ONLY)
        pairs, ints = records(out)
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertEqual(set(pairs), ALL_PAIRS | {FOREIGN_PAIR})
        self.assertEqual(dict(ints), {FOREIGN_INT[0]: FOREIGN_INT[1], **{k: A.FIRST for k in A.VC_BEST}})
        self.assertIn('vc_records', [x['what'] for x in log])

    def test_partial_save_only_gets_what_is_missing(self):
        have = [(A.VC_CONTENT[0], u) for u in CODES] + [(A.VC_CONTENT[1], A.FINISHED), (A.VC_CONTENT[1], A.THIRD)]
        k_third, k_second, k_first = A.VC_BEST[:3]
        ints = [(k_third, A.THIRD - 2 ** 32), (k_second, A.SECOND), (k_first, A.FIRST)]
        out, _ = A.apply(save(pairs=have, ints=ints), RACES_ONLY)
        pairs, now = records(out)
        self.assertEqual(pairs[:len(have)], have)                          # what was there stays where it was
        self.assertEqual(set(pairs), ALL_PAIRS)
        self.assertEqual(len(pairs), len(ALL_PAIRS))
        self.assertEqual(now[:3], [(k, A.FIRST) for k in (k_third, k_second, k_first)])
        self.assertEqual({k for k, _ in now}, set(A.VC_BEST))

    def test_complete_save_is_left_as_it_is(self):
        b = save(won=True, pairs=sorted(ALL_PAIRS), ints=[(k, A.FIRST) for k in A.VC_BEST])
        self.assertEqual(A.apply(b, RACES_ONLY), (b, []))

    def test_second_run_changes_nothing(self):
        out, _ = A.apply(save(), RACES_ONLY)
        self.assertEqual(A.apply(out, RACES_ONLY), (out, []))

    def test_only_records_missing_still_writes(self):
        """Stats already complete, records not: the file must still change."""
        out, log = A.apply(save(won=True), RACES_ONLY)
        self.assertNotEqual(out, save(won=True))
        self.assertEqual([x['what'] for x in log], ['vc_records'])

    def test_only_the_two_sections_change(self):
        b = save(won=True, ints=[FOREIGN_INT])
        before, after = synth.sections(b), synth.sections(A.apply(b, RACES_ONLY)[0])
        self.assertEqual(before[fl.STATS], after[fl.STATS])
        self.assertNotEqual(before[A.POOLS], after[A.POOLS])
        self.assertNotEqual(before[A.SCRIPT_PERSISTENT], after[A.SCRIPT_PERSISTENT])

    def test_unknown_int_value_is_kept(self):
        out, _ = A.apply(save(ints=[(A.VC_BEST[0], 42)]), RACES_ONLY)
        self.assertEqual(dict(records(out)[1])[A.VC_BEST[0]], 42)

    def test_counter_level_does_not_touch_the_records(self):
        b = save()
        out, _ = A.apply(b, {'lines': ['races'], 'level': 'counter', 'unverified_ok': True})
        self.assertEqual(records(out), records(b))

    def test_content_of_unknown_ownership_is_not_written(self):
        out, _ = A.apply(save(), RACES_ONLY)
        self.assertFalse({c for c, _ in records(out)[0]} & set(UNATTRIBUTED))
        kept = [(c, u) for c in UNATTRIBUTED for u in (A.FIRST, A.THIRD)]
        pairs, _ = records(A.apply(save(pairs=kept), RACES_ONLY)[0])
        self.assertEqual(pairs[:len(kept)], kept)                          # a save that has them keeps them as they are
        self.assertEqual([p for p in pairs if p[0] in UNATTRIBUTED], kept)

    def test_repeated_key_is_raised_everywhere_and_not_added_again(self):
        key = A.VC_BEST[0]
        out, _ = A.apply(save(ints=[(key, A.THIRD - 2 ** 32), FOREIGN_INT, (key, A.SECOND)]), RACES_ONLY)
        ints = records(out)[1]
        self.assertEqual([v for k, v in ints if k == key], [A.FIRST, A.FIRST])
        self.assertEqual(ints[1], FOREIGN_INT)


class WithoutTheRecords(unittest.TestCase):
    """A save the game has not given the pool, the sections or their arrays: the stats are written, nothing else changes."""
    NO_VC_POOL = synth.code_section(A.POOLS, {'$0x86ed7191': [{'$key': '0x1db1d389', '$0x9147ec30': [], PAIRS_KEY: []}]})
    CASES = {'no VC pool': dict(pools=NO_VC_POOL),
             'no ContentPools': dict(leave_out=(A.POOLS,)),
             'no ScriptContentPersistent': dict(leave_out=(A.SCRIPT_PERSISTENT,)),
             'no pairs array': dict(pools=pool((), array=False)),
             'no ints array': dict(scripts=persistent((), array=False))}

    def test_stats_are_written_and_nothing_else(self):
        for name, case in self.CASES.items():
            with self.subTest(name):
                b = save(**case)
                out, log = A.apply(b, RACES_ONLY)
                before, after = synth.sections(b), synth.sections(out)
                self.assertEqual(synth.stats_of(out).value('uniqueraceswon', 'vcgroup'), 9)
                for sec in (A.POOLS, A.SCRIPT_PERSISTENT):
                    self.assertEqual(after.get(sec), before.get(sec))
                self.assertNotIn('vc_records', [x['what'] for x in log])
                self.assertEqual(A.apply(out, RACES_ONLY), (out, []))

    def test_one_section_short_writes_neither(self):
        """The pool could be completed but the ints can't: the pool is left as it is too."""
        b = save(scripts=persistent((), array=False))
        self.assertEqual(synth.sections(A.apply(b, RACES_ONLY)[0])[A.POOLS], synth.sections(b)[A.POOLS])


class Reading(unittest.TestCase):
    """The races line says whether records are still to be completed, so the editor offers it at 30 of 30 too."""

    def line(self, b):
        return next(x for x in A.read(b)['lines'] if x['key'] == 'races')

    def test_pending_even_when_every_race_is_won(self):
        won = save(won=True)
        line = self.line(won)
        self.assertEqual((line['counter'] >= line['of'], line['done_line'], line['records']), (True, True, True))
        self.assertIn('races', A.read(won)['possible'])
        self.assertFalse(self.line(A.apply(won, RACES_ONLY)[0])['records'])

    def test_not_offered_without_the_pool(self):
        b = save(won=True, pools=WithoutTheRecords.NO_VC_POOL)
        self.assertFalse(self.line(b)['records'])
        self.assertNotIn('races', A.read(b)['possible'])


class Stats(unittest.TestCase):
    def test_vc_stats_follow_the_existing_rule(self):
        st = synth.stats_of(A.apply(save(), RACES_ONLY)[0])
        self.assertEqual([st.value(b, 'vcgroup') for b in ('uniqueraceswon', 'uniqueracesplayed', 'raceswon', 'firstplacereached')],
                         [9, 9, 9, 9])
        self.assertEqual(st.value('uniqueraceswon'), len(A.RACES))


if __name__ == '__main__':
    unittest.main()
