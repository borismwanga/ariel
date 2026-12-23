"""Settings from the environment; secrets from the environment or ~/ariel-data/secrets.env.

Secrets live in a mode-600 file on the FileVault disk rather than the Keychain, because the login
Keychain is locked in SSH sessions and Uranus is run headless over SSH.
"""

import os
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    persona_dir: Path
    host: str
    port: int
    timezone: str
    chat_model: str
    deep_model: str
    chat_effort: str
    deep_effort: str
    host_code: str = "0xM13"   # OrreryOS host code of the machine Ariel runs on (Uranus: MacBook Air M1 13")
    palette: str = "a"         # OrreryOS palette of the web pages: a, b or c (each browser can pick its own)
    voice_id: str = "zQzu7e27FKnjFswCra71"  # ElevenLabs voice "Ariel", designed by Boris (D12)
    tts_model: str = "eleven_v4_turbo"     # expressive and real-time (D12)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ariel.db"

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        return cls(
            data_dir=Path(env("ARIEL_DATA_DIR", Path.home() / "ariel-data")).expanduser(),
            persona_dir=Path(env("ARIEL_PERSONA_DIR", REPO / "persona")).expanduser(),
            host=env("ARIEL_HOST", "127.0.0.1"),
            port=int(env("ARIEL_PORT", "8740")),
            timezone=env("ARIEL_TZ", "Europe/Brussels"),
            chat_model=env("ARIEL_CHAT_MODEL", "claude-sonnet-5-5"),
            deep_model=env("ARIEL_DEEP_MODEL", "claude-opus-5-5"),
            chat_effort=env("ARIEL_CHAT_EFFORT", "low"),
            deep_effort=env("ARIEL_DEEP_EFFORT", "medium"),
            host_code=env("ARIEL_HOST_CODE", "0xM13"),
            palette=env("ARIEL_PALETTE", "a").lower() if env("ARIEL_PALETTE", "a").lower() in ("a", "b", "c") else "a",
            voice_id=env("ARIEL_VOICE_ID", "zQzu7e27FKnjFswCra71"),
            tts_model=env("ARIEL_TTS_MODEL", "eleven_v4_turbo"),
        )


def secrets_path() -> Path:
    return Settings.from_env().data_dir / "secrets.env"


def _read_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines() if "=" in line)
    return {k.strip(): v.strip() for k, v in pairs}


def read_secret(name: str, path: Path | None = None) -> str | None:
    """Environment first (ARIEL_<NAME>), then the secrets file (`name=value` lines)."""
    value = os.environ.get("ARIEL_" + name.upper().replace("-", "_"))
    return value or _read_file(path or secrets_path()).get(name) or None


def _write_file(path: Path, pairs: dict[str, str]) -> None:
    """Rewrite the secrets file atomically, readable by its owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.writelines(f"{k}={v}\n" for k, v in pairs.items())
    os.replace(tmp, path)


def write_secret(name: str, value: str, path: Path | None = None) -> Path:
    """Set one secret in the secrets file, which is created and kept readable by its owner only."""
    path = path or secrets_path()
    _write_file(path, _read_file(path) | {name: value})
    return path


def remove_secret(name: str, path: Path | None = None) -> bool:
    path = path or secrets_path()
    pairs = _read_file(path)
    if name not in pairs:
        return False
    del pairs[name]
    _write_file(path, pairs)
    return True
