"""Local, research-only Standout recipes. A checkout without the catalogue offers no variants."""

from functools import lru_cache
import json
from pathlib import Path


CATALOGUE = Path(__file__).resolve().parents[1] / 'data' / 'standout.json'


@lru_cache(maxsize=1)
def recipes():
    try:
        rows = json.loads(CATALOGUE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    return {(row['model'], row['preset']): row for row in rows}
