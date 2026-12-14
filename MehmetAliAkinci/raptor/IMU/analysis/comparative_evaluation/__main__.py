"""Reproducible one-thread-per-worker CPU evaluation entry point."""
import os
for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
from .study import main
if __name__ == '__main__':
    main()
