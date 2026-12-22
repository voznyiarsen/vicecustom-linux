# Vice Custom - the one module the CLI and the window call. All save logic lives in core/;
# this file only finds origins, loads the user's keys, reads sections, prepares edits and writes
# them back through localorigin's backup-then-atomic-write path.
import hashlib
import json
import os
from pathlib import Path

from .core import localorigin, money, patch, savedit, xboxsave

__all__ = [
    'ApiError', 'config_dir', 'data_dir', 'keys_path', 'backup_root', 'key_status', 'import_keys',
    'xbox_keys', 'detect', 'list_origin', 'remember_origin', 'find_slot', 'open_save', 'show',
    'preview', 'apply_edits', 'build_set_edits', 'money_change', 'ammo_change', 'fleet_edits',
    'world_edits', 'consumables_edits', 'backups', 'restore', 'schema', 'SECTIONS',
    'EDIT_KEYS', 'WINDOW_PAGES', 'window_pages', 'handled_edit_keys', 'merge_edits',
    'stats_rows', 'build_stats_edit',
]

SECTIONS = ('money', 'ammo', 'items', 'consumables', 'garage', 'world', 'map', 'stats', 'completion')
WHO_INV = {'lucia': 0, 'jason': 1}


class ApiError(Exception):
    """A user-facing failure: code (stable machine string) and detail (English)."""

    def __init__(self, code, detail=''):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _wrap(e):
    return ApiError(getattr(e, 'code', None) or str(e), getattr(e, 'detail', '') or '')


# ---------------------------------------------------------------- storage (XDG)
def config_dir():
    """Where vicecustom keeps config and the key file: $XDG_CONFIG_HOME/vicecustom."""
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'vicecustom'


def data_dir():
    """Where vicecustom keeps backups: $XDG_DATA_HOME/vicecustom."""
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'vicecustom'


def keys_path():
    return config_dir() / 'keys.json'


def backup_root():
    return data_dir() / 'backups'


def _write_private(path, text):
    """Write text to path with owner-only permissions (mode 600), replacing any old file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def key_status():
    return {'installed': keys_path().is_file(), 'path': str(keys_path())}


def xbox_keys():
    """The key values the user gave (keys.json in the config folder, mode 600), or None."""
    try:
        return xboxsave.parse_keys(keys_path().read_bytes())
    except (OSError, xboxsave.XboxSaveError):
        return None


def import_keys(file):
    """Keep the four values of a key file the user gave, once they match xboxsave.KEYS_FINGERPRINT
    (nothing in the file runs: the values are read as text). The file is never downloaded."""
    try:
        data = Path(file).read_bytes()
    except OSError as e:
        raise ApiError('keys_file_unreadable', str(e)[:160]) from e
    try:
        keys = xboxsave.parse_keys(data)
    except xboxsave.XboxSaveError as e:
        raise _wrap(e) from e
    _write_private(keys_path(), xboxsave.keys_json(keys))
    return {'path': str(keys_path()), 'fingerprint': xboxsave.keys_fingerprint(keys)}


def _load_config():
    try:
        cfg = json.loads(config_path().read_text('utf-8'))
    except (OSError, ValueError):
        return {}
    return cfg if isinstance(cfg, dict) else {}


def config_path():
    return config_dir() / 'config.json'


def _custom_paths():
    raw = _load_config().get('localOriginPaths')
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:12]:
        if isinstance(item, dict) and isinstance(item.get('path'), str):
            out.append({'platform': item.get('platform'), 'path': item['path']})
    return out


def remember_origin(platform, path):
    """Remember a manually picked origin folder (the web app kept the newest 8)."""
    try:
        root = str(localorigin.resolve_title_root(path))
    except localorigin.OriginError:
        return
    defaults = {localorigin._norm_key(p) for _, p in localorigin.default_candidates()}
    if localorigin._norm_key(root) in defaults:
        return
    cur = [x for x in _custom_paths() if localorigin._norm_key(x['path']) != localorigin._norm_key(root)]
    cur.insert(0, {'platform': platform if platform in localorigin.LOCAL_PLATFORMS else None, 'path': root})
    cfg = _load_config()
    cfg['localOriginPaths'] = cur[:8]
    _write_private(config_path(), json.dumps(cfg, indent=2))


# ---------------------------------------------------------------- detect / list / open
def detect(extra_path=None, platform=None):
    """Detect installed VODKA, VIctory and Whiplash origins plus remembered/manual folders."""
    custom = list(_custom_paths())
    if extra_path:
        custom.insert(0, {'platform': platform, 'path': extra_path})
        remember_origin(platform, extra_path)
    try:
        out = localorigin.detect_origins(custom_paths=custom)
    except localorigin.OriginError as e:
        raise _wrap(e) from e
    out['keys'] = xbox_keys() is not None
    out['keysPath'] = str(keys_path())
    out['backupRoot'] = str(backup_root())
    return out


def list_origin(path, platform=None):
    """List the story slots of one origin folder (no decryption keys needed)."""
    try:
        return localorigin.scan_title_root(path, platform=platform, custom=True)
    except localorigin.OriginError as e:
        raise _wrap(e) from e


def find_slot(slot):
    """The first detected origin holding slot: its scan dict, or None."""
    for origin in detect()['origins']:
        if any(s['slot'] == slot for s in origin['saves']):
            return origin
    return None


def open_save(origin_path, slot, platform=None):
    """Read and decrypt one slot from an origin folder. Returns a handle dict (jsav/asav bytes inside)."""
    keys = xbox_keys()
    if keys is None:
        raise ApiError('xbox_keys_missing',
                       'no decryption keys installed; run: vicecustom keys import FILE (stored at %s)' % keys_path())
    try:
        got = localorigin.read_origin_slot(origin_path, slot, keys)
    except localorigin.OriginError as e:
        raise _wrap(e) from e
    plat = platform if platform in localorigin.LOCAL_PLATFORMS else localorigin._infer_platform(got['titleRoot'])
    return {
        'platform': plat,
        'label': localorigin.PLATFORM_LABELS.get(plat, plat),
        'path': got['titleRoot'],
        'slot': got['slot'],
        'name': got['name'],
        'title': got['title'],
        'time': got['time'],
        'version': got['version'],
        'jsav': got['jsav'],
        'asav': got['asav'],
    }


# ---------------------------------------------------------------- read sections
def _section_money(jsav):
    info = money.scan(jsav)
    return {'items': info['items'], 'statCash': info['statCash'],
            'ledger': info.get('ledger'), 'savings': info.get('savings')}


def _section_garage(jsav):
    from .core import garage
    r = garage.read(jsav)
    keep = ('problem', 'vehicles', 'garages', 'spots', 'freeSpots', 'propertiesOwned', 'properties', 'fleet')
    out = {k: r[k] for k in keep if k in r}
    if 'vehicles' in out:                      # trim each vehicle to the fields a list/show needs
        fields = ('model', 'item', 'label', 'where', 'storage', 'owner', 'tracked', 'modded',
                  'guid', 'plate', 'fuel', 'condition')
        out['vehicles'] = [{k: v.get(k) for k in fields if k in v} for v in out['vehicles']]
    if 'properties' in out:
        out['properties'] = [p for p in out['properties'] if isinstance(p, dict) and p.get('owned')]
    return out


def _section_world(jsav):
    from .core import player, world
    return {'world': world.read(jsav), 'player': player.read(jsav)}


def _section_map(jsav):
    from .core import fog
    r = fog.read(jsav)
    keep = ('problem', 'regions', 'named', 'cells', 'missing', 'known', 'mapTotal',
            'namedRegions', 'featuredRegions', 'leaveDefault', 'southwind')
    return {k: r[k] for k in keep if k in r}


def _section_items(jsav):
    from .core import items
    return {'items': items.read(jsav)}


def _section_consumables(jsav):
    from .core import consumables
    return consumables.read(jsav)


def _section_stats(jsav):
    txt = savedit.section(jsav, money.SEC_STAT)
    return {'featured': savedit.featured(txt)}


def stats_rows(jsav):
    """Flat list of featured stat rows for the window (each row is editable as a stat change)."""
    txt = savedit.section(jsav, money.SEC_STAT)
    out = []
    for spec in savedit.featured(txt):
        for e in spec['entries']:
            owner = {0: 'total', 1: 'lucia', 2: 'jason'}.get(e['owner'], str(e['owner']))
            label = '%s — %s' % (spec['label'], owner)
            out.append({
                'id': '%s:%s:%s' % (spec['id'], e['group'], e['row']),
                'specId': spec['id'], 'category': spec.get('category'), 'label': label,
                'baseLabel': spec['label'], 'owner': owner, 'ownerNum': e['owner'],
                'group': e['group'], 'row': e['row'], 'base': e['base'], 'qual': e['qual'],
                'type': e['type'], 'value': e['value'], 'risk': spec.get('risk'),
                'max': spec.get('max'), 'maxWhy': spec.get('maxWhy'),
            })
    return out


def build_stats_edit(row, new_value):
    """Build a savedit stats change from a stats_rows() row and a new value."""
    change = {
        'group': row['group'], 'row': row['row'], 'base': row['base'], 'qual': row['qual'],
        'owner': row['ownerNum'], 'value': row['value'], 'newValue': new_value,
        'label': row.get('label') or row.get('baseLabel') or '',
    }
    return {'stats': [change]}

def raw_sections(jsav):
    from .core import savebrowse
    return savebrowse.sections(jsav)


def raw_node(jsav, section_hash, path, offset=0, limit=200):
    from .core import savebrowse
    h = int(section_hash, 16) if isinstance(section_hash, str) else int(section_hash)
    return savebrowse.node(jsav, h, path, offset=offset, limit=limit)


def build_raw_edit(section_hash, path, old_value, new_value, label=None):
    sec = section_hash if isinstance(section_hash, str) else '%08x' % int(section_hash)
    item = {'section': sec, 'path': list(path), 'value': old_value, 'newValue': new_value}
    if label:
        item['label'] = label
    return {'raw': [item]}


def build_fix_inventory(characters=None):
    chars = characters or ['lucia', 'jason']
    return {'fixInventory': {'characters': list(chars)}}


def _section_completion(jsav):
    from .core import checklist
    r = checklist.read(jsav, items=False)
    return {'overall': r.get('overall'), 'lines': r.get('lines')}


_SECTION_FNS = {
    'money': _section_money,
    'ammo': lambda jsav: {'ammo': savedit.ammo(savedit.section(jsav, money.SEC_INV))},
    'items': _section_items,
    'consumables': _section_consumables,
    'garage': _section_garage,
    'world': _section_world,
    'map': _section_map,
    'stats': _section_stats,
    'completion': _section_completion,
}


def show(handle, section=None):
    """Read one section ('money', 'ammo', ...) of an opened save, or all sections.
    With section=None a section that cannot be read reports {'error': code} instead of failing."""
    jsav = handle['jsav']
    if section is not None:
        fn = _SECTION_FNS.get(section)
        if fn is None:
            raise ApiError('bad_section', '%s (valid: %s)' % (section, ', '.join(SECTIONS)))
        try:
            return fn(jsav)
        except Exception as e:
            raise ApiError(getattr(e, 'code', None) or type(e).__name__, str(e)[:160]) from e
    out = {}
    for name, fn in _SECTION_FNS.items():
        try:
            out[name] = fn(jsav)
        except Exception as e:
            out[name] = {'error': getattr(e, 'code', None) or str(e)}
    return out


# ---------------------------------------------------------------- edit builders (shared by CLI set and the window)
def _int_value(field, value):
    try:
        return int(str(value).strip().replace('_', ''))
    except (TypeError, ValueError):
        raise ApiError('bad_value', '%s=%r is not an integer' % (field, value)) from None


def money_change(jsav, inv, kind, new_value):
    """A money.patch change for one scan item (kind: cash, bank, savings, stash, pending)."""
    item = next((x for x in money.scan(jsav)['items'] if x['inv'] == inv and x['kind'] == kind), None)
    if item is None:
        raise ApiError('no_such_money', 'no %s balance for %s' % (kind, 'Lucia' if inv == 0 else 'Jason'))
    if item.get('empty'):
        raise ApiError('empty_money', '%s %s has no money row yet (an empty %s cannot be started here)'
                       % ('Lucia' if inv == 0 else 'Jason', kind, kind))
    return {'inv': item['inv'], 'idx': item['idx'], 'value': item['value'], 'newValue': int(new_value)}


def ammo_change(jsav, inv, ammo_type, new_value):
    row = next((a for a in savedit.ammo(savedit.section(jsav, money.SEC_INV))
                if a['inv'] == inv and a['type'] == ammo_type), None)
    if row is None:
        raise ApiError('no_such_ammo', 'no %s ammo row for %s' % (ammo_type, 'Lucia' if inv == 0 else 'Jason'))
    return {'inv': row['inv'], 'idx': row['idx'], 'value': row['value'], 'newValue': int(new_value)}


def consumables_edits(spec):
    """spec: {who: {consumable_key: qty}} -> a consumables edit body (exact counts, consumables.py 'set' form).
    A qty of 'max'/'all' is resolved by the caller against the read payload."""
    return {'consumables': {who: dict(vals) for who, vals in spec.items() if vals}}


def fleet_edits(repair=False, refuel=False, clean=False):
    """The garage fleet quick actions (garage.py choice 'fleet')."""
    fleet = {}
    if repair:
        fleet['repairAll'] = True
    if refuel:
        fleet['refuelAll'] = True
    if clean:
        fleet['cleanAll'] = True
    return {'garage': {'fleet': fleet}} if fleet else {}


def world_edits(health=None, armour_full=False, fog_choice=None, time_hms=None):
    """A world edit body from the window's/CLI's simple controls."""
    w = {}
    if health is not None:
        w['health'] = float(health)
    if armour_full:
        w['armour'] = 'full'
    if fog_choice is not None:
        w['fog'] = fog_choice
    if time_hms is not None:
        try:
            bits = [int(x) for x in str(time_hms).split(':')]
        except ValueError:
            raise ApiError('bad_value', 'time must be HH:MM or HH:MM:SS') from None
        if len(bits) == 2:
            bits.append(0)
        if len(bits) != 3:
            raise ApiError('bad_value', 'time must be HH:MM or HH:MM:SS')
        w['time'] = {'hour': bits[0], 'minute': bits[1], 'second': bits[2]}
    return {'world': w} if w else {}


def build_set_edits(jsav, assignments):
    """assignments: [(FIELD, raw_value)] from `vicecustom set` -> an edits.json body.
    Fields: money.<kind>.<lucia|jason>=N | ammo.<type>.<who>=N | consumables.<key>.<who>=N|max |
    health=N | armour=full | time=HH:MM[:SS] | map=all|all-but-southwind|<region-key> |
    garage.repair|garage.fuel|garage.clean=true"""
    body = {'money': [], 'ammo': [], 'consumables': {}, 'world': {}}
    fleet = {}
    for field, raw in assignments:
        parts = field.split('.')
        if parts[0] == 'money' and len(parts) == 3 and parts[2] in WHO_INV:
            body['money'].append(money_change(jsav, WHO_INV[parts[2]], parts[1], _int_value(field, raw)))
        elif parts[0] == 'ammo' and len(parts) == 3 and parts[2] in WHO_INV:
            body['ammo'].append(ammo_change(jsav, WHO_INV[parts[2]], parts[1], _int_value(field, raw)))
        elif parts[0] == 'consumables' and len(parts) == 3 and parts[2] in WHO_INV:
            who = parts[2]
            entry = None
            for c in _section_consumables(jsav)['characters']:
                if c['key'] == who:
                    entry = next((x for x in c['consumables'] + c['experimental'] if x['key'] == parts[1]), None)
            if entry is None:
                raise ApiError('bad_field', '%s: no such consumable for %s' % (field, who))
            qty = entry['max'] if str(raw).strip().lower() in ('max', 'all') else _int_value(field, raw)
            body['consumables'].setdefault(who, {})[entry['id']] = qty
        elif field == 'health':
            try:
                body['world']['health'] = float(raw)
            except (TypeError, ValueError):
                raise ApiError('bad_value', '%s=%r is not a number' % (field, raw)) from None
        elif field == 'armour':
            if str(raw).strip().lower() != 'full':
                raise ApiError('bad_value', 'armour only takes: armour=full')
            body['world']['armour'] = 'full'
        elif field == 'time':
            body['world'].update(world_edits(time_hms=raw)['world'])
        elif field == 'map':
            v = str(raw).strip().lower()
            if v == 'all':
                body['world']['fog'] = 'known'
            elif v in ('all-but-southwind', 'except_southwind'):
                body['world']['fog'] = 'except_southwind'
            else:
                body['world']['fog'] = {'regions': [v]}
        elif parts[0] == 'garage' and len(parts) == 2 and parts[1] in ('repair', 'fuel', 'clean'):
            if str(raw).strip().lower() not in ('true', '1', 'yes', 'all'):
                raise ApiError('bad_value', '%s takes true (or all)' % field)
            fleet[{'repair': 'repairAll', 'fuel': 'refuelAll', 'clean': 'cleanAll'}[parts[1]]] = True
        else:
            raise ApiError('bad_field', field)
    out = {}
    if body['money']:
        out['money'] = body['money']
    if body['ammo']:
        out['ammo'] = body['ammo']
    if body['consumables']:
        out['consumables'] = body['consumables']
    if body['world']:
        out['world'] = body['world']
    if fleet:
        out['garage'] = {'fleet': fleet}
    return out


# ---------------------------------------------------------------- preview / apply / write
def _prepare(handle, edits_body):
    try:
        edits = patch.patch_edits(edits_body)
    except ValueError as e:
        raise ApiError('bad_edits', str(e)) from e
    return patch.prepare(handle['jsav'], edits, slot=handle['slot'])


def preview(handle, edits_body):
    """Apply edits to the opened save in memory: {'log': [...], 'edits': {...}}; writes nothing."""
    data, plog = _prepare(handle, edits_body)
    return {'log': plog, 'bytesBefore': len(handle['jsav']), 'bytesAfter': len(data)}


def apply_edits(handle, edits_body, dry_run=False):
    """Apply and (unless dry_run) write back through localorigin (backup first, atomic v<N+1>, verified)."""
    data, plog = _prepare(handle, edits_body)
    result = {'log': plog, 'slot': handle['slot'], 'platform': handle['platform']}
    if dry_run:
        result['dryRun'] = True
        return result
    keys = xbox_keys()
    if keys is None:
        raise ApiError('xbox_keys_missing',
                       'no decryption keys installed; run: vicecustom keys import FILE (stored at %s)' % keys_path())
    try:
        res = localorigin.write_origin_slot(
            handle['path'], handle['slot'], data, keys, backup_root(),
            platform=handle['platform'], template_asav=handle['asav'],
            original_sha256=hashlib.sha256(handle['jsav']).hexdigest(),
            title=handle['title'] or '', percent=patch.platform_percent(data))
    except localorigin.OriginError as e:
        raise _wrap(e) from e
    remember_origin(res['platform'], res['titleRoot'])
    result.update(res)
    return result


# ---------------------------------------------------------------- backups
def backups():
    """Backups made by this tool (newest first): [{id, slot, platform, ...}] from backup-info.json files."""
    root = backup_root()
    out = []
    if root.is_dir():
        for d in sorted(root.iterdir(), reverse=True):
            if not d.is_dir() or not localorigin.BACKUP_ID_RE.fullmatch(d.name):
                continue
            try:
                meta = json.loads((d / 'backup-info.json').read_text('utf-8'))
            except (OSError, ValueError):
                continue
            out.append({k: meta.get(k) for k in
                        ('id', 'platform', 'slot', 'titleRoot', 'previousVersion', 'newVersion', 'created', 'existed')})
    out.sort(key=lambda m: (m.get('created') or 0, m.get('id') or ''), reverse=True)
    return out


def restore(backup_id, force=False):
    """Undo a write by removing the version this tool wrote (localorigin.restore_origin_backup).

    Known limitation (kept from the web app, reported not fixed): if the game saved again after our
    write, its newer version folder still wins on next load, so the old state may not come back."""
    try:
        return localorigin.restore_origin_backup(backup_root(), backup_id, force=force)
    except localorigin.OriginError as e:
        raise _wrap(e) from e
    except (OSError, ValueError) as e:
        raise ApiError('bad_backup', str(e)[:160]) from e


# ---------------------------------------------------------------- schema for edits.json
_GARAGE_CHOICE_KEYS = ('add', 'remove', 'replace', 'properties', 'experimental', 'autosave', 'shared',
                       'moves', 'trunks', 'stance', 'fuel', 'condition', 'radios', 'fleet', 'plates',
                       'upgrades', 'mods', 'partSwaps', 'bulletproof', 'sirens', 'policeKit', 'owners',
                       'specs', 'untrack', 'tracker', 'untag')   # the keys garage._choice reads

# Top-level edit keys accepted by savedit.apply / patch.prepare. The window must handle every one
# (or an explicit page must list it) — see tests/test_gui.py::test_schema_keys_have_window_handlers.
EDIT_KEYS = ('money', 'ammo', 'stats', 'guns', 'items', 'removeItems', 'removeClothing', 'fixVariants',
             'giveTools', 'consumables', 'missingAmmo', 'outfits', 'outfitEditor', 'equip', 'fixInventory',
             'storyHair', 'barber', 'magazineStyles', 'tattoos', 'charLooks', 'npcDress', 'npcWear',
             'eyeColour', 'clearTrunkOutfits', 'completion', 'world', 'garage', 'raw')

# Window page declaration (order = sidebar order). "handles" are top-level edit keys (and/or world.*
# / completion.* subkeys) the page can produce. The GUI renders pages from this list.
WINDOW_PAGES = [
    {'id': 'money', 'label': 'Money', 'experimental': False, 'handles': ['money']},
    {'id': 'ammo', 'label': 'Ammo', 'experimental': False, 'handles': ['ammo', 'missingAmmo']},
    {'id': 'consumables', 'label': 'Consumables', 'experimental': False, 'handles': ['consumables']},
    {'id': 'guns', 'label': 'Guns / weapons', 'experimental': True, 'handles': ['guns', 'fixVariants', 'giveTools']},
    {'id': 'items', 'label': 'Items / wardrobe', 'experimental': True, 'handles': ['items', 'removeItems', 'removeClothing', 'equip']},
    {'id': 'outfits', 'label': 'Outfits', 'experimental': True, 'handles': ['outfits', 'outfitEditor', 'clearTrunkOutfits']},
    {'id': 'appearance', 'label': 'Appearance', 'experimental': True, 'handles': ['storyHair', 'barber', 'magazineStyles', 'tattoos', 'charLooks', 'npcDress', 'npcWear', 'eyeColour']},
    {'id': 'garage', 'label': 'Garage', 'experimental': False, 'handles': ['garage']},
    {'id': 'world', 'label': 'World / player', 'experimental': False, 'handles': ['world']},
    {'id': 'completion', 'label': 'Completion', 'experimental': False, 'handles': ['completion']},
    {'id': 'stats', 'label': 'Stats', 'experimental': False, 'handles': ['stats']},
    {'id': 'raw', 'label': 'Raw save data', 'experimental': True, 'handles': ['raw', 'fixInventory']},
]


def window_pages():
    return [dict(p, handles=list(p['handles'])) for p in WINDOW_PAGES]


def handled_edit_keys():
    out = []
    for p in WINDOW_PAGES:
        for k in p['handles']:
            if k not in out:
                out.append(k)
    return out


def merge_edits(bodies):
    """Merge edit-body dicts into one body (later wins per key; money/ammo/stats lists concat by identity)."""
    merged = {}
    for body in bodies:
        if not isinstance(body, dict):
            continue
        for key, val in body.items():
            if key in ('money', 'ammo', 'stats') and isinstance(val, list):
                merged.setdefault(key, [])
                for item in val:
                    if not isinstance(item, dict):
                        merged[key].append(item)
                        continue
                    if key in ('money', 'ammo'):
                        ident = (item.get('inv'), item.get('idx'))
                        merged[key] = [x for x in merged[key] if not (isinstance(x, dict) and (x.get('inv'), x.get('idx')) == ident)]
                    elif key == 'stats':
                        ident = (item.get('group'), item.get('row'))
                        merged[key] = [x for x in merged[key] if not (isinstance(x, dict) and (x.get('group'), x.get('row')) == ident)]
                    merged[key].append(item)
            elif isinstance(val, dict) and isinstance(merged.get(key), dict):
                _deep_merge(merged[key], val)
            else:
                merged[key] = val
    return {k: v for k, v in merged.items() if v not in (None, {}, [])}


def _deep_merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        elif isinstance(v, list) and isinstance(dst.get(k), list):
            for item in v:
                if item not in dst[k]:
                    dst[k].append(item)
        else:
            dst[k] = v
    return dst


def schema(section=None):
    """Valid keys, ids and limits for edits.json (and for `vicecustom set` fields), from the engine."""
    from .core import consumables, fog, world
    doc = {
        'edits': {
            'money|ammo|stats': 'lists of changes (see money/ammo/stats below)',
            'completion': 'object keyed by savedit.COMPLETION_KEYS: %s' % ', '.join(savedit.COMPLETION_KEYS),
            'world': 'object keyed by any of: %s' % ', '.join(patch.WORLD_KEYS),
            'garage': 'garage.py choice; top-level keys: %s' % ', '.join(_GARAGE_CHOICE_KEYS),
            'guns/items/removeItems/removeClothing/giveTools/consumables/missingAmmo/outfits/outfitEditor/'
            'equip/fixInventory/storyHair/tattoos/barber/magazineStyles/charLooks/npcDress/npcWear/eyeColour':
                'objects in the shape each core module\'s apply() takes (see its docstring)',
            'fixVariants': 'true',
            'clearTrunkOutfits': '"lucia" | "jason" | {"who": ...}',
            'raw': 'list of savebrowse edits',
        },
        'editKeys': list(EDIT_KEYS),
        'windowPages': window_pages(),
        'money': {
            'change': {'inv': '0 (Lucia) | 1 (Jason)', 'idx': 'row index from `show SLOT --section money`',
                       'value': 'current value', 'newValue': 'int',
                       'stacks': 'bool, bank only: allow extra 85,000 stacks', 'repair': 'bool (BuckMe limit fix)',
                       'from': 'one of: %s (pending deposits)' % ', '.join(money.PENDING_SENDERS)},
            'kinds': ['cash', 'bank', 'savings', 'stash', 'pending'],
            'cashMax': money.CASH_MAX, 'bankCeiling': money.BANK_CEILING,
            'pendingSenders': list(money.PENDING_SENDERS),
        },
        'ammo': {
            'types': list(savedit.AMMO_TYPES) + ['speargun'],
            'full': savedit.AMMO_FULL, 'maxUnknownFull': savedit.AMMO_MAX,
            'change': {'inv': '0|1', 'idx': 'row from `show SLOT --section ammo`', 'value': 'current', 'newValue': '1..max'},
        },
        'stats': {
            'types': savedit.TYPE_RANGE,
            'change': {'group': 'stats group hash $0x...', 'row': 'int', 'base': 'int', 'qual': 'int',
                       'owner': 'int (0 total, 1 Lucia, 2 Jason)', 'value': 'current', 'newValue': 'per type range'},
            'protected': 'money-mirror rows (cash/bank/savings/stash stats) are refused',
        },
        'world': {
            'keys': list(patch.WORLD_KEYS),
            'health': '1..%g' % world.HEALTH_MAX,
            'armour': '"full"',
            'time': "{'hour':0..23,'minute':0..59,'second':0..59,'month':1..12,'day':1..days-in-month}",
            'fog': "'known' | 'except_southwind' | {'leave': region-key, 'clearFog': bool} | {'regions': [region-key,...]}",
            'fogRegions': sorted(fog.PLACE),
        },
        'consumables': {
            'choice': "{'lucia': 'all' | [hex ids] | {hex id: 0..max}, 'jason': ...}",
            'items': {key: {'id': consumables.fl.hexid(h), 'max': most}
                      for key, h, most in consumables.CONSUMABLES},
            'experimental': {key: {'id': consumables.fl.hexid(h), 'max': most}
                             for key, h, most in consumables.EXPERIMENTAL},
        },
        'garage': {
            'fleet': {'repairAll': 'bool', 'refuelAll': 'bool', 'cleanAll': 'bool',
                      'biggerTrunkAll': 'bool', 'radioAll': 'station hash/name'},
            'choiceKeys': list(_GARAGE_CHOICE_KEYS),
        },
        'garageFleet': {'repairAll': 'bool', 'refuelAll': 'bool', 'cleanAll': 'bool',
                        'biggerTrunkAll': 'bool', 'radioAll': 'station hash/name'},
        'setFields': [
            'money.<cash|bank|savings|stash|pending>.<lucia|jason>=N',
            'ammo.<type>.<lucia|jason>=N',
            'consumables.<key>.<lucia|jason>=N|max',
            'health=N', 'armour=full', 'time=HH:MM[:SS]',
            'map=all|all-but-southwind|<region-key>',
            'garage.repair|garage.fuel|garage.clean=true',
        ],
        'completionKeys': list(savedit.COMPLETION_KEYS),
        'autosaveMax': savedit.AUTOSAVE_MAX,
    }
    if section is None:
        return doc
    if section not in doc:
        raise ApiError('bad_section', '%s (valid: %s)' % (section, ', '.join(doc)))
    return {section: doc[section]}