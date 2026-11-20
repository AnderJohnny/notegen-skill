"""GPU-first Whisper ASR for lesson audio (faster-whisper large-v3).

Run:  py -3.14 asr.py --audio work/audio_teacher.wav --model-dir DIR --out-prefix work/asr
      [--device auto|cuda|cpu] [--language zh] [--offset 0] [--clock WORK] [--prompt "..."] [--beam 5]

- auto: CUDA float16 if a GPU + cuDNN are present, else CPU int8 (16 threads).
- Loads WAV via the wave module (bypasses faster-whisper + av>=19 decode bug).
- Math-term initial_prompt improves 数学分析 recognition; override per subject.
- Writes <prefix>.txt ([ts] text) and <prefix>.json incrementally.
Timestamps are seconds into the audio; add --offset if the clip starts mid-lesson.
With --clock (a real clock was detected), [ts] is real wall-clock HH:MM:SS and json
segments carry a "wall" field; without it, [ts] is video-relative MM:SS as before.
"""
import os
import sys
import json
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

DEFAULT_PROMPT = (
    "以下是大学数学分析课堂录音，内容涉及黎曼积分、定积分的定义与性质、可积性、分割、"
    "达布和、积分中值定理、柯西不等式、epsilon、delta 等数学术语。"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--language", default="zh")
    ap.add_argument("--out-prefix", required=True)
    ap.add_argument("--offset", type=float, default=0.0)
    ap.add_argument("--clock", default=None,
                    help="WORK dir or clock.json; label timestamps in real wall time when present")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--prompt-file", default=None)
    ap.add_argument("--beam", type=int, default=5)
    ap.add_argument("--cpu-threads", type=int, default=16)
    args = ap.parse_args()

    common.setup_env()
    clock = common.load_clock(args.clock)
    mdir = common.resolve_model_dir(args.model_dir)
    if not os.path.exists(os.path.join(mdir, "model.bin")):
        common.die(f"model.bin not found in {mdir}; run ensure_deps.py first "
                   f"(or pass --model-dir to an existing download)")

    from faster_whisper import WhisperModel
    want_cuda = args.device == "cuda" or (args.device == "auto" and common.gpu_available())
    device, ctype = ("cuda", "float16") if want_cuda else ("cpu", "int8")
    try:
        kw = {} if device == "cuda" else {"cpu_threads": args.cpu_threads}
        model = WhisperModel(mdir, device=device, compute_type=ctype, **kw)
    except Exception as e:
        if device == "cuda":
            print("CUDA load failed, falling back to CPU int8:", repr(e), flush=True)
            device, ctype = "cpu", "int8"
            model = WhisperModel(mdir, device=device, compute_type=ctype, cpu_threads=args.cpu_threads)
        else:
            common.die(f"model load failed: {e!r}")
    print(f"using {device} {ctype}", flush=True)

    audio, sr = common.load_wav(args.audio)
    dur = len(audio) / sr
    print(f"audio {dur:.0f}s @ {sr}Hz", flush=True)

    prompt = args.prompt or DEFAULT_PROMPT
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as f:
            prompt = f.read().strip()

    t0 = time.time()
    segments, _ = model.transcribe(
        audio, language=args.language, vad_filter=True, initial_prompt=prompt,
        beam_size=args.beam, condition_on_previous_text=False)

    segs = []
    txt_path = args.out_prefix + ".txt"
    json_path = args.out_prefix + ".json"
    with open(txt_path, "w", encoding="utf-8") as f:
        for s in segments:
            start = s.start + args.offset
            text = s.text.strip()
            seg = {"start": round(start, 2), "end": round(s.end + args.offset, 2), "text": text}
            if clock:
                seg["wall"] = common.video_to_wall(start, clock).strftime("%H:%M:%S")
            segs.append(seg)
            f.write(f"[{common.fmt_ts_smart(start, clock)}] {text}\n")
            f.flush()
            if len(segs) % 100 == 0:
                print(f"  {len(segs)} segments, t={s.end:.0f}s, elapsed {time.time()-t0:.0f}s", flush=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(segs, f, ensure_ascii=False, indent=1)
    dt = time.time() - t0
    speed = dur / dt if dt > 0 else 0
    print(f"DONE {len(segs)} segments in {dt:.0f}s ({speed:.1f}x realtime) -> {txt_path}")


if __name__ == "__main__":
    main()