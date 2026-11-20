"""Upgraded blackboard sampler: ROI change detection + event-driven supplement.

Run:
  py -3.14 sample_boards.py --video WORK/teacher.mp4 --roi WORK/roi.json --out WORK/board_states
      [--mode both|change|event] [--events 1200,1500,... | --events-file ev.json]
      [--step 25] [--settle 0.8] [--change 2.0] [--settle-count 2] [--scale 2]
      [--event-offsets -5,0,12,30] [--max-crops 500]

Why: fixed spread snapshots miss content written-and-erased between samples.
- change mode: scan the whole video, run a diff+settle state machine PER ROI,
  and save a crop whenever a board region settles into a NEW distinct state.
  Captures every persistent board state, not just N lucky snapshots.
- event mode: capture targeted key-moment snapshots around ASR board-event times
  (students sent to board, critiques, proofs) at discrete offsets (just-before /
  at / just-after). Catches the pre-correction student error and the instant a
  mark is made, and gives neighboring candidates when one frame is occluded
  (吊杆/人体). Bounded: ~len(offsets) frames per event per region, deduped.
- both (default): change scan + event supplement, deduped across modes.

Dedupe: a crop is saved only if its downscaled grayscale differs from EVERY
already-saved state of that region by > --change. Outputs upscaled crops +
boards.json manifest (idx, t, region, source, path). Sliding boards are tracked
by content state automatically (a slide produces a new distinct state).
Tune --settle (static noise ceiling) and --change (distinct-state floor) per video.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

SMALL = (200, 150)


def parse_events(args):
    if args.events:
        return [float(x) for x in args.events.split(",") if x.strip()]
    if args.events_file:
        with open(args.events_file, encoding="utf-8") as f:
            txt = f.read().strip()
        try:
            data = json.loads(txt)
            if isinstance(data, list):
                out = []
                for d in data:
                    if isinstance(d, (int, float)):
                        out.append(float(d))
                    elif isinstance(d, dict) and "t" in d:
                        out.append(float(d["t"]))
                return out
        except json.JSONDecodeError:
            pass
        out = []
        for line in txt.splitlines():
            line = line.strip().lstrip("[").split("]")[0]
            try:
                out.append(float(line))
            except ValueError:
                continue
        return out
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--roi", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", default="both", choices=["both", "change", "event"])
    ap.add_argument("--events", default=None)
    ap.add_argument("--events-file", default=None)
    ap.add_argument("--step", type=int, default=25)
    ap.add_argument("--settle", type=float, default=0.8)
    ap.add_argument("--change", type=float, default=2.0)
    ap.add_argument("--settle-count", type=int, default=2)
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--event-offsets", default="-5,0,12,30",
                    help="comma seconds relative to each event (just-before/at/after)")
    ap.add_argument("--max-crops", type=int, default=500)
    ap.add_argument("--clock", default=None,
                    help="WORK dir or clock.json; label states in real wall time when present")
    args = ap.parse_args()

    import cv2
    import numpy as np

    clock = common.load_clock(args.clock)

    with open(args.roi, encoding="utf-8") as f:
        regions = {k: [int(v) for v in box] for k, box in json.load(f).items()}
    events = parse_events(args)
    if args.mode in ("event", "both") and not events:
        common.die(f"--mode {args.mode} needs --events or --events-file")

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        common.die("cannot open " + args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = nframes / fps if fps else 0
    os.makedirs(args.out, exist_ok=True)

    saved = {r: [] for r in regions}      # region -> list of small grayscale states
    records = []

    def small(crop):
        g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        return cv2.resize(g, SMALL).astype(np.float32)

    def mdiff(a, b):
        return float(np.mean(np.abs(a - b)))

    def save(region, crop, cur, t, source):
        if len(records) >= args.max_crops:
            return False
        for s in saved[region]:
            if mdiff(cur, s) <= args.change:
                return False
        up = cv2.resize(crop, None, fx=args.scale, fy=args.scale, interpolation=cv2.INTER_CUBIC)
        idx = len(records)
        fn = f"board_{idx:03d}_{int(t)}s_{region}.jpg"
        cv2.imwrite(os.path.join(args.out, fn), up, [cv2.IMWRITE_JPEG_QUALITY, 95])
        saved[region].append(cur)
        rec = {"idx": idx, "t": round(t, 1), "region": region,
               "source": source, "path": fn}
        if clock:
            rec["wall"] = common.video_to_wall(t, clock).strftime("%H:%M:%S")
        records.append(rec)
        return True

    def crop_region(frame, box):
        x0, y0, x1, y1 = box
        c = frame[y0:y1, x0:x1]
        return c if c.size else None

    # ---- change detection over whole video ----
    if args.mode in ("change", "both"):
        prev = {r: None for r in regions}
        stable = {r: 0 for r in regions}
        i = 0
        while True:
            if not cap.grab():
                break
            if i % args.step == 0:
                ok, frame = cap.retrieve()
                if ok:
                    t = i / fps
                    for r, box in regions.items():
                        c = crop_region(frame, box)
                        if c is None:
                            continue
                        cur = small(c)
                        if prev[r] is None:
                            save(r, c, cur, t, "change")
                        else:
                            d = mdiff(cur, prev[r])
                            stable[r] = stable[r] + 1 if d < args.settle else 0
                            if stable[r] >= args.settle_count:
                                save(r, c, cur, t, "change")
                                stable[r] = 0
                        prev[r] = cur
            i += 1
        print(f"change scan: {i} frames scanned", flush=True)

    # ---- event-driven key-moment supplement ----
    if args.mode in ("event", "both") and events:
        offsets = [float(x) for x in args.event_offsets.split(",") if x.strip()]
        for t in events:
            for off in offsets:
                tt = min(max(0.0, t + off), dur)
                cap.set(cv2.CAP_PROP_POS_MSEC, tt * 1000)
                ok, frame = cap.read()
                if ok:
                    for r, box in regions.items():
                        c = crop_region(frame, box)
                        if c is not None:
                            save(r, c, small(c), tt, "event")
        print(f"event supplement: {len(events)} events x {len(offsets)} offsets", flush=True)

    cap.release()
    records.sort(key=lambda r: (r["t"], r["region"]))
    for new_idx, r in enumerate(records):
        r["idx"] = new_idx
    manifest = {"video": args.video, "roi": regions,
                "clock_used": bool(clock),
                "origin_wall": clock["origin_wall"] if clock else None,
                "params": {"step": args.step, "settle": args.settle, "change": args.change,
                           "settle_count": args.settle_count, "scale": args.scale,
                           "event_offsets": args.event_offsets},
                "events": events, "states": records,
                "counts": {"change": sum(1 for r in records if r["source"] == "change"),
                           "event": sum(1 for r in records if r["source"] == "event"),
                           "total": len(records)}}
    with open(os.path.join(args.out, "boards.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    c = manifest["counts"]
    print(f"captured {c['total']} board states (change={c['change']}, event={c['event']}) -> {args.out}")
    for r in records[:80]:
        print(f"  {r['idx']:03d} [{common.fmt_ts_smart(r['t'], clock)}] {r['region']:5s} {r['source']:6s} {r['path']}")
    if len(records) > 80:
        print(f"  ... {len(records)-80} more (see boards.json)")


if __name__ == "__main__":
    main()