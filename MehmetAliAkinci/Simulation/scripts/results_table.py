"""Print README tables from a test run: python scripts/results_table.py logs/tests-<time>/scenarios.json"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from raptor_sim import scenarios, settings as S  # noqa: E402

folders = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
f = lambda v, d=3: '-' if v is None else f'{v:.{d}f}'
num = lambda m, s, k='rmse_m': (m['sources'][s]['numeric'] or {}).get(k)
print('| Scenario | UWB | IMU | Fused | Fused max | Fused heading MAE (deg) | Fused available | Detected after (s) |\n|---|---|---|---|---|---|---|---|')
for key, folder in folders.items():
    m = json.loads((S.SIM / 'logs/sessions' / folder / 'metrics.json').read_text(encoding='utf-8'))
    hit = '; '.join(f(x['detected_after_s'], 1) for x in m['faults']) or ''
    print(f"| {key} {scenarios.SCENARIOS[key]['title']} | {f(num(m, 'uwb'))} | {f(num(m, 'imu'))} | {f(num(m, 'fused'))} | {f(num(m, 'fused', 'max_m'))} | "
          f"{f(num(m, 'fused', 'heading_mae_deg'), 2)} | {100 * m['sources']['fused']['availability']:.0f} % | {hit} |")
print('\n---\n| Scenario | Variant | IMU | Fused | Fused max |\n|---|---|---|---|---|')
for key, folder in folders.items():
    file = S.SIM / 'logs/sessions' / folder / 'comparison.json'
    for name, r in (json.loads(file.read_text(encoding='utf-8')) if file.is_file() else {}).items():
        print(f"| {key} | {name} | {f(num(r['metrics'], 'imu'))} | {f(num(r['metrics'], 'fused'))} | {f(num(r['metrics'], 'fused', 'max_m'))} |")
