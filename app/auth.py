"""Schlanke lokale Admin-Authentifizierung (PBKDF2-HMAC-SHA256, persistente Remember-Me-Sessions, CSRF, Setup-Key)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .config import AUTH_PATH, REQUIRE_AUTH, SETUP_KEY_PATH

SESSION_COOKIE_NAME = "stonkarr_session"
SESSION_TTL_REMEMBER_SECONDS = 90 * 24 * 3600  # 90 Tage bei "Angemeldet bleiben"
SESSION_TTL_SHORT_SECONDS = 24 * 3600  # 24 Stunden fuer normale Browser-Session


def _hash_password(password: str, salt: bytes) -> str:
    # PBKDF2-HMAC-SHA256 (310.000 Iterationen, OWASP-konform & portabel zwischen macOS LibreSSL und Linux OpenSSL)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000, dklen=32)
    return base64.b64encode(dk).decode("ascii")


def _hash_sid(sid: str) -> str:
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


class AuthManager:
    """Verwaltet Passwort-Setup, persistente Sessions (Neustart-fest) und CSRF-Schutz (reine Stdlib)."""

    def __init__(
        self,
        auth_path: Path = AUTH_PATH,
        setup_key_path: Path = SETUP_KEY_PATH,
        require_auth: bool = REQUIRE_AUTH,
        sessions_path: Optional[Path] = None,
    ) -> None:
        self.auth_path = auth_path
        self.setup_key_path = setup_key_path
        self.sessions_path = sessions_path or (auth_path.parent / "sessions.json")
        self.require_auth = require_auth
        self._lock = threading.Lock()
        # sid_hash -> {"username": str, "expires_at": float, "csrf": str, "remember_me": bool}
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._load_persisted_sessions()
        if self.require_auth and not self.is_initialized():
            self._ensure_setup_key()

    def _load_persisted_sessions(self) -> None:
        if not self.sessions_path.exists():
            return
        try:
            raw = json.loads(self.sessions_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            now = time.time()
            loaded: Dict[str, Dict[str, Any]] = {}
            for sid_hash, entry in raw.items():
                if not isinstance(entry, dict):
                    continue
                exp = float(entry.get("expires_at", 0))
                if exp > now and entry.get("username") and entry.get("csrf"):
                    loaded[str(sid_hash)] = {
                        "username": str(entry["username"]),
                        "expires_at": exp,
                        "csrf": str(entry["csrf"]),
                        "remember_me": bool(entry.get("remember_me", True)),
                    }
            self._sessions = loaded
        except Exception:
            self._sessions = {}

    def _persist_sessions_locked(self) -> None:
        now = time.time()
        to_save = {
            sid_hash: entry
            for sid_hash, entry in self._sessions.items()
            if float(entry.get("expires_at", 0)) > now and bool(entry.get("remember_me", False))
        }
        try:
            self.sessions_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.sessions_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(to_save, indent=2), encoding="utf-8")
            try:
                os.chmod(tmp_path, 0o600)
            except OSError:
                pass
            tmp_path.replace(self.sessions_path)
            try:
                os.chmod(self.sessions_path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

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

    def setup_admin(
        self,
        username: str,
        password: str,
        setup_key: str,
        *,
        remember_me: bool = True,
    ) -> Tuple[str, str]:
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
        return self._create_session(uname, remember_me=remember_me)

    def login(self, username: str, password: str, *, remember_me: bool = False) -> Tuple[str, str]:
        if not self.is_initialized():
            raise ValueError("Bitte zuerst das Administrator-Konto einrichten.")
        rec = json.loads(self.auth_path.read_text(encoding="utf-8"))
        uname = (username or "").strip()
        salt = base64.b64decode(rec["salt_b64"])
        candidate = _hash_password(password or "", salt)
        if not (hmac.compare_digest(uname, rec["username"]) and hmac.compare_digest(candidate, rec["password_hash"])):
            raise ValueError("Benutzername oder Passwort falsch.")
        return self._create_session(uname, remember_me=remember_me)

    def _create_session(self, username: str, *, remember_me: bool = False) -> Tuple[str, str]:
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        ttl = SESSION_TTL_REMEMBER_SECONDS if remember_me else SESSION_TTL_SHORT_SECONDS
        exp = time.time() + ttl
        sid_hash = _hash_sid(sid)
        with self._lock:
            # Abgelaufene Eintraege aufraeumen
            now = time.time()
            expired = [k for k, v in self._sessions.items() if float(v.get("expires_at", 0)) <= now]
            for k in expired:
                self._sessions.pop(k, None)
            self._sessions[sid_hash] = {
                "username": username,
                "expires_at": exp,
                "csrf": csrf,
                "remember_me": bool(remember_me),
            }
            if remember_me or expired:
                self._persist_sessions_locked()
        return sid, csrf

    def logout(self, cookie_header: str) -> None:
        sid = self._extract_sid(cookie_header)
        if not sid:
            return
        sid_hash = _hash_sid(sid)
        with self._lock:
            removed = self._sessions.pop(sid_hash, None)
            if removed is not None:
                self._persist_sessions_locked()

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
        sid_hash = _hash_sid(sid)
        with self._lock:
            entry = self._sessions.get(sid_hash)
            if not entry:
                return None
            exp = float(entry.get("expires_at", 0))
            if exp < time.time():
                self._sessions.pop(sid_hash, None)
                self._persist_sessions_locked()
                return None
            return str(entry["username"]), exp, str(entry["csrf"])

    def is_request_authorized(self, cookie_header: str, *, require_csrf: bool = False, csrf_header: str = "") -> bool:
        if not self.require_auth:
            return True
        sess = self.get_session_from_cookie(cookie_header)
        if not sess:
            return False
        if require_csrf:
            return hmac.compare_digest((csrf_header or "").strip(), sess[2])
        return True

    def build_set_cookie_header(self, sid: str, *, secure: bool = False, remember_me: bool = False) -> str:
        parts = [
            f"{SESSION_COOKIE_NAME}={sid}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
        ]
        if remember_me:
            parts.append(f"Max-Age={SESSION_TTL_REMEMBER_SECONDS}")
        if secure:
            parts.append("Secure")
        return "; ".join(parts)

    def build_clear_cookie_header(self) -> str:
        return f"{SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
