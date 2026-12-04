"""Lucia's story hairstyles (engine/storyhair.py), on small synthetic saves shaped as the game writes the characters'
SavedOutfits records (nothing here comes from a real save). Her hair is two kits, a style at catalogue slot 68146fbf
and a colour at c428c925, in each of her game records; the edit swaps the style's KitName (and with colour 'story' the
colour's) in every one of them, and nothing else: not Jason, not a saved outfit, not another section."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import os
import re
import unittest

import synth
import featurelib as fl
import hairdata
import money as M
import player as P
import savedit
import storyhair as H

BASE = 0x44e21c90
SHIRT = M.joaat('garment_s01_tanktopcasual_fr1_000_028')
STYLE, COLOUR = 0xae3555cf, 0x42a9a6b5                  # a catalogue (barber) style and colour of Lucia's, at their slots
OTHER_STYLE = 0xdeea2f5c                                 # another catalogue style of hers
J_STYLE, J_COLOUR = 0xcce8414e, 0xca00e972               # Jason's hair, which must never change
WAVES, BRAID, PONYTAIL, STORY_COLOUR = 0xa187dec1, 0x6680f06e, 0xc3705dc9, 0xb9691420
OUTFIT_SLOT = 0x9dc7a0b3                                 # one of the 11 saved-outfit slots
GAME_RECORDS = (0x3db5f65a, 0x13cbed55, 0x2750d0b2, 0xa714bf1a)


def record(slot, kits, label=0, state=BASE):
    return {'$key': '0x%08x' % slot,
            P.K_KITS: [{P.K_KIT: {'$data': '0x%08x' % k}, P.K_KIT_STATE: {'$data': '0x%08x' % (state if k in (STYLE, COLOUR, OTHER_STYLE) else BASE)}} for k in kits],
            '$0x890aca98': [], '$0xce95106e': {'$data': '0x%08x' % label}, '$0xd690d968': 0}


def entry(who, records):
    return {'$key': '0x%08x' % P.OUTFIT_KEY[who], P.K_SAVED: records, P.K_ACTIVE: {'$data': '0x9d26590d'}}


def lucia_records(style=STYLE, colour=COLOUR, state=BASE, extra=None):
    """Her four game records with hair (as the owner's saves have them), one without, and a named saved outfit that
    lists a hair kit of its own."""
    recs = [record(s, [SHIRT] + ([colour] if colour else []) + ([style] if style else []), state=state) for s in GAME_RECORDS]
    recs.append(record(0x1116fccb, [SHIRT]))
    recs.append(record(OUTFIT_SLOT, [SHIRT, PONYTAIL, STORY_COLOUR], label=0x845ad609))
    for i, kits in (extra or {}).items():
        recs[i] = record(GAME_RECORDS[i], kits, state=state)
    return recs


def save(lucia=None, jason=None):
    jason = jason if jason is not None else [record(s, [J_COLOUR, J_STYLE]) for s in GAME_RECORDS[:3]]
    looks = synth.code_section(P.LOOKS, {P.K_OUTFITS: [entry('jason', jason), entry('lucia', lucia if lucia is not None else lucia_records())]})
    other = synth.code_section(P.CHAR, {'$0x12345678': [1, 2, 3]})
    return synth.container([(P.CHAR, other), (P.LOOKS, looks)])


def kits_of(b, who):
    """{record slot: [KitName ints]} of one character."""
    doc = json.loads(fl.Save(b).text(P.LOOKS))
    e = next(x for x in doc[fl.CODE][fl.key(P.LOOKS)][P.K_OUTFITS] if x['$key'] == '0x%08x' % P.OUTFIT_KEY[who])
    return {int(r['$key'], 16): [int(k[P.K_KIT]['$data'], 16) for k in r[P.K_KITS]] for r in e[P.K_SAVED]}


def token_swap(b, swaps):
    """The PS5-tested method, done by hand: each old KitName token replaced by the new one in Lucia's game records only."""
    s = fl.Save(b)
    t = s.text(P.LOOKS)
    at = t.index(b'"$key":"0x%08x"' % P.OUTFIT_KEY['lucia'])
    stop = t.index(b'"$key":"0x%08x"' % OUTFIT_SLOT, at)
    mid = t[at:stop]
    for old, new in swaps.items():
        mid = mid.replace(b'{"$0x65121749":{"$data":"0x%08x"}' % old, b'{"$0x65121749":{"$data":"0x%08x"}' % new)
    s.set_text(P.LOOKS, t[:at] + mid + t[stop:])
    return s.build()


class Read(unittest.TestCase):
    def test_current_hair_and_styles(self):
        r = H.read(save())
        c, = r['characters']
        self.assertEqual((c['key'], c['style'], c['colour'], c['records'], c['problem']), ('lucia', '%08x' % STYLE, '%08x' % COLOUR, 4, None))
        self.assertEqual([x['id'] for x in r['styles']], ['a187dec1', '6680f06e', '15a16cb0', '45cbd48b', 'f7d5f3de',
                                                      'a1d959d6', 'afbc682d', '1b4a8b04', 'c3705dc9'])
        self.assertEqual([x['tested'] for x in r['styles']], [True] * 4 + [False] * 5)   # PS5: the first four (3-4 Dec 2026)
        self.assertEqual(r['storyColour'], 'b9691420')

    def test_a_story_style_is_named(self):
        c, = H.read(save(lucia_records(style=WAVES, colour=STORY_COLOUR)))['characters']
        self.assertEqual((c['styleName'], c['colourName']), ('Chapter 2 waves', 'Story dark'))

    def test_no_hair_is_a_problem_not_an_error(self):
        c, = H.read(save(lucia_records(style=None, colour=None)))['characters']
        self.assertEqual((c['problem'], c['records']), ('no_hair', 0))


class Apply(unittest.TestCase):
    def test_swaps_style_and_colour_in_every_record(self):
        b = save()
        out, log = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        for s in GAME_RECORDS:
            self.assertEqual(k[s], [SHIRT, STORY_COLOUR, WAVES], '%08x' % s)
        self.assertEqual([x['label'] for x in log], ['Story hairstyle (Lucia)', 'Story hair colour (Lucia)'])
        self.assertEqual((log[0]['from'], log[0]['to'], log[0]['records']), ('Bob, wavy (shoulder length), style 6', 'Chapter 2 waves', 4))
        self.assertEqual(log[1]['from'], 'Blonde Balayage 001')

    def test_only_those_tokens_change(self):
        b = save()
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        self.assertEqual(out, token_swap(b, {STYLE: WAVES, COLOUR: STORY_COLOUR}))   # the PS5-tested result, byte for byte
        self.assertEqual(len(out), len(b))
        diff = [i for i, (x, y) in enumerate(zip(b, out)) if x != y]
        self.assertTrue(diff)
        self.assertLessEqual(len(diff), 8 * 2 * len(GAME_RECORDS))
        s0, s1 = fl.Save(b), fl.Save(out)
        self.assertEqual(s0.text(P.CHAR), s1.text(P.CHAR))                               # the other section as it was
        self.assertEqual(kits_of(out, 'jason'), kits_of(b, 'jason'))                      # Jason's hair as it was
        self.assertEqual(kits_of(out, 'lucia')[OUTFIT_SLOT], [SHIRT, PONYTAIL, STORY_COLOUR])   # the saved outfit as it was
        self.assertEqual(kits_of(out, 'lucia')[0x1116fccb], [SHIRT])

    def test_keep_colour(self):
        out, log = H.apply(save(), {'lucia': {'style': '6680f06e', 'colour': 'keep'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s], [SHIRT, COLOUR, BRAID])
        self.assertEqual(len(log), 1)

    def test_colour_defaults_to_keep(self):
        a, _ = H.apply(save(), {'lucia': {'style': '6680f06e'}})
        b, _ = H.apply(save(), {'lucia': {'style': '6680f06e', 'colour': 'keep'}})
        self.assertEqual(a, b)

    def test_found_by_slot_whatever_the_old_kit(self):
        # one record with another barber style, one with a story style: each record's style kit is found and swapped
        b = save(lucia_records(extra={1: [SHIRT, COLOUR, OTHER_STYLE], 2: [WAVES, SHIRT, STORY_COLOUR]}))
        out, log = H.apply(b, {'lucia': {'style': '45cbd48b', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        self.assertEqual(k[GAME_RECORDS[1]], [SHIRT, STORY_COLOUR, 0x45cbd48b])
        self.assertEqual(k[GAME_RECORDS[2]], [0x45cbd48b, SHIRT, STORY_COLOUR])
        self.assertEqual(log[0]['from'], 'Bob, straight (shoulder length), style 11; Bob, wavy (shoulder length), style 6; Chapter 2 waves')

    def test_idempotent(self):
        edit = {'lucia': {'style': 'a187dec1', 'colour': 'story'}}
        once, _ = H.apply(save(), edit)
        twice, log = H.apply(once, edit)
        self.assertEqual(twice, once)
        self.assertEqual(log, [])

    def test_the_menu_captured_styles(self):
        for h in (0xf7d5f3de, 0xa1d959d6, 0xafbc682d, 0x1b4a8b04):
            with self.subTest(style='%08x' % h):
                b = save()
                out, _ = H.apply(b, {'lucia': {'style': '%08x' % h, 'colour': 'keep'}})
                self.assertEqual(out, token_swap(b, {STYLE: h}))

    def test_back_to_the_default_ponytail(self):
        out, _ = H.apply(save(lucia_records(style=WAVES, colour=STORY_COLOUR)), {'lucia': {'style': 'c3705dc9', 'colour': 'keep'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s], [SHIRT, STORY_COLOUR, PONYTAIL])

    def test_through_the_save_pipeline(self):
        b = save()
        out, log = savedit.apply(b, {'storyHair': {'lucia': {'style': '15a16cb0', 'colour': 'story'}}})
        self.assertEqual(out, token_swap(b, {STYLE: 0x15a16cb0, COLOUR: STORY_COLOUR}))
        self.assertEqual({x['what'] for x in log}, {'storyhair'})


class Refused(unittest.TestCase):
    def refused(self, code, b, edit):
        with self.assertRaises(fl.FeatureError) as e:
            H.apply(b, edit)
        self.assertEqual(str(e.exception), code)
        with self.assertRaises(fl.FeatureError) as e:            # and the save pipeline writes nothing either
            savedit.apply(b, {'storyHair': edit})
        self.assertEqual(str(e.exception), code)

    def test_no_hair_kit(self):
        self.refused('no_hair', save(lucia_records(style=None, colour=None)), {'lucia': {'style': 'a187dec1', 'colour': 'keep'}})

    def test_story_colour_without_a_colour_kit(self):
        self.refused('no_hair', save(lucia_records(colour=None)), {'lucia': {'style': 'a187dec1', 'colour': 'story'}})

    def test_only_a_saved_outfit_has_hair(self):
        recs = [r for r in lucia_records(style=None, colour=None)]
        self.refused('no_hair', save(recs), {'lucia': {'style': 'a187dec1'}})

    def test_two_style_kits_in_one_record(self):
        self.refused('hair_layout', save(lucia_records(extra={0: [SHIRT, COLOUR, STYLE, OTHER_STYLE]})), {'lucia': {'style': 'a187dec1'}})

    def test_hair_kit_not_at_base(self):
        self.refused('hair_layout', save(lucia_records(state=0x1e2f0834)), {'lucia': {'style': 'a187dec1'}})

    def test_not_a_story_style(self):
        self.refused('not_offered', save(), {'lucia': {'style': 'deea2f5c'}})

    def test_jason(self):
        self.refused('not_offered', save(), {'jason': {'style': 'a187dec1'}})

    def test_bad_requests(self):
        for edit in ({'lucia': {'style': 'a187dec1', 'colour': 'pink'}}, {'lucia': 'a187dec1'}, {'lucia': {'style': 5}}, ['lucia']):
            with self.subTest(edit=edit), self.assertRaises(fl.FeatureError) as e:
                H.apply(save(), edit)
            self.assertEqual(str(e.exception), 'bad_request')


# A late-story save (Chapter 3 on): the game has given Lucia hair the barber doesn't sell, so the item catalogue doesn't
# list it. These are the kits a game-written save past Chapter 1 holds in her base look record (4 Dec 2026).
LATE_STYLE, LATE_COLOUR = 0xa6beb8f3, 0xfc48b3fd       # 'Hair Ponytail 000 Wavy L08 000', 'Brown Light 000'
LATE_BODY, LATE_NAILS = 0x4f23a9d1, 0xe2c5d158         # her body type and nails, which must never change
BOB, LILAC = 0x9ab945d0, 0x0e566bda                   # her story bob groom_s01_hairbob_fr1_001_wavy_l05_f03_000, 'Lilac 000'
LATE_SAVE = '/home/helm/projects/gta-6-save/saves/SARC0005'


def late_records():
    """Her look records as a late-story save has them: the colour and style apart, with her nails and body type between."""
    recs = [record(s, [SHIRT, LATE_NAILS, LATE_COLOUR, LATE_BODY, LATE_STYLE]) for s in GAME_RECORDS[:2]]
    recs.append(record(0x1116fccb, [SHIRT]))
    recs.append(record(OUTFIT_SLOT, [SHIRT, PONYTAIL, STORY_COLOUR], label=0x845ad609))
    return recs


class LateStory(unittest.TestCase):
    def test_late_story_hair_is_found(self):
        c, = H.read(save(late_records()))['characters']
        self.assertEqual((c['style'], c['colour'], c['records'], c['problem']), ('a6beb8f3', 'fc48b3fd', 2, None))
        # named, not shown as a hash (1.49.0: hairdata.NAMES)
        self.assertEqual((c['styleName'], c['colourName']), ('Ponytail, wavy (long), style 0', 'Brown Light 000'))
        self.assertEqual(c['names'], {'a6beb8f3': 'Ponytail, wavy (long), style 0', 'fc48b3fd': 'Brown Light 000'})

    def test_story_bob_and_lilac_are_named(self):
        c, = H.read(save(lucia_records(extra={0: [SHIRT, LILAC, BOB]})))['characters']
        self.assertEqual((c['styleName'], c['colourName']), ('Bob, wavy (chin length), style 1, fringe 3', 'Lilac 000'))

    def test_late_story_swap(self):
        b = save(late_records())
        out, log = H.apply(b, {'lucia': {'style': '6680f06e', 'colour': 'story'}})
        k = kits_of(out, 'lucia')
        for s in GAME_RECORDS[:2]:
            self.assertEqual(k[s], [SHIRT, LATE_NAILS, STORY_COLOUR, LATE_BODY, BRAID])
        self.assertEqual(out, token_swap(b, {LATE_STYLE: BRAID, LATE_COLOUR: STORY_COLOUR}))
        self.assertEqual((log[0]['from'], log[1]['from']), ('Ponytail, wavy (long), style 0', 'Brown Light 000'))
        self.assertEqual(H.apply(out, {'lucia': {'style': '6680f06e', 'colour': 'story'}})[0], out)

    def test_base_record_hair_the_catalogue_doesnt_know(self):
        # 1.48.0 showed the other records' barber bob as her hair and changed only them; now each record is found
        b = save(lucia_records(extra={0: [SHIRT, LILAC, BOB]}))
        c, = H.read(b)['characters']
        self.assertEqual((c['style'], c['colour'], c['records']), ('9ab945d0', '0e566bda', 4))
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        for s in GAME_RECORDS:
            self.assertEqual(kits_of(out, 'lucia')[s][-2:], [STORY_COLOUR, WAVES], '%08x' % s)

    def test_jason_shaped_colours_in_one_record_are_refused(self):
        # beard and brow colours share the hair colours' names; two in one of her records is not a layout to guess at
        self.refused = Refused.refused.__get__(self)
        self.refused('hair_layout', save(lucia_records(extra={0: [SHIRT, COLOUR, LATE_COLOUR, STYLE]})), {'lucia': {'style': 'a187dec1'}})

    @unittest.skipUnless(os.path.exists(LATE_SAVE), "the late-story save is not on this machine")
    def test_real_late_story_save(self):
        b = open(LATE_SAVE, 'rb').read()
        c, = H.read(b)['characters']
        self.assertEqual((c['style'], c['colour'], c['problem']), ('a6beb8f3', 'fc48b3fd', None))
        self.assertEqual((c['styleName'], c['colourName']), ('Ponytail, wavy (long), style 0', 'Brown Light 000'))
        self.assertEqual(c['names']['a6beb8f3'], 'Ponytail, wavy (long), style 0')
        out, _ = H.apply(b, {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        c, = H.read(out)['characters']
        self.assertEqual((c['style'], c['colour']), ('a187dec1', 'b9691420'))


class Names(unittest.TestCase):
    """hairdata.NAMES (tools/gen_hairnames.py): a readable name for every hair kit storyhair can find."""
    def test_every_kit_is_named(self):
        self.assertEqual(set(hairdata.NAMES), {'%08x' % h for h in hairdata.STYLES | hairdata.COLOURS})
        for x, n in hairdata.NAMES.items():
            self.assertTrue(isinstance(n, str) and n == n.strip() and '0x' not in n and '\u2014' not in n, x)

    def test_style_names_read_as_type_texture_length_style(self):
        rx = re.compile(r"[A-Z][a-z]+( [a-z]+)?, (straight|wavy|curly|braided|twisted) \((shaved|very short|short|ear length|"
                        r"chin length|shoulder length|collarbone length|long|very long)\), style \d+(, fringe \d)?(, variant \d+)?"
                        r"( \([^)]+\))?")
        story = {i for i, _, _, _ in H.STYLES}
        for h in hairdata.STYLES:
            x = '%08x' % h
            if x not in story:
                self.assertRegex(hairdata.NAMES[x], rx)
        self.assertEqual(hairdata.NAMES['ae3555cf'], 'Bob, wavy (shoulder length), style 6')   # groom_s01_hairbob_fr1_006_wavy_l06_000
        self.assertEqual(hairdata.NAMES['79c71a69'], 'Cornrows, braided (collarbone length), style 4 (Cooties)')

    def test_colour_names_are_the_games_labels(self):
        for h in hairdata.COLOURS:
            self.assertRegex(hairdata.NAMES['%08x' % h], r'^[A-Z][a-z]+( [A-Z][a-z]+)? \d{3}$')

    def test_name_order(self):
        self.assertEqual(H.name(WAVES), 'Chapter 2 waves')                 # a story style keeps its own name
        self.assertEqual(H.name(STORY_COLOUR), 'Story dark')
        self.assertEqual(H.name(LATE_STYLE), 'Ponytail, wavy (long), style 0')
        self.assertIsNone(H.name(SHIRT))

    def test_names_decide_nothing(self):
        # display only: with no names at all, the same kits are found and the same bytes written
        b = save(late_records())
        edit = {'lucia': {'style': '6680f06e', 'colour': 'story'}}
        want = H.apply(b, edit)[0]
        old = hairdata.NAMES
        try:
            hairdata.NAMES = {}
            c, = H.read(b)['characters']
            self.assertEqual((c['style'], c['colour'], c['styleName'], c['names']), ('a6beb8f3', 'fc48b3fd', None, {}))
            out, log = H.apply(b, edit)
            self.assertEqual(out, want)
            self.assertEqual((log[0]['from'], log[1]['from']), ('a6beb8f3', 'fc48b3fd'))
        finally:
            hairdata.NAMES = old


class App(unittest.TestCase):
    def test_patch_edits_and_summary(self):
        import app
        edits = app.patch_edits({'storyHair': {'lucia': {'style': 'a187dec1', 'colour': 'story'}}})
        self.assertEqual(edits['storyHair'], {'lucia': {'style': 'a187dec1', 'colour': 'story'}})
        with self.assertRaises(ValueError):
            app.patch_edits({'storyHair': ['lucia']})
        _, log = savedit.apply(save(), edits)
        self.assertEqual([c['label'] for c in app.summarize(log)], ['Story hairstyle (Lucia)', 'Story hair colour (Lucia)'])


if __name__ == '__main__':
    unittest.main()
