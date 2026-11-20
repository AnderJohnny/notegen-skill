"""Detect the real wall-clock burned into the video's top-left corner.

Some lessons show a live clock (e.g. a recording overlay '2026-11-16 14:30:05')
in the top-left of the screen recording. Using it lets every timestamp be real
time, which syncs with user-provided board photos' EXIF capture times. Many
lessons (screen-only, no overlay) have NO clock -> fall back to video-relative
MM:SS. The internal canonical timeline stays video-relative seconds either way;
clock.json just records the wall time at video t=0 ("origin_wall").

Two steps (agent reads the clock visually, no OCR dependency):

1) DUMP top-left crops at a few spread times for the agent to read:
   py -3.14 clock.py --video WORK/screen.mp4 --out WORK [--roi 0,0,480,120]
       [--fracs 0.02,0.5,0.98] [--scale 2]
   -> WORK/clock/clock_<t>s.jpg . Read them; note the wall time at each video t.

2) COMPUTE origin from the readings (checks the clock is live, i.e. consistent):
   py -3.14 clock.py --out WORK --readings "60=2026-11-16 14:01:05;1860=2026-11-16 14:31:05"
       [--date 2026-11-16] [--tol 3]
   (time-only clocks: --readings "60=14:01:05;1860=14:31:05" --date 2026-11-16)
   (or --readings-file ev.json : [{"video_t":60,"wall":"..."}, ...])
   -> WORK/clock.json {has_clock, origin_wall, drift_s, readings, source}

No clock found? Record the fallback explicitly so downstream knows it was checked:
   py -3.14 clock.py --out WORK --no-clock
   (or simply skip clock.json; load_clock() returns None -> video-relative MM:SS)

Pass --clock WORK (or the clock.json path) to asr.py / sample_boards.py /
extract_slides.py / ingest_photos.py to label outputs in real time and sync photos.
"""
import os
import sys
import json
import argparse
import datetime as dt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def parse_readings(args):
    pairs = []
    if args.readings:
        for chunk in args.readings.split(";"):
            chunk = chunk.strip()
            if not chunk or "=" not in chunk:
                continue
            vt, wall = chunk.split("=", 1)
            pairs.append((float(vt.strip()), wall.strip()))
    elif args.readings_file:
        with open(args.readings_file, encoding="utf-8") as f:
            data = json.load(f)
        for d in data:
            if isinstance(d, dict):
                pairs.append((float(d["video_t"]), str(d["wall"])))
            elif isinstance(d, (list, tuple)) and len(d) == 2:
                pairs.append((float(d[0]), str(d[1])))
    return pairs


def dump(args):
    import cv2
    if not args.video:
        common.die("dump mode needs --video")
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        common.die("cannot open " + args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps if fps else 0
    x0, y0, x1, y1 = [int(v) for v in args.roi.split(",")]
    outdir = os.path.join(args.out, "clock")
    os.makedirs(outdir, exist_ok=True)
    paths = []
    for frac in [float(x) for x in args.fracs.split(",") if x.strip()]:
        t = dur * frac
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        h, w = frame.shape[:2]
        crop = frame[max(0, y0):min(h, y1), max(0, x0):min(w, x1)]
        if not crop.size:
            continue
        up = cv2.resize(crop, None, fx=args.scale, fy=args.scale,
                        interpolation=cv2.INTER_CUBIC)
        fp = os.path.join(outdir, f"clock_{int(t)}s.jpg")
        cv2.imwrite(fp, up, [cv2.IMWRITE_JPEG_QUALITY, 95])
        paths.append((int(t), fp))
    cap.release()
    print(f"dumped {len(paths)} top-left crops (roi={args.roi}, dur={dur:.0f}s):")
    for t, fp in paths:
        print(f"  video t={t}s ({common.fmt_ts(t)}): {fp}")
    print("READ each crop. If a live wall-clock is visible, note its time at each "
          "video t, then re-run with --readings \"t=wall;t=wall\" [--date YYYY-MM-DD]. "
          "If NO clock is visible, re-run with --no-clock (fallback to video time).")


def compute(args):
    if args.no_clock:
        clock = {"has_clock": False, "origin_wall": None, "source": "none",
                 "note": "no real clock in frame; timestamps fall back to video-relative MM:SS"}
        _write(args.out, clock)
        print("no-clock fallback recorded -> timestamps use video-relative MM:SS")
        return
    pairs = parse_readings(args)
    if not pairs:
        common.die("compute mode needs --readings or --readings-file (or --no-clock)")
    origins, readings = [], []
    for vt, wall in pairs:
        w = common.parse_wall(wall, args.date)
        origins.append(w - dt.timedelta(seconds=vt))
        readings.append({"video_t": vt, "wall": w.strftime("%Y-%m-%d %H:%M:%S")})
    drift = (max(origins) - min(origins)).total_seconds()
    if drift <= args.tol:
        origin = min(origins) + dt.timedelta(seconds=drift / 2.0)
        clock = {"has_clock": True,
                 "origin_wall": origin.strftime("%Y-%m-%d %H:%M:%S"),
                 "source": args.source, "drift_s": round(drift, 2),
                 "tol_s": args.tol, "readings": readings}
        _write(args.out, clock)
        print(f"clock OK: origin_wall={clock['origin_wall']} (video t=0), "
              f"drift={drift:.2f}s <= tol {args.tol}s, {len(pairs)} readings")
        if len(pairs) < 2:
            print("  WARNING: single reading cannot verify the clock is live; "
                  "prefer >=2 spread readings.")
        for vt, wall in pairs[:3]:
            print(f"  check: video {common.fmt_ts(vt)} -> "
                  f"{common.fmt_ts_smart(vt, clock)}")
    else:
        clock = {"has_clock": False, "origin_wall": None, "source": args.source,
                 "drift_s": round(drift, 2), "readings": readings,
                 "note": f"readings inconsistent (drift {drift:.1f}s > tol {args.tol}s): "
                         "clock may be static/misread; falling back to video time"}
        _write(args.out, clock)
        print(f"clock REJECTED: drift={drift:.2f}s > tol {args.tol}s. "
              "Re-read the crops (is it a live clock? correct date/time?) or use "
              "--no-clock. Falling back to video-relative MM:SS.")


def _write(out, clock):
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "clock.json"), "w", encoding="utf-8") as f:
        json.dump(clock, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="WORK dir (writes WORK/clock.json)")
    ap.add_argument("--video", default=None, help="video to dump top-left crops from")
    ap.add_argument("--roi", default="0,0,480,120", help="top-left clock box x0,y0,x1,y1")
    ap.add_argument("--fracs", default="0.02,0.5,0.98", help="dump positions as duration fractions")
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--readings", default=None, help='"video_s=wall;video_s=wall"')
    ap.add_argument("--readings-file", default=None, help="JSON [{video_t,wall},...]")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD for time-only clocks")
    ap.add_argument("--tol", type=float, default=3.0, help="max origin drift (s) to accept a live clock")
    ap.add_argument("--source", default="screen-top-left")
    ap.add_argument("--no-clock", action="store_true", help="record explicit no-clock fallback")
    args = ap.parse_args()
    if args.readings or args.readings_file or args.no_clock:
        compute(args)
    else:
        dump(args)


if __name__ == "__main__":
    main()