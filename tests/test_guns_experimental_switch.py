"""Adding guns is experimental (1.53.0). PS5 test of 6 Dec 2026, round 2: none of the guns Save Garage added showed up in
the weapon wheel. Every way the page adds a gun row the character doesn't have (the offered list, More guns, Copy guns,
the guns of Everything, weapons in Wardrobe and gear) waits for an Experimental switch; ammo, and finishes and parts for
guns a character owns, don't. The switch helper runs here under Node with a stand-in localStorage."""
import json
import pathlib
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on the path)
import guns
from test_guns_copy_recipes import make_save

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / 'ui' / 'app.js'
LINE = 'Added guns don’t show up in the game’s weapon wheel yet on a PS5. Finishes, ammo and parts for guns you already own still work.'
TEXTS = [LINE, 'Everything: every finish and part',
         'Add guns a character doesn’t have (they don’t show up in the game’s weapon wheel yet):',
         'Adds guns a character doesn’t have yet, each with the kit and default parts the game gives a gun you buy. Only guns '
         'whose parts Save Garage has seen the game write are offered, and nothing a character already has is changed. Each '
         'gun takes a few inventory slots, up to {0} in all.']


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


NODE = r"""
const store = {};
globalThis.localStorage = {getItem: k => k in store ? store[k] : null, setItem: (k, v) => { store[k] = String(v); }};
const S = {gunsExp: null, drafts: {}};
const draftOf = f => S.drafts[f] ||= {guns: {}};
%s
%s
const out = {};
out.off = gunsExpOn('a');
S.drafts.b = {guns: {experimental: {jason: ['62315124']}}};
out.withPicks = gunsExpOn('b');
S.drafts.c = {guns: {variants: {lucia: 'all'}, mods: {lucia: 'all'}, discover: true}};
out.armoryOnly = gunsExpOn('c');
gunsExpSet(true); S.gunsExp = null;                  // the page loads again
out.kept = gunsExpOn('a');
console.log(JSON.stringify(out));
"""


class Engine(unittest.TestCase):
    def test_read_says_adding_doesnt_work_yet(self):
        self.assertFalse(guns.ADD_WORKING)
        self.assertIs(guns.read(make_save())['addWorking'], False)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text(encoding='utf-8')

    def test_the_line(self):
        self.assertIn("const GUNS_EXP_LINE = '%s';" % LINE, self.js)

    def test_gun_adds_wait_for_the_switch(self):
        sec = cut(self.js, '  function gunsSection(s, d) {', '\n  // ---- legendary weapons')
        self.assertIn("riskTag('experimental')", sec)
        self.assertNotIn('show up in the loadout', sec)
        self.assertIn('data-guns-exp', sec)
        self.assertIn("const adds = expOn ? `<div class=\"fields\">${rows}</div>${copySection}${expSection}` : '';", sec)
        self.assertIn('${legendary}${armory}', sec)                     # finishes, parts and discovery stay
        done = cut(self.js, "    if (a === 'guns-complete' || a === 'guns-complete-clear') {", "    if (a === 'guns-all'")
        self.assertIn('gunsExpOn(s.file)', done)
        wd = cut(self.js, '  function wdOffered(', '\n  // a weapon variant')
        self.assertIn('if (!wdExp() && !wdPicks(file, who).some(', wd)

    @unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
    def test_switch(self):
        helpers = cut(self.js, '  const gunPicksOf = ', '\n  // the armory switches')
        sw = cut(self.js, "  const GUNS_EXP_KEY = ", "\n  // the armory switches")
        helpers = helpers.replace(sw, '')
        out = json.loads(subprocess.run(['node', '-e', NODE % (helpers, sw)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, {'off': False, 'withPicks': True, 'armoryOnly': False, 'kept': True})

    def test_translated(self):
        for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text('utf-8'))
            for t in TEXTS:
                self.assertTrue(d.get(t), (f.name, t[:40]))
                self.assertNotIn('—', d[t])


if __name__ == '__main__':
    unittest.main()
