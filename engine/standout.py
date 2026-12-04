"""Standout recipe checks and optional player captures."""

import json
from pathlib import Path
import sys
import zlib

from money import joaat
from standoutdata import RECIPES

ART = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parents[1]) / 'ui' / 'art' / 'standouts'
PLATES = {(0x1044926f, 0x1f500350): 'VAL CIV'}
TRACKER_PARTS = frozenset({0x3a402c7e, 0x499debec, 0x6cfddd3e, 0xbcd8a25f})
TRACKER_ITEMS = frozenset({0x24532939, 0x2650b00f})


def tracker_slot(model):
    return joaat(f'slotid_vmod_{model}_base_tracker')


def checksum(model, preset, recipe):
    # Bind the component words and child rows to the identity checked by the generator.
    values = (model, preset, recipe['spec'], recipe['item'], recipe['saved_preset'], recipe['parts'], recipe['children'])
    return zlib.crc32(json.dumps(values, separators=(',', ':')).encode('ascii'))


def picture(model, preset):
    name = '%08x-%08x.png' % (model, preset)
    return name if (ART / name).is_file() else None
