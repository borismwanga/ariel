"""Taste test for local models (Ollama on Uranus): same scenarios and character bible as taste.py.

Answers the question "can everyday conversation run locally?" with the same evidence the cloud models
got, plus speed and memory. Free to run. Usage:  uv run python bench/taste_local.py [model ...]
"""

import json
import sys
import time
import urllib.request
from datetime import datetime

from taste import SCENARIOS, TZ  # same directory

from ariel.config import Settings
from ariel.conversation.context import load_prompt, turn_note

OLLAMA = "http://127.0.0.1:11434"
MODELS = ["qwen3.5:4b", "gemma3:4b"]
THINKING_MODELS = ("qwen3",)  # these get think=false: everyday chat shouldn't wait for reasoning


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def loaded_gb(model: str) -> float:
    with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=10) as r:
        return sum(m.get("size", 0) for m in json.load(r)["models"] if m["name"] == model) / 1e9


def run(model: str, system: str) -> tuple[dict, list[float], list[float]]:
    results, latencies, speeds = {}, [], []
    for title, at, turns in SCENARIOS:
        now = datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        messages, transcript = [{"role": "system", "content": system}], []
        for text in turns:
            # Local chat templates handle one leading system message reliably, so the per-turn note
            # rides along at the top of the user message instead of as its own system message.
            messages.append({"role": "user", "content": f"[{turn_note(now, 'web')}]\n\n{text}"})
            body = {"model": model, "messages": messages, "stream": False, "keep_alive": "10m",
                    "options": {"num_ctx": 8192}}
            if model.startswith(THINKING_MODELS):
                body["think"] = False
            t = time.perf_counter()
            r = post("/api/chat", body)
            latencies.append(time.perf_counter() - t)
            speeds.append(r["eval_count"] / (r["eval_duration"] / 1e9))
            reply = r["message"]["content"].strip()
            messages.append({"role": "assistant", "content": reply})
            transcript.append((text, reply))
        results[title] = transcript
        print(f"  {model:14} {title}  ({latencies[-1]:.1f}s)", file=sys.stderr)
    return results, latencies, speeds


def main(models: list[str]) -> None:
    settings = Settings.from_env()
    system = "\n\n".join(load_prompt(settings.persona_dir / f) for f in ("ariel.md", "capabilities.md"))
    runs = {}
    for model in models:
        post("/api/generate", {"model": model, "prompt": "", "keep_alive": "10m"})  # load, not timed
        results, lat, spd = run(model, system)
        runs[model] = (results, lat, spd, loaded_gb(model))
        post("/api/generate", {"model": model, "prompt": "", "keep_alive": 0})  # free RAM for the next

    names = "+".join(m.replace(":", "-") for m in runs)
    out = settings.data_dir / "taste" / f"taste-local-{datetime.now(TZ):%Y-%m-%d-%H%M%S}-{names}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Ariel local taste test — {datetime.now(TZ):%d %B %Y %H:%M}", "",
             "Same scenarios and character bible as the cloud taste test. Uranus (M1, 8 GB).", "",
             "| Model | Median reply time | Slowest | Speed | RAM loaded |", "|---|---|---|---|---|"]
    for m, (_, lat, spd, gb) in runs.items():
        lat_sorted = sorted(lat)
        lines.append(f"| {m} | {lat_sorted[len(lat) // 2]:.1f} s | {lat_sorted[-1]:.1f} s"
                     f" | {sorted(spd)[len(spd) // 2]:.0f} tokens/s | {gb:.1f} GB |")
    for title, at, _ in SCENARIOS:
        lines += ["", f"## {title}  ·  {at}"]
        for model, (results, *_rest) in runs.items():
            lines += ["", f"### {model}", ""]
            for user, reply in results[title]:
                lines += [f"> **Boris:** {user}", "", reply, ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:] or MODELS)
