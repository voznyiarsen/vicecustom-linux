"""The garments the story gives, tagged 'story' (1.49.0, tools/gen_storyitems.py), so Add everything and Unlock all
clothing for both leave them out by default: after every garment was added in Chapter 4, the first Chapter 5 mission,
Bird in the Hand, got stuck at its wardrobe step (Discord, adrian_tortuganinja). Checked here: the catalogue holds
exactly the tool's groups, each with its note; Bird in the Hand's own garments are among them; the engine's
clothing_ids / clothing_choice leave them out with story=False and an edit with that choice gives none of them; the page
leaves 'story' items out of both bulk buttons. Synthetic save only (test_outfits), nothing from a real save."""
import importlib.util
import pathlib
import re
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import itemcatalog
import items
import outfitdata as D
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gen_storyitems', ROOT / 'tools' / 'gen_storyitems.py')
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)

BIRD = {'lucia': {'5071bd4a', '572496a3', '86094201'},      # tactical trousers, combat boots, crewneck T-shirt
        'jason': {'9e2ff786', 'a66d06e4'}}                   # tactical trousers, hiking boots
CODE = {'lucia': 'L', 'jason': 'J'}


class Catalogue(unittest.TestCase):
    def test_matches_the_tool(self):
        text = (ROOT / 'engine' / 'itemcatalog.py').read_text(encoding='utf-8')
        new, n = G.build(text)
        self.assertEqual(new, text)                          # tools/gen_storyitems.py --check
        self.assertEqual(n, 133)
        self.assertEqual(G.build(new)[0], new)               # idempotent

    def test_tagged_garments(self):
        want = G.wanted()
        story = {e['id']: e for e in itemcatalog.ITEMS if 'story' in e['tg'] and e['l'] == 4}
        self.assertEqual(set(story), set(want))
        for i, e in story.items():
            g, note, who = want[i]
            self.assertEqual(e['sn'], note)
            self.assertIn(CODE[who], e['c'])
            self.assertEqual(e['k'], 'clothing')
            self.assertEqual(e['tg'][-1], 'story')
            self.assertIn(e['tg'][0], ('game', 'edited'))
        # 'sn' only on these, and the weapon kits keep their own 'story' tags (no note)
        self.assertEqual({e['id'] for e in itemcatalog.ITEMS if 'sn' in e}, set(want))
        self.assertEqual(sum(1 for e in itemcatalog.ITEMS if 'story' in e['tg'] and e['k'] == 'weapon_kit'), 47)

    def test_bird_in_the_hand(self):
        for who, ids in BIRD.items():
            for i in ids:
                e = items.ITEMS[int(i, 16)]
                self.assertIn('story', e['tg'])
                self.assertIn('Bird in the Hand', e['sn'])
            # the bundled Bird in the Hand outfit (the mission's label, coa_helis) holds exactly these catalogue garments
            o = next(o for o in D.OUTFITS if o['who'] == who and o['label'] == '5f04e6e1')
            owned = {k for k, _ in o['kits'] if int(k, 16) in items.ITEMS and items.ITEMS[int(k, 16)]['l'] == 4}
            self.assertEqual(owned, ids)

    def test_notes_name_a_mission_or_window(self):
        for g, d in G.STORY.items():
            self.assertRegex(d['note'], r'Bird in the Hand|Chapter \d')
            self.assertNotIn('—', d['note'])             # no em dashes


class Engine(unittest.TestCase):
    def test_clothing_ids(self):
        for who in ('lucia', 'jason'):
            all_ids, no_story = items.clothing_ids(who), items.clothing_ids(who, story=False)
            story = {i for i in all_ids if 'story' in items.ITEMS[int(i, 16)]['tg']}
            self.assertEqual(set(no_story), set(all_ids) - story)
            self.assertTrue(BIRD[who] <= story)
            self.assertEqual(len(story), sum(1 for _, _, w in G.wanted().values() if w == who))
        self.assertEqual(items.clothing_choice(), items.clothing_choice(story=True))   # the default is unchanged

    def test_unlock_without_story(self):
        b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)
        out, log = savedit.apply(b, {'items': items.clothing_choice(story=False)})
        for who, code in (('lucia', 'L'), ('jason', 'J')):
            have = items._State(items.guns._inventories(items.fl.Save(out).text(items.SEC))[1][items.NTH[who]], who).have
            story = {int(i, 16) for i, (_, _, w) in G.wanted().items() if w == who}
            self.assertFalse(have & story)                   # no story garment was given
            self.assertTrue({int(i, 16) for i in items.clothing_ids(who, story=False)} <= have)
        st = items.clothing_status(out)
        self.assertEqual(st['lucia']['missing'], sum(1 for _, _, w in G.wanted().values() if w == 'lucia'))


class Page(unittest.TestCase):
    def test_bulk_buttons_leave_story_out(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("const wdBulkOK = e => S.wd.story || !e.tg.includes('story');", js)
        add_all = re.search(r'function wdAddAll\(.*?\n  \}\n', js, re.S).group(0)
        clothing = re.search(r'function wdAddClothing\(.*?\n  \}\n', js, re.S).group(0)
        self.assertIn('wdBulkOK(e)', add_all)                # Add everything
        self.assertIn('!wdBulkOK(e)', clothing)              # Unlock all clothing for both
        self.assertIn('story: false', js)                    # "Include story items" starts off
        self.assertIn("t === 'story' && e.sn", js)           # the note shows on the Story tag


if __name__ == '__main__':
    unittest.main()
