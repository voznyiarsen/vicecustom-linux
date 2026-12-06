"""No Paws Clause in the Missed events panel (socialposts, 1.50.0). Detection on the shapes the saves show (killed:
the four ScriptContentPersistent bools or the police article; rescued: Int 222ce3c0 and the furry account's post
43eb0f17, neither killed sign; met with no outcome sign: Int 222ce3c0 alone; never met: none of them), the 1.49.0 bug where a killed save read "probably done" because of the
generic article 91a0570c, the experimental re-offer (exactly the five keys leave ScriptContentPersistent, every other
byte of the save stays), its refusals and the read-back. Synthetic saves first (no player data), then the owner's and
other players' saves when they are on this machine (read only)."""
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import json
import unittest

import synth
import featurelib as fl
import savedit
import socialposts as S
from test_missables import (chapter_tags, social_with, tags_section, news_section, completion_section,
                            KILL_ARTICLE, DONE_ARTICLE, KILL_POST, events)
from test_socialposts import COLLAB, slot

KILLED = [(0x2831d744, False), (0x2cd19999, True), (0x170620f5, True), (0xaa20df6a, True)]   # the game's order
MET = 0x222ce3c0
FIVE = ['222ce3c0', '170620f5', '2831d744', '2cd19999', 'aa20df6a']


def gp_section(bools=(), ints=(), filler=True):
    """ScriptContentPersistent c5c89169 laid out as the game writes it: the empty lists, GlobalPersistentIntData
    0924889d, the two one-entry placeholder lists, GlobalPersistentBoolData 7e28a2a9, the vector and guid lists. With
    filler, unrelated entries around the given ones (3eeac45c = -1 right before 222ce3c0, as in every save)."""
    def row(h, v):
        return '{"$0x6098a50e":{"$data":"0x%08x"},"$0xf4e53011":%s}' % (h, json.dumps(v))
    ints = ([(0x158f035c, 8), (0x3eeac45c, -1)] if filler else []) + list(ints) + ([(0x73b48f89, 19)] if filler else [])
    bools = ([(0x68ff6a35, False), (0x1b81b212, True)] if filler else []) + list(bools) + ([(0x247feca8, True)] if filler else [])
    inner = ('{"$0xa9539d28":[],"$0xe9cc961a":[],"$0x0dc96cf9":[],"$0x0924889d":[%s],'
             '"$0x0b11582f":[{"$0x6098a50e":{"$data":"0x00000000"},"$0xf4e53011":0}],'
             '"$0xd2542122":[{"$0x6098a50e":{"$data":"0x00000000"},"$0xf4e53011":0.0}],"$0x7e28a2a9":[%s],'
             '"$0xa4618110":[{"$0x6098a50e":{"$data":"0xe48e6e21"},"$0xf4e53011":{"$x":3.0,"$y":0.0,"$z":0.0}}],'
             '"$0xd67c4a3d":[{"$0x6098a50e":{"$data":"0x00000000"},"$0xf4e53011":{"$data":"00000000-0000-0000-0000-000000000000"}}]}'
             % (','.join(row(h, v) for h, v in ints), ','.join(row(h, v) for h, v in bools)))
    return ('{"$0x24d043f2":{"$0xc5c89169":{"$0x45a134ec":%s}}}' % inner).encode()


def save(bools=(), ints=(), articles=(), posts=(), ch=(5, 4), records=None, filler=True, gp=True, collab=0):
    secs = [(S.SEC, social_with((COLLAB, collab), [(150 + i, p, 0) for i, p in enumerate(posts)])),
            (S.SEC_TAGS, tags_section(chapter_tags(*ch))), (S.SEC_NEWS, news_section(articles))]
    if gp:
        secs.append((S.SEC_SCP, gp_section(bools, ints, filler)))
    if records is not None:
        secs.append((S.SEC_COMPLETION, completion_section(records)))
    return synth.container(secs)


def np(b):
    return events(b)['noPawsClause']


def killed(**kw):
    """The shape of every killed save we have: the four bools, 222ce3c0, the article and the post (and the generic
    late-game article, as in the End of the Road save)."""
    kw.setdefault('articles', [DONE_ARTICLE, KILL_ARTICLE])
    return save(bools=KILLED, ints=[(MET, 0)], posts=[KILL_POST], **kw)


def others(b):
    s = fl.Save(b)
    return {e[0]: t for e, t in zip(s.ents, s.secs) if e[0] != S.SEC_SCP}


_WAS = S.NOPAWS_REOFFER


def setUpModule():
    """The re-offer is withdrawn in 1.52.0 (a PS5 showed it doesn't re-arm the encounter); its mechanics stay tested."""
    S.NOPAWS_REOFFER = True


def tearDownModule():
    S.NOPAWS_REOFFER = _WAS


class Detect(unittest.TestCase):
    def test_the_killed_signature_reads_missed_not_probably_done(self):
        # the 1.49.0 bug: this shape read 'done_likely' because 91a0570c was a 'done' rule checked before 'missed'
        ev = np(killed())
        self.assertEqual((ev['state'], ev['evidence']), ('missed', ['bools', '170620f5/2831d744/2cd19999/aa20df6a']))
        self.assertEqual((ev['canReoffer'], ev['alreadyOn'], ev['status'], ev['remove']), (True, False, 'experimental', FIVE))

    def test_each_sign_alone_reads_missed(self):
        self.assertEqual(np(save(bools=KILLED, ints=[(MET, 0)]))['evidence'][0], 'bools')
        self.assertEqual(np(save(ints=[(MET, 0)], articles=[KILL_ARTICLE]))['evidence'], ['article', 'ed837404'])
        for b in (save(bools=KILLED), save(ints=[(MET, 0)], articles=[KILL_ARTICLE])):
            self.assertEqual((np(b)['state'], np(b)['canReoffer']), ('missed', True))

    def test_the_bools_count_only_with_the_killed_values(self):
        self.assertEqual(np(save(bools=KILLED[:3], ints=[(MET, 0)]))['state'], 'done')
        self.assertEqual(np(save(bools=[(0x2831d744, True)] + KILLED[1:], ints=[(MET, 0)]))['state'], 'done')

    def test_met_but_not_killed_is_done(self):
        for v in (0, -862726045):                     # 0 or a hash-like value, as the saves have it
            ev = np(save(ints=[(MET, v)], articles=[DONE_ARTICLE]))
            self.assertEqual((ev['state'], ev['evidence'], ev['canReoffer'], ev['reason']),
                             ('done', ['int', '222ce3c0'], False, 'not_missed'))

    def test_the_rescued_signature_reads_done(self):
        # the first rescued save (events-research 2c), as its shape: 222ce3c0 = 0 after 3eeac45c = -1 (the filler),
        # the cop-car post in the furry account's slot, no killed bools, no police article. 1.50.0's first build read
        # it as missed because of the post, and offered the re-offer.
        b = save(ints=[(MET, 0)], posts=[KILL_POST])
        ev = np(b)
        self.assertEqual((ev['state'], ev['evidence'], ev['canReoffer'], ev['alreadyOn'], ev['remove']),
                         ('done', ['int', '222ce3c0'], False, False, []))
        self.assertEqual(np(save(posts=[KILL_POST]))['evidence'], ['post', '43eb0f17'])   # the post alone: met too
        for x in (b, save(posts=[KILL_POST])):
            with self.assertRaises(fl.FeatureError) as e:
                S.apply(x, {'noPawsClause': True})
            self.assertEqual(str(e.exception), 'event_not_missed')

    def test_never_met(self):
        self.assertEqual((np(save())['state'], np(save())['canReoffer']), ('open', False))
        self.assertEqual(np(save(ch=(3, 2)))['state'], 'open')
        self.assertEqual(np(save(ch=(2, 1)))['state'], 'not_reached')
        self.assertEqual(np(save(articles=[DONE_ARTICLE]))['state'], 'open')

    def test_missed_without_the_section_cannot_be_offered(self):
        ev = np(save(articles=[KILL_ARTICLE], gp=False))
        self.assertEqual((ev['state'], ev['canReoffer'], ev['reason']), ('missed', False, 'layout'))


class Reoffer(unittest.TestCase):
    def test_exactly_the_five_entries_leave_the_section(self):
        b = killed(records=[0x0aabbf63])
        nb, log = S.apply(b, {'noPawsClause': True})
        self.assertEqual(others(nb), others(b))                       # every other section byte for byte
        old = fl.Save(b).text(S.SEC_SCP)
        want = old
        for h, v in [(MET, 0)] + KILLED:                              # the text minus each entry and its comma
            row = b'{"$0x6098a50e":{"$data":"0x%08x"},"$0xf4e53011":%s}' % (h, json.dumps(v).encode())
            self.assertEqual(want.count(b',' + row), 1)
            want = want.replace(b',' + row, b'')
        self.assertEqual(fl.Save(nb).text(S.SEC_SCP), want)
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]['event'], log[0]['removed'], log[0]['section'], log[0]['experimental']),
                         ('noPawsClause', FIVE, 'c5c89169', True))

    def test_leaves_the_article_the_post_and_3eeac45c(self):
        nb, _ = S.apply(killed(), {'noPawsClause': 'remove'})
        s = fl.Save(nb)
        self.assertEqual(S._articles(s), {DONE_ARTICLE, KILL_ARTICLE})
        t = s.text(S.SEC)
        self.assertIn(KILL_POST, {S._post_id(t, x) for x in S._posts(t)[1]})
        bools, ints = S._globals(s)
        self.assertEqual(ints[0x3eeac45c], [-1])
        self.assertFalse(set(S.NP_BOOLS) & set(bools) or MET in ints)
        self.assertEqual(len(bools), 3)                               # the three unrelated bools stay

    def test_the_first_entry_of_a_list_can_go(self):
        b = save(bools=KILLED + [(0x11111111, True)], ints=[(MET, 0), (0x22222222, 5)], articles=[KILL_ARTICLE], filler=False)
        nb, _ = S.apply(b, {'noPawsClause': True})
        d = json.loads(fl.Save(nb).text(S.SEC_SCP))['$0x24d043f2']['$0xc5c89169']['$0x45a134ec']
        self.assertEqual(d['$0x7e28a2a9'], [{'$0x6098a50e': {'$data': '0x11111111'}, '$0xf4e53011': True}])
        self.assertEqual(d['$0x0924889d'], [{'$0x6098a50e': {'$data': '0x22222222'}, '$0xf4e53011': 5}])

    def test_removes_only_the_keys_that_are_there(self):
        nb, log = S.apply(save(bools=KILLED, articles=[KILL_ARTICLE]), {'noPawsClause': True})
        self.assertEqual(log[0]['removed'], FIVE[1:])
        nb, log = S.apply(save(ints=[(MET, 7)], articles=[KILL_ARTICLE], posts=[KILL_POST]), {'noPawsClause': True})
        self.assertEqual(log[0]['removed'], ['222ce3c0'])

    def test_read_back_and_idempotent(self):
        nb, _ = S.apply(killed(), {'noPawsClause': True})
        ev = np(nb)
        # still missed (the article and post stay), nothing left to remove: shown as re-offered, no switch
        self.assertEqual((ev['state'], ev['evidence'], ev['canReoffer'], ev['alreadyOn'], ev['remove']),
                         ('missed', ['article', 'ed837404'], False, True, []))
        self.assertEqual(S.apply(nb, {'noPawsClause': True}), (nb, []))

    def test_with_the_1010_collab_in_one_go_and_through_savedit(self):
        b = killed()
        nb, log = S.apply(b, {'collab1010': 'read', 'noPawsClause': True})
        self.assertEqual(slot(nb), (COLLAB, 1))
        self.assertEqual([x['event'] for x in log], ['collab1010', 'noPawsClause'])
        nb2, _ = savedit.apply(b, {'completion': {'missedEvents': {'noPawsClause': True}}})
        self.assertEqual(fl.Save(nb2).text(S.SEC_SCP), fl.Save(S.apply(b, {'noPawsClause': True})[0]).text(S.SEC_SCP))

    def test_off_changes_nothing(self):
        b = killed()
        self.assertEqual(S.apply(b, {'noPawsClause': False}), (b, []))


class Refusals(unittest.TestCase):
    def refused(self, b, code, val=True):
        with self.assertRaises(fl.FeatureError) as e:
            S.apply(b, {'noPawsClause': val})
        self.assertEqual(str(e.exception), code)

    def test_any_state_but_missed(self):
        self.refused(save(ints=[(MET, 0)], articles=[DONE_ARTICLE]), 'event_not_missed')   # met, not killed
        self.refused(save(ints=[(MET, 0)], posts=[KILL_POST]), 'event_not_missed')          # rescued
        self.refused(save(), 'event_not_missed')                                          # never met
        self.refused(save(ch=(2, 1)), 'event_not_missed')                                 # before Chapter 3
        self.refused(save(bools=KILLED[:3], ints=[(MET, 0)]), 'event_not_missed')         # not the killed record

    def test_shapes_no_save_has(self):
        self.refused(save(bools=KILLED[:3], ints=[(MET, 0)], articles=[KILL_ARTICLE]), 'event_layout')   # three of four
        self.refused(save(bools=[(0x2831d744, True)] + KILLED[1:], articles=[KILL_ARTICLE]), 'event_layout')
        self.refused(save(bools=KILLED, ints=[(MET, 0), (MET, 1)]), 'event_layout')       # 222ce3c0 twice
        self.refused(save(bools=KILLED, ints=[(MET, 'x')]), 'event_layout')               # not an int
        self.refused(save(bools=KILLED, ints=[(MET, 0)], filler=False), 'event_layout')   # a list would be left empty
        self.refused(save(articles=[KILL_ARTICLE], gp=False), 'event_layout')             # no ScriptContentPersistent

    def test_bad_values(self):
        for val in ('read', 'delivered', 1, [True]):
            self.refused(killed(), 'bad_request', val)

    def test_a_refusal_through_savedit_writes_nothing(self):
        with self.assertRaises(fl.FeatureError):
            savedit.apply(save(ints=[(MET, 0)]), {'completion': {'missedEvents': {'noPawsClause': True}}})


# ---------------------------------------------------------------- real saves (read only; skipped when absent)
ROOT = '/home/helm/projects/gta-6-save/'
A = ROOT + 'research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC000%d/SARC000%d'
KILLED_SAVES = {'A2': A % (2, 2), 'A5': A % (5, 5), 'DEC': ROOT + 'research_scratch/newsaves/extracted/DECRYPTED/sdimg_SAVEDATASARC0000/SARC0000',
                'U178': ROOT + 'saves/SARC0000', 'D1': ROOT + 'saves/SARC0001'}
MET_SAVE = ROOT + 'research_scratch/megasave/vic100/dec/sdimg_SAVEDATASARC0000/sdimg_SAVEDATASARC0000/SARC0000'
RESCUED = '/home/helm/sandbox/furry-rescued/sdimg_SAVEDATASARC0001/SARC0001'   # another player's, read only
NEVER = {'A1': A % (1, 1), 'U157': ROOT + 'saves/SARC0000 (2)', 'S5': ROOT + 'saves/SARC0005'}


def load(path):
    with open(path, 'rb') as f:
        return f.read()


class RealSaves(unittest.TestCase):
    def test_every_killed_player_reads_missed(self):
        seen = 0
        for name, p in KILLED_SAVES.items():
            if not os.path.exists(p):
                continue
            seen += 1
            ev = np(load(p))
            self.assertEqual((ev['state'], ev['evidence'][0], ev['canReoffer'], ev['remove']), ('missed', 'bools', True, FIVE), name)
        if not seen:
            self.skipTest('no killed save on this machine')

    def test_met_and_never_met(self):
        if os.path.exists(MET_SAVE):
            self.assertEqual((np(load(MET_SAVE))['state'], np(load(MET_SAVE))['canReoffer']), ('done', False))
        for name, p in NEVER.items():
            if os.path.exists(p):
                self.assertIn(np(load(p))['state'], ('open',), name)

    @unittest.skipUnless(os.path.exists(KILLED_SAVES['D1']), 'the End of the Road save is not on this machine')
    def test_end_of_the_road_save(self):
        b = load(KILLED_SAVES['D1'])
        self.assertEqual(np(b)['state'], 'missed')                    # 1.49.0 said 'done_likely' here
        nb, log = S.apply(b, {'noPawsClause': True})
        self.assertEqual(log[0]['removed'], FIVE)
        self.assertEqual(others(nb), others(b))
        old = json.loads(fl.Save(b).text(S.SEC_SCP))['$0x24d043f2']['$0xc5c89169']['$0x45a134ec']
        new = json.loads(fl.Save(nb).text(S.SEC_SCP))['$0x24d043f2']['$0xc5c89169']['$0x45a134ec']
        self.assertEqual({k for k in old if old[k] != new[k]}, {'$0x0924889d', '$0x7e28a2a9'})
        for k, n in (('$0x0924889d', 1), ('$0x7e28a2a9', 4)):
            self.assertEqual(len(old[k]) - len(new[k]), n)
            self.assertEqual([e for e in old[k] if e['$0x6098a50e']['$data'][2:] not in FIVE], new[k])
        ev = np(nb)
        self.assertEqual((ev['state'], ev['canReoffer'], ev['alreadyOn']), ('missed', False, True))
        self.assertEqual(S.apply(nb, {'noPawsClause': True}), (nb, []))

    @unittest.skipUnless(os.path.exists(RESCUED), 'the rescued save is not on this machine')
    def test_the_rescued_save_reads_done_and_is_refused(self):
        b = load(RESCUED)
        ev = np(b)
        self.assertEqual((ev['state'], ev['canReoffer']), ('done', False))
        with self.assertRaises(fl.FeatureError):
            S.apply(b, {'noPawsClause': True})

    @unittest.skipUnless(os.path.exists(MET_SAVE), 'no met save on this machine')
    def test_met_save_is_refused(self):
        with self.assertRaises(fl.FeatureError):
            S.apply(load(MET_SAVE), {'noPawsClause': True})


class TheWords(unittest.TestCase):
    REPO = pathlib.Path(__file__).resolve().parent.parent
    EN = ['Done in this save: Chase survived the encounter.',
          '“No Paws Clause” is the game’s own name for this encounter (text hash 4e808b50).',
          'Re-offering it removes the five flags the game wrote when the police killed Chase. Nothing else in the save changes: the news article and the furry account’s post stay.',
          'The encounter may come back at night on Miramar Drive in Crosstown. Whether it does, and whether the reward is given again, is unknown.',
          'Re-offered already in this save: the flags the game wrote when the police killed Chase are cleared.',
          'This save doesn’t show this event as missed, so it is left as it is.',
          'This part of the save doesn’t look the way Save Garage expects, so this event is left as it is.']

    def test_the_page_says_it_and_every_language_has_it(self):
        app = (self.REPO / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("exp ? 'experimental'", app)                  # the row's tag: Experimental, not tested on a PS5 yet
        self.assertIn("(b.dataset.kind === 'post' ? 'read' : true)", app)   # the pick the engine takes
        files = sorted((self.REPO / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 12)
        for s in self.EN:
            self.assertIn(s, app)
            self.assertNotIn('—', s)
            for f in files:
                d = json.loads(f.read_text(encoding='utf-8'))
                self.assertTrue(d.get(s), (f.name, s))
                self.assertNotIn('—', d[s])
                if '4e808b50' in s:
                    self.assertIn('4e808b50', d[s])
                    self.assertIn('No Paws Clause', d[s])

    def test_readme(self):
        readme = (self.REPO / 'README.md').read_text(encoding='utf-8')
        self.assertIn('the "No Paws Clause" night encounter on a save where the police killed Chase', readme)
        self.assertIn('Re-offering No Paws Clause isn\'t tested on a PS5 yet', readme)


if __name__ == '__main__':
    unittest.main()
