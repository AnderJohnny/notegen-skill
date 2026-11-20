"""Crop blackboard regions from classroom video frames at given times.

Run:  py -3.14 crop_boards.py --video work/teacher.mp4 --roi roi.json --out work/board_crops
      [--times 74,558,1116,...] [--scale 2] [--dump-frame 1674]

roi.json maps region name -> [x0,y0,x1,y1] in source pixels, e.g.
  {"left": [270,130,670,570], "right": [1260,130,1670,570]}
Calibrate ROI by viewing probe preview frames (or --dump-frame T to save one
full frame), then write roi.json. Crops are upscaled (default 2x cubic) for
legibility. Blackboards may be sliding (推拉): track content, not panel position.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--roi", default=None, help="JSON region map")
    ap.add_argument("--out", required=True)
    ap.add_argument("--times", default=None, help="comma-separated seconds; default 8 spread")
    ap.add_argument("--scale", type=float, default=2.0)
    ap.add_argument("--dump-frame", type=float, default=None, help="save one full frame at T then exit")
    args = ap.parse_args()

    import cv2
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        common.die("cannot open " + args.video)
    os.makedirs(args.out, exist_ok=True)

    if args.dump_frame is not None:
        cap.set(cv2.CAP_PROP_POS_MSEC, args.dump_frame * 1000)
        ok, frame = cap.read()
        if not ok:
            common.die(f"cannot read frame at {args.dump_frame}s")
        fp = os.path.join(args.out, f"calib_{int(args.dump_frame)}s.jpg")
        cv2.imwrite(fp, frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        cap.release()
        print("calibration frame saved:", fp, f"({frame.shape[1]}x{frame.shape[0]})")
        return

    if not args.roi:
        common.die("--roi required (or use --dump-frame to calibrate)")
    with open(args.roi, encoding="utf-8") as f:
        regions = json.load(f)

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps if fps else 0
    if args.times:
        times = [float(x) for x in args.times.split(",")]
    else:
        times = [round(dur * fr) for fr in (0.02, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90, 0.98)]

    count = 0
    for idx, t in enumerate(times):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            print(f"  skip t={t}s (read failed)")
            continue
        for name, box in regions.items():
            x0, y0, x1, y1 = [int(v) for v in box]
            crop = frame[y0:y1, x0:x1]
            if crop.size == 0:
                print(f"  skip {name} t={t}s (empty ROI)")
                continue
            crop = cv2.resize(crop, None, fx=args.scale, fy=args.scale, interpolation=cv2.INTER_CUBIC)
            fp = os.path.join(args.out, f"teacher_{idx:02d}_{int(t)}s_{name}.jpg")
            cv2.imwrite(fp, crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            count += 1
    cap.release()
    print(f"saved {count} crops over {len(times)} times -> {args.out}")


if __name__ == "__main__":
    main()