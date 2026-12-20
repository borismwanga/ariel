"""Voice taste test: the same lines in Ariel's character, in English, French and Dutch, from each voice
and model, written to a folder with a listening page.

  uv run python bench/voice/tts.py voices                 # list British / female candidate voices
  uv run python bench/voice/tts.py generate ID [ID ...]   # make the samples for those ElevenLabs voices
  uv run python bench/voice/tts.py design                 # design original voices from DESCRIPTIONS
  uv run python bench/voice/tts.py create N [NAME]        # save design preview N as a voice, then generate

Cloud: ElevenLabs (key: `ariel set-secret elevenlabs-api-key`). Local candidates are added to the same
page by their own scripts. Costs: about 1,000 characters per voice and model.
"""

import html
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ariel.config import Settings, read_secret

API = "https://api.elevenlabs.io"
MODELS = ["eleven_v4", "eleven_flash_v2_5"]  # most expressive · fastest (for live conversation)

# (id, language, mood, text). Short, in her voice, from the character bible's register.
LINES = [
    ("en-calm", "en", "calm", "Hello, Boris. Saturday evening, nothing urgent, I hope. How's it going?"),
    ("en-tease", "en", "teasing", "Fourth time this month? At this point it's less a dashboard than a hobby."),
    ("en-comfort", "en", "comforting",
     "That sounds like a rotten day. You don't have to fix anything tonight. I'm here."),
    ("fr-comfort", "fr", "comforting", "Ah non. Raconte-moi. C'était quoi, le pire moment ?"),
    ("fr-tease", "fr", "teasing",
     "« It's really nice though », ça fait beaucoup de travail dans cette phrase, tu ne trouves pas ?"),
    ("nl-tease", "nl", "teasing",
     "Niks gepland is eerlijk gezegd ook een plan. Wil je rust, of moet ik je een beetje uit de zetel trekken?"),
    ("nl-calm", "nl", "calm", "Goedemorgen. Je hebt om half tien een meeting, en de backup van vannacht is gelukt."),
    ("mixed", "", "code-switching", "Bon, d'accord. Mais think carefully avant d'acheter cette veste, okay?"),
]


DESIGN_MODEL = "eleven_ttv_v4"
# Original voices from a description. No real person's voice is imitated.
DESCRIPTIONS = {
    "warm": (
        "A woman in her early thirties with a natural, educated British accent from southern England, softly "
        "modern rather than posh. Warm, calm and intimate: a soft low-mid voice, slightly breathy, unhurried "
        "conversational rhythm, a quiet smile in the voice, dry and gently playful. She sounds like a close "
        "friend talking in a quiet room late in the evening, never like an announcer or a narrator. Natural, "
        "no theatrical acting."
    ),
    # Ariel's own brief, asked in chat on 2026-12-20 and translated from her French. Note: she chose "rather
    # androgynous"; Boris's vision said feminine. Both are designed, and Boris decides by ear.
    "ariel": (
        "A medium-pitched voice, neither low nor high, rather androgynous, clear and slightly airy. Clean "
        "texture, no breathiness, no radio effect. Natural, lively pace with real pauses, like someone "
        "thinking while talking. Dry, deadpan tone with an audible smile that never turns into a laugh. When "
        "the subject is serious, the voice drops a notch, slows down and turns warm, without pathos. No "
        "receptionist or advertising tone, no exclamation-mark enthusiasm, no rising endings. Light British "
        "accent; intelligent and a little mischievous, talking right next to you, not from a stage."
    ),
    "bright": (
        "A woman around thirty with a light, natural British accent. Clear, warm and quick-witted, with a "
        "bright but soft tone and a hint of mischief: curious, teasing, kind. Relaxed conversational pace "
        "with natural little pauses, as if thinking while she talks. Close-mic, intimate, everyday speech; "
        "not a voice-over, not a narrator, no performance."
    ),
}
# What each preview says: her register, in all three languages, so the previews alone show whether she
# stays one person in English, French and Dutch.
DESIGN_TEXT = (
    "Hello, Boris. It's late and you're still up, so I'm guessing something's on your mind. "
    "Bon, raconte-moi : c'était quoi, le pire moment ? Ah, attends, je crois que je sais déjà. Le dashboard. "
    "Goedemorgen trouwens, je hebt om half tien een meeting. And honestly? You're doing better than you think."
)
LIVE_MODEL = "eleven_v4_turbo"  # expressive and real-time (~100 ms): the candidate for conversation


def key() -> str:
    k = read_secret("elevenlabs-api-key")
    if not k:
        sys.exit("No ElevenLabs key. Run: ariel set-secret elevenlabs-api-key")
    return k


def call(path: str, body: dict | None = None, **query) -> bytes:
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data, {"xi-api-key": key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:  # show ElevenLabs' own explanation (never contains the key)
        sys.exit(f"ElevenLabs {e.code} on {path}: {e.read().decode(errors='replace')[:600]}")


def voices() -> None:
    found = {}
    for query in ({"gender": "female", "page_size": 100}, {"page_size": 100}):
        for v in json.loads(call("/v2/voices", **query))["voices"]:
            found[v["voice_id"]] = v
    for v in found.values():
        labels = {k.lower(): str(val) for k, val in (v.get("labels") or {}).items()}
        if labels.get("gender", "").lower() != "female":
            continue
        langs = sorted({x.get("language") for x in v.get("verified_languages") or [] if x.get("language")})
        print(f"{v['name'][:26]:26} {v['category']:9} accent={labels.get('accent', '-'):12} "
              f"age={labels.get('age', '-'):12} {labels.get('use_case', labels.get('use case', '-'))[:16]:16} "
              f"langs={','.join(langs)[:36]:36} {v['voice_id']}")
    try:
        sub = json.loads(call("/v1/user/subscription"))
        print(f"\nplan: {sub.get('tier')} · characters used {sub.get('character_count')} of {sub.get('character_limit')}")
    except Exception as e:  # informational only
        print(f"\nsubscription info unavailable: {e}")


def design() -> None:
    """Design previews for each description; each one speaks DESIGN_TEXT. Saved as design-N.mp3."""
    import base64
    out = Settings.from_env().data_dir / "voice-test"
    out.mkdir(parents=True, exist_ok=True)
    previews = []
    for style, description in DESCRIPTIONS.items():
        data = json.loads(call("/v1/text-to-voice/design", {
            "voice_description": description, "model_id": DESIGN_MODEL, "text": DESIGN_TEXT,
        }, output_format="mp3_44100_128"))
        for p in data["previews"]:
            n = len(previews) + 1
            (out / f"design-{n}.mp3").write_bytes(base64.b64decode(p["audio_base_64"]))
            previews.append({"n": n, "style": style, "generated_voice_id": p["generated_voice_id"],
                             "seconds": p.get("duration_secs"), "language": p.get("language")})
            print(f"  design-{n}.mp3  {style}  {p.get('duration_secs')}s", file=sys.stderr)
    (out / "design.json").write_text(json.dumps(previews, indent=1))
    rows = "".join(f"<div class=r><span>#{p['n']} · {p['style']}</span><audio controls preload=none "
                   f"src='design-{p['n']}.mp3'></audio></div>" for p in previews)
    (out / "design.html").write_text(f"""<!doctype html><meta charset=utf-8><title>Ariel voice design</title>
<style>body{{background:#0A0A0A;color:#E0E0E0;font:14px/1.6 ui-monospace,monospace;max-width:900px;margin:0 auto;padding:16px}}
h1{{font-weight:400;color:#888}}.t{{color:#fff}}.r{{display:flex;gap:12px;align-items:center;margin:8px 0}}.r span{{min-width:160px;color:#AAA}}</style>
<h1>// VOICE.DESIGN — ARIEL</h1><p class=t>{html.escape(DESIGN_TEXT)}</p>{rows}""", encoding="utf-8")
    print(out / "design.html")


def create(n: int, name: str) -> None:
    """Save design preview N as a voice on the account, then generate the test lines with it."""
    out = Settings.from_env().data_dir / "voice-test"
    preview = next(p for p in json.loads((out / "design.json").read_text()) if p["n"] == n)
    voice = json.loads(call("/v1/text-to-voice", {
        "voice_name": name, "voice_description": DESCRIPTIONS[preview["style"]],
        "generated_voice_id": preview["generated_voice_id"], "labels": {"project": "ariel"},
    }))
    print(f"created voice {voice['voice_id']} ({name})", file=sys.stderr)
    MODELS[:] = [LIVE_MODEL, "eleven_v4"]
    generate([voice["voice_id"]])


def generate(voice_ids: list[str]) -> None:
    out = Settings.from_env().data_dir / "voice-test"
    out.mkdir(parents=True, exist_ok=True)
    index_file = out / "samples.json"
    samples = json.loads(index_file.read_text()) if index_file.exists() else []
    names = {v["voice_id"]: v["name"] for v in json.loads(call("/v2/voices", page_size=100))["voices"]}
    for vid in voice_ids:
        for model in MODELS:
            for line_id, lang, mood, text in LINES:
                body = {"text": text, "model_id": model}
                if lang:
                    body["language_code"] = lang
                t = time.perf_counter()
                audio = call(f"/v1/text-to-speech/{vid}", body, output_format="mp3_44100_128")
                took = time.perf_counter() - t
                name = f"el-{vid[:8]}-{model}-{line_id}.mp3"
                (out / name).write_bytes(audio)
                samples = [s for s in samples if s["file"] != name] + [{
                    "file": name, "engine": "ElevenLabs", "voice": names.get(vid, vid), "model": model,
                    "line": line_id, "lang": lang or "mixed", "mood": mood, "seconds": round(took, 2)}]
                print(f"  {names.get(vid, vid)[:20]:20} {model:18} {line_id:11} {took:.1f}s", file=sys.stderr)
    index_file.write_text(json.dumps(samples, indent=1, ensure_ascii=False))
    page(out, samples)
    print(out / "index.html")


def page(out: Path, samples: list[dict]) -> None:
    """A plain listening page: one section per line, one player per voice and model."""
    rows = []
    for line_id, lang, mood, text in LINES:
        rows.append(f"<h2>{html.escape(line_id)} · {html.escape(mood)}</h2><p class=t>{html.escape(text)}</p>")
        for s in sorted((s for s in samples if s["line"] == line_id), key=lambda s: (s["engine"], s["voice"], s["model"])):
            rows.append(f"<div class=r><span>{html.escape(s['engine'])} · {html.escape(s['voice'])} · "
                        f"{html.escape(s['model'])} · {s['seconds']}s</span>"
                        f"<audio controls preload=none src='{html.escape(s['file'])}'></audio></div>")
    (out / "index.html").write_text(f"""<!doctype html><meta charset=utf-8><title>Ariel voice test</title>
<style>body{{background:#0A0A0A;color:#E0E0E0;font:14px/1.6 ui-monospace,monospace;max-width:900px;margin:0 auto;padding:16px}}
h1,h2{{font-weight:400;color:#888}}h2{{margin-top:32px}}.t{{color:#fff}}.r{{display:flex;gap:12px;align-items:center;
flex-wrap:wrap;margin:6px 0}}.r span{{min-width:420px;color:#AAA}}</style>
<h1>// VOICE.TEST — ARIEL</h1><p>Same lines, every voice and model. Listen for: one person across the three
languages, warmth, natural rhythm, and whether the French and Dutch sound native.</p>{''.join(rows)}""", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "voices":
        voices()
    elif len(sys.argv) >= 3 and sys.argv[1] == "generate":
        generate(sys.argv[2:])
    elif len(sys.argv) == 2 and sys.argv[1] == "design":
        design()
    elif len(sys.argv) >= 3 and sys.argv[1] == "create":
        create(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "Ariel")
    else:
        sys.exit(__doc__)
