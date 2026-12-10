#!/usr/bin/env python3
"""Entry point: ``python fusion_cli.py <command>`` from this folder (``python3`` on the Pi). See README.md."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
# Import the package as ``fusion`` from its parent folder, not its modules as top-level names.
sys.path[:] = [p for p in sys.path if Path(p or '.').resolve() != HERE]
sys.path.insert(0, str(HERE.parent))

from fusion.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main())
