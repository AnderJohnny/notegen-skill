"""Estimate A/V lag between two recordings via FFT cross-correlation.

Run:  py -3.14 align.py --a work/audio_screen.wav --b work/audio_teacher.wav [--max-lag 200]

Prints best lag (a relative to b) and normalized correlation; writes align.json.
A small |lag| (<~0.5s) with decent corr means the two tracks are naturally
aligned and timestamps can be shared. Prefer the teacher/classroom mic for ASR
(usually cleaner than screen-capture audio). Skip if only one recording exists.
"""
import os
import sys
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def load4k(path):
    import numpy as np
    a, sr = common.load_wav(path)
    factor = max(1, sr // 4000)
    a = a[: len(a) // factor * factor].reshape(-1, factor).mean(axis=1)
    a = a - a.mean()
    return a, sr // factor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--max-lag", type=float, default=200.0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    import numpy as np

    a, sr = load4k(args.a)
    b, _ = load4k(args.b)
    rms_a = float(np.sqrt((a ** 2).mean()))
    rms_b = float(np.sqrt((b ** 2).mean()))
    n = 1 << (len(a) + len(b) - 1).bit_length()
    A = np.fft.rfft(a, n)
    B = np.fft.rfft(b, n)
    corr = np.fft.irfft(A * np.conj(B), n)
    max_lag = int(args.max_lag * sr)
    idx = np.concatenate([np.arange(0, max_lag), np.arange(n - max_lag, n)])
    k = int(idx[np.argmax(corr[idx])])
    lag = k if k <= n // 2 else k - n
    norm = float(corr[k] / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
    result = {"lag_s": round(lag / sr, 3), "norm_corr": round(norm, 3),
              "rms_a": round(rms_a, 5), "rms_b": round(rms_b, 5),
              "aligned": abs(lag / sr) < 0.5 and norm > 0.2}
    out = args.out or os.path.join(os.path.dirname(args.a), "align.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(f"lag(a vs b) = {result['lag_s']:+.3f}s  norm_corr = {result['norm_corr']:.3f}  "
          f"aligned = {result['aligned']}")
    print(f"RMS a={rms_a:.4f} b={rms_b:.4f}  -> {out}")


if __name__ == "__main__":
    main()