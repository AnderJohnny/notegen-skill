"""Probe lesson videos: metadata + spread preview frames.

Run:  py -3.14 probe.py --work DIR --screen PATH [--teacher PATH]

Hardlinks inputs to work/screen.mp4 and work/teacher.mp4 (instant, dodges
non-ASCII path bugs in cv2/ffmpeg). Writes work/probe.json and 8 spread
frames per video into work/frames_screen/ and work/frames_teacher/.
View those frames to calibrate blackboard ROI and confirm content type.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

FRACS = [0.02, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90, 0.98]


def probe_one(path, work, key):
    import cv2
    link = common.hardlink(path, os.path.join(work, key + ".mp4"))
    cap = cv2.VideoCapture(link)
    if not cap.isOpened():
        common.die(f"cannot open {key}: {path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps if fps else 0
    outdir = os.path.join(work, "frames_" + key)
    os.makedirs(outdir, exist_ok=True)
    frames = []
    for i, frac in enumerate(FRACS):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * frac))
        ok, frame = cap.read()
        if ok:
            t = int(dur * frac)
            fp = os.path.join(outdir, f"{key}_{i:02d}_{t}s.jpg")
            cv2.imwrite(fp, frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
            frames.append(os.path.basename(fp))
    cap.release()
    return {"path": path, "link": link, "width": w, "height": h,
            "fps": round(fps, 3), "frames": n, "duration_s": round(dur, 1),
            "preview_frames": frames}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--screen", required=True)
    ap.add_argument("--teacher", default=None)
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)
    info = {"screen": probe_one(args.screen, args.work, "screen")}
    if args.teacher:
        info["teacher"] = probe_one(args.teacher, args.work, "teacher")
    with open(os.path.join(args.work, "probe.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    for k, v in info.items():
        print(f"{k}: {v['width']}x{v['height']} @{v['fps']}fps  {v['duration_s']}s  "
              f"({v['frames']} frames)  previews={len(v['preview_frames'])}")
    print("probe.json + frames written to", args.work)


if __name__ == "__main__":
    main()