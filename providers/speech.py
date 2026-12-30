"""Local Parakeet recognition. Adapted from PeakCut studio/transcribe.py (providers/LICENSE)."""

import functools, re, subprocess, threading
import numpy as np
from fastapi import HTTPException
from . import config

MODEL = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
PROVIDER = "cpu"
_lock = threading.Lock()
SR = 16000


def _model_files(d) -> dict:
    """The model's three parts. A graphics card wants the full-precision files; processors the compact ones."""
    kinds = ("fp16", "", "int8") if PROVIDER != "cpu" else ("int8", "", "fp16")
    # Each part on its own: some models ship only one part compact (GigaAM: encoder.int8.onnx with plain decoder
    # and joiner), so the best file there is is taken for each part.
    out = {}
    for p in ("encoder", "decoder", "joiner"):
        for k in kinds:
            f = d / (f"{p}.{k}.onnx" if k else f"{p}.onnx")
            if f.is_file():
                out[p] = str(f)
                break
        else:
            raise FileNotFoundError(f"No speech model files in {d}")
    return out


def _chunks(audio: np.ndarray, lo=12.0, hi=24.0):
    """Split at the quietest point between lo and hi seconds so words are not cut in half."""
    sr, hop = 16000, 800  # 50 ms frames
    n = len(audio)
    frames = n // hop
    if frames == 0:
        return
    x = audio[: frames * hop].reshape(frames, hop).astype(np.float32)
    rms = np.sqrt((x**2).mean(axis=1))
    pos = 0
    while pos < n:
        if n - pos <= hi * sr:
            yield pos, n
            return
        a, b = (pos + int(lo * sr)) // hop, (pos + int(hi * sr)) // hop
        cut = (a + int(np.argmin(rms[a:b]))) * hop + hop // 2
        yield pos, cut
        pos = cut


ARABIC_MARKS = re.compile(r"[ً-ْٰـ]")  # vowel marks and the stretching line (tatweel)


def _words(tokens, timestamps, a: int, b: int) -> list:
    out = []
    tokens = [
        ARABIC_MARKS.sub("", t) for t in tokens
    ]  # Arabic captions read as people type them: no vowel marks
    off, seg_end = a / 16000.0, b / 16000.0
    cur, gap, grouped = None, False, False
    for tok, t in zip(tokens, timestamps):
        new_word = tok.startswith((" ", "▁")) or gap
        piece = tok.replace("▁", " ").strip()
        if not piece:
            gap = True  # a space on its own: whatever comes next starts a new word ("in" "120", not "in120")
            continue
        if piece.strip("—–") == "":
            gap = True  # a dash between sentences or before a line of dialogue (GigaAM): not a caption word
            continue
        if (
            piece == "₽"
        ):  # GigaAM writes "5 ₽": spelled out, as some caption fonts have no ₽
            piece, new_word = "руб.", True
        elif (
            cur
            and new_word
            and re.fullmatch(r"\d{3}", piece)
            and (re.fullmatch(r"\d{1,3}", cur["w"]) or (grouped and cur["w"].isdigit()))
        ):
            new_word, grouped = (
                False,
                True,
            )  # "1 000 000" written with spaces between the thousands: one number
        elif new_word:
            grouped = False
        gap = False
        is_punct = all(not c.isalnum() for c in piece)
        if cur is None or (new_word and not is_punct):
            if cur:
                out.append(cur)
            cur = {"w": piece, "s": round(off + t, 2), "e": round(off + t + 0.12, 2)}
        else:
            cur["w"] += piece
            cur["e"] = round(off + t + 0.12, 2)
    if cur:
        cur["e"] = min(cur["e"], round(seg_end, 2))
        out.append(cur)
    return out


@functools.lru_cache(maxsize=1)
def recognizer(folder):
    import sherpa_onnx

    if not all(
        (folder / name).is_file()
        for name in (
            "tokens.txt",
            "encoder.int8.onnx",
            "decoder.int8.onnx",
            "joiner.int8.onnx",
        )
    ):
        raise HTTPException(
            503,
            "Install the Parakeet model in data/models as described in README, or use frames only.",
        )
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **_model_files(folder),
        tokens=str(folder / "tokens.txt"),
        num_threads=4,
        sample_rate=SR,
        feature_dim=80,
        decoding_method="greedy_search",
        model_type="nemo_transducer",
        provider=PROVIDER,
    )


def segments(pipe):
    # Keep the unconsumed samples across reads, so cuts land at pauses.
    carry = b""
    while True:
        block = pipe.read(30 * SR * 4)
        samples = np.frombuffer(carry + block, dtype="<f4")
        start = 0
        for a, b in _chunks(samples):
            if block and b == len(samples):
                break
            yield samples[a:b]
            start = b
        if not block:
            return
        carry = samples[start:].tobytes()


def lines(words):
    groups = []
    for word in words:
        if not groups or word["s"] - groups[-1][0] >= 10:
            groups.append((word["s"], []))
        groups[-1][1].append(word["w"])
    return "\n".join(
        f"[{int(t) // 60:02d}:{int(t) % 60:02d}] " + " ".join(group)
        for t, group in groups
    )


@functools.lru_cache(maxsize=4)
def _decode(path, mtime, size, folder):
    fmt = ["-v", "error", "-protocol_whitelist", "file", "-f", "mov"]
    audio = subprocess.check_output(
        [
            "ffprobe",
            *fmt,
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(path),
        ],
        timeout=20,
        stderr=subprocess.DEVNULL,
    )
    if not audio.strip():
        return dict(text="", count=0, audio=False)
    rec = recognizer(folder)
    cmd = [
        "ffmpeg",
        "-nostdin",
        *fmt,
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-ac",
        "1",
        "-ar",
        str(SR),
        "-f",
        "f32le",
        "pipe:1",
    ]
    words = []
    offset = 0
    with subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as proc:
        try:
            for seg in segments(proc.stdout):
                end = offset + len(seg)
                if np.max(np.abs(seg)) > 0.0001:
                    st = rec.create_stream()
                    st.accept_waveform(SR, seg)
                    rec.decode_stream(st)
                    words.extend(
                        _words(st.result.tokens, st.result.timestamps, offset, end)
                    )
                offset = end
            if proc.wait() != 0:
                raise ValueError()
        finally:
            if proc.poll() is None:
                proc.kill()
    groups = []
    for w in words:
        if not groups or len(groups[-1]) >= 6 or w["s"] - groups[-1][-1]["e"] > 0.65:
            groups.append([])
        groups[-1].append(w)
    return dict(
        text=lines(words),
        count=len(words),
        audio=True,
        segments=[(g[0]["s"], g[-1]["e"], " ".join(w["w"] for w in g)) for g in groups],
    )


@functools.lru_cache(maxsize=4)
def multilingual(path, mtime, language, model):
    import tempfile, json, shutil
    from .roman import to_roman
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        if not subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-f",
                "mov",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                str(path),
            ],
            timeout=20,
        ).strip():
            return dict(text="", count=0, audio=False)
        if not model.is_file() or not shutil.which("whisper-cli"):
            raise HTTPException(
                422,
                "Install whisper-cli and data/models/ggml-base.bin for multilingual speech or select English.",
            )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-protocol_whitelist",
                "file",
                "-f",
                "mov",
                "-i",
                str(path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "audio.wav",
            ],
            cwd=tmp,
            check=True,
            timeout=600,
        )
        subprocess.run(
            [
                "whisper-cli",
                "-ng",
                "-m",
                str(model.resolve()),
                "-l",
                "ur" if language == "roman-ur" else language,
                "-f",
                "audio.wav",
                "-oj",
                "-of",
                "out",
                "-ml",
                "42",
                "-sow",
            ],
            cwd=tmp,
            capture_output=True,
            check=True,
            timeout=7200,
        )
        raw = json.loads((Path(tmp) / "out.json").read_text())
        cues = []
        for item in raw["transcription"]:
            t = item["text"].strip()
            if t and not t.startswith("["):
                cues.append(
                    (
                        item["offsets"]["from"] / 1000,
                        item["offsets"]["to"] / 1000,
                        to_roman(t) if language == "roman-ur" else t,
                    )
                )
        text = "\n".join(
            f"[{int(a) // 60:02}:{int(a) % 60:02}] {t}" for a, _, t in cues
        )
        return dict(
            text=text,
            count=sum(len(t.split()) for _, _, t in cues),
            segments=cues,
            language=raw["result"]["language"],
            audio=True,
        )


def transcript(path, language="en"):
    try:
        path = path.resolve()
        info = path.stat()
        with _lock:
            if language != "en":
                return multilingual(
                    path,
                    info.st_mtime_ns,
                    language,
                    config.DATA_DIR.parent / "models" / "ggml-base.bin",
                )
            return _decode(
                path,
                info.st_mtime_ns,
                info.st_size,
                config.DATA_DIR.parent / "models" / MODEL,
            )
    except HTTPException:
        raise
    except (
        OSError,
        ValueError,
        RuntimeError,
        ImportError,
        subprocess.SubprocessError,
    ) as exc:
        raise HTTPException(
            422,
            "Local transcription failed. Check the model and FFmpeg or choose frames only.",
        ) from exc
