"""Geheimnisspeicher fuer API-Keys & Push-Tokens (/secrets/secrets.json, 0600, Maskierung)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Iterable, List

from .config import SECRETS_PATH

KNOWN_SECRET_KEYS = (
    "gemini_api_key",
    "nvidia_api_key",
    "eodhd_api_key",
    "alpaca_api_key",
    "alpaca_api_secret",
    "pushover_api_token",
    "pushover_user_key",
)

ENV_FALLBACK_MAP = {
    "gemini_api_key": "GEMINI_API_KEY",
    "nvidia_api_key": "NVIDIA_API_KEY",
    "eodhd_api_key": "EODHD_API_KEY",
    "alpaca_api_key": "ALPACA_API_KEY",
    "alpaca_api_secret": "ALPACA_API_SECRET",
    "pushover_api_token": "PUSHOVER_API_TOKEN",
    "pushover_user_key": "PUSHOVER_USER_KEY",
}


def mask_secret(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "••••"
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


class SecretsStore:
    """Speichert Geheimnisse getrennt von der DB in /secrets/secrets.json (0600)."""

    def __init__(self, path: Path = SECRETS_PATH) -> None:
        self.path = path

    def load_all(self) -> Dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v.strip()}
        except Exception:
            return {}
        return {}

    def get(self, key: str) -> str:
        stored = self.load_all().get(key, "").strip()
        if stored:
            return stored
        env_name = ENV_FALLBACK_MAP.get(key)
        if env_name:
            return os.environ.get(env_name, "").strip()
        return ""

    def save_updates(self, updates: Dict[str, str]) -> Dict[str, Dict[str, object]]:
        """Aktualisiert Schluessel. Leerer String belaesst bestehenden Wert, '__CLEAR__' loescht ihn."""
        current = self.load_all()
        for key, value in updates.items():
            if key not in KNOWN_SECRET_KEYS:
                continue
            val = (value or "").strip()
            if val == "__CLEAR__":
                current.pop(key, None)
            elif val:
                current[key] = val

        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(current, indent=2, sort_keys=True), encoding="utf-8")
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        tmp_path.replace(self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return self.status_summary()

    def status_summary(self) -> Dict[str, Dict[str, object]]:
        """Gibt niemals Klartext-Schluessel an den Browser zurueck."""
        stored = self.load_all()
        summary: Dict[str, Dict[str, object]] = {}
        for key in KNOWN_SECRET_KEYS:
            val = self.get(key)
            source = "file" if key in stored else ("env" if val else "none")
            summary[key] = {
                "configured": bool(val),
                "masked": mask_secret(val) if val else "",
                "source": source,
            }
        return summary

    def all_secret_values(self) -> List[str]:
        vals: List[str] = []
        for key in KNOWN_SECRET_KEYS:
            val = self.get(key)
            if val and len(val) >= 6:
                vals.append(val)
        setup_sec = os.environ.get("SETUP_SECRET", "").strip()
        if setup_sec and len(setup_sec) >= 6:
            vals.append(setup_sec)
        return vals

    def redact_text(self, text: str, extra_secrets: Iterable[str] = ()) -> str:
        result = text
        for secret in list(self.all_secret_values()) + [s for s in extra_secrets if s and len(s) >= 6]:
            if secret in result:
                result = result.replace(secret, "[REDACTED_SECRET]")
        return result
