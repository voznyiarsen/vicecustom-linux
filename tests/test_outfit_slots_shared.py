"""Saved outfits and the Outfit editor share one staged view of the 11 outfit slots (1.51.0, THATDONFC on Discord): each
slot's real number (1 to 11 in the save's order, slot 6 the one the game doesn't list) and what it holds (outfits.read
'outfitSlots'); a slot the Outfit editor empties is free for Saved outfits, and an outfit Saved outfits adds shows as
pending in the Outfit editor (ui/app.js ofSlotPlan); "Add N selected outfits to free slots" adds only ticked outfits and
says why when it can't. On test_outfits' small synthetic save (nothing from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import shutil
import subprocess
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import outfits as O
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parent.parent
NUDIST = 0xe4cdbfa1                                              # a bundled outfit's label (Lucia's Nudist)


class SlotDetails(unittest.TestCase):
    def test_numbers_names_and_garments(self):
        b = T.save(lucia={**T.own_outfit(), 0x563e915a: ([(0x239be3cc, 0x44e21c90)], NUDIST, 1)})
        c = next(x for x in O.read(b)['characters'] if x['key'] == 'lucia')
        sl = c['outfitSlots']
        self.assertEqual([x['number'] for x in sl], list(range(1, 12)))
        self.assertEqual([x['slot'] for x in sl], ['%08x' % s for s in O.OUTFIT_ORDER])
        six = sl[5]
        self.assertEqual((six['slot'], six['listed']), ('a1205245', False))      # slot 6: the one the game doesn't list
        own = next(x for x in sl if x['slot'] == 'e251a9c6')
        self.assertEqual((own['label'], own['labelName'], own['flag'], own['empty']), ('cbe62f7c', 'Outfit', 0, False))
        self.assertEqual(own['kits'], [{'id': g, 'state': '44e21c90'} for g in T.OWN])
        nud = next(x for x in sl if x['slot'] == '563e915a')
        self.assertEqual((nud['labelName'], nud['flag'], nud['kits']), ('Nudist', 1, [{'id': '239be3cc', 'state': '44e21c90'}]))
        empty = next(x for x in sl if x['slot'] == '6d89bedc')
        self.assertEqual((empty['empty'], empty['label'], empty['labelName'], empty['kits']), (True, '00000000', None, []))

    def test_label_names(self):
        self.assertEqual(O.label_name(O.OUTFIT_LABEL), 'Outfit')
        self.assertEqual(O.label_name(0x62131f35), 'Prologue')
        self.assertIsNone(O.label_name(0x12345678))


def block(app, start, end):
    a = app.index(start)
    return app[a:app.index(end, a)]


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class SharedView(unittest.TestCase):
    """ofSlotPlan, run in Node with the page's helpers stubbed: Saved outfits' draft and the Outfit editor's together."""

    def plan(self, scenario):
        app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        code = block(app, '  function ofSlotPlan(file, who) {', '  const ofRoom = ')
        script = r"""
const SLOTS = ['563e915a', '6d89bedc', '880274e1', '9c0b9d3b', '9dc7a0b3', 'a1205245', 'b8a05664', 'ca6379ea', 'e251a9c6', 'fd375f91', 'fefd631d'];
const sc = """ + json.dumps(scenario) + r""";
const C = {problem: null, outfits: sc.outfits.map(id => ({id, garments: []})),
  outfitSlots: SLOTS.map((slot, i) => ({slot, number: i + 1, empty: !sc.full.includes(slot), listed: slot !== 'a1205245', kits: []}))};
const ofChar = () => C, ofLimit = () => 10, draftOf = () => ({outfitEditor: {lucia: {slots: sc.oe}}});
const ofPicks = () => sc.add, ofClears = () => sc.clear, ofPlaces = () => sc.place;
const ofAuto = () => C.outfits.filter(o => sc.add.includes(o.id) && !sc.place[o.id]);
""" + code + r"""
const p = ofSlotPlan('f', 'lucia');
console.log(JSON.stringify({used: p.used, room: p.room, filled: p.filled, rows: p.rows.map(r => [r.number, r.by, r.outfit, r.occupied])}));
"""
        r = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)






class Wiring(unittest.TestCase):
    def setUp(self):
        self.app = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')






if __name__ == '__main__':
    unittest.main()
