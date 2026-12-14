---
name: notegen
description: Compile course recordings (a screen/PPT/PDF video plus an optional classroom video showing blackboards, plus optional board photos) into ONE professor-voice, pure-text lecture note in Markdown + Word, entirely in-agent using local scripts and GPU-or-CPU Whisper ASR (no cloud API). Covers every knowledge point, every example with correct and multiple solutions, extra oral examples, emphases and grading cautions exactly once; handout rigorous statements verbatim in blockquotes; problems quoted vs solutions format-distinct; student errors omitted (correct board work kept as solution methods); source ambiguities resolved with inline reasoning. Also covers fetching those recordings from 思源学堂 (lms.xjtu.edu.cn) without cookies. Use when the user wants 课程录屏/课堂录像/课程录音 turned into 课堂笔记/讲稿, 板书转录, 例题正解多解, 录播下载, or to run the notegen workflow. Triggers include notegen, 整理课堂笔记, 录屏转笔记, 板书转录, 例题正解, GPU 转写, 板书照片, 照片补全, 真实时间戳, 思源学堂, 录播下载.
---

# notegen

## Overview

Turn a lesson's recordings into one detailed, fused lecture note (Markdown +
Word) without any cloud API. Local scripts handle the deterministic heavy
lifting (probe, slide keyframes, board crops, A/V align, GPU Whisper ASR, Word
export, verify); the agent handles visual transcription, fusion, correctness
checking, and writing correct/multiple solutions. The delivered note is a
**pure-text, professor-voice manuscript**: exhaustive coverage with each item
exactly once, handout rigorous statements verbatim, no images/timestamps/
process labels; evidence chains and 判错 stay in WORK intermediates.

## When to use / Inputs

Use when the user wants course recordings compiled into notes. A lesson half
(~60 min) = a **screen** recording (PPT/PDF) + an optional **classroom/teacher**
recording (blackboards + teacher mic). The user may also give **optional board
photos** (possibly incomplete) that supplement, never replace, the video workflow.
Identify which file is which; ask only if unclear. Keep the per-lesson `WORK` dir
on the same drive as the sources (NTFS hardlink requirement). `<skill>` below =
this skill's directory; run scripts with `py -3.14` on Windows or `python3`
(3.10–3.14) on macOS/Linux. **New machine? Read `references/portability.md`
first** (copy skill, deps, model reuse, GPU/CPU, first-run check).

**No recordings yet?** If the sources have to come out of 思源学堂
(`lms.xjtu.edu.cn`), do step 0 first — see `references/lms-download.md`.

## Workflow

Follow `references/workflow.md` for full detail. Condensed sequence:

0. **Source acquisition (only if the videos are not on disk)**: log in to
   `lms.xjtu.edu.cn` once, run the in-page collector to get each lesson's embed
   JWT, then `lms_fetch.py resolve` + `lms_fetch.py fetch-manifest --camera auto`
   (both cookie-free; presigned mp4 links live 6 days). `auto` follows the
   per-course camera policy — math needs BOTH teacher+screen, 语文/化学 screen
   only — never download all cameras blindly. Details, API endpoints, course
   ids and pitfalls: `references/lms-download.md`.
1. **Deps/model**: `py -3.14 <skill>/scripts/ensure_deps.py [--with-gpu] [--model-dir DIR]`
   (first time add `--with-gpu`; pass `--model-dir` to reuse an existing large-v3).
2. **Probe**: `probe.py --work WORK --screen "PATH" [--teacher "PATH"]` → metadata
   + preview frames. Read frames to confirm content type, locate boards, spot PII.
2b. **Real clock (optional)**: `clock.py --video WORK/screen.mp4 --out WORK` dumps
   top-left crops; Read them. If a live wall-clock shows, compute the origin with
   `clock.py --out WORK --readings "t=wall;t=wall" [--date ...]` → `clock.json`; if
   none, `--no-clock` (fallback to video `MM:SS`). Pass `--clock WORK` to steps 4/5/7
   so outputs use real `HH:MM:SS` (syncs with photo EXIF times).
3. **Calibrate ROI**: view a classroom frame (`crop_boards.py --dump-frame T`),
   write `WORK/roi.json` (`{"left":[x0,y0,x1,y1],"right":[...]}`). Boards may slide.
4. **Slides**: `extract_slides.py --video WORK/screen.mp4 --out WORK/slides [--clock WORK]`.
5. **Boards (change detection)**: `sample_boards.py --video WORK/teacher.mp4 --roi WORK/roi.json --out WORK/board_states --mode change [--clock WORK]`
   → every distinct settled board state per ROI (not fixed snapshots). `crop_boards.py`
   stays for calibration/manual times.
5b. **User photos (optional)**: if provided, `ingest_photos.py --photos "DIR_OR_FILES" --out WORK [--clock WORK]`
   → reads EXIF capture time, syncs to the video timeline (`photos.json`), upright
   copies in `WORK/photos/`. No clock/EXIF → match by content. Supplement only; keep
   the video workflow. Read & reconcile in step 8.
6. **Audio/align**: `common.extract_audio(teacher.mp4 → audio_teacher.wav)` (16 kHz
   mono); if two videos, `align.py --a ... --b ...` to confirm shared timestamps.
7. **GPU ASR**: `asr.py --audio WORK/audio_teacher.wav --model-dir DIR --out-prefix WORK/asr [--clock WORK]`.
   Read the full `asr.txt`; build the teaching timeline; correct math terms per
   `references/asr-glossary.md`. Then **event-driven board supplement**: collect
   board-event times and re-run `sample_boards.py --mode both --events t1,t2,... [--clock WORK]`
   to capture key moments (pre-correction errors, occlusion neighbors) on top of
   the change-scan states.
8. **Visual transcription (agent)**: Read every slide + board image + user photo →
   write `sources_slides.md` / `sources_board.md` (LaTeX). **Filter PII** (attendance/
   login/desktop). Track sliding boards by content state; flag occlusions `[?]`.
   **Photos are an authoritative reference**: prefer them over video crops on
   clarity/completeness to correct misreads & fill omissions (tag 照片); keep 判错
   evidence-based; never drop video content just because no photo covers it.
9. **Fusion (agent)**: write ONE **professor-voice, pure-text lecture note** per
   lesson (both halves fused) per `references/note-template.md`: NO images, NO
   timestamps, NO source tags, NO 【AI·待核对】/`[?]`/误区 boxes, NO classroom
   process narratives; every point/example/solution/★/grading caution exactly
   once in one flowing exposition; **verify all math before writing and fix
   source errors yourself**; resolve source ambiguities with inline reasoning
   (注); ignore student errors, present correct student board work as solution
   methods; examples/exercises as conspicuous headed blocks; **handout rigorous
   statements verbatim in blockquotes, 题面 quoted vs 解答/证明 normal bold-led
   paragraphs**; strip teacher colloquialisms but keep plain concise explanations;
   generous layout; math in `$...$`/`$$...$$`; target ≈45-min deep read.
10. **Export/verify**: `export_docx.py NOTE.md NOTE.docx` then `verify_docx.py NOTE.docx`
    (must show `leftover_raw_latex: NONE` and `images=0` for the pure-text note).
11. **Deliver**: MD + DOCX links + concise summary. Confirm style/granularity
    before scaling to more lessons.

## Scripts

| Script | Purpose |
|---|---|
| `common.py` | env helpers: mirrors, NO_PROXY clear, CUDA DLL dirs, ffmpeg, GPU detect, hardlink, WAV load, audio extract, model path |
| `ensure_deps.py` | check/install deps (Aliyun) + large-v3 model (hf-mirror); `--with-gpu` |
| `probe.py` | video metadata + 8 preview frames; ASCII hardlinks |
| `clock.py` | detect real top-left wall-clock: dump crops to read, compute origin → clock.json; `--no-clock` fallback to video time |
| `extract_slides.py` | settled slide keyframes + slides.json |
| `crop_boards.py` | board ROI crops (2×); `--dump-frame` for calibration; manual fixed times |
| `sample_boards.py` | upgraded board sampler: per-ROI change detection (all settled states) + event-driven key-moment supplement; deduped; boards.json manifest |
| `ingest_photos.py` | optional user board photos: EXIF capture time → video-timeline sync (photos.json), upright copies; authoritative reference to correct/fill board transcription |
| `align.py` | FFT cross-correlation A/V lag |
| `asr.py` | GPU-first faster-whisper large-v3 → asr.txt/json |
| `export_docx.py` | Markdown → Word (OMML math + embedded images + TOC) |
| `verify_docx.py` | headings / oMath / images / leftover-LaTeX check |

## Hard rules

- **Mirrors mandatory**: pip Aliyun, HF hf-mirror.com; never slow direct sources.
  `common.setup_env()` handles this + clears `NO_PROXY` (a `[::1]` entry crashes
  httpx). See `references/environment.md` for all pitfalls (av>=19 decode bug,
  non-ASCII paths, GPU DLL dirs, model location).
- **GPU first**: `asr.py --device auto` uses CUDA float16 (~11.6× realtime) and
  falls back to CPU int8 (~5.6×). Prefer the teacher mic over screen audio.
- **PII never enters any deliverable**: skip attendance/login pages; no student
  names/学号/photos.
- **Evidence-based 判错 (in WORK intermediates only)**: judge only steps with real
  evidence (board ×, teacher quote, transcribed board proof); transcribe student
  work fully even when wrong. The **final note omits error narratives**: wrong
  student work is ignored, correct student work becomes a solution method, and
  the mathematical caution survives as a clean teaching remark.
- **Verify before writing; no process labels in the note**: check every
  definition/example/solution and fix source errors yourself; resolve ambiguous
  sources with inline mathematical reasoning (注). 【AI·待核对】, `[?]`, source
  tags, timestamps and evidence chains stay in WORK intermediates, never in the
  delivered note. Trust the board over contradictory speech when deciding the
  correct math.
- **Pure text, professor voice**: no images/figures in the note; no classroom
  chatter quotes or meta (breaks, PII filtering, 素材指针, 待核对 lists);
  examples/exercises conspicuous; generous spacing; ≈45-min single read.
- **Photos supplement, never replace**: user board photos are an optional,
  possibly-incomplete authoritative reference — prefer them on clarity/completeness
  to correct misreads & fill omissions (tag 照片), but keep the video workflow and
  never drop video content for lack of a photo. 判错 stays evidence-based.
- **Timestamps (WORK only)**: real top-left wall-clock `HH:MM:SS` when detected
  (`clock.json`), else video-relative `MM:SS`; real time syncs with photo EXIF
  capture times. Used to align intermediates; the delivered note carries none.
- **Exhaustive but non-redundant note**: every knowledge point, example,
  correct/multiple solution, teacher's extra oral example, ★emphasized point, and
  grading caution must appear — **exactly once**, in one coherent professor-voice
  narrative (single-read, ≈45 min); cross-reference instead of restating.
- **Math → OMML**: use `$...$`/`$$...$$`; avoid exotic macros. The delivered
  note carries no images (verify reports `images=0`).

## Resources

- `references/workflow.md` — stage-by-stage agent procedure (clock detection, ROI
  calibration, PII filtering, sliding boards, event re-cropping, optional photo
  sync/reconciliation, fusion, delivery).
- `references/note-template.md` — the coherent single-read note spec (zero
  redundancy, 45-min target) + labeling/evidence rules + writing requirements.
- `references/environment.md` — machine setup, mirrors, GPU, and known pitfalls.
- `references/portability.md` — using the skill on another device: what to copy,
  per-OS setup, model reuse, GPU/CPU fallback, first-run checklist.
- `references/asr-glossary.md` — math-term ASR error→correct table + prompt guidance.
- `references/lms-download.md` — fetching the raw recordings from 思源学堂
  (`lms.xjtu.edu.cn`): three-layer API (lms → rms-v5 → presigned S3), the
  in-page token collector, `lms_fetch.py resolve/fetch-manifest`, naming rules,
  course ids, and the CORS / session-cookie / 30 s-eval pitfalls.
