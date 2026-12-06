"""The send-back's save crypto end to end (1.51.0): every scenario of tests/sendback_sim.py (a fake GarlicSaves and a fake
backup service as HTTP servers on 127.0.0.1, the engine's own Garlic, RelayCrypto and FailoverGarlic through curl) ends
with exactly one correct result, or a clear error, within its time bound, and the backup service is never sent more
than one request at a time, nor anything at all when the user switched it off. Nothing goes to a network."""
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sendback_sim as sim

SCALE = 40
IMAGE = 'sdimg_SAVEDATASARC0000'


@unittest.skipUnless(shutil.which('curl'), 'needs curl, as the engine does')
class SendBack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = sim.load_engine(Path(__file__).resolve().parents[1] / 'engine')

    def scenario(self, name):
        what, sc, allowed, bound = sim.SCENARIOS[name]
        r = sim.Sim(self.engine, sc, SCALE).run()
        with self.subTest(name):
            self.assertIn(r['outcome'], allowed, '%s: %s' % (what, r))
            self.assertLessEqual(r['seconds'], bound, '%s: %s' % (what, r))
            # exactly one result, the right one (sim.Sim checks it is one of the two images and a save image), or none
            self.assertEqual(r['files'], [IMAGE] if r['outcome'] in ('garlic', 'backup') else [], r)
            self.assertLessEqual(r['relay_max_at_once'], 1, r)
        return r

    def test_fast(self):
        r = self.scenario('fast')
        self.assertEqual((r['relay_posts'], r['relay_status']), (0, 0))       # the backup isn't even asked

    def test_slow_queue(self):
        r = self.scenario('slow_queue')
        self.assertEqual(r['garlic_results'], 0)                                # GarlicSaves' result is never fetched

    def test_long_queue_position(self):
        self.assertLess(self.scenario('long_queue_position')['seconds'], 25)

    def test_stuck(self):
        self.scenario('stuck')

    def test_5xx(self):
        self.scenario('5xx')

    def test_5xx_once(self):
        self.scenario('5xx_once')

    def test_timeout(self):
        self.scenario('timeout')

    def test_wrong_result(self):
        self.scenario('wrong_result')

    def test_relay_busy(self):
        self.assertEqual(self.scenario('relay_busy')['relay_posts'], 0)        # busy: nothing sent to it

    def test_relay_429(self):
        self.assertLessEqual(self.scenario('relay_429')['relay_posts'], 1)

    def test_relay_down(self):
        self.scenario('relay_down')

    def test_relay_without_status(self):
        self.scenario('relay_old')

    def test_opted_out(self):
        r = self.scenario('opted_out')
        self.assertEqual((r['relay_posts'], r['relay_status']), (0, 0))       # not even its status is asked

    def test_cancel(self):
        self.scenario('cancel')

    def test_submit_hang(self):
        self.scenario('submit_hang')

    def test_garlicsaves_down(self):
        self.scenario('garlic_down')

    def test_the_next_save_in_an_outage_goes_to_the_backup_first(self):
        r = self.scenario('outage_next_save')
        self.assertEqual(r['again']['outcome'], 'backup', r)
        self.assertLess(r['again']['seconds'], 15, r)                         # no wait for GarlicSaves to fail again

    def test_both_at_once(self):
        for _ in range(3):
            self.scenario('both_at_once')


if __name__ == '__main__':
    unittest.main()
