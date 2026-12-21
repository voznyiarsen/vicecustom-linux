"""Synthetic origins for api/cli/gui tests: a real 7952987A folder holding one encrypted
slot, built from synth containers and made-up keys (never real save data)."""
import json
import pathlib
import struct

import synth
from vicecustom.core import guns, money as M, platforms as P, xboxsave as X

J = M.joaat
HIGH = 0x5eed0001
SP = (HIGH << 32) | 1


def col(kind, vals):
    return {'$content': kind, '$data': list(vals)}


def game_container(sections):
    """A JSAV laid out as the game writes it (like tests/test_xboxsave.py's jsav_like, code sections only):
    index, 8 zero bytes, then {"CodeSaveBlocks":[ sections ]}, zero padding to 16."""
    out = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + bytes(20 * len(sections)) + bytes(8))
    out += b'{"CodeSaveBlocks":['
    ents = []
    for i, (h, text) in enumerate(sections):
        if i:
            out += b',\r\n'
        ents.append((h, 1, 0, len(out), len(text)))
        out += text
    out += b']}'
    out += bytes(-len(out) % 16)
    for i, e in enumerate(ents):
        struct.pack_into('<5I', out, 16 + 20 * i, *e)
    return bytes(out)


# ---- builders copied from tests/test_money_cash.py and tests/test_consumables.py (kept tests)
def _money_inventory(cash, bank=None):
    rows = [(100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1)]
    parents = [100]
    if bank is not None:
        box, slot, _ = M.CHECKING_BOXES[1]
        rows += [(101, 0, M.joaat('bank_checking'), M.joaat('slotid_banks'), 1), (102, 1, box, M.BOX_SLOT, 1),
                 (200, 2, M.MONEY_CAT, slot, bank)]
        parents += [101, 102]
    rows.append((201, 0, M.MONEY_CAT, M.CASH_SLOT, cash))
    return {M.K_MAIN: {M.K_GUID: col('int64_array', [r[0] for r in rows]), M.K_PARENT: col('int_array', [r[1] for r in rows]),
                       M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
                       M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)},
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]), M.K_PARENTS: col('int64_array', parents)}


def money_save(cash=(100, 200), banks=(5000, None)):
    invs = [_money_inventory(c, b) for c, b in zip(cash, banks)]
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': invs}}}, separators=(',', ':')).encode()
    group = {'$0x92f37a48': col('int_array', []), '$0x4d20ff5b': col('int_array', []),
             '$0x46be9d78': col('int_array', []), '$0x450ce2f0': col('int64_array', [])}
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': group}}}, separators=(',', ':')).encode()
    return game_container([(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)])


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
        out = {M.K_GUID: col('int64_array', g), M.K_PARENT: col('int_array', [r[1] for r in rows]),
               M.K_ITEM: col('int_array', [r[2] for r in rows]), M.K_SLOT: col('int_array', [r[3] for r in rows]),
               M.K_QTY: col('int64_array', [r[4] for r in rows]), M.K_FLAG: [False] * len(rows)}
        for k in cols:
            out[k] = col('int_array', []) if k not in guns.BOOL_COLUMNS else []
        return out

    weapons = lst([], guns.WEAPON_COLUMNS[6:])
    return {guns.K_INV_ID: guns.INVENTORY_ID[who] - (1 << 32), M.K_MAIN: lst(main, ()), M.K_SUBLISTS[0]: lst([], ()),
            M.K_SUBLISTS[1]: weapons, M.K_SUBLISTS[2]: lst([], ('$0x9dac6294',)), M.K_SUBLISTS[3]: lst(chars, ()),
            M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(main))] + [5]),
            M.K_PARENTS: col('int64_array', [p - (1 << 64) if p >= 1 << 63 else p for p in parents]), guns.K_HISTORY: []}


ZOMBIX = J('consumable_pocket_pills_001')
ADRENALINE = J('consumable_pocket_bullshark_001')
CIGARETTES = J('consumable_pocket_cigarettes_001')
CARD = 0x137c39e6


def consumables_save():
    invs = [_cons_inventory('lucia', {ZOMBIX: 2, CARD: 1}), _cons_inventory('jason', {ADRENALINE: 1, CIGARETTES: 40})]
    inv_txt = synth.code_section(M.SEC_INV, {guns.K_INVS: invs, '$0x3521b964': 1})
    return game_container([(M.SEC_INV, inv_txt),
                           (M.SEC_STAT, synth.stats_section([('int32', 'numused', 'adrenaline', 'story000', 4)]))])


def with_body(jsav):
    """A synth-layout container converted to the game layout is not supported; builders here already
    return game-layout containers, so this is the identity (kept for call-site symmetry)."""
    return jsav


def made_up_keys():
    doc = {'key': '11' * 32, 'counter': '22' * 16,
           'inner': ['%08x' % i for i in range(1, 9)], 'outer': ['%08x' % i for i in range(9, 17)]}
    return X.parse_keys(json.dumps(doc), verify=False), json.dumps(doc)


def install_keys(keys):
    """Install made-up keys directly (api.import_keys verifies the real game's fingerprint and
    would refuse these; tests only need working AES)."""
    from vicecustom import api
    api._write_private(api.keys_path(), X.keys_json(keys))


def write_origin(base, jsav, keys, slot='SARC0001', platform='victory', title='Test Save'):
    """Write one encrypted slot as v1 under base/<data>/7952987A/...; return the title root."""
    root = pathlib.Path(base) / 'data' / P.TITLE_ID
    folder = P.container_folder(slot)
    vdir = root / 'saves' / P.USER / P.SCID / folder / 'v1'
    vdir.mkdir(parents=True)
    asav = X.encode(with_body(jsav), P.make_header(slot, title, when=1700000000, percent=10.0), keys, X.XBOX)
    for name, data in P.slot_files(asav).items():
        (vdir / name).write_bytes(data)
    return root
