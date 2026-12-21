# Vice Custom - command line interface. Thin: argument parsing and printing only; all save
# logic is in vicecustom.api / vicecustom.core. No arguments opens the window (Qt imported
# only there, so every subcommand works without PySide6 installed).
import argparse
import json
import sys
from pathlib import Path

from . import __version__, api
from .core import patch as _patch


def _fmt_log(x):
    what = x.get('what') or 'change'
    label = x.get('label') or x.get('kind') or x.get('type') or ''
    if 'from' in x:
        return '%s %s: %s -> %s' % (what, label, x.get('from'), x.get('to'))
    return '%s %s' % (what, label)


def _print_log(log):
    for x in log:
        print(_fmt_log(x))


def _open(slot, origin_path):
    if origin_path:
        return api.open_save(origin_path, slot)
    found = api.find_slot(slot)
    if found is None:
        raise api.ApiError('no_such_slot', '%s not found in any detected origin (use --origin PATH)' % slot)
    return api.open_save(found['path'], slot, platform=found['platform'])


def _show_money(d):
    for it in d['items']:
        who = 'Lucia' if it['inv'] == 0 else 'Jason'
        print('%s %-8s %s / %s' % (who, it['kind'], it['value'], it.get('max', '?')))
    if d.get('statCash') and any(v is not None for v in d['statCash']):
        print('cash stats: Lucia %s, Jason %s' % (d['statCash'][0], d['statCash'][1]))


def _show_ammo(d):
    for a in d['ammo']:
        who = 'Lucia' if a['inv'] == 0 else 'Jason'
        print('%s %-18s %s (full %s)' % (who, a['type'], a['value'], a['full']))


def _show_consumables(d):
    for c in d['characters']:
        if c.get('problem'):
            print('%s: %s' % (c['name'], c['problem']))
            continue
        for x in c['consumables'] + c['experimental']:
            print('%s %-24s %s/%s (%s)' % (c['name'], x['label'], x['value'], x['max'], x['state']))


def _show_garage(d):
    if d.get('problem'):
        print('garage: %s' % d['problem'])
        return
    for v in d.get('vehicles', []):
        print('%s [%s] %s%s' % (v.get('label'), v.get('where'), v.get('plate') or '', ' tracked' if v.get('tracked') else ''))
    if d.get('freeSpots') is not None:
        print('free garage spots: %s' % d['freeSpots'])


def _show_world(d):
    w = d['world']
    print('health %s/%s  armour %s/%s' % (w['health'], w['healthMax'], w['armour'], w['armourMax']))
    c = w['clock']
    print('clock %04d-%02d-%02d %02d:%02d:%02d' % (c['year'], c['month'], c['day'], c['hour'], c['minute'], c['second']))


def _show_map(d):
    print('regions on map: %s named, %s cells; missing %s of %s known' % (d.get('named'), d.get('cells'), d.get('missing'), d.get('mapTotal')))
    for r in d.get('namedRegions', []):
        if r.get('revealed'):
            print('  revealed: %s' % r['name'])


def _show_stats(d):
    for f in d['featured']:
        print('%s: %s' % (f.get('label') or f.get('id'), f.get('value')))


def _show_completion(d):
    o = d.get('overall') or {}
    print('100%% completion: stored %s, computed %s' % (o.get('stored'), o.get('computed')))


_PRINTERS = {'money': _show_money, 'ammo': _show_ammo, 'consumables': _show_consumables,
             'garage': _show_garage, 'world': _show_world, 'map': _show_map,
             'stats': _show_stats, 'completion': _show_completion}


def _print_section(name, data):
    if isinstance(data, dict) and 'error' in data:
        print('%s: error %s' % (name, data['error']))
        return
    fn = _PRINTERS.get(name)
    if fn:
        print('== %s ==' % name)
        try:
            fn(data)
            return
        except Exception:
            pass
    print('== %s ==' % name)
    print(json.dumps(data, indent=2, default=str)[:4000])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        from . import gui
        return gui.main()
    parser = argparse.ArgumentParser(
        prog='vicecustom',
        description='Vice Custom (modified, unofficial Linux edition of Save Garage) — '
                    'edit VIctory, VODKA and Whiplash story saves. '
                    'Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage).')
    parser.add_argument('--version', action='version',
                        version='vicecustom %s (modified, unofficial Linux edition; based on Save Garage by NotHGM)'
                                % __version__)
    sub = parser.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('detect', help='find VIctory/VODKA/Whiplash save folders')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('list', help='list story slots in an origin folder')
    p.add_argument('--origin', required=True)
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('show', help='show a save section')
    p.add_argument('slot')
    p.add_argument('--section', choices=list(api.SECTIONS))
    p.add_argument('--origin')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('set', help='set simple fields (FIELD=VALUE...), then write')
    p.add_argument('slot')
    p.add_argument('fields', nargs='+')
    p.add_argument('--origin')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('apply', help='apply an edits.json file')
    p.add_argument('slot')
    p.add_argument('edits_file')
    p.add_argument('--origin')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('schema', help='valid keys, ids and limits for edits.json')
    p.add_argument('section', nargs='?')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('backups', help='list backups made by this tool')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('restore', help='restore a backup (removes the version this tool wrote)')
    p.add_argument('backup_id')
    p.add_argument('--force', action='store_true')
    p.add_argument('--json', action='store_true')
    p = sub.add_parser('keys', help='decryption key file (supplied by you, never downloaded)')
    kp = p.add_subparsers(dest='keys_cmd', required=True)
    ki = kp.add_parser('import', help='import a key file (stored in the config folder, mode 600)')
    ki.add_argument('file')
    ki.add_argument('--json', action='store_true')

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except api.ApiError as e:
        print('error: %s: %s' % (e.code, e.detail), file=sys.stderr)
        return 1
    except _patch.PatchError as e:
        detail = e.detail
        if e.part:
            detail = ('%s: ' % e.part) + (detail or e.field or '')
        print('error: %s: %s' % (e.code, detail), file=sys.stderr)
        return 1
    except (api.localorigin.OriginError, api.xboxsave.XboxSaveError) as e:
        print('error: %s: %s' % (getattr(e, 'code', e), getattr(e, 'detail', '')), file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print('error: %s' % str(e)[:200], file=sys.stderr)
        return 1


def _run(args):
    cmd = args.cmd
    if cmd == 'detect':
        out = api.detect()
        if args.json:
            print(json.dumps(out, indent=2, default=str))
        else:
            for o in out['origins']:
                print('%s (%s)%s — %d save(s): %s' % (o['label'], o['platform'],
                      '' if o['exists'] else ' [not found]', len(o['saves']), o['path']))
                for s in o['saves']:
                    print('  %s %s%s' % (s['slot'], s.get('title') or '', ' v%d' % s['version'] if s.get('version') else ''))
            print('keys installed: %s (%s)' % (out['keys'], out['keysPath']))
            print('backups: %s' % out['backupRoot'])
            if out['runningProcesses']:
                print('WARNING: game running (%s) — writes will be refused' % ', '.join(out['runningProcesses']))
        return 0
    if cmd == 'list':
        info = api.list_origin(args.origin)
        if args.json:
            print(json.dumps(info, indent=2, default=str))
        else:
            print('%s: %s' % (info['label'], info['path']))
            for s in info['saves']:
                print('  %s  %-30s %s  %s%%  v%s' % (s['slot'], s.get('title') or '', s.get('time') or '',
                                                    s.get('percent'), s.get('version')))
        return 0
    if cmd == 'show':
        handle = _open(args.slot, args.origin)
        data = api.show(handle, args.section)
        if args.json:
            print(json.dumps(data, indent=2, default=str))
        elif args.section:
            _print_section(args.section, data)
        else:
            for name in api.SECTIONS:
                _print_section(name, data.get(name, {}))
        return 0
    if cmd == 'schema':
        out = api.schema(args.section)
        print(json.dumps(out, indent=2, default=str))
        return 0
    if cmd == 'backups':
        rows = api.backups()
        if args.json:
            print(json.dumps(rows, indent=2, default=str))
        else:
            for r in rows:
                print('%s  %s %s  (v%s -> v%s, %s)' % (r['id'], r['platform'], r['slot'],
                                                       r['previousVersion'], r['newVersion'], r['titleRoot']))
            if not rows:
                print('no backups')
        return 0
    if cmd == 'restore':
        out = api.restore(args.backup_id, force=args.force)
        if args.json:
            print(json.dumps(out, indent=2, default=str))
        else:
            print('restored %s: removed editor version v%s (previous v%s restored if still present)'
                  % (out['backupId'], out.get('removedVersion'), out.get('restoredVersion')))
            print('note: if the game saved again after our write, that newer version still wins on load')
        return 0
    if cmd == 'keys':
        out = api.import_keys(args.file)
        if args.json:
            print(json.dumps(out, indent=2, default=str))
        else:
            print('keys imported: %s' % out['path'])
        return 0
    if cmd in ('set', 'apply'):
        handle = _open(args.slot, args.origin)
        if cmd == 'apply':
            try:
                body = json.loads(Path(args.edits_file).read_text('utf-8'))
            except (OSError, ValueError) as e:
                print('error: bad_edits: %s' % str(e)[:200], file=sys.stderr)
                return 1
        else:
            pairs = []
            for f in args.fields:
                if '=' not in f:
                    print('error: bad_field: %s (expected FIELD=VALUE)' % f, file=sys.stderr)
                    return 1
                k, v = f.split('=', 1)
                pairs.append((k, v))
            body = api.build_set_edits(handle['jsav'], pairs)
        out = api.apply_edits(handle, body, dry_run=args.dry_run)
        if args.json:
            print(json.dumps(out, indent=2, default=str))
        else:
            _print_log(out['log'])
            if out.get('dryRun'):
                print('(dry run: nothing written)')
            else:
                print('written: %s v%s (backup %s)' % (out['slot'], out['version'], out['backupId']))
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main())
