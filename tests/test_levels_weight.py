"""levels: the weight level (levels.py WEIGHT). On small synthetic saves shaped as the game writes the physique record
and the stats (nothing here comes from a real save): the weight sits in $0x1f03ac22 and the stats 'weight' rows, and in
$0x98a91935 as 4 x strength + weight; setting strength keeps it (vitherenegade: maxing strength took the weight away)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth
import featurelib as fl
import levels as L


def save(strength=(0, 0), weight=(0, 0), progress=None, with_weight=True, ups=None):
    progress = progress or tuple(4 * s + w for s, w in zip(strength, weight))
    recs = {}
    for i, who in enumerate(('lucia', 'jason')):
        r = {L.LEVEL['muscle']: strength[i], L.POINTS['muscle']: 0, L.LEVEL['cardio']: 0, L.POINTS['cardio']: 0,
             L.LEVEL['focus']: 0, L.POINTS['focus']: 0, L.PROGRESS: progress[i], '$0x00000001': 1.5}
        if with_weight:
            r[L.WEIGHT_LEVEL], r[L.WEIGHT_POINTS] = weight[i], 0
        recs[L.RECORD[who]] = r
    phys = json.dumps({'$0x24d043f2': {fl.key(L.SEC): {'$0x45a134ec': recs}}}, separators=(',', ':')).encode()
    rows = []
    for i, who in enumerate(('lucia', 'jason')):
        o = L.OWNER[who]
        for a, v in (('muscle', strength[i]), ('cardio', 0), ('focus', 0)) + ((('weight', weight[i]),) if with_weight else ()):
            u = (ups or {}).get((who, a), v)
            rows += [('int32', 'currentlevel', a, o, v), ('int32', 'numlevelups', a, o, u), ('int32', 'numleveldowns', a, o, u - v)]
    return synth.container([(L.SEC, phys), (fl.STATS, synth.stats_section(rows))])


def state(b, who):
    _, ph, st = L._load(b)
    w = ph[who]['weight']
    return (ph[who]['muscle']['level'][1], ph[who]['muscle']['progress'][1], w and w['level'][1],
            st.value('currentlevel', 'weight', L.OWNER[who]))


class Weight(unittest.TestCase):
    def test_read(self):
        c = L.read(save(strength=(0, 2), weight=(1, 0)))['characters']
        self.assertEqual(c[0]['weight']['value'], 1)
        self.assertEqual(c[0]['weight']['inShape'], 1)
        self.assertTrue(c[0]['weight']['consistent'])
        self.assertEqual(c[1]['weight']['bodyShape'], 8)
        self.assertEqual(L.read(save())['weightMax'], 1)

    def test_max_strength_keeps_the_weight(self):
        out, log = L.apply(save(strength=(0, 0), weight=(1, 0)), {'lucia': {'muscle': 4}})
        self.assertEqual(state(out, 'lucia'), (4, 17, 1, 1))                      # 4 x 4 + 1, the weight stays
        self.assertTrue(L.read(out)['characters'][0]['levels']['muscle']['progressConsistent'])

    def test_set_the_weight(self):
        b = save(strength=(1, 3))
        out, log = L.apply(b, {'jason': {'weight': 1}})
        self.assertEqual(state(out, 'jason'), (3, 13, 1, 1))
        self.assertEqual(state(out, 'lucia'), (1, 4, 0, 0))
        st = fl.Stats(synth.sections(out)[fl.STATS])
        self.assertEqual(st.value('numlevelups', 'weight', 'charjason') - st.value('numleveldowns', 'weight', 'charjason'), 1)
        self.assertEqual([x['label'] for x in log], ['Weight level (Jason)'])
        self.assertEqual(L.apply(out, {'jason': {'weight': 1}}), (out, []))       # again: nothing

    def test_weight_and_strength_together(self):
        out, _ = L.apply(save(strength=(2, 0), weight=(1, 0)), {'lucia': {'muscle': 3, 'weight': 0}})
        self.assertEqual(state(out, 'lucia'), (3, 12, 0, 0))

    def test_restores_a_weight_an_older_strength_edit_took_out(self):
        b = save(strength=(4, 0), weight=(1, 0), progress=(16, 0))                 # 1.51.0 wrote 4 x 4 over the weight
        w = L.read(b)['characters'][0]['weight']
        self.assertFalse(w['consistent'])
        out, log = L.apply(b, {'lucia': {'weight': 1}})
        self.assertEqual(state(out, 'lucia'), (4, 17, 1, 1))
        self.assertTrue(L.read(out)['characters'][0]['weight']['consistent'])

    def test_range(self):
        self.assertEqual(self._code(lambda: L.apply(save(), {'lucia': {'weight': 2}})), 'out_of_range')
        self.assertEqual(self._code(lambda: L.apply(save(), {'lucia': {'weight': True}})), 'bad_request')

    def test_a_save_without_the_weight(self):
        b = save(with_weight=False)
        self.assertIsNone(L.read(b)['characters'][0]['weight'])
        self.assertEqual(self._code(lambda: L.apply(b, {'lucia': {'weight': 1}})), 'levels_layout')
        out, _ = L.apply(b, {'lucia': {'muscle': 2}})                              # strength as before: 4 x the level
        self.assertEqual(state(out, 'lucia')[:2], (2, 8))

    # 1.52.1 (Patch on Discord: "Weight level 4 of 2"): a weight past the range the game writes
    def test_out_of_range_is_shown_in_range_and_flagged(self):
        b = save(strength=(4, 2), weight=(3, 0), progress=(19, 8))                # 1.52.0 kept a weight of 3 in the body value
        c = L.read(b)['characters']
        w = c[0]['weight']
        self.assertEqual((w['value'], w['raw'], w['max'], w['outOfRange']), (1, 3, 1, True))
        self.assertLessEqual(w['value'], w['max'])                               # never "4 of 2"
        self.assertFalse(c[1]['weight']['outOfRange'])
        self.assertEqual(L.read(b)['repair'], {'lucia': {'weight': 1}})

    def test_repair_puts_it_back_in_range(self):
        b = save(strength=(4, 2), weight=(3, 0), progress=(19, 8))
        out, log = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (4, 17, 1, 1))                      # 4 x 4 + 1
        self.assertEqual(state(out, 'jason'), state(b, 'jason'))
        w = L.read(out)['characters'][0]['weight']
        self.assertFalse(w['outOfRange'])
        self.assertTrue(w['consistent'])
        self.assertIsNone(L.read(out)['repair'])
        self.assertEqual(L.repair(out), (out, []))                               # again: nothing
        self.assertEqual([(x['label'], x['from'], x['to']) for x in log], [('Weight level (Lucia)', 4, 2)])

    def test_stat_or_body_value_out_of_range(self):
        b = save(strength=(1, 0), weight=(0, 0), progress=(7, 0))                # body value 4 x 1 + 3
        self.assertTrue(L.read(b)['characters'][0]['weight']['outOfRange'])
        self.assertEqual(L.read(b)['repair'], {'lucia': {'weight': 0}})           # the record's own level, in range
        out, _ = L.repair(b)
        self.assertEqual(state(out, 'lucia'), (1, 4, 0, 0))
        self.assertFalse(L.read(out)['characters'][0]['weight']['outOfRange'])

    def test_strength_never_writes_a_weight_out_of_range(self):
        b = save(strength=(0, 0), weight=(3, 0), progress=(3, 0))
        out, _ = L.apply(b, {'lucia': {'muscle': 4}})
        self.assertEqual(state(out, 'lucia')[:2], (4, 17))                       # 4 x 4 + 1, not + 3
        # the same strength again still brings a body value out of range back
        b2 = save(strength=(2, 0), weight=(0, 0), progress=(11, 0))
        out2, _ = L.apply(b2, {'lucia': {'muscle': 2, 'cardio': 1}})
        self.assertEqual(state(out2, 'lucia')[:2], (2, 8))

    def test_choosing_a_level_repairs_too(self):
        b = save(strength=(1, 0), weight=(3, 0), progress=(7, 0))
        out, _ = L.apply(b, {'lucia': {'weight': 0}})
        self.assertEqual(state(out, 'lucia'), (1, 4, 0, 0))
        self.assertEqual(self._code(lambda: L.apply(b, {'lucia': {'weight': 3}})), 'out_of_range')

    @staticmethod
    def _code(fn):
        try:
            fn()
        except fl.FeatureError as e:
            return str(e)


if __name__ == '__main__':
    unittest.main()
