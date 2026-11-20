"""Bootstrap dependencies and the Whisper model for notegen.

Idempotent. Uses Aliyun pip mirror and hf-mirror.com (never slow direct sources).
Run:  py -3.14 ensure_deps.py [--model-dir DIR] [--with-gpu]

- Checks/installs required Python packages.
- --with-gpu also installs CUDA runtime libs (cublas, cudnn9, nvrtc) for GPU ASR.
- Ensures faster-whisper large-v3 exists in the model dir (downloads via hf-mirror
  if absent). Pass --model-dir to reuse an existing download and skip fetching.
"""
import os
import sys
import argparse
import importlib
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

REQUIRED = [
    ("numpy", "numpy"),
    ("cv2", "opencv-python"),
    ("ctranslate2", "ctranslate2"),
    ("faster_whisper", "faster-whisper"),
    ("pypandoc", "pypandoc-binary"),
    ("imageio_ffmpeg", "imageio-ffmpeg"),
    ("PIL", "Pillow"),
]
GPU_PKGS = ["nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*", "nvidia-cuda-nvrtc-cu12"]


def pip_install(pkgs):
    cmd = [sys.executable, "-m", "pip", "install", "-i", common.ALIYUN_PIP, *pkgs]
    r = subprocess.run(cmd, capture_output=True, text=True)
    tail = (r.stdout or "")[-600:]
    if r.returncode != 0:
        common.die("pip install failed:\n" + tail + "\n" + (r.stderr or "")[-600:])
    print(tail.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--with-gpu", action="store_true")
    ap.add_argument("--skip-model", action="store_true")
    args = ap.parse_args()

    common.setup_env()

    missing = [pkg for mod, pkg in REQUIRED if not _has(mod)]
    if missing:
        print("installing missing deps:", ", ".join(missing), flush=True)
        pip_install(missing)
    else:
        print("deps ok:", ", ".join(m for m, _ in REQUIRED))

    if args.with_gpu and not common.gpu_available():
        print("installing CUDA runtime libs via Aliyun ...", flush=True)
        pip_install(GPU_PKGS)
        common.setup_env()
    print("gpu_available:", common.gpu_available())

    if not args.skip_model:
        mdir = common.resolve_model_dir(args.model_dir)
        if os.path.exists(os.path.join(mdir, "model.bin")):
            print("model present:", mdir)
        else:
            print("downloading faster-whisper large-v3 via hf-mirror ->", mdir, flush=True)
            os.makedirs(mdir, exist_ok=True)
            os.environ["HF_ENDPOINT"] = common.HF_MIRROR
            try:
                from faster_whisper import download_model
                download_model("large-v3", output_dir=mdir)
            except Exception as e:
                common.die(f"model download failed: {e!r}")
            print("model downloaded:", mdir)
    print("DONE")


def _has(mod):
    try:
        importlib.import_module(mod)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    main()