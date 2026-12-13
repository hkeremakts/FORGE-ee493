"""Vendored upstream RINS-W code (M. Brossard, A. Barrau, S. Bonnabel; MIT License, see LICENSE in this folder).

Source: https://github.com/mbrossar/RINS-W, commit 35fa92c14e8e5076ed9f0c9b860b165a260eeb62 (2020-08-08), files src/*.py.
The files here are the upstream files with the minimal compatibility edits listed in upstream.patch (relative imports,
CPU instead of CUDA, torch.solve -> torch.linalg.solve, unused matplotlib import removed, optional termcolor). Every
edit is marked "[RAPTOR]". The numerical algorithm is unchanged. Provenance and checksums: ../PROVENANCE.md.
Do not edit these files for RAPTOR features: adapt in ../filter.py, ../detector.py and ../navigator.py instead.
"""
