# Portability: using notegen on another device

The skill is self-contained: `SKILL.md` + `references/` + `scripts/` (12 Python
files, no compiled artifacts). Everything machine-specific is handled at
runtime by `scripts/common.py` (mirrors, NO_PROXY, CUDA lib dirs, ffmpeg,
hardlinks, WAV loading). Nothing in the skill hard-codes this machine's paths.

## What transfers, what does not

| Item | Transfer? | How |
|---|---|---|
| skill folder (`SKILL.md`, `references/`, `scripts/`) | yes, required | copy / zip (~90 KB) |
| Whisper large-v3 weights (~3 GB) | optional | copy `~/.qoder-cn/notegen/models/` (or any dir with `model.bin`) via disk/LAN, else re-download via hf-mirror |
| Python deps | no | re-install per machine with `ensure_deps.py` (Aliyun mirror) |
| per-lesson `WORK/` dirs, sources, deliverables | no | per-machine project data; keep WORK on the same drive as the sources |
| Qoder auto-memory / project memory | no | Qoder-side, not part of the skill |

## New-device setup (step by step)

1. **Install the skill.** Copy the folder into Qoder's user skills directory:
   - Windows: `C:/Users/<name>/.qoder-cn/skills/notegen/`
   - macOS/Linux: `~/.qoder-cn/skills/notegen/`
   (If that Qoder build keeps skills elsewhere, put it next to the existing
   user skills.) A zip of the folder works too — unzip in place. Restart/refresh
   Qoder so the skill list picks it up.
2. **Install Python.** CPython 3.10–3.14 x64 (3.14 on the reference machine).
   Windows: the `py` launcher gives `py -3.14`; macOS/Linux: `python3`. Ensure
   `pip` works. No system ffmpeg needed (`imageio-ffmpeg` ships one).
3. **Bootstrap deps + model.** From any directory:
   ```
   py -3.14 <skill>/scripts/ensure_deps.py --with-gpu          # NVIDIA machine, first time
   py -3.14 <skill>/scripts/ensure_deps.py                     # CPU-only machine
   py -3.14 <skill>/scripts/ensure_deps.py --model-dir D:/models/whisper-large-v3
   ```
   Idempotent. Installs `numpy, opencv-python, ctranslate2, faster-whisper,
   pypandoc-binary, imageio-ffmpeg, Pillow` via Aliyun; `--with-gpu` adds
   `nvidia-cublas-cu12, nvidia-cudnn-cu12==9.*, nvidia-cuda-nvrtc-cu12`.
   Downloads large-v3 via hf-mirror only if `model.bin` is absent; `--model-dir`
   (or env `NOTEGEN_MODEL_DIR`) reuses a copied download and skips the ~3 GB fetch.
   Prints `gpu_available: True/False` and `DONE`.
4. **GPU or CPU.** `asr.py --device auto` picks CUDA float16 when
   `gpu_available()` (CUDA device visible AND cuDNN libs present; Windows `bin/`
   or Linux `lib/` layouts both accepted), else CPU int8 (~5.6× realtime vs
   ~11.6× GPU on the reference machine). A CPU-only laptop is fully usable —
   a 60-min half transcribes in ~11 min. No NVIDIA GPU (e.g. Apple Silicon):
   CPU path, no extra setup.
5. **First-run check (5 min).** On a short clip of a real lesson:
   `probe.py --work WORK --screen ...` (read preview frames), then
   `extract_slides.py`, then `common.extract_audio` + `asr.py` on ~1 min of audio.
   Expect: frames saved, `asr.txt` readable, `verify_docx.py` on a tiny test MD
   reports `leftover_raw_latex: NONE`. Any failure → `references/environment.md`.
6. **Run a lesson.** In Qoder chat say e.g. "用 notegen 整理这节课：屏幕录屏 X，
   教室视频 Y，板书照片 Z" (or `/notegen`, or any trigger like 整理课堂笔记 /
   录屏转笔记). The agent follows `references/workflow.md`; create the per-lesson
   `WORK` dir **on the same drive as the source videos** (NTFS hardlink for
   non-ASCII filenames; on macOS/Linux the hardlink is a bonus, plain paths work).

## Mirrors & network

- Defaults are China mirrors: pip Aliyun, HF `hf-mirror.com`; `setup_env()` also
  clears `NO_PROXY` (a `[::1]` entry crashes httpx). `PIP_INDEX_URL` is
  `setdefault`, so a pre-set env var overrides it; `HF_ENDPOINT` is forced to
  hf-mirror (reachable outside China too). A local proxy (e.g. 127.0.0.1:7897)
  is picked up automatically if present.
- Offline device: copy the model dir AND pre-install the wheels elsewhere
  (`pip download` on a connected machine, `pip install --no-index --find-links`
  on the target); `ensure_deps.py --skip-model` then only checks imports.

## Known limits (unchanged by moving devices)

- Scroll/animation sampling boundaries: nonstop scroll or <~1 s pauses, and
  short-hold (<~1.5 s) incremental PPT builds / large continuous animations can
  miss content (settle-based sampler). Page-flip PDF, long-hold PPT, paused
  scroll are fine. Scroll/animation modes are a planned upgrade, not shipped.
- Screen-only lessons work (audio from the screen recording) **if it contains a
  mic track**; check probe metadata, else supply a separate audio recording.
- HEIC photos unsupported — export JPG/PNG.
- Word export needs no Office install (pypandoc-binary bundles pandoc); viewing
  the .docx of course does.

## Troubleshooting pointers

All encoded pitfalls and their fixes: `references/environment.md` (NO_PROXY
crash, av>=19 decode bug bypass, non-ASCII paths, CUDA DLL/lib dirs, model repo
mapping, OMML math macros). Script-level help: `py -3.14 <script> --help`.