"""English for Mehmet Ali's Turkish fusion page and messages (table: translations_en.json, next to this file).

The table is made by tools/position_tr_extract.py + tools/position_tr_build.py from his page and server code. When he
adds or changes Turkish text, run them again; until then a new phrase simply stays Turkish.
"""
import json
import os
import re

from .. import resource_path

_HERE = os.path.dirname(os.path.abspath(__file__))
_pairs = None
_rx = None
_L = r"[^\W\d_]"            # a letter, in any language


def _table_path(name):
    for base in (_HERE, resource_path("gs", "position")):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(name)


def pairs():
    global _pairs
    if _pairs is None:
        with open(_table_path("translations_en.json"), encoding="utf-8") as f:
            _pairs = [tuple(p) for p in json.load(f)]
        _pairs.sort(key=lambda p: -len(p[0]))        # longest first: whole sentences win over their words
    return _pairs


def translate(text):
    """English for one message (whole Turkish phrases replaced, everything else kept)."""
    global _rx
    if not text:
        return text
    if _rx is None:
        parts = []
        for tr, _ in pairs():
            p = re.escape(tr)
            if re.match(_L, tr):
                p = r"(?<!" + _L + ")" + p
            if re.search(_L + "$", tr):
                p += r"(?!" + _L + ")"
            parts.append(p)
        _rx = (re.compile("|".join(parts)), dict(pairs()))
    rx, table = _rx
    return rx.sub(lambda m: table[m.group(0)], text)


def page_script():
    """The JavaScript injected into his page (translate.js with the table filled in)."""
    with open(_table_path("translate.js"), encoding="utf-8") as f:
        src = f.read()
    return src.replace("__PAIRS__", json.dumps([list(p) for p in pairs()], ensure_ascii=False))
