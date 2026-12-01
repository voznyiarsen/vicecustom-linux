"""money: BuckMe pending deposits account (0x72151ac3 under slotid_banks, holding currency_cash at slotid_currency)
paired with the pending queue ($0x92a8e532) in ScriptBankLedger (experimental, not tested on a PS5 yet)."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth
import copyedits
import money as M

BOXES = [box for box, _, _ in M.CHECKING_BOXES]
SLOTS = {box: slot for box, slot, _ in M.CHECKING_BOXES}
STAT_ROWS = 3300


def make_save(tier=2, bank_vals=None, pending_qty=None, pending_entries=None, with_ledger=True):
    """Build a synthetic JSAV save with checking boxes (tier 1..4) and the 0x72151ac3 pending account."""
    bank_vals = bank_vals if bank_vals is not None else {0: 5983, 1: 42626}
    rows = [
        (100, 0, M.joaat('sp_player'), M.joaat('slotid_none'), 1),
        (101, 0, M.joaat('bank_checking'), M.BANKS_SLOT, 1),
    ]
    parents = [100, 101]
    guid = 200
    for i in range(tier):
        rows.append((102 + i, 1, BOXES[i], M.BOX_SLOT, 1))
    checking_total = 0
    for i in range(tier):
        if i in bank_vals:
            parents.append(102 + i)
            rows.append((guid, len(parents) - 1, M.MONEY_CAT, SLOTS[BOXES[i]], bank_vals[i]))
            checking_total += bank_vals[i]
            guid += 1

    # BuckMe pending account (0x72151ac3) under slotid_banks
    pend_root_guid = 150
    rows.append((pend_root_guid, 0, M.PENDING_ACCOUNT, M.BANKS_SLOT, 1))
    pend_total = 0
    if pending_qty is not None:
        parents.append(pend_root_guid)
        rows.append((guid, len(parents) - 1, M.MONEY_CAT, M.PENDING_SLOT, pending_qty))
        pend_total = pending_qty
        guid += 1

    def col(kind, vals):
        return {'$content': kind, '$data': vals}

    inv = {
        '$0x6e2ab3b8': -1073741822,
        M.K_MAIN: {
            M.K_GUID: col('int64_array', [r[0] for r in rows]),
            M.K_PARENT: col('int_array', [r[1] for r in rows]),
            M.K_ITEM: col('int_array', [r[2] for r in rows]),
            M.K_SLOT: col('int_array', [r[3] for r in rows]),
            M.K_QTY: col('int64_array', [r[4] for r in rows]),
            M.K_FLAG: [False] * len(rows),
        },
        M.K_ITEMS: col('int_array', [(k << 4) | 1 for k in range(len(rows))]),
        M.K_PARENTS: col('int64_array', parents),
    }
    inv_txt = json.dumps({'$0x7a47cb05': {'$0xd3f59a5e': {'$0x789bdd41': [inv]}}}, separators=(',', ':')).encode()

    base, owner, vals = [0] * STAT_ROWS, [0] * STAT_ROWS, [0] * STAT_ROWS
    # As observed in real saves, moneyownednowbank (262) and moneyownednow (274) include pending alongside checking.
    base[10], owner[10], vals[10] = M.STAT_CHECKING, 1, checking_total + pend_total
    base[11], owner[11], vals[11] = M.STAT_CASH_PLUS_CHECKING, 1, checking_total + pend_total
    st = {
        '$0x92f37a48': col('int_array', base),
        '$0x4d20ff5b': col('int_array', [0] * STAT_ROWS),
        '$0x46be9d78': col('int_array', owner),
        '$0x450ce2f0': col('int64_array', vals),
    }
    st_txt = json.dumps({'$0x7a47cb05': {'$0x0635cbd9': {'$0x97232209': st}}}, separators=(',', ':')).encode()

    secs = [(M.SEC_INV, inv_txt), (M.SEC_STAT, st_txt)]
    if with_ledger:
        if pending_entries is None:
            pend_list = [json.loads(M.PENDING_ZERO_ENTRY)]
        else:
            pend_list = pending_entries
        chk_entry = {
            M.K_ENTRY: 310,
            M.K_OWNER: 0xc0000002,
            '$0xf0e40798': {'$data': '0x00000000'},
            '$0x37f7ebed': {'$data': '0x00000000'},
            '$0xd876c338': {'$data': '0x00000000'},
            '$0xcfcdc72c': 0,
            '$0x706a1287': 0,
            M.K_DELTA: -156,
            M.K_BALANCE: checking_total,
        }
        led_doc = {
            '$0x24d043f2': {
                '$0x6296c122': {
                    '$0x45a134ec': {
                        M.LEDGER_PENDING: pend_list,
                        M.LEDGER_CHECKING: [chk_entry],
                        M.LEDGER_SAVINGS: [],
                    }
                }
            }
        }
        secs.append((M.SEC_LEDGER, json.dumps(led_doc, separators=(',', ':')).encode()))
    return synth.container(secs)


def item_of(b, kind):
    return next(x for x in M.scan(b)['items'] if x['kind'] == kind)


def ledger_pending(b):
    doc = json.loads(synth.sections(b)[M.SEC_LEDGER])
    return doc['$0x24d043f2']['$0x6296c122']['$0x45a134ec'][M.LEDGER_PENDING]


class PendingMoney(unittest.TestCase):
    def test_scan_empty_and_tier_chunk_limits(self):
        for tier, bank_max, chunk in ((1, 15000, 7500), (2, 100000, 50000), (3, 500000, 250000), (4, 2000000, 1000000)):
            b = make_save(tier=tier, bank_vals={0: 1000})
            p = item_of(b, 'pending')
            self.assertEqual(p['value'], 0)
            self.assertTrue(p['empty'])
            self.assertTrue(p['experimental'])
            self.assertEqual(p['chunkSize'], chunk)
            self.assertEqual(p['max'], chunk * M.PENDING_MAX_ENTRIES)
            self.assertEqual(p['entries'], 0)
            # Never leaks into kind='other'
            self.assertFalse(any(x['kind'] == 'other' for x in M.scan(b)['items']))

    def test_fill_from_empty_uses_single_inventory_row_and_chunks_ledger(self):
        b = make_save(tier=4, bank_vals={0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        p = item_of(b, 'pending')
        before_items = M._inventory(synth.sections(b)[M.SEC_INV], 0)['items_n']

        out, log = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 0, 'newValue': 3500000}])
        after_items = M._inventory(synth.sections(out)[M.SEC_INV], 0)['items_n']
        self.assertEqual(after_items, before_items + 1)          # exactly 1 inventory slot added

        p2 = item_of(out, 'pending')
        self.assertEqual(p2['value'], 3500000)
        self.assertFalse(p2['empty'])
        self.assertEqual(p2['entries'], 4)                       # 3 x $1,000,000 + $500,000

        entries = ledger_pending(out)
        self.assertEqual([e[M.K_DELTA] for e in entries], [1000000, 1000000, 1000000, 500000])
        self.assertTrue(all(e[M.K_BALANCE] == -1 for e in entries))
        self.assertEqual([e[M.K_ENTRY] for e in entries], [311, 312, 313, 314])
        self.assertEqual(len({e[M.K_PENDING_UUID]['$data'] for e in entries}), 4)

        # Stats 262 and 274 move from 2,000,000 to 5,500,000
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (5500000, 5500000))
        self.assertTrue(any(e['what'] == 'pending_ledger' and e['entries'] == 4 for e in log))

        # Applying the same edit twice produces identical bytes (deterministic UUIDs)
        out2, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 0, 'newValue': 3500000}])
        self.assertEqual(out, out2)

    def test_preserves_existing_active_pending_entry_when_raising(self):
        existing = [{
            M.K_ENTRY: 260,
            M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'},
            '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'},
            '$0xcfcdc72c': 0,
            '$0x706a1287': 0,
            M.K_DELTA: 79200,
            M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }]
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=existing)
        p = item_of(b, 'pending')
        self.assertEqual((p['value'], p['entries']), (79200, 1))

        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        entries = ledger_pending(out)
        self.assertEqual(entries[0], existing[0])                # real game entry kept verbatim
        self.assertEqual(sum(e[M.K_DELTA] for e in entries), 200000)
        self.assertEqual([e[M.K_DELTA] for e in entries], [79200, 50000, 50000, 20800])
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (48609 + 200000, 48609 + 200000))

    def test_preserves_completed_nonactive_entry_when_raising(self):
        completed = {   # a deposit that already cleared: balance isn't -1, so it is not an active pending entry
            M.K_ENTRY: 250, M.K_OWNER: 0xc0000002,
            '$0xf0e40798': {'$data': '0x11111111'}, '$0x37f7ebed': {'$data': '0x22222222'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 5000, M.K_BALANCE: 90000,
            M.K_PENDING_UUID: {'$data': 'aaaaaaaa-0000-0000-0000-000000000001'},
        }
        active = {
            M.K_ENTRY: 260, M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'}, '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 79200, M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=[completed, active])
        p = item_of(b, 'pending')
        self.assertEqual((p['value'], p['entries']), (79200, 1))      # only the active entry counts as pending

        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        entries = ledger_pending(out)
        self.assertIn(completed, entries)                            # the cleared deposit is kept verbatim, not dropped
        self.assertIn(active, entries)                               # the real active entry kept verbatim
        actives = [e for e in entries if e.get(M.K_BALANCE) == -1 and e.get(M.K_DELTA, 0) > 0]
        self.assertEqual(sum(e[M.K_DELTA] for e in actives), 200000)

        out2, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 200000}])
        self.assertEqual(out, out2)                                  # deterministic: byte-identical on re-apply

    def test_clear_to_zero_writes_zero_placeholder(self):
        existing = [{
            M.K_ENTRY: 260, M.K_OWNER: 0xc0000003,
            '$0xf0e40798': {'$data': '0x72835a4a'}, '$0x37f7ebed': {'$data': '0x07ff023d'},
            '$0xd876c338': {'$data': '0x00000000'}, '$0xcfcdc72c': 0, '$0x706a1287': 0,
            M.K_DELTA: 79200, M.K_BALANCE: -1,
            M.K_PENDING_UUID: {'$data': 'b8080dcc-8027-11dd-a594-719b49cfc845'},
        }]
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200, pending_entries=existing)
        p = item_of(b, 'pending')
        out, _ = M.patch(b, [{'inv': p['inv'], 'idx': p['idx'], 'value': 79200, 'newValue': 0}])
        self.assertEqual(item_of(out, 'pending')['value'], 0)
        self.assertEqual(item_of(out, 'pending')['entries'], 0)
        self.assertEqual(ledger_pending(out), [json.loads(M.PENDING_ZERO_ENTRY)])
        st = M.scan(out)['stats']
        self.assertEqual((st[10], st[11]), (48609, 48609))

    def test_bank_and_pending_stats_stay_in_sync_in_either_order(self):
        b = make_save(tier=2, bank_vals={0: 5983, 1: 42626}, pending_qty=79200)
        bank, pend = item_of(b, 'bank'), item_of(b, 'pending')

        # Edit bank alone while pending is active: stat 262 stays checking + pending
        out_bank, _ = M.patch(b, [{'inv': bank['inv'], 'idx': bank['idx'], 'value': 48609, 'newValue': 100000}])
        self.assertEqual(M.scan(out_bank)['stats'][10], 179200)
        self.assertEqual(M.scan(out_bank)['stats'][11], 179200)

        # Edit both bank and pending together in both orders
        c_bank = {'inv': bank['inv'], 'idx': bank['idx'], 'value': 48609, 'newValue': 100000}
        c_pend = {'inv': pend['inv'], 'idx': pend['idx'], 'value': 79200, 'newValue': 500000}
        out_ab, _ = M.patch(b, [c_bank, c_pend])
        out_ba, _ = M.patch(b, [c_pend, c_bank])
        for out in (out_ab, out_ba):
            self.assertEqual(item_of(out, 'bank')['value'], 100000)
            self.assertEqual(item_of(out, 'pending')['value'], 500000)
            self.assertEqual(M.scan(out)['stats'][10], 600000)
            self.assertEqual(M.scan(out)['stats'][11], 600000)

    def test_copyedits_matches_and_clamps_pending(self):
        src = make_save(tier=4, bank_vals={0: 15000, 1: 85000, 2: 400000, 3: 1500000})
        dst = make_save(tier=1, bank_vals={0: 5000})
        sp = item_of(src, 'pending')
        skipped = []
        copied = copyedits._money(src, dst, [{'inv': sp['inv'], 'idx': sp['idx'], 'value': 0, 'newValue': 10000000, 'label': 'BuckMe pending'}], skipped)
        self.assertEqual(skipped, [])
        self.assertEqual(len(copied), 1)
        self.assertEqual(copied[0]['newValue'], 750000)          # clamped to Standard tier max (100 x $7,500)


if __name__ == '__main__':
    unittest.main()
