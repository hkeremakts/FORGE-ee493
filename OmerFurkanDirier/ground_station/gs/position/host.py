"""Run Mehmet Ali's fusion page servers inside this app, with his code unchanged.

    Live              his "station" (fusion_cli.py station): the page here, the sensors and estimators on the Pi.
                      It copies his code to the Pi over ssh/scp and starts it there (see MehmetAliAkinci/fusion).
    Recording Review  his "review" server: recorded sessions, on this PC only.
    Demo              his "demo" server: synthetic data, on this PC only.

Each one is his own server class, bound to a free port on 127.0.0.1; the window shows its page.

Two adapters, applied to his modules at runtime and only inside this app (his files are not edited):
  * ssh, scp and git run without a console window (this app has no console; every call would flash one);
  * ssh accepts the Pi's host key the first time (StrictHostKeyChecking=accept-new, like answering "yes"), so a
    teammate's first start does not fail with "Host key verification failed". A changed key is still refused.
"""
import hashlib
import importlib
import os
import shutil
import subprocess
import sys

from .. import resource_path
from ..config import APP_DIR

POSITION_DIR = os.path.join(APP_DIR, "position")
ARENA_FILE = os.path.join(POSITION_DIR, "arena_live.yaml")
ARENA_SEED_HASH = os.path.join(POSITION_DIR, "arena_live.seed.sha256")
PI_PROGRAM_PORT = 8090          # his program on the Pi; the same port his own tools use


class FusionUnavailable(Exception):
    pass


def mehmet_root():
    """MehmetAliAkinci folder: shipped with the exe, or next to this folder in the team repo."""
    for c in (resource_path("MehmetAliAkinci"),
              os.path.join(os.path.dirname(resource_path()), "..", "MehmetAliAkinci")):
        if os.path.exists(os.path.join(c, "fusion", "web.py")):
            return os.path.abspath(c)
    raise FusionUnavailable("Mehmet Ali's fusion code (MehmetAliAkinci/fusion) was not found. In the team repo, "
                            "run git pull.")


class _QuietSubprocess:
    """Stands in for the subprocess module inside his modules: same functions, but no console windows."""

    def __getattr__(self, name):
        return getattr(subprocess, name)

    @staticmethod
    def _quiet(kwargs):
        if os.name == "nt":
            kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        return kwargs

    def run(self, *args, **kwargs):
        return subprocess.run(*args, **self._quiet(kwargs))

    def Popen(self, *args, **kwargs):  # noqa: N802 - same name as subprocess.Popen
        return subprocess.Popen(*args, **self._quiet(kwargs))


_mods = None


def load():
    """Import his package once (from the repo or the exe) and apply the adapters. Returns (station, web, config)."""
    global _mods
    if _mods is not None:
        return _mods
    root = mehmet_root()
    if root not in sys.path:
        sys.path.insert(0, root)
    importlib.import_module("fusion.paths")          # puts his UWB and IMU folders on sys.path
    station = importlib.import_module("fusion.station")
    web = importlib.import_module("fusion.web")
    config = importlib.import_module("fusion.config")
    runtime = importlib.import_module("fusion.runtime")
    quiet = _QuietSubprocess()
    for mod in (station, runtime):
        if hasattr(mod, "subprocess"):
            mod.subprocess = quiet
    if not any("StrictHostKeyChecking" in o for o in station.SSH_OPTIONS):
        station.SSH_OPTIONS = list(station.SSH_OPTIONS) + ["-o", "StrictHostKeyChecking=accept-new"]
    _mods = (station, web, config)
    return _mods


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def arena_file():
    """This app's copy of his live arena file (his page writes it when arena settings are saved).

    Seeded from MehmetAliAkinci/raptor/UWB/config/arena_live.yaml. When his file changes (new anchor positions in the
    repo or a new exe) and this copy was not edited here, the copy is refreshed; an edited copy is kept."""
    os.makedirs(POSITION_DIR, exist_ok=True)
    seed = os.path.join(mehmet_root(), "raptor", "UWB", "config", "arena_live.yaml")
    if not os.path.exists(seed):
        raise FusionUnavailable("Arena file not found: %s" % seed)
    seed_hash = _sha(seed)
    old_seed = open(ARENA_SEED_HASH).read().strip() if os.path.exists(ARENA_SEED_HASH) else None
    if not os.path.exists(ARENA_FILE) or (old_seed and old_seed != seed_hash and _sha(ARENA_FILE) == old_seed):
        shutil.copyfile(seed, ARENA_FILE)
        with open(ARENA_SEED_HASH, "w") as f:
            f.write(seed_hash)
    return ARENA_FILE


class PageServer:
    """One of his servers, running in this process. url is set after start()."""

    def __init__(self, kind):
        self.kind = kind            # live, review, demo
        self.url = None
        self.server = None
        self.app = None

    @property
    def running(self):
        return self.server is not None

    def start_live(self, pi_address, user, key, sessions_dir):
        station, web, _ = load()
        os.makedirs(sessions_dir, exist_ok=True)
        transport = station.SshTransport(pi_address, user=user, key=key)
        app = station.Station(pi_address, PI_PROGRAM_PORT, arena_file(), (), transport=transport, key=key,
                              sessions_dir=sessions_dir)
        self._serve(web, app)
        try:
            app.start()
        except Exception:
            self.stop()
            raise
        return self.url

    def start_local(self, sessions_dir):
        """Recording Review or Demo (nothing on the Pi)."""
        _, web, config = load()
        os.makedirs(sessions_dir, exist_ok=True)
        app = web.ServeApp(config.load(None, []), sessions_root=sessions_dir, assignments=[],
                           purpose="review" if self.kind == "review" else "demo")
        if self.kind == "demo":
            app.speed = 1.0
            app.load_demo("tour")
        self._serve(web, app)
        app.start()
        return self.url

    def _serve(self, web, app):
        server = web.FusionServer(("127.0.0.1", 0), app)       # any free port
        server.start()
        self.server, self.app = server, app
        self.url = "http://127.0.0.1:%d/" % server.server_address[1]

    def stop(self):
        """Stop the page server; Live also stops his program on the Pi and copies new sessions. Returns lines."""
        server, app, self.server, self.app, self.url = self.server, self.app, None, None, None
        lines = []
        if server is not None:
            server.stop()
        if app is not None:
            if self.kind == "live":
                lines = list(app.shutdown())
            else:
                app.stop()
        return lines

    def info(self):
        """Live only: his one-line connection state, e.g. 'Connected: ...' (Turkish; translated in the page)."""
        if self.kind == "live" and self.app is not None:
            try:
                return self.app.station_info().get("text", "")
            except Exception:  # noqa: BLE001 - only a display line
                return ""
        return ""
