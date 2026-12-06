# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""No Paws Clause's re-offer is withdrawn in 1.52.0: a PS5 test (dewrano, about ten in-game nights) showed removing
the five keys doesn't bring the encounter back. A missed save still reads 'missed', but nothing is offered or written."""
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import socialposts as S


class Withdrawn(unittest.TestCase):
    def test_off_by_default(self):
        self.assertFalse(S.NOPAWS_REOFFER)

    def test_missed_save_is_not_offered(self):
        orig = S._nopaws_plan
        S._nopaws_plan = lambda gp: ([0x170620f5], [0x222ce3c0])
        try:
            info = S._nopaws_info({}, 'missed')
        finally:
            S._nopaws_plan = orig
        self.assertFalse(info['canReoffer'])
        self.assertEqual(info['reason'], 'not_working')

    def test_apply_refuses(self):
        orig = S._nopaws_state
        S._nopaws_state = lambda s: ('missed', None, {})
        orig_save = fl.Save
        fl.Save = lambda b: object()
        try:
            with self.assertRaises(fl.FeatureError):
                S._apply_nopaws(b'')
        finally:
            S._nopaws_state, fl.Save = orig, orig_save


if __name__ == '__main__':
    unittest.main()
