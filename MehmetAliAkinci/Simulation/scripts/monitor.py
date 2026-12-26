"""Read operational telemetry; evaluation/ground truth is deliberately excluded."""
import argparse
import json
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument('log',nargs='?',default='logs/latest/raptor.jsonl'); args=p.parse_args()
rows=Path(args.log).read_text().splitlines()
if not rows: raise SystemExit('No telemetry yet')
r=json.loads(rows[-1])
print(json.dumps({k:r[k] for k in ('stamp','state','waypoint_index','pose_est','cmd_vel','imu','uwb','camera_bytes')},indent=2))
