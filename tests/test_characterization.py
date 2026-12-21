"""Characterization hashes recorded on the untouched web-app tree (commit b21d3e2c, before the
engine moved to vicecustom/core). The same synthetic saves and edits, through the same code
paths (savedit.apply, xboxsave.encode/decode, platforms.newest), must still produce these
SHA-256 outputs byte for byte. Builders copied from tests/test_money_cash.py and
tests/test_consumables.py; the clock is fixed (make_header/newest with explicit times)."""
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import synth  # noqa: E402
from vicecustom.core import guns, money as M, platforms as P, savedit, xboxsave as X  # noqa: E402

J = M.joaat


def h(b):
    return hashlib.sha256(b).hexdigest()


def _col_money(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def _money_inventory(cash, bank=None):
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1)]
    parents = [100]
    if bank is not None:
        box, slot, _ = M.CHECKING_BOXES[1]
        rows += [(101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1), (102, 1, box, M.BOX_SLOT, 1),
                 (200, 2, M.MONEY_CAT, slot, bank)]
        parents += [101, 102]
    rows.append((201, 0, M.MONEY_CAT, M.CASH_SLOT, cash))
    return {M.K_MAIN: {M.K_GUID: _col_money('int64_array', [r[0] for r in rows]), M.K_PARENT: _col_money('int_array', [r[1] for r in rows]),
                       M.K_ITEM: _col_money('int_array', [r[2] for r in rows]), M.K_SLOT: _col_money('int_array', [r[3] for r in rows]),
                       M.K_QTY: _col_money('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: _col_money('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: _col_money('int64_array', parents)}


def _col_cons(kind, vals):
    return {'$content': kind, '$data': vals} if vals else {'$content': kind}


HIGH = 0x5eed0001
SP = (HIGH << 32) | 1
ZOMBIX = J('consumable_pocket_pills_001')
ADRENALINE = J('consumable_pocket_bullshark_001')
CIGARETTES = J('consumable_pocket_cigarettes_001')
CARD = 0x137c39e6


def _cons_inventory(who, pocket):
    n = 0 if who == 'lucia' else 1
    root = (HIGH << 32) | (10 + n)
    base = 100 + 50 * n
    parents = [SP, root]
    main = [(SP, 0, J('sp_player'), J('slotid_none'), 1), ((HIGH << 32) | base, 1, J('weapon_container'), J('slotid_weapon_container'), 1),
            ((HIGH << 32) | (base + 1), 1, J('ammo_pistol'), J('slotid_ammo'), 40)]
    for k, (item, qty) in enumerate(pocket.items()):
        main.append(((HIGH << 32) | (base + 2 + k), 1, item, J('slotid_pocket'), qty))
    chars = [(root, 0, J('character'), J('slotid_character_%d' % n), 1)]

    def lst(rows, cols):
        g = [r[0] - (1 << 64) if r[0] >= 1 << 63 else r[0] for r in rows]
        out = {M.K_GUID: _col_cons('int64_array', g), M.K_PARENT: _col_cons('int_array', [r[1] for r in rows]),
               M.K_ITEM: _col_cons('int_array', [r[2] for r in rows]), M.K_SLOT: _col_cons('int_array', [r[3] for r in rows]),
               M.K_QTY: _col_cons('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in cols:
            out[k] = _col_cons('int_array', []) if k not in guns.BOOL_COLUMNS else []
        return out

    weapons = lst([], guns.WEAPON_COLUMNS[6:])
    return {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main, ()), M.K_SUBLISTS[0]: lst([], ()),
            M.K_SUBLISTS[1]: weapons, M.K_SUBLISTS[2]: lst([], ('$0x9dac6294',)), M.K_SUBLISTS[3]: lst(chars, ()),
            M.K_ITEMS: _col_cons('int_array', [(k << 4) | 1 for k in range(len(main))] + [5]),
            M.K_PARENTS: _col_cons('int64_array', [p - (1 << 64) if p >= 1 << 63 else p for p in parents]), guns.K_HISTORY: []}


def money_save():
    invs = [_money_inventory(c, b) for c, b in ((100, 5000), (200, None))]
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    group = {'$0x92f37a48': _col_money('int_array', []), '$0x4d20ff5b': _col_money('int_array', []),
             '$0x46be9d78': _col_money('int_array', []), '$0x450ce2f0': _col_money('int64_array', [])}
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': group}}}, separators=(',', ':')).encode()
    return synth.container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


def consumables_save():
    invs = [_cons_inventory('lucia', {ZOMBIX: 2, CARD: 1}), _cons_inventory('jason', {ADRENALINE: 1, CIGARETTES: 40})]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return synth.container([(M.SEC_INV, inv_txt),
                            (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


class Golden(unittest.TestCase):
    def test_money_cash(self):
        b = money_save()
        item = next(x for x in M.scan(b)['items'] if x['inv'] == 0 and x['kind'] == 'cash')
        chg = {'inv': 0, 'idx': item['idx'], 'value': item['value'], 'newValue': 5000}
        out, log = savedit.apply(b, {'money': [chg]})
        self.assertEqual(log, [{'what': 'money', 'kind': 'cash', 'from': 100, 'to': 5000}])
        self.assertEqual(savedit.apply(b, {'money': [chg]})[0], out)   # repeatable
        self.assertEqual(h(out), 'f5f5d0008b8488df8ddc91114105cdf9645a450ee1e048fbe453224c983cdcbe')

    def test_consumables_and_ammo(self):
        b = consumables_save()
        rows = savedit.ammo(savedit.section(b, M.SEC_INV))
        ammo_chg = {'inv': rows[0]['inv'], 'idx': rows[0]['idx'], 'value': rows[0]['value'], 'newValue': 100}
        edits = {'consumables': {'lucia': 'all', 'jason': 'all'}, 'ammo': [ammo_chg]}
        out, _log = savedit.apply(b, edits)
        self.assertEqual(savedit.apply(b, edits)[0], out)
        self.assertEqual(h(out), '9396feeb7f532ff6f3288dd87e23c022d60490c70923b1540ec4dde147c18a17')

    def test_stats(self):
        bs = synth.container([(M.SEC_STAT, synth.stats_section(
            [('int32', 'numused', 'adrenaline', 'story000', 4), ('int32', 'numused', 'adrenaline', 'charlucia', 2)]))])
        groups, _tables = savedit.stat_rows(savedit.section(bs, M.SEC_STAT))
        g = next(iter(groups))
        G = groups[g]
        ch = {'group': g, 'row': 1, 'base': G['base'][1], 'qual': G['qual'][1], 'owner': G['owner'][1],
              'value': G['value'][1], 'newValue': 9, 'label': 'test'}
        out, _log = savedit.apply(bs, {'stats': [ch]})
        self.assertEqual(h(out), '66f344b52c69c063bec51d7d3642ba75e3048bc63b594d8ee4e400fcfe085147')

    def test_aes_roundtrip_made_up_keys(self):
        rows = savedit.ammo(savedit.section(consumables_save(), M.SEC_INV))
        ammo_chg = {'inv': rows[0]['inv'], 'idx': rows[0]['idx'], 'value': rows[0]['value'], 'newValue': 100}
        outb, _ = savedit.apply(consumables_save(),
                                {'consumables': {'lucia': 'all', 'jason': 'all'}, 'ammo': [ammo_chg]})
        jsav = outb.rstrip(b'\0') + b'{"CodeSaveBlocks":[{},{}],"ScriptSaveBlocks":[]}' + b'\0' * 16
        doc = {'key': '11' * 32, 'counter': '22' * 16,
               'inner': ['%08x' % i for i in range(1, 9)], 'outer': ['%08x' % i for i in range(9, 17)]}
        keys = X.parse_keys(json.dumps(doc), verify=False)
        head = P.make_header('SARC0001', 'Test', when=1700000000, percent=12.5)
        asav = X.encode(jsav, head, keys, X.XBOX)
        back, _hh = X.decode(asav, keys)
        self.assertEqual(back, jsav)
        dated = P.newest(asav, jsav, keys, now=1700001000)
        self.assertEqual(X.decode(dated, keys)[0], jsav)
        self.assertEqual(h(dated), '87036e91399a10004a6ea4ab2809c80a6ff8c62c386e7d1fa511517217a000da')
        self.assertEqual(h(P.slot_files(asav)['1']),
                         'ae2376cac868499456a67deb511187f35bced844bcb56c0f1ec4673640cc4d9d')


if __name__ == '__main__':
    unittest.main()
