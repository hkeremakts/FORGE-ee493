"""python -m fusion.imu_research {audit,benchmark,optimize,figures,compare} (run from MehmetAliAkinci)."""
import argparse
import json

from . import benchmark as bm


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m fusion.imu_research')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('audit', help='dataset audit -> results/dataset_audit.md')
    b = sub.add_parser('benchmark', help='synthetic Monte Carlo + recorded sessions -> results/benchmark*.md/json')
    b.add_argument('--seeds', choices=sorted(bm.SEEDS), default='eval')
    b.add_argument('--workers', type=int, default=6)
    b.add_argument('--variants', default=','.join(bm.MAIN))
    b.add_argument('--scenarios', default='')
    b.add_argument('--no-real', action='store_true')
    b.add_argument('--tag', default='')
    o = sub.add_parser('optimize', help='seeded random search on dev seeds -> results/optimization_*.json/md')
    o.add_argument('--profile', choices=('board', 'robot'), default='board')
    o.add_argument('--trials', type=int, default=24)
    o.add_argument('--seed', type=int, default=20261215)
    o.add_argument('--workers', type=int, default=6)
    f = sub.add_parser('figures', help='trace figures of recorded sessions and synthetic cases -> results/figures/')
    c = sub.add_parser('compare', help='replay ONE recorded session (IMU only) with S3, Erken ZUPT, Adaptive Board and '
                                       'Adaptive Robot: rest positions table + figure')
    c.add_argument('session', help='folder name under fusion/data/sessions or a path to it')
    a = ap.parse_args(argv)
    if a.cmd == 'audit':
        from . import sessions
        rows = sessions.write_audit(bm.RESULTS / 'dataset_audit.md')
        print(f'{len(rows)} sessions -> {bm.RESULTS / "dataset_audit.md"}')
    elif a.cmd == 'benchmark':
        variants = tuple(v for v in a.variants.split(',') if v)
        scen = [s for s in a.scenarios.split(',') if s] or None
        syn, rj, meta = bm.run(a.seeds, a.workers, variants, scen, not a.no_real, tag=a.tag)
        path = bm.RESULTS / f'benchmark{a.tag}_{a.seeds}.md'
        bm.write_report(syn, rj, meta, path)
        print(bm.summary_table(syn, variants, ('pos_rmse', 'max_err', 'final_err', 'false_zupt_s')))
        print(f"{len(syn)} synthetic + {len(rj)} recorded runs in {meta['wall_s']:.0f} s -> {path}")
    elif a.cmd == 'optimize':
        from . import optimize
        res = optimize.random_search(a.profile, a.trials, a.seed, a.workers)
        print(json.dumps(res['best'], indent=1))
    elif a.cmd == 'figures':
        from . import figures
        for p in figures.make_all():
            print(p)
    elif a.cmd == 'compare':
        from . import figures
        print(figures.compare(a.session))


if __name__ == '__main__':
    main()
