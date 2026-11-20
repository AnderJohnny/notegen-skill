"""Ingest OPTIONAL user-provided board photos as an authoritative reference.

The user may photograph important blackboard content during class. These photos
are usually sharper/closer than the classroom video and can CORRECT misreads or
FILL omissions in the video-derived board transcription. They are optional and
may be incomplete -> the original video workflow is kept unchanged; photos only
supplement it.

Sync: a photo's EXIF capture time (DateTimeOriginal) is real wall time. If a
clock.json exists (real clock detected in the video), the photo is mapped onto
the same video-relative timeline via the shared origin, so it lines up with board
states / ASR segments. No clock, or no EXIF time -> video_t=null and the agent
matches the photo by CONTENT instead.

Run:
  py -3.14 ingest_photos.py --photos "DIR_OR_FILES_OR_GLOB" --out WORK [--clock WORK]

Writes WORK/photos/ (upright working copies, EXIF time preserved) + WORK/photos.json
{clock_used, origin_wall, count, synced_count, photos:[{idx,file,src,exif_wall,
video_t,synced,orientation,width,height,out_of_range}]}. originals are untouched.

Agent next: Read every photo, transcribe it, and reconcile against sources_board.md
(photo wins on clarity/completeness; still evidence-based; note any conflict).
"""
import os
import sys
import glob
import json
import shutil
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
EXIF_IFD = 0x8769
TAG_DTO, TAG_DTD, TAG_DT, TAG_ORIENT = 36867, 36868, 306, 274


def gather(spec):
    files = []
    for part in spec.split(","):
        part = part.strip().strip('"')
        if not part:
            continue
        if os.path.isdir(part):
            for root, _, fs in os.walk(part):
                files += [os.path.join(root, f) for f in fs]
        elif any(ch in part for ch in "*?"):
            files += glob.glob(part, recursive=True)
        elif os.path.isfile(part):
            files.append(part)
    seen, out = set(), []
    for f in files:
        f = os.path.abspath(f)
        if f in seen:
            continue
        seen.add(f)
        if os.path.splitext(f)[1].lower() in EXTS:
            out.append(f)
        else:
            print("  skip (unsupported image type, e.g. HEIC):", os.path.basename(f))
    return out


def read_meta(fp):
    from PIL import Image
    img = Image.open(fp)
    exif = img.getexif()
    sub = exif.get_ifd(EXIF_IFD)
    raw = sub.get(TAG_DTO) or sub.get(TAG_DTD) or exif.get(TAG_DT)
    orient = exif.get(TAG_ORIENT, 1)
    wall = None
    if raw:
        try:
            wall = common.parse_wall(str(raw)).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            wall = None
    return img, exif, wall, orient


def save_copy(img, exif, orient, src, dst):
    """Upright working copy with EXIF time preserved (orientation baked in)."""
    ext = os.path.splitext(dst)[1].lower()
    if ext in (".jpg", ".jpeg", ".png"):
        from PIL import ImageOps
        oriented = ImageOps.exif_transpose(img)
        e = oriented.getexif()
        e.pop(TAG_ORIENT, None)          # pixels already rotated; avoid double-rotate
        try:
            if ext == ".png":
                oriented.save(dst, exif=e.tobytes())
            else:
                oriented.save(dst, quality=95, exif=e.tobytes())
            return
        except Exception:
            pass
    shutil.copy2(src, dst)               # faithful fallback (other formats / save error)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photos", required=True, help="dir, comma-separated files, or glob")
    ap.add_argument("--out", required=True, help="WORK dir")
    ap.add_argument("--clock", default=None, help="WORK dir or clock.json (optional)")
    args = ap.parse_args()

    clock = common.load_clock(args.clock) if args.clock else common.load_clock(args.out)
    files = gather(args.photos)
    if not files:
        common.die("no supported images found in: " + args.photos)

    # duration sanity window (optional, from probe.json)
    dur = None
    pj = os.path.join(args.out, "probe.json")
    if os.path.exists(pj):
        try:
            p = json.load(open(pj, encoding="utf-8"))
            dur = max(v.get("duration_s", 0) for v in p.values())
        except Exception:
            dur = None

    metas = []
    for fp in files:
        try:
            img, exif, wall, orient = read_meta(fp)
            metas.append((fp, img, exif, wall, orient, img.size))
        except Exception as e:
            print("  cannot read:", os.path.basename(fp), repr(e))
    # order by capture time (unknown-time photos last, then by name)
    metas.sort(key=lambda m: (m[3] is None, m[3] or "", os.path.basename(m[0])))

    pdir = os.path.join(args.out, "photos")
    os.makedirs(pdir, exist_ok=True)
    records = []
    for idx, (fp, img, exif, wall, orient, size) in enumerate(metas):
        ext = os.path.splitext(fp)[1].lower()
        if ext == ".jpeg":
            ext = ".jpg"
        fn = f"photo_{idx:03d}{ext}"
        dst = os.path.join(pdir, fn)
        save_copy(img, exif, orient, fp, dst)
        img.close()
        vt = common.wall_to_video(wall, clock) if (wall and clock) else None
        oor = bool(vt is not None and dur and (vt < -120 or vt > dur + 120))
        if vt is None:
            reason = "no EXIF time" if not wall else "no clock (cannot sync by time)"
        elif oor:
            reason = "EXIF time outside this lesson's duration (different half/lesson?)"
        else:
            reason = ""
        records.append({"idx": idx, "file": fn, "src": fp,
                        "exif_wall": wall, "video_t": round(vt, 1) if vt is not None else None,
                        "synced": vt is not None and not oor, "orientation": orient,
                        "width": size[0], "height": size[1],
                        "out_of_range": oor, "note": reason})

    manifest = {"clock_used": bool(clock),
                "origin_wall": clock["origin_wall"] if clock else None,
                "count": len(records),
                "synced_count": sum(1 for r in records if r["synced"]),
                "photos": records}
    with open(os.path.join(args.out, "photos.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(f"ingested {len(records)} photos -> {pdir}  "
          f"(synced to timeline: {manifest['synced_count']}, clock_used={bool(clock)})")
    for r in records:
        ts = common.fmt_ts_smart(r["video_t"], clock) if r["video_t"] is not None else "--:--"
        tag = "synced" if r["synced"] else ("UNSYNCED: " + r["note"])
        print(f"  {r['idx']:03d} wall={r['exif_wall'] or 'none'} video={ts} "
              f"{r['width']}x{r['height']} {tag}  {r['file']}")
    print("Agent: Read each photo, transcribe, and reconcile against sources_board.md "
          "(photo wins on clarity/completeness; unsynced photos match by content). "
          "Originals untouched; photos are an OPTIONAL supplement, not a replacement.")


if __name__ == "__main__":
    main()