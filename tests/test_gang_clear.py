"""Clear gang operations already found (gangs.py, THE SAFE SUBSET; 1.51.0, from pull request #128's follow-up by
NexusRisen, tested on a PS5 by him). Experimental.

Only a location the game has a record of, found in all three places (stats, Enterprises Status 0x10 with
TasksUnlocked, map flag 0x200), one of the 39, in step, with every item seen there taken, is offered; it is cleared the
way the game-written saves hold a cleared one (Status 0x8be / 0x8ba without 0x400, every Task resolved at Progress 1,
map flags 0x380 / 0x280, stats cleared with a hit, the counters recounted, never lowered). Tipped-only, unregistered
and partly looted locations are refused; no record or map entry is ever made; written twice, nothing changes; the
other sections stay byte for byte. Issue #116: a hideout stuck on an owned luxury watch is offered and its watch slot
taken. Synthetic saves; copies of the game-written saves when they are on this computer."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import checklist
import featurelib as fl
import gangs as G
import hideoutwatches as HW

ST = 'story000'
EXP = {'clear_found': 'all', 'experimental': True}
FOUND = 'compoundkoltbowlingalley'          # found, every seen item taken: offered (tipped: 0x3e, map 0x300)
UNTIPPED = 'compoundkoltstashhouse'         # found without a tip: offered (0x32, map 0x200)
TIPPED = 'compoundkoltabandonedhotel'       # a tip only: refused (not_found)
LOOT = 'compoundkoltandassociatesdocks'     # found, an item seen and not taken: refused (items_left)
WATCH = 'compoundguardiabrothersstagingpoint'   # issue #116: only its Crowex watch left, owned
CLEARED = 'compoundkoltworkvangarage'       # cleared by the game
STILT = 'compoundkingfishersstilthouse'     # not one of the 39: refused
OTHER = 0x13572468                          # an unrelated Discovery entry
SAFE, CROWEX = 0x3825210a, 0xb0f0574a


def o(n):
    return G._owner(n)


def build(watch_owned=True):
    st = {o(FOUND): (1, 0, 1, 1), o(UNTIPPED): (1, 0, 0, 0), o(TIPPED): (0, 0, 0, 0), o(LOOT): (1, 0, 0, 0),
          o(WATCH): (1, 0, 1, 3), o(CLEARED): (1, 1, 1, 1), o(STILT): (1, 0, 0, 0)}
    slots = {o(FOUND): [(G.SLOTS[1], SAFE, True)], o(LOOT): [(G.SLOTS[0], SAFE, False)],
             o(WATCH): [(G.SLOTS[0], SAFE, True), (G.SLOTS[1], SAFE, True), (G.SLOTS[2], CROWEX, False), (G.SLOTS[3], SAFE, True)],
             o(CLEARED): [(G.SLOTS[1], SAFE, True)]}
    rows, sums = [], {}
    for name, gang, *_ in G.LOCATIONS:
        h = o(name)
        d, c, hits, items = st.get(h, (0, 0, 0, 0))
        rows += [('bool', 'ganglocationdiscovered', 0, h, bool(d)), ('bool', 'ganglocationcleared', 0, h, bool(c)),
                 ('int32', 'successfulhits', 0, h, hits), ('int32', 'uniqueitemsfound', 0, h, items)]
        for q in G.SLOTS:
            sl = next((x for x in slots.get(h, []) if x[0] == q), None)
            rows += [('bool', G.B_SLOT_TAKEN, q, h, bool(sl and sl[2])), ('u32', G.B_SLOT_ITEM, q, h, sl[1] if sl else 0)]
        if gang:
            g = sums.setdefault(gang, [0, 0, 0, 0, 0])
            for i, v in enumerate((d, c, hits, items, bool(hits))):
                g[i] += v
    tot = [sum(g[i] for g in sums.values()) for i in range(5)]
    for key, q, _, _ in G.GANGS:
        g = sums.get(key, [0] * 5)
        rows += [('int32', b, q, ST, g[i]) for i, b in enumerate(('ganglocationsdiscovered', 'ganglocationscleared',
                                                                     'successfulhits', 'uniqueitemsfound', 'uniquehits'))]
    rows += [('int32', b, 'allgangs', ST, tot[i]) for i, b in enumerate(('ganglocationsdiscovered', 'ganglocationscleared',
                                                                          'successfulhits', 'uniqueitemsfound', 'uniquehits'))]
    for base in ('valuestolen', 'uniqueencounters', 'kills'):
        rows += [('int32', base, q, ST, 0) for _, q, _, _ in G.GANGS] + [('int32', base, 'allgangs', ST, 0)]
    rows += [('int32', 'successfulhits', 'allgangs', 'withpartner', 0)]
    rows += [('float', 'totalprogressmade', ln['qual'], ST, fl.pct32(tot[1], 39) if ln['key'] == 'gangs' else 0.0)
             for ln in checklist.LINES]
    rows += [('float', 'totalprogressmade', 0, ST, 0.0)]

    def rec(name, status, tasks, unlocked=True, tip=True):
        r = {G.K_ID: o(name), G.K_STATUS: status, fl.key('TasksUnlocked'): unlocked,
             G.K_TASKS: [{G.K_ID: 0x1000 + i, G.K_TASK_PROGRESS: p, G.K_TASK_RESOLVED: res} for i, (p, res) in enumerate(tasks)]}
        if tip:
            r[G.K_TIP] = 0xc9e1fd05
        return r
    ent = {G.K_DATA: [rec(FOUND, 0x4be, [(1, True), (0, False)]), rec(UNTIPPED, 0x32, [], tip=False),
                      rec(TIPPED, 0x26, [], unlocked=False), rec(LOOT, 0x3e, [(0, False)]),
                      rec(WATCH, 0xbe, [(1, True), (1, True), (1, True), (0, False)]),
                      rec(CLEARED, 0x8be, [(1, True)]), rec(STILT, 0x3e, [])],
           G.K_GANGS: [{G.K_ID: q, G.K_KNOWN: True} for _, q, _, _ in G.GANGS]}
    fs = [(o(FOUND), 0x700), (o(UNTIPPED), 0x200), (o(TIPPED), 0x100), (o(LOOT), 0x300), (o(WATCH), 0x300),
          (o(CLEARED), 0x380), (o(STILT), 0x300), (OTHER, 0xc0)]
    dis = {G.K_DISCOVERED: [], G.K_CATS: [], G.K_FLAGSTATE: [{G.K_NAME: {'$data': '0x%08x' % h}, G.K_STATEFLAGS: f} for h, f in fs]}
    b = synth.container([(fl.STATS, synth.stats_section(rows)), (G.SEC_ENTERPRISES, synth.code_section(G.SEC_ENTERPRISES, ent)),
                         (G.SEC_DISCOVERY, synth.code_section(G.SEC_DISCOVERY, dis)), (0x3000010d, synth.empty_challenges())])
    owned = {'lucia': {HW.J(HW.LOCATION_GARMENT[WATCH][1])} if watch_owned else set(), 'jason': set()}
    return b, owned


def loc(r, name):
    return next(x for x in r['locations'] if x['id'] == fl.hexid(o(name)))


class GangClear(unittest.TestCase):
    def setUp(self):
        self.b, owned = build()
        p = mock.patch.object(HW, '_owned', return_value=(owned, {'lucia': set(), 'jason': set()}))
        p.start()
        self.addCleanup(p.stop)

    def test_what_is_offered(self):
        r = G.read(self.b)
        why = {n: loc(r, n)['clearWhy'] for n in (FOUND, UNTIPPED, TIPPED, LOOT, WATCH, CLEARED, STILT)}
        self.assertEqual(why, {FOUND: None, UNTIPPED: None, TIPPED: 'not_found', LOOT: 'items_left', WATCH: None,
                               CLEARED: 'cleared', STILT: 'not_counted'})
        self.assertEqual(loc(r, WATCH)['watch116'], [fl.hexid(G.SLOTS[2])])
        self.assertEqual(sorted(r['clearFound']['offered']), sorted(fl.hexid(o(n)) for n in (FOUND, UNTIPPED, WATCH)))
        self.assertTrue(all(x['clearWhy'] == 'no_record' for x in r['locations']
                            if x['counted'] and o(x['owner']) not in {o(n) for n in (FOUND, UNTIPPED, TIPPED, LOOT, WATCH, CLEARED)}))

    def test_watch_not_owned_is_refused(self):
        b, owned = build(watch_owned=False)
        with mock.patch.object(HW, '_owned', return_value=(owned, {'lucia': set(), 'jason': set()})):
            self.assertEqual(loc(G.read(b), WATCH)['clearWhy'], 'items_left')

    def test_clear_all(self):
        out, log = G.apply(self.b, EXP)
        self.assertEqual(sorted(x['id'] for x in log if x['what'] == 'gang_clear'), sorted(fl.hexid(o(n)) for n in (FOUND, UNTIPPED, WATCH)))
        ent = {e[G.K_ID]: e for e in fl.payload(fl.Save(out).text(G.SEC_ENTERPRISES), G.SEC_ENTERPRISES)[G.K_DATA]}
        self.assertEqual(ent[o(FOUND)][G.K_STATUS], 0x8be)                     # 0x4be: 0x400 gone, tip kept
        self.assertEqual(ent[o(UNTIPPED)][G.K_STATUS], 0x8ba)                  # 0x32: the game's untipped clear
        self.assertEqual(ent[o(WATCH)][G.K_STATUS], 0x8be)
        self.assertEqual([(t[G.K_TASK_PROGRESS], t[G.K_TASK_RESOLVED]) for t in ent[o(FOUND)][G.K_TASKS]], [(1, True), (1, True)])
        for n in (TIPPED, LOOT, CLEARED, STILT):                               # left as they were
            self.assertEqual(ent[o(n)], {e[G.K_ID]: e for e in fl.payload(fl.Save(self.b).text(G.SEC_ENTERPRISES),
                                                                           G.SEC_ENTERPRISES)[G.K_DATA]}[o(n)])
        dis = fl.payload(fl.Save(out).text(G.SEC_DISCOVERY), G.SEC_DISCOVERY)
        fs = {G._hash(e[G.K_NAME]): e[G.K_STATEFLAGS] for e in dis[G.K_FLAGSTATE]}
        self.assertEqual(len(dis[G.K_FLAGSTATE]), 8)                           # nothing appended
        self.assertEqual((fs[o(FOUND)], fs[o(UNTIPPED)], fs[o(WATCH)]), (0x380, 0x280, 0x380))
        self.assertEqual((fs[o(TIPPED)], fs[o(LOOT)], fs[OTHER]), (0x100, 0x300, 0xc0))
        st = synth.stats_of(out)
        for n in (FOUND, UNTIPPED, WATCH):
            self.assertTrue(st.value('ganglocationcleared', 0, o(n)))
            self.assertGreaterEqual(st.value('successfulhits', 0, o(n)), 1)
        self.assertTrue(st.value(G.B_SLOT_TAKEN, G.SLOTS[2], o(WATCH)))         # issue #116: the watch taken
        self.assertEqual(st.value('uniqueitemsfound', 0, o(WATCH)), 4)
        self.assertFalse(st.value(G.B_SLOT_TAKEN, G.SLOTS[0], o(LOOT)))
        r = G.read(out)
        self.assertEqual(r['checklist']['value'], 4)
        self.assertTrue(r['checklist']['percentConsistent'] and r['sectionsInSync'] and r['allGangs']['countersMatchLocations'])
        self.assertTrue(all(g['countersMatchLocations'] for g in r['gangs']))
        self.assertEqual(G.apply(out, EXP), (out, []))                         # written twice: nothing changes
        s0, s1 = fl.Save(self.b), fl.Save(out)
        self.assertEqual(s0.text(0x3000010d), s1.text(0x3000010d))

    def test_one_by_one_and_refusals(self):
        out, log = G.apply(self.b, {'clear_found': [fl.hexid(o(UNTIPPED))], 'experimental': True})
        self.assertEqual([x['id'] for x in log if x['what'] == 'gang_clear'], [fl.hexid(o(UNTIPPED))])
        self.assertFalse(loc(G.read(out), FOUND)['cleared'])
        for n in (TIPPED, LOOT, STILT):
            with self.assertRaises(fl.FeatureError) as e:
                G.apply(self.b, {'clear_found': [fl.hexid(o(n))], 'experimental': True})
            self.assertEqual(str(e.exception), 'gang_not_offered')
        self.assertEqual(G.apply(self.b, {'clear_found': [fl.hexid(o(CLEARED))], 'experimental': True}), (self.b, []))
        with self.assertRaises(fl.FeatureError) as e:
            G.apply(self.b, {'clear_found': 'all'})
        self.assertEqual(str(e.exception), 'gang_experimental_off')
        for bad in ({'clear_found': 'all', 'experimental': True, 'x': 1}, {'clear_found': 3, 'experimental': True}):
            with self.assertRaises(fl.FeatureError) as e:
                G.apply(self.b, bad)
            self.assertEqual(str(e.exception), 'bad_request')

    def test_with_the_counter_pick(self):
        out, log = G.apply(self.b, dict(EXP, counter_only=True))
        self.assertEqual(synth.stats_of(out).value('ganglocationscleared', 'allgangs'), 39)
        self.assertTrue(loc(G.read(out), FOUND)['cleared'])

    def test_hideout_watch_repair_has_nothing_left(self):
        out, _ = G.apply(self.b, EXP)
        r = G.read(out)
        self.assertTrue(all(sl['taken'] for sl in loc(r, WATCH)['items']))


P = '/home/helm/projects/gta-6-save/'
SAVES = [P + 'research_scratch/features/saves/A6a', P + 'research_scratch/features/saves/B7a', P + 'saves/SARC0001',
         P + 'saves/SARC0002', '/home/helm/sandbox/issue116/save/SARC0001']


@unittest.skipUnless(all(os.path.exists(p) for p in SAVES), 'the game-written saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_copies(self):
        for p in SAVES:
            with self.subTest(p):
                b = pathlib.Path(p).read_bytes()
                r0 = G.read(b)
                out, log = G.apply(b, EXP)
                r1 = G.read(out)
                n = len(r0['clearFound']['offered'])
                self.assertEqual(sum(1 for x in log if x['what'] == 'gang_clear'), n)
                self.assertEqual(sum(1 for x in r1['locations'] if x['counted'] and x['cleared']),
                                 sum(1 for x in r0['locations'] if x['counted'] and x['cleared']) + n)
                self.assertEqual(r1['sectionsInSync'], r0['sectionsInSync'])
                self.assertEqual(r1['allGangs']['countersMatchLocations'], r0['allGangs']['countersMatchLocations'])
                self.assertEqual(G.apply(out, EXP), (out, []))
                s0, s1 = fl.Save(b), fl.Save(out)
                changed = {e[0] for e, x, y in zip(s0.ents, s0.secs, s1.secs) if x != y}
                self.assertLessEqual(changed, {G.SEC_ENTERPRISES, G.SEC_DISCOVERY, fl.STATS})

    def test_issue_116_save(self):
        b = pathlib.Path(SAVES[-1]).read_bytes()
        r = G.read(b)
        self.assertEqual(sorted(x['label'] for x in r['locations'] if x.get('watch116')), ['Casa Guardia', 'Saber Shipping Facility'])
        out, _ = G.apply(b, EXP)
        self.assertEqual([x['label'] for x in HW.read(out)['locations']], ['Watson Bay Safehouse'])   # its watch isn't mapped
        self.assertEqual(HW.apply(out, {'locations': 'all'}), (out, []))


if __name__ == '__main__':
    unittest.main()
