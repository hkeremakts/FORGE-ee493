"""Files of one map session: raw.log (serial bytes), fixes.jsonl, the arena file used, session.json."""
from datetime import datetime
import json
from pathlib import Path
import shutil

from .sources import utc_now


class Session:
    def __init__(self, root, config_path, info):
        name, number = 'map_' + datetime.now().strftime('%Y%m%d_%H%M%S'), 1
        while True:
            self.folder = Path(root) / (name if number == 1 else f'{name}_{number}')
            try:
                self.folder.mkdir(parents=True)
                break
            except FileExistsError:  # started twice in a second
                number += 1
        config_path = Path(config_path)
        shutil.copyfile(config_path, self.folder / ('arena' + config_path.suffix))
        self.raw_path = self.folder / 'raw.log'
        self.info = dict(info, started_utc=utc_now(), config_file=config_path.name)
        self.fixes = (self.folder / 'fixes.jsonl').open('x', encoding='utf-8', newline='\n')
        self._save()

    def _save(self):
        (self.folder / 'session.json').write_text(json.dumps(self.info, indent=2) + '\n', encoding='utf-8')

    def new_arena(self, config_path):
        """The arena changed during the session. Replay uses the newest; older ones are kept."""
        current = self.folder / ('arena' + Path(config_path).suffix)
        number = self.info.get('arena_changes', 0) + 1
        current.replace(self.folder / f'arena_before_change_{number}{current.suffix}')
        shutil.copyfile(config_path, current)
        self.info['arena_changes'] = number
        self._save()

    def write(self, record):
        self.fixes.write(json.dumps(record, separators=(',', ':')) + '\n')
        self.fixes.flush()

    def close(self, summary):
        self.fixes.close()
        self.info.update(summary, ended_utc=utc_now())
        self._save()


def open_session(path):
    """(raw log, arena file or None) of a session folder, or of a plain capture file."""
    path = Path(path)
    if path.is_file():
        return path, None
    raw = path / 'raw.log'
    if not raw.is_file():
        raise FileNotFoundError(f'{path} is neither a recorded log nor a session folder with raw.log')
    return raw, next(iter(sorted(path.glob('arena.*'))), None)
