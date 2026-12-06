"""Fix the inventory (engine/invrepair.py, Wardrobe and gear, 1.49.0): an inventory another tool left with a row written
twice, exactly alike, or an Items entry listed twice is repaired by keeping the first and taking out the copies; any
other broken rule is named and left alone. Synthetic saves (test_consumables' inventories, nothing from a real save),
plus, when the owner's save is on this computer, copies made in it and taken out again."""
import copy
import os
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth
import featurelib as fl
import guns
import invrepair as R
import money as M
import savedit
import test_consumables as tc

REAL = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'


def build(lucia_inv, jason_inv=None):
    invs = [lucia_inv, jason_inv or tc.inventory('jason', {tc.ADRENALINE: 1})]
    txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(M.SEC_INV, txt), (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


def clean():
    return tc.inventory('lucia', {tc.ZOMBIX: 2, tc.CIGARETTES: 40})


def copy_row(inv, pos, items=True):
    """The main list's row pos written again at the end, as a tool that copies a row would (Items listing it too)."""
    inv = copy.deepcopy(inv)
    m = inv[M.K_MAIN]
    for k, v in m.items():
        vals = v if isinstance(v, list) else v['$data']
        vals.append(vals[pos])
    if items:
        inv[M.K_ITEMS]['$data'].append(((len(m[M.K_GUID]['$data']) - 1) << 4) | 1)
    return inv


def repeat_item(inv, i):
    inv = copy.deepcopy(inv)
    inv[M.K_ITEMS]['$data'].insert(i + 1, inv[M.K_ITEMS]['$data'][i])
    return inv


def lucia(b):
    return fl.payload(fl.Save(b).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS][0]


def state(b, who='lucia'):
    return next(c for c in R.read(b)['characters'] if c['key'] == who)


class Read(unittest.TestCase):
    def test_clean(self):
        c = state(build(clean()))
        self.assertEqual((c['state'], c['problems'], c['changes']), ('ok', {}, None))

    def test_a_row_written_twice(self):
        c = state(build(copy_row(clean(), 3)))
        self.assertEqual((c['state'], c['problems'], c['changes']), ('repairable', {'duplicate_rows': 1}, {'rows': 1, 'items': 0}))

    def test_an_item_listed_twice(self):
        c = state(build(repeat_item(clean(), 2)))
        self.assertEqual((c['state'], c['problems']), ('repairable', {'items_listed_twice': 1}))

    def test_the_wardrobe_refuses_it_until_repaired(self):
        import items
        r = items.read(build(repeat_item(clean(), 2)))
        self.assertEqual(r['characters'][0]['problem'], 'inventory_damaged')

    def test_others_are_named_not_repaired(self):
        inv = copy_row(clean(), 3)
        inv[M.K_MAIN][M.K_QTY]['$data'][-1] += 1                    # the copy differs now: one GUID, two rows
        c = state(build(inv))
        self.assertEqual((c['state'], c['problems']), ('damaged', {'guid_twice': 1}))
        inv = clean()
        inv[M.K_ITEMS]['$data'].append((40 << 4) | 1)               # an entry with no row
        self.assertEqual(state(build(inv))['problems'], {'items_unknown': 1})
        inv = clean()
        inv[M.K_ITEMS]['$data'].pop(1)                              # a row Items doesn't list
        self.assertEqual(state(build(inv))['problems'], {'items_missing': 1})
        inv = clean()
        inv[M.K_PARENTS]['$data'].append(12345)                     # a parent entry with nothing under it
        self.assertEqual(state(build(inv))['problems'], {'parent_unused': 1})
        inv = clean()
        inv[M.K_MAIN][M.K_PARENT]['$data'][2] = 9                   # a parent index outside ParentGuids
        self.assertEqual(state(build(inv))['problems'], {'parent_dangling': 1})
        inv = clean()
        inv[M.K_PARENTS]['$data'].append(inv[M.K_PARENTS]['$data'][0])
        self.assertIn('parents_twice', state(build(inv))['problems'])


class Apply(unittest.TestCase):
    def test_copy_taken_out_the_first_kept(self):
        b = build(copy_row(clean(), 3))
        out, log = R.apply(b, {'characters': ['lucia']})
        self.assertEqual(lucia(out), lucia(build(clean())))         # exactly the inventory before the copy
        self.assertEqual(state(out)['state'], 'ok')
        self.assertEqual((log[0]['rows'], log[0]['items'], log[0]['experimental']), (1, 0, True))
        guns._view(lucia(out), 'lucia')                             # every rule kept

    def test_a_copy_in_the_middle_renumbers_items(self):
        inv = copy_row(clean(), 1)
        # move the copy's Items entry to the front, then repeat an entry: both repaired, the order of the rest kept
        it = inv[M.K_ITEMS]['$data']
        it.insert(0, it.pop())
        inv = repeat_item(inv, 3)
        b = build(inv)
        self.assertEqual(state(b)['problems'], {'duplicate_rows': 1, 'items_listed_twice': 1})
        out, _ = R.apply(b, {'characters': ['lucia']})
        self.assertEqual(lucia(out), lucia(build(clean())))

    def test_only_the_named_character_and_only_the_inventory(self):
        b = build(repeat_item(clean(), 2), repeat_item(tc.inventory('jason', {tc.ADRENALINE: 1}), 1))
        out, _ = R.apply(b, {'characters': ['lucia']})
        inv0, inv1 = (fl.payload(fl.Save(x).text(M.SEC_INV), M.SEC_INV)[guns.K_INVS] for x in (b, out))
        self.assertEqual(inv1[1], inv0[1])
        self.assertEqual(state(out, 'jason')['state'], 'repairable')
        self.assertEqual(fl.Save(out).text(M.SEC_STAT), fl.Save(b).text(M.SEC_STAT))
        both, _ = R.apply(b, {'characters': ['jason', 'lucia']})
        self.assertEqual([c['state'] for c in R.read(both)['characters']], ['ok', 'ok'])

    def test_refused(self):
        def code(b, choice):
            with self.assertRaises(fl.FeatureError) as e:
                R.apply(b, choice)
            return str(e.exception)
        self.assertEqual(code(build(clean()), {'characters': ['lucia']}), 'inventory_ok')
        inv = copy_row(clean(), 3)
        inv[M.K_ITEMS]['$data'].append((40 << 4) | 1)               # a copied row and an entry with no row
        self.assertEqual(state(build(inv))['state'], 'damaged')
        self.assertEqual(code(build(inv), {'characters': ['lucia']}), 'not_repairable')
        for bad in ({}, {'characters': []}, {'characters': ['niko']}, {'characters': 'lucia'}, ['lucia']):
            self.assertEqual(code(build(clean()), bad), 'bad_request')

    def test_through_the_save_pipeline_with_another_edit(self):
        b = build(repeat_item(clean(), 2))
        with self.assertRaises(savedit.SaveError) as e:
            savedit.apply(b, {'consumables': {'lucia': 'all'}})
        self.assertEqual(str(e.exception), 'inventory_damaged')
        out, log = savedit.apply(b, {'fixInventory': {'characters': ['lucia']}, 'consumables': {'lucia': 'all'}})
        self.assertEqual(log[0]['feature'], 'invrepair')
        self.assertEqual(state(out)['state'], 'ok')
        import app
        self.assertEqual(app.patch_edits({'fixInventory': {'characters': ['lucia']}})['fixInventory'], {'characters': ['lucia']})
        self.assertIn('Inventory fixed (Lucia)', [c['label'] for c in app.summarize(log)])


@unittest.skipUnless(os.path.isfile(REAL), "the owner's decrypted save is not on this computer")
class RealSave(unittest.TestCase):
    def test_copies_made_in_a_game_save_are_taken_out_again(self):
        import garage
        b = open(REAL, 'rb').read()
        for nth, who in ((0, 'lucia'), (1, 'jason')):
            s = fl.Save(b)
            t = s.text(M.SEC_INV)
            a_invs, _ = fl.walk(t, fl.CODE, fl.key(M.SEC_INV), guns.K_INVS)
            mem = {k: (vs, ve) for k, vs, ve in fl.members(t, fl.elements(t, a_invs)[nth][0])}
            edits = []
            for _k, cvs, cve in fl.members(t, mem[guns.LISTS[3]][0]):     # the wardrobe list's first row, written again
                (s0, s1), toks, _ = garage._col_span(t, cvs, cve)
                n = len(toks)
                edits.append((s0, s1, b','.join(toks + [toks[0]])))
            (s0, s1), toks, _ = garage._col_span(t, *mem[M.K_ITEMS])
            edits.append((s0, s1, b','.join(list(toks[:5]) + [toks[4]] + list(toks[5:]) + [b'%d' % ((n << 4) | 4)])))
            for s0, s1, new in sorted(edits, key=lambda e: -e[0]):
                t = t[:s0] + new + t[s1:]
            s.set_text(M.SEC_INV, t)
            bad = s.build()
            self.assertEqual(state(bad, who)['problems'], {'duplicate_rows': 1, 'items_listed_twice': 1})
            out, _ = R.apply(bad, {'characters': [who]})
            self.assertEqual(fl.Save(out).text(M.SEC_INV), fl.Save(b).text(M.SEC_INV))   # the game's text, byte for byte



class PageSavesAFixAlone(unittest.TestCase):
    """The page's Save edits: "Fix the inventory" staged on its own is an edit to save, not "no edits" (the button did
    nothing on a save whose only edit was the fix: the release-1.49.0 UI pass)."""

    def test_save_does_not_treat_a_fix_as_no_edits(self):
        app = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        body = app.split('  function saveCurrentSlot(checked = false) {\n', 1)[1].split('\n  }\n', 1)[0]
        none = next(line for line in body.split('\n') if 'const none =' in line)
        self.assertIn('!d.fixInventory', none)


if __name__ == '__main__':
    unittest.main()
