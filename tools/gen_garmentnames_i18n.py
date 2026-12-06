# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Builds engine/garmentnames_i18n.py: the wardrobe's garment names in the page's other languages. DISPLAY ONLY, like
garmentnames.py.

    python3 -I tools/gen_garmentnames_i18n.py --catalog <catalog_sp.zmt> --lang <lang dir> [--desc <dir>] [--check]

--catalog   the game's single-player item database as vicerpf writes it decoded (see tools/gen_gamenames.py)
--lang      the folder holding the game's text tables per language as JSON, as `vicerpf convert` writes
            data.rpf/data/lang/<language>_final.rpf (american_final.rpf, german_final.rpf, ...); only the idb_clothing,
            idb_cosmetic and idb_phone_mod tables are read
--desc      a folder of desc_<code>.json files ({"English": "translation"}): Save Garage's own descriptive names
            (garmentnames.LABELS words that aren't the game's text, and itemcatalog.TYPES), translated with the page's
            translation tooling. Without it the module's present DESC is kept.
--check     build and compare with engine/garmentnames_i18n.py; exit 1 when they differ (nothing written)
The game files are read as data at run time and never copied: only the names below come out of them.

THE NAMES
  The item database links an item id to two text labels (tools/gen_gamenames.py, THE LINK): its name and its variant
  (a garment's colour or print). The labels are the same in every language; each language's text tables give their
  text. A name is "Name (Variant)", the variant left out where it is the name, exactly as the English names of
  garmentnames.py and gamenames.py are made (the English tables reproduce every one of them; checked here).
  ITEMS holds every item of the item database whose name label is a clothing, cosmetic or phone text (the wardrobe's
  items), TEXT the labels' text per language. The game ships no Dutch or Arabic text: the page shows the game's English
  names there, as the game itself does for those players, and translates only Save Garage's own descriptive names
  (DESC).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tools'))
import gen_gamenames as GG  # noqa: E402
import garmentnames  # noqa: E402
import itemcatalog as IC  # noqa: E402

OUT = ROOT / 'engine' / 'garmentnames_i18n.py'
TABLES = ('idb_clothing', 'idb_cosmetic', 'idb_phone_mod')
# the page's languages (ui/i18n.js) -> the game's text tables; None: the game has no text in that language
LANGS = {'de': 'german', 'nl': None, 'fr': 'french', 'es': 'spanish', 'pt-BR': 'brazilian', 'it': 'italian',
         'pl': 'polish', 'ru': 'russian', 'ar': None, 'ja': 'japanese', 'ko': 'korean', 'zh-CN': 'chinesesimp'}


def read_tables(folder):
    """{label hash: text} of the clothing and cosmetic tables of one language."""
    out = {}
    for t in TABLES:
        f = Path(folder) / (t + '.json')
        for k, v in json.loads(f.read_text('utf-8')).items():
            try:
                out[int(k, 16)] = GG.clean(v)
            except ValueError:
                continue
    return out


def descriptive():
    """Save Garage's own English names to translate: the non-game words of garmentnames.LABELS and the type words."""
    return sorted({v[0] for v in garmentnames.LABELS.values() if v[4] != 'game'} | set(IC.TYPES.values()))


def build(catalog, lang_dir, desc_dir):
    _, rel = GG.read_catalog(catalog)
    lang_dir = Path(lang_dir)
    en = read_tables(lang_dir / 'american_final.rpf')
    items = {}
    for h, r in rel.items():
        name = next((x for x in r.get(GG.NAME, []) if x in en), None)
        variant = next((x for x in r.get(GG.VARIANT, []) if x in en), None)
        if name is None and r.get(GG.NAME):
            continue                                           # its name's label has no text here: not a wardrobe item
        name = name if name is not None else variant
        if name is None:
            continue
        if variant is not None and en[variant] == en[name]:
            variant = None
        items['%08x' % h] = [name, variant]
    # the check: the English made this way is garmentnames' game text, for every one of them
    for h, p in garmentnames.LABELS.items():
        if p[4] == 'game' and h in items:
            n, v = items[h]
            if en[n] + (' (%s)' % en[v] if v is not None else '') != p[0]:
                raise SystemExit('%s: %r is not garmentnames %r' % (h, en[n], p[0]))
    used = sorted({x for p in items.values() for x in p if x is not None})
    text = {}
    for code, game in LANGS.items():
        if not game:
            continue
        t = read_tables(lang_dir / ('%s_final.rpf' % game))
        text[code] = {'%08x' % x: t[x] for x in used if t.get(x)}
    if desc_dir:
        want, desc = descriptive(), {}
        for code in LANGS:
            d = json.loads((Path(desc_dir) / ('desc_%s.json' % code)).read_text('utf-8'))
            desc[code] = {k: d[k].strip() for k in want if d.get(k, '').strip()}
    else:
        try:
            import garmentnames_i18n as cur
            desc = cur.DESC
        except ImportError:
            desc = {}
    items = {h: ['%08x' % n, '%08x' % v if v is not None else None] for h, (n, v) in items.items()}
    return items, text, desc


def render(items, text, desc):
    head = '''# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The wardrobe's garment names in the page's other languages. Generated by tools/gen_garmentnames_i18n.py from the
game's item database and its text in each language it ships (the owner's game files, read at run time); do not edit.

DISPLAY ONLY, like garmentnames.py: names for people to read and search. Nothing that checks or writes a save reads
them.

LANGS: the page's language -> the game's text tables it comes from; None: the game ships no text in it (Dutch, Arabic),
  so the game's English names stay, as the game shows them to those players.
ITEMS: item hash -> [name label, variant label or None], the same labels in every language.
TEXT: language -> {label: text}.
DESC: language -> {English: translation} for Save Garage's own descriptive names (garmentnames.LABELS words that aren't
  the game's text, and itemcatalog.TYPES), translated with the page's translation tooling.
names(lang) gives {item hash: name} for the page; coverage() what share of the wardrobe's names each language has.
"""
'''
    j = lambda v: json.dumps(v, ensure_ascii=False)
    body = 'LANGS = %s\n\n' % json.dumps(LANGS).replace('null', 'None')
    table = lambda t: ''.join('        %s: %s,\n' % (j(k), j(v)) for k, v in sorted(t.items()))
    body += 'ITEMS = {\n' + ''.join('    %s: %s,\n' % (j(h), j(v).replace('null', 'None'))
                                   for h, v in sorted(items.items())) + '}\n\n'
    body += 'TEXT = {\n' + ''.join('    %s: {\n%s    },\n' % (j(c), table(t)) for c, t in text.items()) + '}\n\n'
    body += 'DESC = {\n' + ''.join('    %s: {\n%s    },\n' % (j(c), table(t)) for c, t in desc.items()) + '}\n'
    tail = '''

def name(lang, h):
    """The game's name of a wardrobe item (int or 8 hex digits) in a language, its variant in brackets, or None."""
    p, t = ITEMS.get(h if isinstance(h, str) else '%08x' % (h & 0xffffffff)), TEXT.get(lang)
    if not p or not t or p[0] not in t or (p[1] and p[1] not in t):
        return None
    return t[p[0]] + (' (%s)' % t[p[1]] if p[1] else '')


def names(lang):
    """{item hash: name in this language} for the page: the game's text where it has the item, else Save Garage's own
    descriptive name translated (garmentnames.LABELS); {} for English or a language Save Garage doesn't know."""
    import garmentnames
    if lang not in LANGS:
        return {}
    d, out = DESC.get(lang, {}), {}
    for h, p in garmentnames.LABELS.items():
        n = name(lang, h) if p[4] == 'game' else d.get(p[0])
        if n:
            out[h] = n
    for h in ITEMS:
        if h not in out:
            n = name(lang, h)
            if n:
                out[h] = n
    return out


def types(lang):
    """{type token: type word in this language} for itemcatalog.TYPES (the names of pieces with no other name)."""
    import itemcatalog
    d = DESC.get(lang, {})
    return {k: d[v] for k, v in itemcatalog.TYPES.items() if v in d}


def coverage():
    """{lang: {"game": [translated, of], "own": [translated, of], "all": [translated, of]}} over garmentnames.LABELS:
    the game's names, Save Garage's own descriptive ones, and both."""
    import garmentnames
    out = {}
    for lang in LANGS:
        n, g, o = names(lang), [0, 0], [0, 0]
        for h, p in garmentnames.LABELS.items():
            c = g if p[4] == 'game' else o
            c[1] += 1
            c[0] += h in n
        out[lang] = {'game': g, 'own': o, 'all': [g[0] + o[0], g[1] + o[1]]}
    return out
'''
    return head + body + tail


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--catalog', required=True, type=Path)
    ap.add_argument('--lang', required=True, type=Path)
    ap.add_argument('--desc', type=Path)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    items, text, desc = build(a.catalog, a.lang, a.desc)
    out = render(items, text, desc)
    if '\u2014' in out:
        raise SystemExit('an em dash in the names')
    print('items', len(items), 'labels', {c: len(t) for c, t in text.items()},
          'descriptive', {c: len(t) for c, t in desc.items()})
    if a.check:
        same = OUT.exists() and OUT.read_text('utf-8') == out
        print('up to date' if same else 'engine/garmentnames_i18n.py differs')
        sys.exit(0 if same else 1)
    OUT.write_text(out, 'utf-8')
    print('wrote', OUT, len(out), 'bytes')


if __name__ == '__main__':
    main()
