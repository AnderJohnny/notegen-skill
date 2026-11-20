# Workflow: recordings -> detailed fused lecture note

Run entirely in-agent: local scripts do the deterministic heavy lifting; the
agent does visual transcription, fusion, judgment, and solution writing. No
cloud API. All paths below assume `<skill>` = this skill's folder and a per-lesson
`WORK` dir (e.g. `E:/work/notegen/work`). Use absolute paths.

Interpreter: `py -3.14` in the commands below is the Windows launcher; on
macOS/Linux substitute `python3` (3.10–3.14). On a new machine read
`references/portability.md` before Stage 1.

## Inputs

A lesson half (~60 min) = a **screen** recording (PPT or PDF, page-flip or scroll)
plus an optional **classroom/teacher** recording (shows blackboards + teacher mic).
The user may ALSO provide **optional photos** of important board content taken
during class (possibly incomplete) — these supplement, never replace, the video
workflow. Identify which file is which from name/content; ask the user only if
unclear. Keep WORK on the same drive as the sources (hardlink requirement).

## Stage 1 — Dependencies & model

```
py -3.14 <skill>/scripts/ensure_deps.py [--with-gpu] [--model-dir DIR]
```
First time on a machine add `--with-gpu`. Pass `--model-dir` to reuse an existing
large-v3 download (skips the ~3 GB fetch). See references/environment.md.

## Stage 2 — Probe & preview

```
py -3.14 <skill>/scripts/probe.py --work WORK --screen "PATH" [--teacher "PATH"]
```
Writes `WORK/probe.json` + 8 preview frames per video. **Read the preview frames**
to: (a) confirm screen content type (page-flip PDF / PPT / continuous scroll);
(b) locate blackboard regions in the classroom frame; (c) spot PII pages
(attendance/login) to filter later.

## Stage 2b — Detect the real clock (optional; enables real-time timestamps)

Some screen recordings burn a **live wall-clock** into the top-left corner. Using
it makes every timestamp real time, which syncs with user photos' EXIF capture
times. Many lessons (screen-only, no overlay) have **no clock** -> fall back to
video-relative `MM:SS`. The internal timeline stays video-relative seconds either
way; `clock.json` only records the wall time at video t=0.

Dump top-left crops and **Read** them:
```
py -3.14 <skill>/scripts/clock.py --video WORK/screen.mp4 --out WORK [--roi 0,0,480,120]
```
- **Clock visible**: note its time at >=2 spread video t (verify it ticks: the wall
  delta should match the video delta), then compute the origin:
  ```
  py -3.14 <skill>/scripts/clock.py --out WORK --readings "60=2026-11-16 14:01:05;1860=2026-11-16 14:31:05" [--date YYYY-MM-DD]
  ```
  Time-only clocks: pass `--date`. Writes `WORK/clock.json`; origin drift > `--tol`
  rejects a static/misread clock (then re-read or use `--no-clock`).
- **No clock**: `clock.py --out WORK --no-clock` (or skip). Fallback is automatic.

Then pass `--clock WORK` to `extract_slides.py` / `sample_boards.py` / `asr.py` so
their outputs are labelled in real `HH:MM:SS`. If the only recording is the teacher
video and IT carries the overlay, point `clock.py --video` at that instead.

## Stage 3 — Calibrate blackboard ROI

View a classroom preview frame (or dump one):
```
py -3.14 <skill>/scripts/crop_boards.py --video WORK/teacher.mp4 --out WORK --dump-frame 1674
```
Pick pixel boxes for each board and write `WORK/roi.json`, e.g.
`{"left":[270,130,670,570],"right":[1260,130,1670,570]}`. Boards may be **sliding
(推拉)**: panels move, so track *content states*, not fixed panel positions.
Note occlusions (吊杆/人体) — flag them `[?]` later.

## Stage 4 — Extract slides

```
py -3.14 <skill>/scripts/extract_slides.py --video WORK/screen.mp4 --out WORK/slides [--clock WORK]
```
Settled-viewport keyframes + `WORK/slides.json`. For continuous-scroll sources
this captures viewports, not a stitched page — stitch manually if needed.
Tune `--change/--settle/--step` for noisy sources.

## Stage 5 — Sample boards (ROI change detection)

Use the upgraded sampler, NOT fixed spread snapshots (those miss content
written-and-erased between samples):
```
py -3.14 <skill>/scripts/sample_boards.py --video WORK/teacher.mp4 --roi WORK/roi.json --out WORK/board_states --mode change [--clock WORK]
```
Runs a diff+settle state machine **per ROI** over the whole video and saves every
distinct settled board state (sliding boards tracked by content automatically).
Writes crops + `boards.json` manifest. Tune `--settle` (static-noise ceiling) and
`--change` (distinct-state floor) per video; `--step` controls scan density.
`crop_boards.py` remains for calibration (`--dump-frame`) and manual fixed times.
The event-driven supplement runs after ASR (stage 7).

## Stage 5b — Ingest user board photos (OPTIONAL supplement)

If the user provided photos of important board content, ingest them. They are
optional and may be incomplete: **keep the video workflow above unchanged**; photos
only supplement it (correct misreads, fill omissions).
```
py -3.14 <skill>/scripts/ingest_photos.py --photos "DIR_OR_FILES_OR_GLOB" --out WORK [--clock WORK]
```
Reads each photo's EXIF `DateTimeOriginal`; with `clock.json` it maps the capture
time onto the video timeline (`video_t`) so photos line up with board states / ASR.
No clock or no EXIF -> `video_t=null`, match by **content**. Writes `WORK/photos/`
(upright working copies, EXIF time preserved) + `photos.json`. Originals untouched.
HEIC unsupported — ask the user to export JPG/PNG. Read & reconcile every photo in
Stage 8. Skip this stage entirely if no photos were given.

## Stage 6 — Extract audio & align

Extract 16 kHz mono WAV (prefer teacher mic):
```
py -3.14 -c "import sys; sys.path.insert(0,r'<skill>/scripts'); import common; common.extract_audio(r'WORK/teacher.mp4', r'WORK/audio_teacher.wav')"
```
If two recordings, check alignment:
```
py -3.14 <skill>/scripts/align.py --a WORK/audio_screen.wav --b WORK/audio_teacher.wav
```
Small |lag| + decent corr => share timestamps across sources.

## Stage 7 — GPU ASR

```
py -3.14 <skill>/scripts/asr.py --audio WORK/audio_teacher.wav --model-dir DIR --out-prefix WORK/asr [--clock WORK] [--prompt "..."]
```
GPU float16 auto-selected. **Read the full `WORK/asr.txt`.** Build the teaching
timeline: knowledge points, examples assigned, students sent to board, teacher
critiques (判错 moments), emphasized points, homework. Correct math terms per
references/asr-glossary.md.

**Event-driven board supplement**: from the timeline, collect board-event times
(student sent to board, proof finished, teacher critique/×, sliding) and re-run
the sampler in `both` mode so key moments (just-before/at/after each event) are
captured on top of the change-scan states — this catches pre-correction student
errors and gives occlusion neighbors:
```
py -3.14 <skill>/scripts/sample_boards.py --video WORK/teacher.mp4 --roi WORK/roi.json --out WORK/board_states --mode both --events t1,t2,... [--clock WORK]
```
Deduped across modes; `--event-offsets` (default `-5,0,12,30`) sets the snapshots
per event. Review `boards.json` + crops; keep legible math states, discard
empty/occluded, flag `[?]`.

## Stage 8 — Visual transcription (agent)

**Read every slide image, board crop, and user photo (if provided).** Write two
intermediate drafts:
- `WORK/sources_slides.md`: each content page as LaTeX, tagged `Sxx` + time.
  **Filter PII**: skip attendance/login/desktop pages — student names/学号/photos
  must NEVER enter any deliverable.
- `WORK/sources_board.md`: board *content states* (A, B, C, ...) as LaTeX, tagged
  with time. Handle sliding boards by content. Flag occluded/faint text `[?]`.
  Record × / ✓ marks and who wrote what (student vs teacher) when known.

**Reconcile user photos (if provided)** — read each `WORK/photos/` image and use it
as an *authoritative reference* against `sources_board.md`:
- Where a photo is clearer/more complete than the video crop at the same time
  (`video_t`), **prefer the photo**; use it to **correct** misread board text and
  **fill** content the video sampling missed (written-and-erased, occluded).
- Tag photo-sourced content **照片** (with its wall/video time). If a photo conflicts
  with the video, note the discrepancy — the photo usually wins on legibility, but
  keep 判错 evidence-based (a clearer photo of a wrong proof is still wrong).
- Unsynced photos (`video_t=null`: no EXIF or no clock) are matched to board states
  by **content**, not time.
- Photos may be **incomplete**: never drop video-derived content just because no
  photo covers it. The video workflow remains the backbone; photos only enrich it.

## Stage 9 — Fusion & synthesis (agent): the professor's manuscript

Write ONE **pure-text, professor-voice lecture note** per lesson (fuse both halves
into one knowledge-spine narrative) following **references/note-template.md**.
Before writing, run two checks against the intermediates: (a) coverage checklist
(every point/example/solution/extra oral example/★/grading caution ticked once);
(b) **correctness check** of every definition, hypothesis, estimate and solution —
fix source errors yourself and write the correct math. Requirements:
- **No images, no timestamps, no source tags, no 【AI·待核对】/`[?]`, no 误区/判错
  boxes, no classroom process narratives** (student errors, teacher corrections,
  photo confirmations, breaks, PII notes, 素材指针, 待核对 lists). All evidence
  stays in WORK intermediates.
- Student errors are **ignored**; a **correct** student board proof is presented
  as a solution method. The caution behind a corrected error survives only as a
  clean teaching remark (e.g. why the coefficient is 2, why ≤ not <).
- Ambiguous/self-contradictory sources are resolved by **inline reasoning** in a
  short professor-style 注 (exponent sign, open/closed tag convention, endpoint
  intervals, …), never by flags.
- Emphases/grading cautions are the narrator's own remarks; no classroom chatter
  quotes or colloquialisms ("不许猜" etc.), but keep plain concise explanations.
  **Handout rigorous language (definitions/propositions/theorems/criteria/题面)
  verbatim in blockquotes**; solutions/proofs in normal bold-led paragraphs so
  problems and solutions are format-distinct. Examples/exercises as conspicuous
  headed blocks.
- Generous layout: blank lines around paragraphs and display math; bold lead-ins;
  consistent notation; one 承上启下 sentence between chapters; each item exactly
  once; cross-reference instead of repeating; no restating summary chapter.
- Length budget ≈45-min deep read (≈12–16k Chinese-equivalent chars incl. math);
  compress prose rather than dropping items. Read end-to-end for flow, duplicate
  scan and **dissonance scan** (leftover meta = defect) before export.

## Stage 10 — Export & verify

```
py -3.14 <skill>/scripts/export_docx.py NOTE.md NOTE.docx
py -3.14 <skill>/scripts/verify_docx.py NOTE.docx
```
Verify must report `leftover_raw_latex: NONE` and `images=0` (pure-text note).

## Stage 11 — Deliver

Give the user MD + DOCX links and a concise summary of coverage and style. Ask
whether granularity/format fits before scaling to more lessons. Evidence chains,
判错 judgments and 待核对 items remain available in WORK intermediates on request.

## Batch / later

Repeat per lesson half. A cloud-API route (e.g. 阿里百炼 Qwen for unattended
transcription/synthesis) is a future extension — out of scope for this in-agent
skill. The deterministic scripts are reusable as-is for that route.