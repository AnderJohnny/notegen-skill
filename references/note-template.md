# Lecture-note template (the deliverable spec): a professor's teaching manuscript

Goal: ONE **pure-text lecture note** per lesson (both halves fused) that reads as
if written by an experienced professor as his own teaching manuscript (讲稿).
A student deep-reading it in ~45 minutes knows **everything taught**: every
knowledge point, every example with its solution(s), extra oral examples,
emphases, grading cautions. Exhaustive in coverage, zero redundancy in text,
**zero process artifacts**. Produce Markdown, then export to Word.

## The professor-voice principle (hard rule)

- **Pure text. No images, no screenshots, no figures at all.** Everything the
  figures showed is said in words or math.
- **No process metadata anywhere**: no timestamps, no source tags (课件/板书/
  照片/口述/板演), no 【AI·待核对】, no `[?]`, no 误区/判错 boxes, no "student
  wrote / teacher corrected / photo confirms" narratives, no break/PII/filter
  notes, no 素材指针, no 待核对 list, no "teacher said at HH:MM" quotes.
  Classroom chatter quotes ("太简单了就不证了" etc.) are dissonant — drop them.
- **The narrator is the professor.** Emphases and grading cautions appear as the
  narrator's own remarks ("注意……", "这里是批改中的常见扣分点", "这是经典考题"),
  never as reports of what happened in class.
- **Student errors are ignored.** Do not narrate wrong board work. Where a
  student's board proof was **correct**, present it as a solution method
  (解法/证明) like any other. The mathematical caution behind a corrected error
  survives only as a clean teaching remark (e.g. "系数 2 不能丢：……"), with no
  mention of who erred.
- **Verify before writing.** Check every definition, hypothesis, example,
  estimate and solution for correctness against the sources; **fix errors
  yourself** and write the correct mathematics. Where a source is ambiguous or
  self-contradictory (mislabelled exponent, open/closed tag convention, endpoint
  interval, reversed min/max speech), **write your reasoning** as a short
  professor-style 注/remark that resolves it mathematically — not as a flag.
- **Verbatim formal language**: every rigorous statement on the handout
  (definitions, propositions, theorems, criteria, exercise statements) is
  reproduced **word-for-word** in a blockquote block, math included. The note's
  own plain explanations surround the block but never paraphrase it from inside.
- **Problem/solution format split**: 题面 and formal statements live in
  blockquotes; 解答/证明 live in normal paragraphs with bold leads
  (**解答。** / **证明。** / **解法一。**), so problems and solutions are visually
  distinct in Markdown and Word.
- **Strip the teacher's colloquialisms** ("不许猜", "要多接近有多接近",
  "两行完事", "比初中题还简单", …) while **keeping the plain, concise
  explanations** (rectangle/circle-cutting intuition, area± intuition, average
  height, analogies): intuition stays, classroom slang goes.
- **Each item exactly once**, at its natural place in the knowledge spine;
  cross-reference ("见 §3") instead of repeating; no parallel source blocks; no
  summary chapter restating content.
- **Examples and exercises conspicuous**: each as its own headed block
  (`### 例 n（……）`) with 题面 → 思路一句 → 解答/证明 (解法一/二 only if genuinely
  distinct and taught or required); proofs end cleanly. Homework stated where
  the topic lands and listed once at the end with pointers.
- **Generous, beautiful layout**: blank line between every paragraph and around
  every display equation; short paragraphs; bold lead-ins for properties/steps;
  display math for anything worth displaying; consistent notation throughout;
  one 承上启下 sentence between chapters.
- **Length budget** ≈12–16k Chinese-equivalent characters including math
  (≈45 min deep read). Compress prose, never drop items.

## What stays in WORK (never in the note)

Evidence chains (board ×, correction strokes, teacher quotes, photo EXIF),
判错 judgments, occlusion flags `[?]`, AI-provenance labels 【AI·待核对】,
timestamps, source transcriptions, manifests — all live in `WORK/sources_*.md`,
`WORK/solutions.md`, `boards.json`, `photos.json`, `clock.json`. They are the
audit trail behind the note's correctness, not its content. PII never enters
**any** file that is delivered.

## Document structure

1. **Title + opening paragraph** (professor's framing, ≤1 screen): the question
   the lesson answers and the knowledge spine in one flowing paragraph. No
   conventions block, no chapter table, no meta.
2. **Chapters in knowledge order** (`## 一、……` etc., titles only, no times):
   flowing exposition; handout definitions/propositions/theorems/criteria as
   **verbatim blockquotes** with complete hypotheses; the teacher's intuition/
   analogy/★emphasis rewritten as the narrator's own teaching remarks in normal
   prose; examples as headed blocks whose 题面 is a blockquote and whose 解答/
   证明 are normal bold-led paragraphs; short 注/remarks carrying the reasoning
   that resolves source ambiguities and the grading cautions; homework pointers
   where topics land.
3. **收尾** (≤1 screen): one paragraph mapping the *relations* between concepts
   (the logical chain, not restatements); a numbered 作业 list with pointers to
   where reference solutions already appear; one forward-looking sentence.
   Nothing else.

## Writing requirements

- Coverage checklist against ASR timeline + slides + boards + photos **before**
  writing; correctness check of every math item **before** writing; every item
  ticked exactly once in the note.
- Math in `$...$` / `$$...$$` (pandoc → native Word equations); plain macros;
  prefer prose/unicode (∵ ∴ ⇒) over exotic commands.
- No image syntax at all; export verify must report `images=0` and
  `leftover_raw_latex: NONE`.
- Read the note end-to-end once for flow, duplicate scan, and **dissonance scan**
  (any leftover timestamp/label/source-tag/classroom narrative is a defect).

## Skeleton (abbreviated)

```markdown
# <课程> 讲稿 · <主题>（DATE）
<opening paragraph: the question + the spine + 体例 one sentence>
## 一、<knowledge A>
   flowing prose + > verbatim handout statements + bold lead-ins + 注 remarks
### 例 1（……）
   > 题面（讲义原文）
   **解答。** ……
## 二、<knowledge B>（承上启下一句开头）
…
## 收尾：逻辑链与作业
   relation paragraph + numbered 作业 with pointers + one outlook sentence
```