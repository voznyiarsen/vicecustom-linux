"""Tattoo rows and the Remove button (ririlicious.png, Discord #issues, 7 Dec 2026, Save Garage 1.54.0 on a PS5: "i tried
the remove button in the editor but nothing happens"). Her "Why the salon may be stuck" listed 18 of Lucia's tattoos
as "unlisted: <id> at tattoos, not in the catalogue (the Remove button takes it out)", and pressing Remove left every
one. The button never takes out a tattoo the catalogue doesn't list (a character owns many tattoos in a game-written
save: story, reward and parlour ones), so the line was wrong: such a row is now 'tattoo_left', said as the button
leaving it, and a save that only holds the game's own tattoos no longer reads as unusual."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import os
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import itemcatalog
import items
import money as M
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANY = '/home/helm/projects/gta-6-save/saves/SARC0000 (2)'      # Lucia 17 tattoos, Jason 16, game-written
# one of the tattoos in her report: Lucia's "Fast Life" (Outline), a parlour tattoo the catalogue doesn't list
FAST_LIFE = '7535b8e4'
assert int(FAST_LIFE, 16) not in items.ITEMS


def _swap_item(b, old_hex, new_hex):
    s = fl.Save(b)
    t = s.text(M.SEC_INV)
    old, new = str(int(old_hex, 16)).encode(), str(int(new_hex, 16)).encode()
    assert t.count(old) == 1, old_hex
    s.set_text(M.SEC_INV, t.replace(old, new))
    return s.build()


def _tattoo_rows(b, who='lucia'):
    return items.salon_report(b)['characters'][who]['slots'].get('%08x' % items.TATTOO_SLOT, [])


class ReportSaysTheButtonLeavesIt(unittest.TestCase):
    """A synthetic save with one of Lucia's parlour tattoos the catalogue doesn't list, owned as the game owns one."""

    def setUp(self):
        cat = next(e['id'] for e in itemcatalog.ITEMS if e['k'] == 'tattoo' and 'L' in e['c'])
        b = savedit.apply(T.save(lucia_owned=T.OWN), {'items': {'add': [{'owner': 'lucia', 'item': cat}]}})[0]
        self.b = _swap_item(b, cat, FAST_LIFE)

    def test_flag_is_tattoo_left_not_unlisted(self):
        flags = items.salon_report(self.b)['characters']['lucia']['flags']
        self.assertIn({'flag': 'tattoo_left', 'slot': '1e13e02c', 'item': FAST_LIFE}, flags)
        self.assertFalse([f for f in flags if f['flag'] == 'unlisted' and f['item'] == FAST_LIFE])

    def test_the_button_really_leaves_it(self):
        rows = _tattoo_rows(self.b)
        self.assertEqual([(r['item'], r['listed'], r['removable']) for r in rows], [(FAST_LIFE, False, False)])
        st = items.removable_status(self.b)['lucia']
        self.assertNotIn(FAST_LIFE, st['items'])
        out, _ = items.remove(self.b, {'remove': items.remove_choice(self.b, 'lucia')['remove']})
        self.assertEqual([r['item'] for r in _tattoo_rows(out)], [FAST_LIFE])


@unittest.skipUnless(os.path.exists(MANY), 'needs the game-written save SARC0000 (2)')
class GameWrittenTattoos(unittest.TestCase):
    """Lucia's 17 tattoos in a game-written save: none in the catalogue, none 'unlisted', each left by the button."""

    def test_no_line_says_the_button_takes_a_tattoo_out(self):
        b = open(MANY, 'rb').read()
        rep = items.salon_report(b)['characters']['lucia']
        rows = _tattoo_rows(b)
        self.assertEqual(len(rows), 17)
        self.assertFalse([f for f in rep['flags'] if f['flag'] == 'unlisted' and f['slot'] == '1e13e02c'])
        self.assertEqual(sorted(f['item'] for f in rep['flags'] if f['flag'] == 'tattoo_left'),
                         sorted(r['item'] for r in rows))


class PageLine(unittest.TestCase):
    """The page's Show details text: a tattoo_left line never says the button takes it out, and the flag doesn't make
    a save of the game's own tattoos look unusual."""

    def setUp(self):
        self.js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_tattoo_left_line(self):
        m = re.search(r"tattoo_left: f => `([^`]*)`", self.js)
        self.assertIsNotNone(m)
        self.assertIn('the Remove button leaves it', m.group(1))
        self.assertNotIn('takes it out', m.group(1))

    def test_not_counted_as_odd(self):
        self.assertIn("f.flag !== 'worn_not_owned' && f.flag !== 'tattoo_left'", self.js)


if __name__ == '__main__':
    unittest.main()
