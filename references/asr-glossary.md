# ASR math-term glossary & prompt guidance

Whisper mis-hears math symbols/terms. Correct them using **visual context
(slides/board) + math knowledge**, not blind replacement. Keep timestamps.
The teacher/classroom mic is usually cleaner than screen-capture audio.

## Observed error -> correct (数学分析 sample)

| ASR output (wrong) | Correct |
|---|---|
| 离慢 / 狐狸曼 / 里门 / 立漫 / 离盲 / 黎曼克级 | 黎曼 (Riemann) / 黎曼可积 |
| 1平 / 1π / 一比 / 一平 / 仪表 / 一比数 | ε (epsilon) |
| 德塔 / 德尔塔 / 特塔 | δ (delta) |
| J (作为函数名) | g |
| 哥补法 / 戈卜法 / 戈布法 / 戈补法 | 割补法 |
| 可惜不等式 | 柯西不等式 (Cauchy–Schwarz) |
| 介质定理 | 介值定理 |
| 可思认 / 可塞 / 可赛 | ξ (xi) |
| 单不了性 | 单调性 |
| 黎曼河 | 黎曼和 |
| 分化 (积分语境) | 分割 |
| 充耀条件 | 充要条件 |
| 有借 / 有积 | 有界 |
| 按数 / 暗数 / 含数值 | 函数 / 函数值 |
| 挣 / 正 (证明语境) | 证 |
| 上脸 | 上黑板 |
| 二维码 (积分语境) | 多为杂讯，按上下文判断 |

Garbled fragments (e.g. 顺一不胸, 复兴) are usually names/noise — paraphrase
from context or omit; do not fabricate. When speech contradicts the board
(e.g. teacher says max/min in reversed order), **trust the board** and note it.

## initial_prompt

`asr.py` defaults to a 数学分析 prompt. For other subjects pass `--prompt`
(or `--prompt-file`) listing the domain's terms so Whisper biases correctly:

- 数学分析: 黎曼积分、定积分、可积性、分割、达布和、积分中值定理、柯西不等式、epsilon、delta
- 线性代数: 矩阵、行列式、特征值、特征向量、秩、线性相关、二次型
- 概率统计: 分布、期望、方差、协方差、大数定律、中心极限定理、假设检验
- 通用: 把本节课件/板书里的专有名词、希腊字母、定理名提前塞进 prompt

## Transcribe settings (already in asr.py)

`language="zh"`, `vad_filter=True`, `beam_size=5`,
`condition_on_previous_text=False` (prevents error propagation across segments).
Timestamps are seconds into the audio; use `--offset` for mid-lesson clips.