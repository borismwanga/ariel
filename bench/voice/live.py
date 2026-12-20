"""Conversation-mode protocol check: stream a recording to Scribe realtime as if it were a live microphone
(16 kHz PCM, 100 ms chunks, in real time) through the same single-use token the browser uses, and print
what comes back: partials, turns committed by turn prediction, errors.

  uv run --with websockets python bench/voice/live.py RECORDING [seconds]
"""

import asyncio
import base64
import json
import subprocess
import sys
import time

import websockets

from ariel.voice import live_session

CHUNK = 3200  # 100 ms of 16 kHz 16-bit mono


async def main(path: str, seconds: float) -> None:
    pcm = subprocess.run(["/opt/homebrew/bin/ffmpeg", "-v", "error", "-i", path, "-t", str(seconds), "-ac", "1",
                          "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    session = live_session()
    t0 = time.perf_counter()
    stamp = lambda: f"{time.perf_counter() - t0:5.1f}s"
    async with websockets.connect(session["url"], max_size=None) as ws:
        async def send():
            for i in range(0, len(pcm), CHUNK):
                await ws.send(json.dumps({"message_type": "input_audio_chunk", "commit": False, "sample_rate": 16000,
                                          "audio_base_64": base64.b64encode(pcm[i:i + CHUNK]).decode()}))
                await asyncio.sleep(0.1)  # real time, like a microphone
            for _ in range(30):           # 3 s of silence so the last turn can end
                await ws.send(json.dumps({"message_type": "input_audio_chunk", "commit": False, "sample_rate": 16000,
                                          "audio_base_64": base64.b64encode(bytes(CHUNK)).decode()}))
                await asyncio.sleep(0.1)

        sender = asyncio.create_task(send())
        last_partial = ""
        try:
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                kind = msg.get("message_type")
                if kind == "session_started":
                    c = msg.get("config", {})
                    print(f"{stamp()} session {c.get('model_id')} · {c.get('commit_strategy')} · "
                          f"{len(c.get('keyterms') or [])} keyterms")
                elif kind == "partial_transcript":
                    last_partial = msg.get("text", "")
                elif kind == "committed_transcript":
                    print(f"{stamp()} TURN: {msg.get('text')}")
                elif kind in ("eager_end_of_turn", "turn_resumed"):
                    pass
                else:
                    print(f"{stamp()} {kind}: {json.dumps(msg)[:200]}")
        except asyncio.TimeoutError:
            print(f"{stamp()} quiet for 8 s; last partial: {last_partial!r}")
        sender.cancel()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 40))
