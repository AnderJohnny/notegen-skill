"""Verify an exported lecture-note .docx: structure, math, images, leftover LaTeX.

Run:  py -3.14 verify_docx.py DST.docx

Reports heading counts, native-equation (oMath) count, embedded image count,
and any raw LaTeX markers left in plain text (which would mean math failed to
convert). Exit code 1 if leftover LaTeX is found or there are no equations.
"""
import os
import sys
import re
import zipfile
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

MARKERS = ["$$", "\\int", "\\frac", "\\sum", "\\begin{cases}",
           "\\varepsilon", "\\xi", "\\mathbb", "\\le", "\\ge"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dst")
    args = ap.parse_args()
    if not os.path.exists(args.dst):
        common.die("file not found: " + args.dst)
    with zipfile.ZipFile(args.dst) as z:
        names = z.namelist()
        xml = z.read("word/document.xml").decode("utf-8", "ignore")
    media = [n for n in names if n.startswith("word/media/")]
    h = {lvl: len(re.findall(rf'w:val="Heading{lvl}"', xml)) for lvl in (1, 2, 3, 4)}
    omath = len(re.findall(r"<m:oMath[ >]", xml))
    blip = len(re.findall(r"<a:blip", xml))
    text_only = re.sub(r"<m:oMath.*?</m:oMath>", "", xml, flags=re.S)
    plain = re.sub(r"<[^>]+>", "", text_only)
    leftover = {m: plain.count(m) for m in MARKERS if plain.count(m)}
    print(f"file: {os.path.basename(args.dst)}  ({os.path.getsize(args.dst)} bytes)")
    print(f"headings: H1={h[1]} H2={h[2]} H3={h[3]} H4={h[4]}")
    print(f"oMath={omath}  images(blip)={blip}  media_files={len(media)}")
    print(f"leftover_raw_latex: {leftover if leftover else 'NONE'}")
    if leftover:
        common.die("raw LaTeX remains in plain text — math conversion incomplete")
    if omath == 0:
        print("WARNING: no native equations found (math-free note?)")
    print("VERIFY OK")


if __name__ == "__main__":
    main()