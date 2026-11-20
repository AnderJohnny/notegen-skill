"""Extract settled slide keyframes from a screen recording.

Run:  py -3.14 extract_slides.py --video work/screen.mp4 --out work/slides

Handles both page-flip PDF and PPT: detects a change, waits for the viewport
to settle, then saves the frame if it differs from the last saved slide.
Writes slide_NNN_tTs.jpg + slides.json (idx, t, path). Tune thresholds for
noisy sources. Continuous-scroll sources may need stitching instead (see
references/workflow.md).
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
    ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=15, help="sample every N frames")
    ap.add_argument("--change", type=float, default=0.5, help="diff to flag a change")
    ap.add_argument("--settle", type=float, default=0.2, help="diff to count as settled")
    ap.add_argument("--settle-count", type=int, default=2)
    ap.add_argument("--clock", default=None,
                    help="WORK dir or clock.json; label slides in real wall time when present")
    args = ap.parse_args()

    import cv2
    import numpy as np
    clock = common.load_clock(args.clock)
    os.makedirs(args.out, exist_ok=True)
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        common.die("cannot open " + args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30

    def small(frame):
        return cv2.cvtColor(cv2.resize(frame, (320, 180)), cv2.COLOR_BGR2GRAY).astype(np.float32)

    slides, prev, last_saved = [], None, None
    changing, stable_count = False, 0
    i = 0
    while True:
        if not cap.grab():
            break
        if i % args.step == 0:
            ok, frame = cap.retrieve()
            if ok:
                t = i / fps
                cur = small(frame)
                if prev is None:
                    fp = os.path.join(args.out, f"slide_000_t{int(t)}s.jpg")
                    cv2.imwrite(fp, frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                    slides.append({"idx": 0, "t": round(t, 1), "path": os.path.basename(fp)})
                    last_saved = cur
                else:
                    diff = float(np.mean(np.abs(cur - prev)))
                    if diff > args.change:
                        changing, stable_count = True, 0
                    elif changing:
                        if diff < args.settle:
                            stable_count += 1
                            if stable_count >= args.settle_count:
                                if last_saved is None or float(np.mean(np.abs(cur - last_saved))) > args.change:
                                    idx = len(slides)
                                    fp = os.path.join(args.out, f"slide_{idx:03d}_t{int(t)}s.jpg")
                                    cv2.imwrite(fp, frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                                    slides.append({"idx": idx, "t": round(t, 1), "path": os.path.basename(fp)})
                                    last_saved = cur
                                changing, stable_count = False, 0
                        else:
                            stable_count = 0
                prev = cur
        i += 1
    cap.release()
    if clock:
        for s in slides:
            s["wall"] = common.video_to_wall(s["t"], clock).strftime("%H:%M:%S")
    with open(os.path.join(os.path.dirname(args.out), "slides.json"), "w", encoding="utf-8") as f:
        json.dump(slides, f, ensure_ascii=False, indent=1)
    print(f"scanned {i} frames, captured {len(slides)} slides -> {args.out}")
    for s in slides:
        print(f"  {s['idx']:03d} [{common.fmt_ts_smart(s['t'], clock)}] {s['path']}")


if __name__ == "__main__":
    main()