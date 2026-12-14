"""Check that the Position tab's English table covers Mehmet Ali's current Turkish texts.

    python tools/position_tr_check.py [path/to/MehmetAliAkinci]

Collects the Turkish text of his page (fusion/web/index.html) and of his server messages (fusion/*.py), splits it at
the places where numbers or names are filled in, and lists every phrase that gs/position/translations_en.json does not
translate yet. Add those to the JSON (a list of [Turkish, English]; longest phrases are matched first, whole words
only) and run this again. Phrases without Turkish letters (e.g. "Pi adresi") are found only by the word list below,
so also look at the page in the app.
"""
import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent.parent / "MehmetAliAkinci"
TABLE = HERE.parent / "gs" / "position" / "translations_en.json"
TR_CHARS = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
TR_WORDS = re.compile(r"\b(ve|yok|ile|için|bir|bu|değil|yalnız|henüz|kayıt|kaydı|alan|ayar|başla|durdur|konum|sorun|"
                      r"bağlantı|güncel|veri|deney|program|dosya|sayfa|harita|izler?|gerçek|sentetik|canlı|senaryo|"
                      r"onayla|kapat|aç|seç|uygula|vazgeç|yeniden|dene|bekle|hazır|eski|yeni|durum|gelişmiş|ölç|örnek|"
                      r"hız|sapma|kalibrasyon|araç|duruyor|tamam|hata|uyarı|çalış|başlat|kes|mesafe|nokta|geliyor|"
                      r"gelmiyor|paket|sonra|eksik|bitti|sakin|uzunluk|etiket|oturum|adresi|hareket)\w*", re.I)


def turkish(s):
    s = s.strip()
    return len(re.sub(r"[^A-Za-zçğıöşüÇĞİÖŞÜ]", "", s)) >= 2 and (TR_CHARS.search(s) or TR_WORDS.search(s))


found = {}
def add(s, where):
    for part in re.split(r"\$\{[^}]*\}|\{[^{}]*\}|\\\d+|\(\?P?[^)]*\)|\([^)]*\\[sd][^)]*\)", s):         # split out JS ${} and Python {} placeholders
        part = part.strip(" \n\t")
        if part and turkish(part):
            found.setdefault(part, where)
# HTML: text nodes and attributes; JS string literals in <script>
html = (ROOT / "fusion/web/index.html").read_text(encoding="utf-8")
class P(HTMLParser):
    def __init__(s): super().__init__(); s.in_script = False
    def handle_starttag(s, tag, attrs):
        s.in_script = tag in ("script", "style")
        for k, v in attrs:
            if k in ("title", "placeholder", "aria-label", "alt", "value", "data-tip") and v: add(v, "html@" + k)
    def handle_endtag(s, tag):
        if tag in ("script", "style"): s.in_script = False
    def handle_data(s, d):
        if s.in_script:
            for m in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`", d):
                lit = next(g for g in m.groups() if g is not None)
                lit = re.sub(r"<[^>]+>", "\n", lit.encode().decode("unicode_escape", "ignore") if "\\u" in lit else lit)
                for piece in lit.split("\n"): add(piece, "js")
        elif d.strip(): add(d, "html")
P().feed(html)
# Python: string constants and f-string constant parts
for rel in ["fusion/station.py", "fusion/status.py", "fusion/web.py", "fusion/runtime.py", "fusion/arena_edit.py",
            "fusion/core.py", "fusion/estimators.py", "fusion/session.py", "fusion/acquisition.py", "fusion/imu_profile.py",
            "fusion/synthetic.py", "fusion/recordings.py", "fusion/sensors.py", "fusion/uwb_adapter.py"]:
    p = ROOT / rel
    if not p.exists(): continue
    tree = ast.parse(p.read_text(encoding="utf-8")); skip = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Module, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc: skip.add(doc)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value not in skip:
            add(node.value, rel)

table = {tr for tr, _ in json.load(open(TABLE, encoding="utf-8"))}
missing = sorted((s, w) for s, w in found.items() if s not in table and not s.isascii() or
                 (s not in table and TR_WORDS.search(s) and len(s) < 200))
for s, w in missing:
    print("%-22s %s" % (w, s.replace("\n", " ")))
print("%d phrase(s) not in %s" % (len(missing), TABLE.name))
