# Environment & known pitfalls

Read before running the pipeline. `scripts/common.py` already encodes most of
these; this file explains why, so failures can be diagnosed. For moving the
skill to another device see `references/portability.md`.

## Python & invocation

- Windows launcher: `py -3.14` (CPython 3.14, x64). Run scripts as
  `py -3.14 <skill>/scripts/NAME.py ...`. Sibling scripts `import common`.
- macOS/Linux: substitute `python3` (3.10–3.14; any version with ctranslate2 /
  faster-whisper wheels). Reference machine: 32 logical CPUs, RTX 5060 Laptop 8 GB.

## Mirrors (mandatory — never slow direct sources)

- pip: Aliyun `https://mirrors.aliyun.com/pypi/simple/` (TUNA returned 403).
- HuggingFace: `HF_ENDPOINT=https://hf-mirror.com` (model weights).
- `common.setup_env()` sets both and is called by every script.
- Local proxy `127.0.0.1:7897` exists as a fallback if a mirror is unreachable.

## NO_PROXY pitfall

A `NO_PROXY` entry containing `[::1]` crashes new `httpx` inside
`huggingface_hub` (`InvalidURL: Invalid port: ':1]'`). `setup_env()` pops
`NO_PROXY`/`no_proxy`. If model download fails with that error, this is why.

## faster-whisper + av>=19 decode bug

`faster_whisper.decode_audio` passes a `metadata_errors` kwarg that PyAV 19
rejects (`TypeError: open() unexpected keyword`). Bypass: never call
`decode_audio`; load WAV with the `wave` module into a float32 numpy array
(`common.load_wav`) and pass that array to `model.transcribe`. Audio must be
16 kHz mono (`common.extract_audio` produces this via ffmpeg).

## GPU ASR

- CUDA runtime libs (install via Aliyun, `ensure_deps.py --with-gpu`):
  `nvidia-cublas-cu12`, `nvidia-cudnn-cu12==9.*`, `nvidia-cuda-nvrtc-cu12`.
- Windows wheels put DLLs in `site-packages/nvidia/{cublas,cudnn,cuda_nvrtc}/bin`;
  Linux wheels put `.so` in `nvidia/*/lib`. `setup_env()` registers both (`os.add_dll_directory`
  on Windows, PATH + LD_LIBRARY_PATH everywhere); `gpu_available()` accepts either layout.
- `common.gpu_available()` = ctranslate2 sees >=1 CUDA device AND cudnn bin exists.
- `asr.py --device auto` picks CUDA float16, else CPU int8 (16 threads), and
  falls back to CPU if CUDA load throws.
- Measured: GPU float16 ~11.6x realtime; CPU int8 ~5.6x realtime (large-v3).

## ffmpeg

No system ffmpeg needed: `imageio_ffmpeg` ships a binary.
`common.ffmpeg_bin()` returns it (`imageio_ffmpeg.get_ffmpeg_exe()`).

## Non-ASCII paths

cv2.VideoCapture and ffmpeg can fail on Chinese filenames. `common.hardlink`
makes an instant NTFS hardlink to an ASCII path (`work/screen.mp4`). Hardlinks
only work within one volume — keep the work dir on the same drive as the source
videos, else it falls back to the original path (which may then fail).

## Model

- faster-whisper `large-v3` (HF repo `Systran/faster-whisper-large-v3`), ~3 GB.
- Default dir: `~/.qoder-cn/notegen/models`. Override with `NOTEGEN_MODEL_DIR`
  env or `--model-dir`. To reuse an existing download, pass `--model-dir`.
- `ensure_deps.py` downloads via hf-mirror only if `model.bin` is absent.
- Wrong repo `Syftran/whisper-large-v3-ct2` is 404; the correct mapping is
  handled internally by `faster_whisper.download_model("large-v3")`.

## Dependencies

`numpy, opencv-python, ctranslate2, faster-whisper, pypandoc-binary,
imageio-ffmpeg, Pillow` (+ GPU libs above). `pypandoc-binary` bundles pandoc, so
Markdown -> DOCX works without a separate pandoc install. LaTeX math becomes
native Word equations (OMML); images embed. `Pillow` reads photo EXIF capture
times for timeline sync. `ensure_deps.py` checks/installs.

## Word export notes

- Use `$...$` / `$$...$$` for math; avoid exotic macros. `\mathbb`, `\varepsilon`,
  `\varphi`, `\xi`, `\begin{cases}`, `\tfrac`, `\blacksquare`, `\iff` all convert.
  Prefer prose or unicode (∵ ∴ ⇒) over `\because`/`\therefore` inside math.
- Set image widths (`{width=6.3in}` slides, `{width=4.6in}` board crops) so they
  fit the page. `--resource-path` defaults to the Markdown's folder.

## Real clock & user photos (timestamps / optional reference)

- **Internal timeline is always video-relative seconds.** `clock.json` only records
  the wall-clock time at video t=0 (`origin_wall`). `common.load_clock()` returns
  None when absent/rejected -> everything falls back to video `MM:SS`.
- `clock.py` dumps top-left crops for the agent to READ (no OCR dependency). It
  computes `origin = wall - video_t` from >=2 readings and rejects the clock if the
  origin drift > `--tol` (a static overlay or misread). Time-only clocks need
  `--date`. No clock -> `--no-clock` (or skip); fallback is automatic.
- Pass `--clock WORK` to `extract_slides.py` / `sample_boards.py` / `asr.py` to label
  outputs in real `HH:MM:SS` (json/manifest also carry `wall`/`origin_wall`).
- `ingest_photos.py` reads EXIF `DateTimeOriginal` (tag 36867, Exif IFD 0x8769;
  fallback DateTimeDigitized 36868 / DateTime 306) via Pillow, converts capture time
  to `video_t` through the same origin, and writes upright working copies (EXIF
  preserved, orientation baked in) + `photos.json`. No EXIF / no clock -> `video_t`
  null, match by content. HEIC is unsupported (Pillow default) — ask for JPG/PNG.
- Photos are an OPTIONAL, possibly-incomplete supplement: never replace or drop the
  video-derived workflow/content because of them. Both wall times are naive local
  time, so no timezone math is needed.