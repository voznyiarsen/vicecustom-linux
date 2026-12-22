"""Remove Lucia's (or Jason's) hair, make-up and tattoos on a "give everything" save (Discord, 4 Dec 2026: Remove, plus a
Garage change, then save failed with save_not_offered on 1.43.4, 1.47.0 and 1.48.0, and Remove on its own showed no
Save edits).

A tool that gives a character everything leaves the other character's cosmetics in its inventory too: Jason's tattoos
and hairstyles under Lucia, for example. removable_status lists every shop cosmetic a character has, so the Remove
button stages those as well, and items.remove refused them because the catalogue has them for the other character.
Now they are removed with the rest. On the page, a removal alone didn't make the save dirty (its edits key left
removeItems out), so the bar said the edits were saved; that part runs under Node when Node is installed."""
import json
import pathlib
import shutil
import subprocess
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import featurelib as fl
import guns
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]


def ids(kind, code, n):
    """n catalogue items of that kind the catalogue has for that character only."""
    return [e['id'] for e in itemcatalog.ITEMS if e['k'] == kind and e['c'] == code][:n]


def give_everything(b, entries):
    """items.apply with the per-character check off, as a "give everything" tool writes the rows: [(who, item)]."""
    saved = {}
    for _, i in entries:
        c = items.ITEMS[int(i, 16)]
        saved.setdefault(int(i, 16), c['c'])
        c['c'] = 'LJ'
    try:
        return items.apply(b, {'add': [{'owner': w, 'item': i} for w, i in entries]})[0]
    finally:
        for h, code in saved.items():
            items.ITEMS[h]['c'] = code


def refusal(fn):
    try:
        fn()
    except fl.FeatureError as e:
        return str(e), getattr(e, 'detail', None)
    return None


class OtherCharactersCosmetics(unittest.TestCase):
    def setUp(self):
        self.b = T.save(lucia_owned=T.OWN, jason_owned=[e['id'] for e in itemcatalog.ITEMS if e['l'] == 4 and e['c'] == 'J'][:1])
        self.own = ids('hair', 'L', 2) + ids('makeup', 'L', 2)
        self.jasons = ids('tattoo', 'J', 3) + ids('hair', 'J', 2)       # Jason's, given to Lucia
        self.lucias = ids('makeup', 'L', 2)                              # Lucia's, given to Jason
        self.given = give_everything(self.b, [('lucia', i) for i in self.own + self.jasons] + [('jason', i) for i in self.lucias])

    def test_status_lists_them(self):
        st = items.removable_status(self.given)
        self.assertEqual(set(st['lucia']['items']), set(self.own + self.jasons))
        self.assertEqual(set(st['jason']['items']), set(self.lucias))

    def test_the_report_remove_for_each_and_both(self):
        # what the page sends for Remove (Lucia), then Remove (Jason): remove_choice is the button's pick
        for who in ('lucia', 'jason', None):
            out, log = savedit.apply(self.given, {'removeItems': items.remove_choice(self.given, who)})
            st = items.removable_status(out)
            for w in ('lucia', 'jason'):
                self.assertEqual(st[w]['count'], 0 if who in (None, w) else items.removable_status(self.given)[w]['count'], (who, w))
            self.assertTrue(all(x['what'] == 'items' and x.get('removed') for x in log))
        out, _ = savedit.apply(self.given, {'removeItems': items.remove_choice(self.given)})
        self.assertEqual(synth.sections(out)[M.SEC_INV], synth.sections(self.b)[M.SEC_INV])    # byte for byte, as before the gift
        guns._view(guns._inventories(fl.Save(out).text(items.SEC))[1][0], 'lucia')

    def test_still_only_shop_cosmetics(self):
        garment = items.clothing_ids('jason')[0]
        code, detail = refusal(lambda: items.remove(self.given, {'remove': [{'owner': 'lucia', 'item': garment}]}))
        self.assertEqual(code, 'not_offered')
        self.assertIn('0x' + garment.upper(), detail)




if __name__ == '__main__':
    unittest.main()
