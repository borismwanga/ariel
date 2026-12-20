"""Hearing test: transcribe Boris's recording (bench/voice/phrases.md read aloud, then free talk) with each
speech-to-text candidate, and score the scripted part by word error rate.

  uv run --with mlx-whisper --with parakeet-mlx python bench/voice/stt.py RECORDING [candidate ...]

Candidates: scribe (ElevenLabs, cloud), whisper (large-v3-turbo, local MLX), parakeet (v3, local MLX).
The local models download once (about 1.6 and 2.5 GB) and run on Uranus; the recording never leaves it
for them. Scoring: the reference words are aligned to the best-matching start of the transcript, so the
free talk at the end doesn't count; accents and punctuation are ignored, numbers count as written.
"""

import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from ariel.config import Settings, read_secret

HERE = Path(__file__).parent


def references() -> list[str]:
    return [m.group(1) for line in (HERE / "phrases.md").read_text(encoding="utf-8").splitlines()
            if (m := re.match(r"^\d+\. (.+)$", line))]


def words(text: str) -> list[str]:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.findall(r"[a-z0-9]+", t.replace("'", " "))


def scripted_wer(reference: list[str], hypothesis: list[str]) -> tuple[float, int]:
    """Edit distance from the reference to the best prefix of the hypothesis (free talk follows it)."""
    prev = [0] * (len(hypothesis) + 1)  # free start: leading noise before phrase 1 isn't counted
    for i, r in enumerate(reference, 1):
        cur = [i] + [0] * len(hypothesis)
        for j, h in enumerate(hypothesis, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    errors = min(prev)
    return errors / len(reference), errors


def scribe(path: Path) -> str:
    key = read_secret("elevenlabs-api-key")
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="model_id"\r\n\r\nscribe_v3\r\n'.encode(),
             f'--{boundary}\r\nContent-Disposition: form-data; name="tag_audio_events"\r\n\r\nfalse\r\n'.encode(),
             f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
             f"Content-Type: audio/mp4\r\n\r\n".encode() + path.read_bytes() + b"\r\n",
             f"--{boundary}--\r\n".encode()]
    req = urllib.request.Request("https://api.elevenlabs.io/v1/speech-to-text", b"".join(parts),
                                 {"xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)["text"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs {e.code}: {e.read().decode(errors='replace')[:300]}") from None


def whisper(path: Path) -> str:
    import mlx_whisper
    return mlx_whisper.transcribe(str(path), path_or_hf_repo="mlx-community/whisper-large-v3-turbo")["text"]


def parakeet(path: Path) -> str:
    from parakeet_mlx import from_pretrained
    return from_pretrained("mlx-community/parakeet-tdt-0.6b-v3").transcribe(str(path)).text


CANDIDATES = {"scribe": scribe, "whisper": whisper, "parakeet": parakeet}


def main(recording: Path, names: list[str]) -> None:
    reference = [w for phrase in references() for w in words(phrase)]
    out = Settings.from_env().data_dir / "voice-test" / "stt"
    out.mkdir(parents=True, exist_ok=True)
    report = []
    for name in names:
        fn = CANDIDATES[name]
        try:
            if name != "scribe":
                fn(recording)  # first run downloads and loads the model; time the second
            t = time.perf_counter()
            text = fn(recording)
            took = time.perf_counter() - t
        except Exception as e:
            print(f"{name:9} failed: {e}", file=sys.stderr)
            report.append({"name": name, "error": str(e)})
            continue
        wer, errors = scripted_wer(reference, words(text))
        print(f"{name:9} WER {wer:6.1%} ({errors} errors / {len(reference)} words) · {took:5.1f} s", file=sys.stderr)
        report.append({"name": name, "wer": wer, "errors": errors, "seconds": round(took, 1), "text": text})
    (out / "results.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    for r in report:
        if "text" in r:
            print(f"\n=== {r['name']} · WER {r['wer']:.1%} · {r['seconds']} s\n{r['text'].strip()}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).expanduser(), sys.argv[2:] or list(CANDIDATES))
