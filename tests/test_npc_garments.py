"""1.52.0, other characters' clothes (dev_notes/npc_clothing.md): "Worn by other characters" only ever offers catalogue
wardrobe items the character can own (npcgarments.py, display only), written by items.apply like any garment; and
Lucia's Chapter 1 light blue crop top, which can't be owned, comes as the game's own outfit (outfitdata, src 'game')."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401
import garmentdrops
import garmentnames
import itemcatalog
import items
import npcgarments as N
import outfitdata as D
import savedit
import test_outfits as T

CAT = {e['id']: e for e in itemcatalog.ITEMS}
APP = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')


class Offered(unittest.TestCase):
    def test_only_ownable_catalogue_garments(self):
        self.assertTrue(N.WORN_BY)
        for table in (N.WORN_BY, N.SAME_MODEL):
            for h, who in table.items():
                e = CAT.get(h)
                self.assertIsNotNone(e, h)
                self.assertEqual(e['l'], 4, h)                       # a wardrobe-list garment, owned like a bought one
                self.assertNotIn(int(h, 16), garmentdrops.DROPPED, h)
                self.assertTrue(who and all(isinstance(w, str) and w for w in who), h)
        self.assertFalse(set(N.WORN_BY) & set(N.SAME_MODEL))

    def test_characters_body_matches_the_item(self):
        for h, who in N.WORN_BY.items():
            for w in who:
                self.assertIn(N.PEOPLE[w], CAT[h]['c'], (h, w))

    def test_counts_say_what_isnt_offered(self):
        self.assertEqual(set(N.COUNTS), {'exact', 'model', 'none'})
        self.assertGreater(N.COUNTS['none'], 0)

    def test_catalog_marks_them_for_the_page(self):
        shown = {e['id']: e for e in items.catalog()['items']}
        h = next(iter(N.WORN_BY))
        self.assertEqual(shown[h]['wb'], N.WORN_BY[h])
        m = next(iter(N.SAME_MODEL))
        self.assertEqual(shown[m]['wm'], N.SAME_MODEL[m])
        self.assertNotIn('wb', CAT[h])                               # the catalogue itself is left as it is

    def test_added_with_the_usual_writer(self):
        h = next(h for h in N.WORN_BY if 'L' in CAT[h]['c'] and 'story' not in CAT[h]['tg'])
        b = T.save(lucia_owned=T.OWN)
        out, log = savedit.apply(b, {'items': {'add': [{'owner': 'lucia', 'item': h}]}})
        self.assertTrue(any(l.get('what') == 'items' and l.get('to') == 1 for l in log))
        lucia = next(c for c in items.read(out)['characters'] if c['key'] == 'lucia')
        self.assertIn(h, lucia['have'])

    def test_page_category(self):
        self.assertIn("['npc', 'Worn by other characters']", APP)
        self.assertIn("'tattoos', 'npc']", APP)                      # not part of Add everything (same items twice)
        self.assertIn('if (e.wb || e.wm) (byCat.npc ||= []).push(e);', APP)


class ChapterOneTop(unittest.TestCase):
    def test_the_blue_crop_top_is_named(self):
        self.assertEqual(garmentnames.LABELS['936336fd'][0], 'Light blue crop top (Chapter 1 look)')

    def test_it_comes_as_the_games_own_outfits(self):
        rows = {o['id']: o for o in D.OUTFITS if o.get('gameOutfit') in ('93b26265', 'f9f1502a')}
        self.assertEqual(set(rows), {'l-ch1-blue-crop-jeans-game', 'l-ch1-blue-crop-shorts-game'})
        for o in rows.values():
            self.assertEqual((o['who'], o['src'], o['label']), ('lucia', 'game', '97628e9f'))
            self.assertFalse(o.get('tested'))
            self.assertIn('936336fd', [g for g, _ in o['kits']])
            self.assertIn(o['variant'], APP)
        # it can't be owned: the PS5 dropped it from the wardrobe, and the catalogue doesn't offer it
        self.assertIn(0x936336fd, garmentdrops.DROPPED)
        self.assertNotIn('936336fd', CAT)


if __name__ == '__main__':
    unittest.main()
