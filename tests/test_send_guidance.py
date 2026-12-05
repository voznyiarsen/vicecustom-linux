"""1.51.0: the Send back step says up front what most failed send-backs came down to (the PS5 power button, a GTA VI save
still on the PS5 when it stops at "0 of N files", sending more than User data), and once the save is back it says which
save to load, warns when the Autosave was edited and warns about PS Plus auto-sync. Static checks on ui/app.js and the
12 translations; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = [json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))]

MUSTS = ['Before you send', 'Send User data only.',
         'When the PS5 asks what to transfer, tick User data and nothing else.', 'Stopped at {0} of {1} files?',
         'Your GTA VI saves are still on the PS5. Delete them on the PS5 first, then send again.']
LOAD = ['Load one of the saves you edited', 'Load the save you edited', 'Pick it from Load Game in the game’s menu.',
        'Continue loads the Autosave, not a manual save.', 'You edited the Autosave.',
        'Load it with Continue before you load anything else. If you load another save first, the game autosaves over it and your edits are gone.',
        'Turn off PS Plus auto-sync for GTA VI.',
        'If it’s on, it can replace this save with the older copy in cloud storage, and your edits are gone.']


def body(name):
    i = JS.index(name)
    return JS[i:JS.index('`;\n', i)]


class SendGuidance(unittest.TestCase):
    def test_musts_come_before_the_steps(self):
        view = JS[JS.index('function viewSend()'):JS.index('const stallSlot')]
        self.assertLess(view.index('sendMusts(total)'), view.index('<ol class="how">', view.index('sendMusts(total)')))
        musts = body('const sendMusts')
        for text in MUSTS:
            self.assertIn(text.replace('{0} of {1}', '0 of ${total}'), musts)
        self.assertIn('${NO_POWER}', musts)
        self.assertIn('${NO_POWER_WHY}', musts)

    def test_said_once_on_the_screen(self):
        # merged with fixc's job-box hints: the musts box goes while an upload runs or the PS5 stopped before any file,
        # where the job box has the power-button callout and the delete steps; the steps list doesn't repeat it
        view = JS[JS.index('function viewSend()'):JS.index('const stallSlot')]
        self.assertIn("${uploading || NO_FILES.includes(job.hint) ? '' : sendMusts(total)}", view)
        self.assertIn("const uploading = job.kind === 'upload' && job.status === 'running';", view)
        self.assertNotIn('${NO_POWER}', view)
        self.assertNotIn('Send User data only.', view)
        stall = JS[JS.index('function renderStall()'):JS.index('function renderJob()')]
        self.assertNotIn('NO_POWER', stall)

    def test_done_names_the_save_and_warns(self):
        view = JS[JS.index('function viewSend()'):JS.index('const stallSlot')]
        done = view[view.index('if (done)'):view.index('if (!st.readyToUpload')]
        self.assertIn('${loadGuide(st)}', done)
        guide = body('function loadGuide(st)')
        for text in LOAD:
            self.assertIn(text, guide)
        self.assertIn('x.modified', guide)                 # only the saves that were edited
        self.assertIn("label(x) === 'Autosave'", guide)    # the Autosave warning only when it was edited
        self.assertIn('saved(x.savedAt)', guide)          # its save time, as Load Game lists it

    def test_every_text_in_every_language(self):
        self.assertEqual(len(LANGS), 12)
        units = MUSTS + LOAD + ['Your GTA VI saves are still on the PS5.', 'Delete them on the PS5 first, then send again.',
                                'Load it with Continue before you load anything else.',
                                'If you load another save first, the game autosaves over it and your edits are gone.']
        for text in units:
            self.assertNotIn('—', text)
            for d in LANGS:
                self.assertTrue(d.get(text), text)
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])))


if __name__ == '__main__':
    unittest.main()
