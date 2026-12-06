"""Remove owned clothing (1.52.0, issue #129, removeclothes.py, edit 'removeClothing'): on the small synthetic save,
picked garments or all of them come out of the wardrobe; story garments, worn ones and ones a saved outfit holds are
never offered and a pick of one is refused with nothing written; a second run changes nothing; the edit goes through
savedit like the other inventory edits. Synthetic saves only."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import removeclothes as R
import savedit
import test_outfits as T


def lucia_garments(n, story=False):
    return [e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and 'L' in e['c'] and ('story' in e['tg']) == story
            and int(e['id'], 16) not in items.VEST_GARMENTS][:n]


def owned(b, who):
    _, invs = guns._inventories(fl.Save(b).text(M.SEC_INV))
    v = guns._view(invs[items.NTH[who]], who)
    return {'%08x' % r['item'] for r in v['rows'] if r['list'] == 4}


def err(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e)
    return None


class RemoveClothing(unittest.TestCase):
    def setUp(self):
        self.plain = lucia_garments(4)
        self.story = lucia_garments(1, story=True)
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN + self.plain + self.story)

    def test_status_offers_only_plain_garments(self):
        st = R.status(self.b)['lucia']
        self.assertEqual(set(st['items']), set(self.plain))
        self.assertEqual(st['kept']['story'], 1)
        self.assertEqual(st['kept']['outfit'], 2)              # T.OWN: in Lucia's own saved outfit
        self.assertEqual(R.status(self.b)['jason']['count'], 0)

    def test_remove_some(self):
        b2, log = R.apply(self.b, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}, {'owner': 'lucia', 'item': self.plain[1]}]})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.plain[2:] + self.story))
        self.assertEqual(log[0]['to'], 2)
        self.assertEqual(R.apply(b2, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}]}), (b2, []))   # gone already

    def test_remove_all_keeps_story_and_outfit_garments(self):
        b2, log = R.apply(self.b, {'all': ['lucia']})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.story))
        self.assertEqual(R.status(b2)['lucia']['count'], 0)
        self.assertEqual(R.apply(b2, {'all': ['lucia']}), (b2, []))              # a second run changes nothing

    def test_refusals_write_nothing(self):
        for item in self.story + T.OWN:
            self.assertEqual(err(lambda: R.apply(self.b, {'remove': [{'owner': 'lucia', 'item': item}]})), 'not_offered')
        for bad in ({}, {'remove': 'x'}, {'all': ['bob']}, {'remove': [{'owner': 'lucia'}]}, {'other': 1},
                    {'remove': [{'owner': 'lucia', 'item': 'zz'}]}):
            self.assertEqual(err(lambda: R.apply(self.b, bad)), 'bad_request', bad)

    def test_a_worn_garment_is_kept(self):
        b = self.b
        s = fl.Save(b)
        t = s.text(M.SEC_INV)
        _, invs = guns._inventories(t)
        # put the first plain garment on: its EquippedFlags entry true (the wardrobe list's flags column)
        v = guns._view(invs[0], 'lucia')
        row = next(r for r in v['rows'] if r['list'] == 4 and '%08x' % r['item'] == self.plain[0])
        flags = [False] * len(items._column(invs[0][items.K_WARDROBE][items.F]))
        flags[row['pos']] = True
        old = ('"%s":[%s]' % (items.F, ','.join(['false'] * len(flags)))).encode()
        new = ('"%s":[%s]' % (items.F, ','.join('true' if f else 'false' for f in flags))).encode()
        i = t.index(old, t.index(items.K_WARDROBE.encode()))
        s.set_text(M.SEC_INV, t[:i] + new + t[i + len(old):])
        b = s.build()
        st = R.status(b)['lucia']
        self.assertNotIn(self.plain[0], st['items'])
        self.assertEqual(st['kept']['worn'], 1)
        self.assertEqual(err(lambda: R.apply(b, {'remove': [{'owner': 'lucia', 'item': self.plain[0]}]})), 'not_offered')
        b2, _ = R.apply(b, {'all': ['lucia']})
        self.assertIn(self.plain[0], owned(b2, 'lucia'))

    def test_through_savedit(self):
        b2, log = savedit.apply(self.b, {'removeClothing': {'all': ['lucia']}})
        self.assertEqual(owned(b2, 'lucia'), set(T.OWN + self.story))
        self.assertTrue(any(e.get('label') == 'Clothing removed (Lucia)' for e in log))
        # and back again with the Wardrobe's add: the removed garments can be added again
        b3, _ = items.apply(b2, {'add': [{'owner': 'lucia', 'item': i} for i in self.plain]})
        self.assertEqual(owned(b3, 'lucia'), set(T.OWN + self.plain + self.story))


if __name__ == '__main__':
    unittest.main()


class Wiring(unittest.TestCase):
    def test_the_api_takes_the_edit(self):
        import app
        edits = app.patch_edits({'removeClothing': {'all': ['lucia']}})
        self.assertEqual(edits.get('removeClothing'), {'all': ['lucia']})
        with self.assertRaises(ValueError):
            app.patch_edits({'removeClothing': ['lucia']})

    def test_the_page_stages_and_sends_it(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        self.assertIn('removeClothing: rcEdit(d.removeClothes)', js)
        self.assertIn('wdRemoveClothes(s, who)', js)
        panel = js[js.index('function wdRemoveClothes'):js.index('function wdFixVariants')]
        self.assertIn("riskTag('experimental')", panel)
        self.assertIn('removableClothing', panel)
