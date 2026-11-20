"""Shared environment helpers for the notegen pipeline.

Encodes machine-specific setup that is easy to get wrong:
- China mirrors for pip / HuggingFace (never slow direct sources).
- Clear NO_PROXY (a "[::1]" entry crashes new httpx in huggingface_hub).
- Register NVIDIA CUDA DLL dirs so ctranslate2 can use the GPU.
- Locate the bundled ffmpeg binary (imageio_ffmpeg).
- NTFS hardlink to dodge cv2/ffmpeg non-ASCII path failures.
- Load WAV via the wave module (bypasses faster-whisper + av>=19 decode bug).
"""
import os
import sys
import glob
import json
import shutil
import subprocess
import sysconfig
import datetime as _dt

ALIYUN_PIP = "https://mirrors.aliyun.com/pypi/simple/"
HF_MIRROR = "https://hf-mirror.com"


def site_packages():
    return sysconfig.get_paths()["purelib"]


def setup_env():
    """Apply mirrors, clear NO_PROXY, register CUDA DLL dirs. Idempotent."""
    os.environ["HF_ENDPOINT"] = HF_MIRROR
    os.environ.setdefault("PIP_INDEX_URL", ALIYUN_PIP)
    os.environ.pop("NO_PROXY", None)
    os.environ.pop("no_proxy", None)
    sp = site_packages()
    for p in glob.glob(os.path.join(sp, "nvidia", "*", "bin")) + \
            glob.glob(os.path.join(sp, "nvidia", "*", "lib")):
        if os.path.isdir(p):
            try:
                os.add_dll_directory(p)
            except (OSError, AttributeError):
                pass
            os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")
            os.environ["LD_LIBRARY_PATH"] = p + os.pathsep + os.environ.get("LD_LIBRARY_PATH", "")
    return sp


def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    cand = glob.glob(os.path.join(site_packages(), "imageio_ffmpeg", "binaries", "ffmpeg*"))
    return cand[0] if cand else "ffmpeg"


def gpu_available():
    """True only if a CUDA device is visible AND cuDNN libs are present.

    Windows pip wheels put DLLs in nvidia/*/bin; Linux wheels put .so in
    nvidia/*/lib — accept either.
    """
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            return False
    except Exception:
        return False
    return any(os.path.isdir(os.path.join(site_packages(), "nvidia", "cudnn", d))
               for d in ("bin", "lib"))


def hardlink(src, dst):
    """Instant NTFS hardlink; fall back to the original path on failure."""
    if os.path.exists(dst):
        return dst
    d = os.path.dirname(dst)
    if d:
        os.makedirs(d, exist_ok=True)
    try:
        os.link(src, dst)
        return dst
    except OSError:
        return src


def load_wav(path):
    """Return (float32 mono array in [-1,1], sample_rate). 16 kHz expected."""
    import wave
    import numpy as np
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
        a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            a = a.reshape(-1, w.getnchannels()).mean(axis=1)
    return a, sr


def extract_audio(video, out_wav, sr=16000):
    """Extract mono PCM WAV at sr (default 16 kHz for Whisper) via ffmpeg."""
    d = os.path.dirname(out_wav)
    if d:
        os.makedirs(d, exist_ok=True)
    cmd = [ffmpeg_bin(), "-y", "-i", video, "-vn", "-ac", "1",
           "-ar", str(sr), "-c:a", "pcm_s16le", out_wav]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(out_wav):
        raise RuntimeError("ffmpeg audio extract failed: " + (r.stderr or "")[-400:])
    return out_wav


def default_model_dir():
    env = os.environ.get("NOTEGEN_MODEL_DIR")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), ".qoder-cn", "notegen", "models")


def resolve_model_dir(arg=None):
    """arg > NOTEGEN_MODEL_DIR > shared user cache."""
    if arg:
        return arg
    return default_model_dir()


def fmt_ts(sec):
    m, s = divmod(int(sec), 60)
    return f"{m:02d}:{s:02d}"


# --- real-clock timeline helpers -------------------------------------------
# Internal canonical timeline = video-relative seconds (unchanged). clock.json
# records the wall-clock time at video t=0 ("origin_wall"); when present, outputs
# can be labelled in real time so they sync with user photos' EXIF capture times.

def parse_wall(s, date=None):
    """Parse a wall-clock string -> naive datetime.

    Accepts 'YYYY:MM:DD HH:MM:SS' (EXIF), 'YYYY-MM-DD HH:MM:SS',
    'YYYY/MM/DD HH:MM:SS', or time-only 'HH:MM[:SS]' (combined with `date`
    'YYYY-MM-DD', else today). Naive local time on both sides, so no tz math.
    """
    s = str(s).strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S"):
        try:
            return _dt.datetime.strptime(s, fmt)
        except ValueError:
            pass
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            tt = _dt.datetime.strptime(s, fmt).time()
            d = (_dt.datetime.strptime(date, "%Y-%m-%d").date()
                 if date else _dt.date.today())
            return _dt.datetime.combine(d, tt)
        except ValueError:
            pass
    raise ValueError("unrecognized wall time: " + repr(s))


def load_clock(path):
    """path = clock.json file OR a WORK dir containing it. Returns dict or None.

    None means 'no real clock' -> callers fall back to video-relative MM:SS.
    """
    if not path:
        return None
    if os.path.isdir(path):
        path = os.path.join(path, "clock.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    return c if c.get("has_clock") and c.get("origin_wall") else None


def video_to_wall(t, clock):
    """video-relative seconds -> naive wall datetime (or None if no clock)."""
    if not clock:
        return None
    return parse_wall(clock["origin_wall"]) + _dt.timedelta(seconds=float(t))


def wall_to_video(wall, clock):
    """wall datetime/str -> video-relative seconds (or None if no clock)."""
    if not clock:
        return None
    w = parse_wall(wall) if isinstance(wall, str) else wall
    return (w - parse_wall(clock["origin_wall"])).total_seconds()


def fmt_ts_smart(t, clock=None):
    """Real wall-clock HH:MM:SS when a clock exists, else video MM:SS."""
    w = video_to_wall(t, clock)
    return w.strftime("%H:%M:%S") if w is not None else fmt_ts(t)


def die(msg, code=1):
    print("ERROR: " + msg, flush=True)
    sys.exit(code)