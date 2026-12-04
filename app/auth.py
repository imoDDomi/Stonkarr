"""Schlanke lokale Admin-Authentifizierung (PBKDF2-HMAC-SHA256, HttpOnly-Cookies, CSRF-Token, Setup-Key)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Dict, Optional, Tuple

from .config import AUTH_PATH, REQUIRE_AUTH, SETUP_KEY_PATH

SESSION_COOKIE_NAME = "stonkarr_session"
SESSION_TTL_SECONDS = 14 * 24 * 3600  # 14 Tage bequem fuer Einzelanwender


def _hash_password(password: str, salt: bytes) -> str:
    # PBKDF2-HMAC-SHA256 (310.000 Iterationen, OWASP-konform & portabel zwischen macOS LibreSSL und Linux OpenSSL)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000, dklen=32)
    return base64.b64encode(dk).decode("ascii")


class AuthManager:
    """Verwaltet Passwort-Setup, signierte Sessions und CSRF-Schutz (reine Stdlib)."""

    def __init__(
        self,
        auth_path: Path = AUTH_PATH,
        setup_key_path: Path = SETUP_KEY_PATH,
        require_auth: bool = REQUIRE_AUTH,
    ) -> None:
        self.auth_path = auth_path
        self.setup_key_path = setup_key_path
        self.require_auth = require_auth
        self._sessions: Dict[str, Tuple[str, float, str]] = {}  # sid -> (user, exp, csrf)
        if self.require_auth and not self.is_initialized():
            self._ensure_setup_key()

    def _ensure_setup_key(self) -> str:
        if self.setup_key_path.exists():
            val = self.setup_key_path.read_text(encoding="utf-8").strip()
            if val:
                return val
        self.setup_key_path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_urlsafe(18)
        self.setup_key_path.write_text(key + "\n", encoding="utf-8")
        try:
            os.chmod(self.setup_key_path, 0o600)
        except OSError:
            pass
        return key

    def is_initialized(self) -> bool:
        return self.auth_path.exists()

    def status(self, cookie_header: str = "") -> Dict[str, object]:
        if not self.require_auth:
            return {
                "require_auth": False,
                "initialized": True,
                "authenticated": True,
                "username": "local",
                "csrf_token": "local-dev",
            }
        sess = self.get_session_from_cookie(cookie_header)
        return {
            "require_auth": True,
            "initialized": self.is_initialized(),
            "authenticated": sess is not None,
            "username": sess[0] if sess else "",
            "csrf_token": sess[2] if sess else "",
            "setup_key_file": str(self.setup_key_path) if not self.is_initialized() else "",
        }

    def setup_admin(self, username: str, password: str, setup_key: str) -> Tuple[str, str]:
        """Einmalige Einrichtung des Admin-Kontos mit lokalem Setup-Schluessel."""
        if self.is_initialized():
            raise ValueError("Administrator-Konto ist bereits eingerichtet.")
        uname = (username or "admin").strip()
        if len(uname) < 2 or len(password or "") < 8:
            raise ValueError("Benutzername (min. 2 Zeichen) und Passwort (min. 8 Zeichen) erforderlich.")

        expected_key = self._ensure_setup_key()
        if not hmac.compare_digest((setup_key or "").strip(), expected_key):
            raise ValueError("Einrichtungsschluessel ungueltig (siehe Datei /secrets/setup_key.txt).")

        salt = secrets.token_bytes(16)
        record = {
            "username": uname,
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "password_hash": _hash_password(password, salt),
            "created_at": int(time.time()),
        }
        self.auth_path.parent.mkdir(parents=True, exist_ok=True)
        self.auth_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        try:
            os.chmod(self.auth_path, 0o600)
        except OSError:
            pass
        try:
            self.setup_key_path.unlink()
        except OSError:
            pass
        return self._create_session(uname)

    def login(self, username: str, password: str) -> Tuple[str, str]:
        if not self.is_initialized():
            raise ValueError("Bitte zuerst das Administrator-Konto einrichten.")
        rec = json.loads(self.auth_path.read_text(encoding="utf-8"))
        uname = (username or "").strip()
        salt = base64.b64decode(rec["salt_b64"])
        candidate = _hash_password(password or "", salt)
        if not (hmac.compare_digest(uname, rec["username"]) and hmac.compare_digest(candidate, rec["password_hash"])):
            raise ValueError("Benutzername oder Passwort falsch.")
        return self._create_session(uname)

    def _create_session(self, username: str) -> Tuple[str, str]:
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        exp = time.time() + SESSION_TTL_SECONDS
        self._sessions[sid] = (username, exp, csrf)
        return sid, csrf

    def logout(self, cookie_header: str) -> None:
        sid = self._extract_sid(cookie_header)
        if sid:
            self._sessions.pop(sid, None)

    def _extract_sid(self, cookie_header: str) -> str:
        if not cookie_header:
            return ""
        c = SimpleCookie()
        try:
            c.load(cookie_header)
        except Exception:
            return ""
        morsel = c.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel else ""

    def get_session_from_cookie(self, cookie_header: str) -> Optional[Tuple[str, float, str]]:
        sid = self._extract_sid(cookie_header)
        if not sid:
            return None
        sess = self._sessions.get(sid)
        if not sess:
            return None
        if sess[1] < time.time():
            self._sessions.pop(sid, None)
            return None
        return sess

    def is_request_authorized(self, cookie_header: str, *, require_csrf: bool = False, csrf_header: str = "") -> bool:
        if not self.require_auth:
            return True
        sess = self.get_session_from_cookie(cookie_header)
        if not sess:
            return False
        if require_csrf:
            return hmac.compare_digest((csrf_header or "").strip(), sess[2])
        return True

    def build_set_cookie_header(self, sid: str, *, secure: bool = False) -> str:
        parts = [
            f"{SESSION_COOKIE_NAME}={sid}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={SESSION_TTL_SECONDS}",
        ]
        if secure:
            parts.append("Secure")
        return "; ".join(parts)

    def build_clear_cookie_header(self) -> str:
        return f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
