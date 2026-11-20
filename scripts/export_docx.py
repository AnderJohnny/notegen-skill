"""Export a fused lecture-note Markdown to Word (.docx) via pandoc.

Run:  py -3.14 export_docx.py SRC.md DST.docx [--resource-path DIR] [--toc-depth 2]

LaTeX math ($...$ / $$...$$) becomes native Word equations (OMML); images are
embedded. resource-path defaults to the Markdown's directory so relative image
paths (e.g. work/slides/...) resolve. Prints oMath / image counts as a sanity check.
"""
import os
import sys
import re
import zipfile
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--resource-path", default=None)
    ap.add_argument("--toc-depth", type=int, default=2)
    args = ap.parse_args()
    common.setup_env()
    import pypandoc
    resource = args.resource_path or os.path.dirname(os.path.abspath(args.src))
    try:
        pypandoc.convert_file(
            args.src, "docx", outputfile=args.dst,
            extra_args=["--standalone", f"--resource-path={resource}",
                        "--toc", f"--toc-depth={args.toc_depth}"],
        )
    except Exception as e:
        common.die(f"pandoc conversion failed: {e!r}")
    with zipfile.ZipFile(args.dst) as z:
        xml = z.read("word/document.xml").decode("utf-8", "ignore")
    n_math = len(re.findall(r"<m:oMath[ >]", xml))
    n_img = len(re.findall(r"<a:blip", xml))
    print(f"OK {args.dst}: {os.path.getsize(args.dst)} bytes, oMath={n_math}, images={n_img}")


if __name__ == "__main__":
    main()