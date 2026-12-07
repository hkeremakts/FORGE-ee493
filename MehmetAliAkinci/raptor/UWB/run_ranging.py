"""Record one unchanged physical setup. All durations use monotonic time."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import time
import uuid
import serial
from communication.protocol import parse, SequenceTracker
from communication.serial_link import SerialLink

FIELDS = ['experiment_id','host_reception_timestamp','monotonic_s','device_report_ms','device_result_ms','sequence_id','initiator_id','responder_id','anchor_id','raw_range_m','reference_range_m','range_error_m','calibrated_range_m','filtered_range_m','rssi','first_path_power','signal_quality','valid','status']
CALIBRATION_FIELDS = ['set_id','calibration_status','calibration_model']

def range_pipeline(reference):
    """Calibration for the live display and CSV, or None. The raw serial log is never changed."""
    if reference in (None, 'none'):
        return None
    from ranging.pipeline import build_pipeline, check_profile
    from ranging.profiles import load_profile, resolve_profile_path
    path = resolve_profile_path(reference)
    return build_pipeline('calibrated', check_profile('calibrated', load_profile(path) if path else None))

def collect(args):
    pipeline = range_pipeline(args.calibration)
    experiment = args.name + '_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + uuid.uuid4().hex[:8]
    folder = Path(args.output) / experiment
    folder.mkdir(parents=True, exist_ok=False)
    meta = dict(vars(args), experiment_id=experiment, evidence='physical_serial', platform=platform.platform(),
                clock_note='Host clock may be unsynchronized; device time is result arrival, not RF timestamp.',
                antenna_orientation=None, environment=None, height_difference_m=None)
    (folder/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
    (folder/'configuration.yaml').write_text(json.dumps(vars(args),indent=2)+'\n')
    link = SerialLink(args.port)
    tracker = SequenceTracker()
    counts = dict(bytes=0, lines=0, packets=0, valid_ranges=0, invalid_lines=0, firmware_events=0, reconnects=0)
    start = time.monotonic()
    cpu_start = time.process_time()
    reconnect_at = start + args.reopen_every if args.reopen_every else float('inf')
    try:
        with (folder/'raw_serial.log').open('xb') as raw, (folder/'raw_data.csv').open('x',newline='') as output, (folder/'events.jsonl').open('x') as events:
            writer = csv.DictWriter(output,fieldnames=FIELDS+(CALIBRATION_FIELDS if pipeline else [])); writer.writeheader()
            while time.monotonic()-start < args.seconds:
                try:
                    if link.connection is None:
                        link.open()
                    if time.monotonic() >= reconnect_at:
                        link.open(); counts['reconnects'] += 1
                        events.write(json.dumps({'event':'scheduled_reopen','monotonic_s':time.monotonic()})+'\n')
                        reconnect_at = time.monotonic()+args.reopen_every
                    chunk, lines = link.read()
                    raw.write(chunk); counts['bytes'] += len(chunk)
                    received = datetime.now(timezone.utc).isoformat(); mono = time.monotonic()
                    for line in lines:
                        counts['lines'] += 1
                        try:
                            packet = parse(line)
                        except (ValueError,TypeError,KeyError,UnicodeError):
                            counts['invalid_lines'] += 1; continue
                        if 'ranges' not in packet:
                            counts['firmware_events'] += 1
                            events.write(json.dumps(packet)+'\n'); continue
                        if not tracker.update(packet['sequence'],packet['timestamp_ms']):
                            continue
                        counts['packets'] += 1
                        calibrated = {m.anchor_id: m for m in pipeline.process_packet(packet)} if pipeline else {}
                        for r in packet['ranges']:
                            valid = r['status']=='OK'
                            distance = r['distance_mm']/1000 if valid else None
                            row = dict.fromkeys(FIELDS)
                            row.update(experiment_id=experiment,host_reception_timestamp=received,monotonic_s=mono,device_report_ms=packet['timestamp_ms'],device_result_ms=r['timestamp_ms'],sequence_id=packet['sequence'],initiator_id=packet['tag_id'],responder_id=r['anchor_id'],anchor_id=r['anchor_id'],raw_range_m=distance,reference_range_m=args.reference,range_error_m=distance-args.reference if valid and args.reference is not None else None,valid=valid,status=r['status'])
                            m = calibrated.get(r['anchor_id'])
                            if m is not None:
                                row.update(calibrated_range_m=m.value_m,set_id=m.set_id,calibration_status=m.calibration_status,calibration_model=m.model_id)
                            writer.writerow(row)
                            counts['valid_ranges'] += valid
                            if valid and args.live:
                                shown = f" -> {m.value_m:.3f} m [{m.calibration_status}]" if m is not None and m.valid else ''
                                print(f"T{packet['tag_id']} A{r['anchor_id']} {distance:.3f} m{shown}",flush=True)
                    raw.flush(); output.flush()
                except (serial.SerialException,OSError) as exc:
                    events.write(json.dumps({'error':str(exc),'monotonic_s':time.monotonic()})+'\n'); events.flush()
                    link.close(); counts['reconnects'] += 1
                    time.sleep(min(.5,max(0,args.seconds-(time.monotonic()-start))))
    finally:
        link.close()
        elapsed=time.monotonic()-start
        counts.update(elapsed_s=elapsed,process_cpu_one_core_percent=100*(time.process_time()-cpu_start)/elapsed,sequence_missing=tracker.missing,sequence_resets=tracker.resets,duplicates=tracker.duplicates,line_overflow=link.overflow)
        (folder/'summary.json').write_text(json.dumps(counts,indent=2)+'\n')
    print(json.dumps({'folder':str(folder),**counts},indent=2),flush=True)
    return counts

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',default='/dev/serial/by-id/usb-SEGGER_J-Link_000760231265-if00')
    p.add_argument('--seconds',type=float,default=30)
    p.add_argument('--reference',type=float,default=.8)
    p.add_argument('--name',default='static')
    p.add_argument('--output',default='logs/static_ranging')
    p.add_argument('--live',action='store_true')
    p.add_argument('--calibration',help="link profile path or 'active': also record calibrated_range_m (default: off)")
    p.add_argument('--reopen-every',type=float,default=0)
    p.add_argument('--setup-note',default='Orientation, obstacles and height not verified')
    args=p.parse_args()
    if args.seconds<=0 or args.reopen_every<0 or args.reference<=0: p.error('invalid duration/reference')
    return 0 if collect(args)['valid_ranges'] else 2

if __name__=='__main__':
    raise SystemExit(main())
