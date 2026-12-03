"""outfits: the nine saved outfits of Lucia's and seven of Jason's captured with the Leonida mod menu and tested on a PS5
(src 'leonida'), and
where an outfit goes now that there are more outfits than outfit slots: its own slot when that is empty, else the first
other empty outfit slot, or the slot the player names ('place'), with the record's text exactly the source record's but
for its slot key; never twice, never into one of the 20 game slots, and the same edit again changing nothing. On
test_outfits' small synthetic save (nothing here comes from a real save), plus, when it is on this machine, the very
save the PS5 test loaded (each bundled record compared with it byte for byte)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import copyedits
import featurelib as fl
import money as M
import outfitdata as D
import outfits as O
import savedit
import test_outfits as T

J = M.joaat
TESTED = '/home/helm/projects/gta-6-save/research_scratch/leonida/v6/SARC0000'   # the save the owner's PS5 listed them from
LEONIDA = [o for o in D.OUTFITS if o['src'] == 'leonida' and o['who'] == 'lucia']
JASON = [o for o in D.OUTFITS if o['src'] == 'leonida' and o['who'] == 'jason']
# slot: (label, the game's text for it, the mission id the label is the joaat of, where one is known)
WANT = {'9c0b9d3b': ('30005f6d', 'Jumpsuit', None), '9dc7a0b3': ('845ad609', 'Mall Rats', 'csc_drt_mall'),
        'b8a05664': ('45a85dea', 'The AudaCity', None), '880274e1': ('62131f35', 'Prologue', 'int_prolo'),
        '6d89bedc': ('62131f35', 'Prologue', 'int_prolo'), '563e915a': ('d1e3e73e', "Dealer's Choice", 'clb_deal'),
        'ca6379ea': ('050f6e37', 'Operation Savage Glory', 'coa_ship'), 'e251a9c6': ('e9816d77', 'The Cartel Heist', 'ban_final'),
        'fd375f91': ('5f04e6e1', 'Bird in the Hand', 'coa_helis')}
# Jason's seven, tested on the owner's PS5 on 3 Dec 2026: slot: (label, the game's text for it, kits)
WANT_J = {'6d89bedc': ('e9816d77', 'The Cartel Heist', 13), '880274e1': ('37108ffc', 'VCIA Takedown', 8),
          '9c0b9d3b': ('30005f6d', 'Jumpsuit', 8), '9dc7a0b3': ('050f6e37', 'Operation Savage Glory', 10),
          'b8a05664': ('0ce5d246', 'Soldier', 19), 'ca6379ea': ('6d7920f8', 'Police', 16),
          'fd375f91': ('5f04e6e1', 'Bird in the Hand', 11)}
BODY = 23                                                       # the body/appearance items a captured look starts with


def rec(b, who, slot):
    t = fl.Save(b).text(O.SEC)
    return t[slice(*O._layout(t)[who][slot])]


def game_slots(b):
    """Both characters' 20 game-slot records, as bytes."""
    t = fl.Save(b).text(O.SEC)
    sp = O._layout(t)
    return {(w, s): t[slice(*sp[w][s])] for w in sp for s in O.SLOTS if s not in O.OUTFIT_SLOTS}


class Data(unittest.TestCase):
    def test_leonida(self):
        self.assertEqual(len(LEONIDA), 9)
        self.assertEqual({o['slot'] for o in LEONIDA}, set(WANT))
        self.assertNotIn('a1205245', {o['slot'] for o in LEONIDA})                  # the Cartel Heist variant the game hid
        for o in LEONIDA:
            label, name, mission = WANT[o['slot']]
            self.assertEqual((o['who'], o['label'], o['name'], o['flag']), ('lucia', label, name, 0))
            if mission:
                self.assertEqual('%08x' % J(mission), o['label'])                    # the game's own text key
            self.assertTrue(o['id'].startswith('l-') and o['id'].endswith('-ps5'))
            self.assertTrue(0 < len(o['kits']) < BODY)                              # garments only, no captured look
            for g, s in o['kits']:
                e = O.items.ITEMS.get(int(g, 16))
                self.assertTrue(e is None or e['k'] in ('clothing', 'piercing'), g)   # no hair, makeup or face paint
        prologue = sorted((o['slot'], o.get('variant')) for o in LEONIDA if o['name'] == 'Prologue')
        self.assertEqual(prologue, [('6d89bedc', 'hood_down'), ('880274e1', 'hood_up')])
        hoodie = {o['variant']: dict(o['kits'])['eaba8bc0'] for o in LEONIDA if o.get('variant')}
        self.assertEqual(hoodie, {'hood_up': '%08x' % J('hoodup'), 'hood_down': '%08x' % J('hooddown')})
        self.assertTrue(all('variant' not in o for o in D.OUTFITS if o['name'] != 'Prologue'))
        self.assertEqual(O.ORDER['lucia'][-9:], [o['id'] for o in LEONIDA])         # listed after the others: numbers kept
        for g in ('eaba8bc0', '82677fe6'):                                          # their joaat names, for the page
            self.assertEqual('%08x' % J(D.NAMES[g]), g)

    def test_jason(self):
        """Jason's seven: his own slots, the game's labels and names, garments only, ids that clash with no other; the
        pieces that hid an outfit on the PS5 left out."""
        self.assertEqual(len(JASON), 7)
        self.assertEqual({o['slot'] for o in JASON}, set(WANT_J))
        self.assertTrue(set(WANT_J) <= set(D.OUTFIT_SLOTS))
        for o in JASON:
            label, name, n = WANT_J[o['slot']]
            self.assertEqual((o['who'], o['label'], o['name'], o['flag'], len(o['kits'])), ('jason', label, name, 0, n))
            self.assertEqual(o['id'], 'j-%s-ps5' % o['slot'])
            self.assertNotIn('variant', o)
            self.assertTrue(0 < len(o['kits']) < BODY)
            for g, s in o['kits']:
                e = O.items.ITEMS.get(int(g, 16))
                self.assertTrue(e is None or e['k'] in ('clothing', 'piercing'), g)
        self.assertEqual(O.ORDER['jason'][-7:], [o['id'] for o in JASON])          # listed after the others: numbers kept
        kits = {o['name']: [g for g, _ in o['kits']] for o in JASON}
        self.assertNotIn('7b3dc03d', kits['Police'])                                # the camo shorts that hid the sheriff look
        self.assertNotIn('03fc7fc1', kits['Bird in the Hand'])                      # the green vest that hid it
        self.assertNotIn('82c4094b', kits['Bird in the Hand'])                      # the copy with it was hidden
        self.assertIn('960ac1f8', kits['Bird in the Hand'])                         # the headset
        # Jumpsuit, Soldier and Police share a label with one of his bundled outfits, but not the record
        for name in ('Jumpsuit', 'Soldier', 'Police'):
            mine = next(o for o in JASON if o['name'] == name)
            old = next(o for o in D.OUTFITS if o['who'] == 'jason' and o['name'] == name and o['src'] in ('both', 'mega'))
            self.assertEqual(old['label'], mine['label'])
            self.assertNotEqual(O._body(O.outfit_text(old)), O._body(O.outfit_text(mine)))

    @unittest.skipUnless(os.path.exists(TESTED), 'the PS5-tested Leonida save is not on this machine')
    def test_records_are_the_tested_ones(self):
        """Each bundled record is the tested save's record for that slot, byte for byte."""
        b = open(TESTED, 'rb').read()
        for o in LEONIDA:
            self.assertEqual(O.outfit_text(o), rec(b, 'lucia', int(o['slot'], 16)), o['id'])
        self.assertTrue(all(x['state'] == 'has' for x in T.chars(b)['lucia']['outfits'] if x['src'] == 'leonida'))


class Leonida(unittest.TestCase):
    def test_nine_write_exactly(self):
        """On a save with every outfit slot empty the nine go into their own slots, each the source record byte for
        byte; nothing else in the section changes; again changes nothing."""
        b = T.save()
        out, log = savedit.apply(b, {'outfits': {'lucia': [o['id'] for o in LEONIDA]}})
        t0, t1 = fl.Save(b).text(O.SEC), fl.Save(out).text(O.SEC)
        want = t0
        sp = O._layout(t0)['lucia']
        for a, z, new in sorted(((sp[int(o['slot'], 16)] + (O.outfit_text(o),)) for o in LEONIDA), key=lambda x: -x[0]):
            want = want[:a] + new + want[z:]
        self.assertEqual(t1, want)
        lo = next(x for x in log if x['what'] == 'outfits')
        self.assertEqual((lo['to'], lo['outfits'], lo['slots']), (9, [o['id'] for o in LEONIDA], [o['slot'] for o in LEONIDA]))
        c = T.chars(out)['lucia']
        self.assertEqual((c['free'], c['inUse']), (2, 9))
        st = {o['id']: (o['state'], o['at']) for o in c['outfits']}
        self.assertTrue(all(st[o['id']] == ('has', o['slot']) for o in LEONIDA))
        self.assertTrue(all(x['tested'] == (x['src'] == 'leonida') for x in c['outfits']))
        self.assertEqual(savedit.apply(out, {'outfits': {'lucia': [o['id'] for o in LEONIDA]}}), (out, []))
        self.assertEqual(game_slots(out), game_slots(b))

    def test_into_other_empty_slots(self):
        """With the bundled outfits in their slots, the nine go into the slots left, in the save's slot order, each the
        source record with only its key changed."""
        b, _ = O.apply(T.save(), {'lucia': ['l-563e915a', 'l-6d89bedc', 'l-880274e1', 'l-9c0b9d3b', 'l-9dc7a0b3', 'l-a1205245',
                                            'l-b8a05664']})
        left = [s for s in O.OUTFIT_ORDER if rec(b, 'lucia', s) == O.empty_text(s)]
        self.assertEqual(['%08x' % s for s in left], ['ca6379ea', 'e251a9c6', 'fd375f91', 'fefd631d'])
        out, log = O.apply(b, {'lucia': 'all'})
        lo = next(x for x in log if x['what'] == 'outfits')
        # own slot first (the bundled Officer XXX, Nudist, Nudist and Police: their slots are the free ones), then none left
        self.assertEqual(lo['outfits'], ['l-ca6379ea', 'l-e251a9c6', 'l-fd375f91', 'l-fefd631d'])
        # the nine alone: the three whose own slot is free go there, byte for byte; the first of the others (Jumpsuit)
        # into the one slot left, with only its key changed; the other five find none
        out, log = O.apply(b, {'lucia': [o['id'] for o in LEONIDA]})
        lo = next(x for x in log if x['what'] == 'outfits')
        by = {o['id']: o for o in LEONIDA}
        placed = dict(zip(lo['outfits'], lo['slots']))
        self.assertEqual(placed, {'l-9c0b9d3b-ps5': 'fefd631d', 'l-ca6379ea-ps5': 'ca6379ea', 'l-e251a9c6-ps5': 'e251a9c6',
                                  'l-fd375f91-ps5': 'fd375f91'})
        for i, s in placed.items():
            r = rec(out, 'lucia', int(s, 16))
            self.assertEqual(r, O.outfit_text(by[i], int(s, 16)))
            self.assertEqual(O._body(r), O._body(O.outfit_text(by[i])))
            self.assertEqual(json.loads(r)['$key'], '0x' + s)
            if s == by[i]['slot']:
                self.assertEqual(r, O.outfit_text(by[i]))                       # in its own slot: the source record itself
        c = T.chars(out)['lucia']
        self.assertEqual(c['free'], 0)
        self.assertEqual([x['state'] for x in c['outfits'] if x['src'] == 'leonida'],
                         ['has'] + ['slot_in_use'] * 5 + ['has'] * 3)
        self.assertEqual({x['slot']: x['has'] for x in c['outfitSlots'] if x['slot'] in ('ca6379ea', 'fefd631d')},
                         {'ca6379ea': 'l-ca6379ea-ps5', 'fefd631d': 'l-9c0b9d3b-ps5'})
        self.assertEqual(O.apply(out, {'lucia': [o['id'] for o in LEONIDA]}), (out, []))     # again: nothing
        self.assertEqual(game_slots(out), game_slots(b))

    def test_place_replaces_a_chosen_slot(self):
        """'place' puts an outfit into the slot the player names: a slot being cleared (a replace), or an empty one."""
        full = T.save(lucia=T.full_outfits(), lucia_owned=T.OWN)
        bird = next(o for o in LEONIDA if o['name'] == 'Bird in the Hand')
        self.assertEqual(next(x for x in T.chars(full)['lucia']['outfits'] if x['id'] == bird['id'])['state'], 'slot_in_use')
        choice = {'lucia': {'add': [bird['id']], 'clear': ['9c0b9d3b'], 'place': {bird['id']: '9c0b9d3b'}}}
        out, log = savedit.apply(full, {'outfits': choice})
        self.assertEqual(rec(out, 'lucia', 0x9c0b9d3b), O.outfit_text(bird, 0x9c0b9d3b))
        t0, t1 = fl.Save(full).text(O.SEC), fl.Save(out).text(O.SEC)
        a, z = O._layout(t0)['lucia'][0x9c0b9d3b]
        self.assertEqual(t1, t0[:a] + O.outfit_text(bird, 0x9c0b9d3b) + t0[z:])   # exactly that one record changed
        self.assertEqual([(x['label'], x['slots']) for x in log if x['what'] == 'outfits'], [('Saved outfits added (Lucia)', ['9c0b9d3b'])])
        self.assertEqual(savedit.apply(out, {'outfits': choice}), (out, []))      # the same replace again: nothing
        # into an empty slot that isn't the first one (and not its own)
        b = T.save()
        out2, log2 = O.apply(b, {'lucia': {'add': [bird['id']], 'place': {bird['id']: 'fefd631d'}}})
        self.assertEqual(rec(out2, 'lucia', 0xfefd631d), O.outfit_text(bird, 0xfefd631d))
        self.assertEqual(rec(out2, 'lucia', int(bird['slot'], 16)), O.empty_text(int(bird['slot'], 16)))
        # a slot in use that isn't being cleared: skipped, nothing written
        self.assertEqual(O.apply(full, {'lucia': {'add': [bird['id']], 'place': {bird['id']: '9c0b9d3b'}}}), (full, []))
        # the chosen slot isn't given to another outfit, and the others still find their own or a free slot
        out3, log3 = O.apply(b, {'lucia': {'add': [bird['id'], 'l-563e915a'], 'place': {bird['id']: '563e915a'}}})
        lo = next(x for x in log3 if x['what'] == 'outfits')
        self.assertEqual(dict(zip(lo['outfits'], lo['slots'])), {'l-563e915a': '6d89bedc', bird['id']: '563e915a'})

    def test_moved_outfit_counts_as_in_the_save(self):
        """An outfit in another slot than its own is 'has' there; adding it, or 'all', never writes it twice; clearing
        that slot and adding it puts it back in its own slot when that is free."""
        b = T.save()
        jump = LEONIDA[0]
        out, _ = O.apply(b, {'lucia': {'add': [jump['id']], 'place': {jump['id']: 'fefd631d'}}})
        x = next(x for x in T.chars(out)['lucia']['outfits'] if x['id'] == jump['id'])
        self.assertEqual((x['state'], x['at']), ('has', 'fefd631d'))
        self.assertEqual(O.apply(out, {'lucia': [jump['id']]}), (out, []))
        allout, _ = O.apply(out, {'lucia': 'all'})
        t = fl.Save(allout).text(O.SEC)
        self.assertEqual(t.count(O._body(O.outfit_text(jump))), 1)
        back, _ = O.apply(out, {'lucia': {'add': [jump['id']], 'clear': ['fefd631d']}})
        self.assertEqual(rec(back, 'lucia', 0x9c0b9d3b), O.outfit_text(jump))
        self.assertEqual(rec(back, 'lucia', 0xfefd631d), O.empty_text(0xfefd631d))

    def test_jason_seven_write_exactly(self):
        """On a save with every outfit slot empty Jason's seven go into their own slots, each the source record byte for
        byte, tagged tested; nothing else changes; again changes nothing; Lucia's slots untouched."""
        b = T.save()
        ids = [o['id'] for o in JASON]
        out, log = savedit.apply(b, {'outfits': {'jason': ids}})
        t0, t1 = fl.Save(b).text(O.SEC), fl.Save(out).text(O.SEC)
        want = t0
        sp = O._layout(t0)['jason']
        for a, z, new in sorted(((sp[int(o['slot'], 16)] + (O.outfit_text(o),)) for o in JASON), key=lambda x: -x[0]):
            want = want[:a] + new + want[z:]
        self.assertEqual(t1, want)
        lo = next(x for x in log if x['what'] == 'outfits')
        self.assertEqual((lo['to'], lo['outfits'], lo['slots']), (7, ids, [o['slot'] for o in JASON]))
        c = T.chars(out)
        self.assertEqual((c['jason']['free'], c['jason']['inUse'], c['lucia']['free']), (4, 7, 11))
        st = {o['id']: (o['state'], o['at'], o['tested']) for o in c['jason']['outfits']}
        self.assertTrue(all(st[o['id']] == ('has', o['slot'], True) for o in JASON))
        self.assertTrue(all(x['tested'] == (x['src'] == 'leonida') for x in c['jason']['outfits']))
        self.assertEqual(savedit.apply(out, {'outfits': {'jason': ids}}), (out, []))
        self.assertEqual(game_slots(out), game_slots(b))

    def test_jason_into_other_empty_slots(self):
        """With seven of his bundled outfits in their slots, Police and Bird in the Hand take their own free slots, the
        first others in order take the two slots left (only the key changed), and the rest find none."""
        b, _ = O.apply(T.save(), {'jason': ['j-563e915a', 'j-6d89bedc', 'j-880274e1', 'j-9c0b9d3b', 'j-9dc7a0b3', 'j-a1205245',
                                            'j-b8a05664']})
        left = [s for s in O.OUTFIT_ORDER if rec(b, 'jason', s) == O.empty_text(s)]
        self.assertEqual(['%08x' % s for s in left], ['ca6379ea', 'e251a9c6', 'fd375f91', 'fefd631d'])
        out, log = O.apply(b, {'jason': [o['id'] for o in JASON]})
        lo = next(x for x in log if x['what'] == 'outfits')
        placed = dict(zip(lo['outfits'], lo['slots']))
        self.assertEqual(placed, {'j-ca6379ea-ps5': 'ca6379ea', 'j-fd375f91-ps5': 'fd375f91', 'j-6d89bedc-ps5': 'e251a9c6',
                                  'j-880274e1-ps5': 'fefd631d'})
        by = {o['id']: o for o in JASON}
        for i, s in placed.items():
            self.assertEqual(rec(out, 'jason', int(s, 16)), O.outfit_text(by[i], int(s, 16)))
        c = T.chars(out)['jason']
        self.assertEqual(c['free'], 0)
        self.assertEqual([x['state'] for x in c['outfits'] if x['src'] == 'leonida'], ['has'] * 2 + ['slot_in_use'] * 3 + ['has'] * 2)
        self.assertEqual(O.apply(out, {'jason': [o['id'] for o in JASON]}), (out, []))      # again: nothing
        self.assertEqual(game_slots(out), game_slots(b))

    def test_jason_replace(self):
        """On a save with every one of Jason's outfit slots in use, the tested Soldier replaces the slot the player
        clears, and only that record changes."""
        full = T.save(jason=T.full_outfits())
        soldier = next(o for o in JASON if o['name'] == 'Soldier')
        self.assertEqual(next(x for x in T.chars(full)['jason']['outfits'] if x['id'] == soldier['id'])['state'], 'slot_in_use')
        choice = {'jason': {'add': [soldier['id']], 'clear': ['a1205245'], 'place': {soldier['id']: 'a1205245'}}}
        out, log = savedit.apply(full, {'outfits': choice})
        t0, t1 = fl.Save(full).text(O.SEC), fl.Save(out).text(O.SEC)
        a, z = O._layout(t0)['jason'][0xa1205245]
        self.assertEqual(t1, t0[:a] + O.outfit_text(soldier, 0xa1205245) + t0[z:])
        self.assertEqual(savedit.apply(out, {'outfits': choice}), (out, []))

    def test_place_refusals(self):
        b = T.save()
        i = LEONIDA[0]['id']
        for bad in ({'lucia': {'add': [i], 'place': ['9c0b9d3b']}}, {'lucia': {'add': [i], 'place': {i: 5}}},
                    {'lucia': {'add': [i], 'place': {i: 'zzzzzzzz'}}}, {'lucia': {'place': {i: '9c0b9d3b'}}},
                    {'lucia': {'add': [i, 'l-563e915a'], 'place': {i: '9c0b9d3b', 'l-563e915a': '9c0b9d3b'}}},
                    {'lucia': {'add': [i], 'place': {'l-563e915a': '9c0b9d3b'}}}):
            self.assertEqual(T.code(lambda: O.apply(b, bad)), 'bad_request', bad)
        self.assertEqual(T.code(lambda: O.apply(b, {'lucia': {'add': [i], 'place': {i: '1116fccb'}}})), 'not_offered')   # a game slot
        self.assertEqual(T.code(lambda: O.apply(b, {'jason': [i]})), 'not_offered')       # Lucia's outfit, not Jason's
        self.assertEqual(T.code(lambda: O.apply(b, {'lucia': [JASON[0]['id']]})), 'not_offered')   # and the other way

    def test_copy_takes_what_fits(self):
        """copyedits keeps as many outfits as the other save has empty slots; places and clears stay behind."""
        dst = T.save(lucia=T.full_outfits(), lucia_owned=T.OWN)
        skipped = []
        self.assertEqual(copyedits._outfits(dst, {'lucia': [o['id'] for o in LEONIDA]}, skipped), {})
        self.assertEqual(skipped, [{'part': 'outfits', 'label': 'Saved outfits (Lucia)', 'why': 'slot_in_use', 'count': 9}])
        skipped = []
        two = T.save(lucia={s: v for s, v in T.full_outfits().items() if s not in (0x563e915a, 0x6d89bedc)}, lucia_owned=T.OWN)
        self.assertEqual(copyedits._outfits(two, {'lucia': {'add': 'all', 'place': {LEONIDA[0]['id']: '9c0b9d3b'}}}, skipped),
                         {'lucia': ['l-563e915a', 'l-6d89bedc']})


if __name__ == '__main__':
    unittest.main()
