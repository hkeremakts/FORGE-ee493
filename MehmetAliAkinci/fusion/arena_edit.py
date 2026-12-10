"""The "Alan ve Anchor Ayarları" panel: the live map's setup form (livemap/editor.py) for the fusion page.

Reused, not re-implemented: the form values, the file text and every check come from livemap.editor
(form_values, build = render + load_config + check_arena). One conversion place: the form is in the
units of the arena file (localization.coordinate_system); every message the map draws is in metres
(livemap.state.arena_message). The page never converts: it asks for a preview of the typed values.

Where the values go is decided by the caller (web.py, station.py): the live arena file read by the UWB
solver, never a recorded session's copy and never the synthetic demo file.
"""
from dataclasses import replace
import os
from pathlib import Path
import re

from . import paths
from livemap.check import check_arena
from livemap.editor import build, form_values
from livemap.state import arena_message
from localization.coordinate_system import from_metres, load_config

STALE_AFTER_S = 1.0          # as livemap/app.py

# The English texts of livemap/editor.py, livemap/check.py and fusion/uwb_adapter.py, for the Turkish page.
# An unknown text is shown as it is, in English.
_TURKISH = [
    (r'^(x|y) (min|max) must be a number$',
     lambda m: f"{m[1]} {'en küçük' if m[2] == 'min' else 'en büyük'} değeri bir sayı olmalı."),
    (r'^tag height must be a number$', 'Etiket yüksekliği (tag z) bir sayı olmalı.'),
    (r'^A(\d+) ([xyz]) \(fill x, y and z, or leave all three empty\) must be a number$',
     r'A\1 \2 bir sayı olmalı: x, y ve z’nin üçünü de doldurun ya da ölçülmediyse üçünü de boş bırakın.'),
    (r'^(.+) must be a number$', r'\1 bir sayı olmalı.'),
    (r'^the form is incomplete$', 'Form eksik.'),
    (r'^each "to" value must be larger than its "from" value$',
     'Her “en büyük” değer “en küçük” değerden büyük olmalı (x en büyük > x en küçük, y en büyük > y en küçük).'),
    (r'^A(\d+) at x = (\S+), y = (\S+) (\w+) is outside the arena \(x (\S+) to (\S+), y (\S+) to (\S+)\)\.$',
     r'A\1 (x = \2, y = \3 \4) alanın dışında (x: \5 … \6, y: \7 … \8). Alan sınırlarını genişletin ya da anchor değerini düzeltin.'),
    (r'^A(\d+) and A(\d+) are at the same place \(x = (\S+), y = (\S+) (\w+)\)\.$',
     r'A\1 ve A\2 aynı yerde (x = \3, y = \4 \5).'),
    (r'^(.+): position is still TODO in the arena file, so (?:it is|they are) not used\.$',
     r'\1: konumu girilmemiş (TODO), kullanılmıyor.'),
    (r'^A position needs 3 anchors, but only (\d+) can be used\. The map will show NO FIX\.$',
     r'Konum için en az 3 anchor gerekir; şu an yalnız \1 kullanılabilir. UWB konumu hesaplanamaz (NO FIX).'),
    (r'^(.+) are almost on one straight line, so no position can be calculated\. Move one of them off the line\.$',
     r'\1 neredeyse aynı doğru üzerinde: konum hesaplanamaz. Birini doğrunun dışına taşıyın.'),
    (r'^(.+) are close to one straight line\. Expect large errors across that line\.$',
     r'\1 bir doğruya yakın: o doğruya dik yönde büyük hata beklenir.'),
    (r'^Without A(\d+), the other anchors are close to one straight line: expect large errors or NO FIX whenever it times out\.$',
     r'A\1 olmadan diğer anchor’lar bir doğruya yakın: A\1 ölçüm vermezse büyük hata ya da NO FIX beklenir.'),
    (r'^(.+): height z is missing and counts as 0\. The other anchors have one\.$',
     r'\1: yükseklik (z) yok, 0 sayılıyor; diğer anchor’larda var.'),
    (r'^This file holds invented anchor positions for the demo\..*$',
     'Bu dosya demo için uydurulmuş anchor konumları içeriyor; gerçek alan için kullanılamaz.'),
    (r'^A(\d+) is missing under anchors\..*$', r'A\1 dosyada yok: x, y, z girin ya da ölçülmediyse boş bırakın.'),
    (r'^tag_z is 0 in the arena file\..*$',
     'Etiket yüksekliği (tag z) 0: etiket anteni gerçekten yerde değilse bu bir ölçüm değildir. Ölçüp girin.'),
]


def turkish(text):
    """One message of the checks in Turkish (the original English if it is not known)."""
    for pattern, replacement in _TURKISH:
        match = re.match(pattern, text)
        if match:
            return replacement(match) if callable(replacement) else match.expand(replacement)
    return text


def turkish_all(text):
    return '\n'.join(turkish(line) for line in str(text).splitlines() if line.strip())


def warnings_of(config, mode='live'):
    """(errors, warnings) of an arena, in Turkish, with the tag_z note of uwb_adapter.open_uwb_map."""
    errors, warnings = check_arena(config, 'live' if mode == 'live' else 'demo')
    if config.tag_z == 0:
        warnings = warnings + ['tag_z is 0 in the arena file.']
    return [turkish(e) for e in errors], [turkish(w) for w in warnings]


def form_document(config, label, editable, notes=(), units=None, mode='live'):
    """What the panel shows: the form in the units of the arena file, where it comes from, what is wrong.
    units: show another file's values in these units (they will be saved into a file that uses them)."""
    shown = config if units in (None, config.units) else replace(config, units=units)
    errors, warnings = warnings_of(config, mode)
    return {'form': form_values(shown), 'units': shown.units, 'per_metre': from_metres(1.0, shown.units),
            'file': label, 'editable': bool(editable), 'notes': list(notes), 'errors': errors,
            'warnings': warnings, 'version': config.version}


def preview(config, form, mode='live'):
    """The arena message (metres) and warnings the typed values would give. Raises ValueError in Turkish."""
    text, new, warnings = checked(config, form, mode)
    message = arena_message(new, 'preview', mode, STALE_AFTER_S)
    if new.tag_z == 0:
        warnings = warnings + [turkish('tag_z is 0 in the arena file.')]
    return {'ok': True, 'arena': message, 'width_m': round(new.width, 4), 'height_m': round(new.height, 4),
            'warnings': warnings, 'units': new.units}


def checked(config, form, mode='live'):
    """(file text, new config, Turkish warnings) through livemap.editor.build, or ValueError in Turkish."""
    try:
        text, new, warnings = build(config, form, 'live' if mode == 'live' else 'demo')
    except ValueError as exc:
        raise ValueError(turkish_all(exc)) from None
    return text, new, [turkish(w) for w in warnings]


def write_atomic(path, text):
    """The whole file or nothing (a cut write would leave the solver without an arena at the next start)."""
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(text, encoding='utf-8', newline='\n')
    os.replace(temporary, path)


def describe(path):
    """A short label for an arena file: its path inside MehmetAliAkinci, or the name."""
    path = Path(path).resolve()
    try:
        return path.relative_to(paths.ROOT).as_posix()
    except ValueError:
        return path.name


# ---- earlier arena files (read only): the copies saved with live-map and fusion sessions
def arena_sources(limit=30):
    """Arena files that sessions used, newest first. They are offered as a starting point for the form only;
    loading one changes nothing until the user saves, and it is labelled as not checked today."""
    found = []
    for pattern in ('raptor/UWB/logs/live_map/*/arena.yaml', 'fusion/data/sessions/*/arena.yaml'):
        for path in paths.ROOT.glob(pattern):
            try:
                config = load_config(path)
            except (OSError, ValueError):
                continue
            if config.source.get('synthetic_only'):
                continue
            measured = sorted(a.anchor_id for a in config.anchors.values() if a.enabled)
            found.append({'id': path.relative_to(paths.ROOT).as_posix(), 'session': path.parent.name,
                          'anchors': len(measured), 'tag_z_m': config.tag_z, 'mtime': path.stat().st_mtime})
    found.sort(key=lambda item: item['mtime'], reverse=True)
    return found[:limit]


def source_path(source_id):
    """The file of an id from arena_sources() (nothing else can be opened this way)."""
    for item in arena_sources(limit=1000):
        if item['id'] == source_id:
            return paths.ROOT / item['id']
    raise ValueError('bu dosya listede yok')
