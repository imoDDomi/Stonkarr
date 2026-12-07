"""Schlanke lokale Admin-Authentifizierung (PBKDF2-HMAC-SHA256, persistente Remember-Me-Sessions, CSRF, Brute-Force-Schutz, SETUP_SECRET / Setup-Key)."""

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
from typing import Any, Dict, List, Optional, Tuple

from .config import AUTH_PATH, SETUP_KEY_PATH

SESSION_COOKIE_NAME = "stonkarr_session"
SESSION_TTL_REMEMBER_SECONDS = 90 * 24 * 3600  # 90 Tage bei "Angemeldet bleiben"
SESSION_TTL_SHORT_SECONDS = 24 * 3600  # 24 Stunden fuer normale Browser-Session

AUTH_RATE_LIMIT_MAX_ATTEMPTS = 5
AUTH_RATE_LIMIT_WINDOW_SECONDS = 300  # 5 Minuten Sperrfenster pro Client-IP
MAX_TRACKED_RATE_LIMIT_CLIENTS = 1024
MAX_USERNAME_LENGTH = 64
MAX_PASSWORD_LENGTH = 256
MIN_SETUP_SECRET_LENGTH = 16
MAX_SETUP_SECRET_LENGTH = 256

_PLACEHOLDER_SECRET_PREFIXES = (
    "replace",
    "change-me",
    "changeme",
    "your-secret",
    "your_secret",
    "example",
    "placeholder",
    "dein-secret",
    "dein_secret",
)


class RateLimitError(Exception):
    """Wird ausgeloest, wenn zu viele fehlgeschlagene Anmelde- oder Setup-Versuche erfolgt sind."""

    def __init__(self, message: str, *, retry_after: int = AUTH_RATE_LIMIT_WINDOW_SECONDS) -> None:
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))


def validate_setup_secret_value(value: str) -> Optional[str]:
    """Prueft ein per Umgebungsvariable uebergebenes SETUP_SECRET auf Mindestlaenge und Entropie."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if any(ch.isspace() for ch in cleaned):
        return "SETUP_SECRET must not contain whitespace characters."
    if len(cleaned) < MIN_SETUP_SECRET_LENGTH or len(cleaned) > MAX_SETUP_SECRET_LENGTH:
        return (
            f"SETUP_SECRET must be between {MIN_SETUP_SECRET_LENGTH} and {MAX_SETUP_SECRET_LENGTH} characters "
            "(generate a random secret, e.g. 32+ chars)."
        )
    low = cleaned.lower()
    if any(low.startswith(prefix) for prefix in _PLACEHOLDER_SECRET_PREFIXES):
        return "SETUP_SECRET looks like a placeholder value. Please generate a real random secret."
    if len(set(cleaned)) < 4:
        return "SETUP_SECRET is too weak (too few distinct characters). Please generate a random secret."
    return None


def _hash_password(password: str, salt: bytes) -> str:
    # PBKDF2-HMAC-SHA256 (310.000 Iterationen, OWASP-konform & portabel zwischen macOS LibreSSL und Linux OpenSSL)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000, dklen=32)
    return base64.b64encode(dk).decode("ascii")


def _hash_sid(sid: str) -> str:
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def _atomic_write_secret_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    tmp_path.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class AuthManager:
    """Verwaltet verpflichtendes Admin-Login, persistente Sessions (Neustart-fest), Brute-Force-Schutz und CSRF (reine Stdlib)."""

    def __init__(
        self,
        auth_path: Path = AUTH_PATH,
        setup_key_path: Path = SETUP_KEY_PATH,
        require_auth: bool = True,
        sessions_path: Optional[Path] = None,
        setup_secret: Optional[str] = None,
        rate_limit_max_attempts: int = AUTH_RATE_LIMIT_MAX_ATTEMPTS,
        rate_limit_window_seconds: int = AUTH_RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self.auth_path = auth_path
        self.setup_key_path = setup_key_path
        self.sessions_path = sessions_path or (auth_path.parent / "sessions.json")
        self.require_auth = bool(require_auth)
        raw_secret = os.environ.get("SETUP_SECRET", "") if setup_secret is None else setup_secret
        self.setup_secret = (raw_secret or "").strip()
        self.setup_secret_error = validate_setup_secret_value(self.setup_secret) if self.setup_secret else None
        self.rate_limit_max_attempts = max(1, int(rate_limit_max_attempts))
        self.rate_limit_window_seconds = max(1, int(rate_limit_window_seconds))
        self._lock = threading.Lock()
        # sid_hash -> {"username": str, "expires_at": float, "csrf": str, "remember_me": bool}
        self._sessions: Dict[str, Dict[str, Any]] = {}
        # client_id -> list[monotonic_timestamp]
        self._failed_attempts: Dict[str, List[float]] = {}
        self._load_persisted_sessions()
        if self.require_auth and not self.is_initialized() and not self.setup_secret:
            self._ensure_setup_key()

    def _check_rate_limit_locked(self, client_id: str) -> None:
        key = (client_id or "unknown").strip() or "unknown"
        now = time.monotonic()
        cutoff = now - self.rate_limit_window_seconds
        recent = [ts for ts in self._failed_attempts.get(key, []) if ts > cutoff]
        if recent:
            self._failed_attempts[key] = recent
        else:
            self._failed_attempts.pop(key, None)
        if len(recent) >= self.rate_limit_max_attempts:
            retry_after = max(1, int((recent[0] + self.rate_limit_window_seconds) - now) + 1)
            raise RateLimitError(
                f"Too many failed authentication attempts. Please try again in {retry_after}s.",
                retry_after=retry_after,
            )

    def _record_failure_locked(self, client_id: str) -> None:
        key = (client_id or "unknown").strip() or "unknown"
        now = time.monotonic()
        cutoff = now - self.rate_limit_window_seconds
        if len(self._failed_attempts) >= MAX_TRACKED_RATE_LIMIT_CLIENTS and key not in self._failed_attempts:
            stale = [k for k, vals in self._failed_attempts.items() if not any(ts > cutoff for ts in vals)]
            for k in stale:
                self._failed_attempts.pop(k, None)
            if len(self._failed_attempts) >= MAX_TRACKED_RATE_LIMIT_CLIENTS:
                oldest_key = min(self._failed_attempts, key=lambda k: self._failed_attempts[k][-1])
                self._failed_attempts.pop(oldest_key, None)
        recent = [ts for ts in self._failed_attempts.get(key, []) if ts > cutoff]
        recent.append(now)
        self._failed_attempts[key] = recent

    def _clear_failures_locked(self, client_id: str) -> None:
        key = (client_id or "unknown").strip() or "unknown"
        self._failed_attempts.pop(key, None)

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
            _atomic_write_secret_file(self.sessions_path, json.dumps(to_save, indent=2))
        except OSError:
            pass

    def _ensure_setup_key(self) -> str:
        if self.setup_key_path.exists():
            val = self.setup_key_path.read_text(encoding="utf-8").strip()
            if val:
                return val
        key = secrets.token_urlsafe(18)
        _atomic_write_secret_file(self.setup_key_path, key + "\n")
        return key

    def is_initialized(self) -> bool:
        return self.auth_path.exists()

    def status(self, cookie_header: str = "") -> Dict[str, object]:
        if not self.require_auth:
            return {
                "require_auth": False,
                "initialized": True,
                "authenticated": True,
                "username": "demo",
                "csrf_token": "demo-mode",
                "setup_key_source": "",
                "setup_key_file": "",
                "setup_secret_error": "",
            }
        initialized = self.is_initialized()
        sess = self.get_session_from_cookie(cookie_header)
        setup_source = ""
        setup_file = ""
        setup_err = ""
        if not initialized:
            if self.setup_secret:
                setup_source = "env_invalid" if self.setup_secret_error else "env"
                setup_err = self.setup_secret_error or ""
            else:
                setup_source = "file"
                setup_file = str(self.setup_key_path)
        return {
            "require_auth": True,
            "initialized": initialized,
            "authenticated": sess is not None,
            "username": sess[0] if sess else "",
            "csrf_token": sess[2] if sess else "",
            "setup_key_source": setup_source,
            "setup_key_file": setup_file,
            "setup_secret_error": setup_err,
        }

    def setup_admin(
        self,
        username: str,
        password: str,
        setup_key: str,
        *,
        remember_me: bool = True,
        client_id: str = "local",
    ) -> Tuple[str, str]:
        """Einmalige Einrichtung des Admin-Kontos mit SETUP_SECRET (Env) oder lokalem Setup-Schluessel."""
        with self._lock:
            self._check_rate_limit_locked(client_id)
            if self.is_initialized():
                raise ValueError("Administrator account is already configured.")
            uname = (username or "admin").strip()
            pwd = password or ""
            if len(uname) < 2 or len(uname) > MAX_USERNAME_LENGTH:
                raise ValueError(f"Username must be between 2 and {MAX_USERNAME_LENGTH} characters.")
            if len(pwd) < 8 or len(pwd) > MAX_PASSWORD_LENGTH:
                raise ValueError(f"Password must be between 8 and {MAX_PASSWORD_LENGTH} characters.")

            provided_key = (setup_key or "").strip()
            if self.setup_secret:
                if self.setup_secret_error:
                    raise ValueError(self.setup_secret_error)
                if not hmac.compare_digest(provided_key, self.setup_secret):
                    self._record_failure_locked(client_id)
                    raise ValueError("Invalid setup secret (must match the container SETUP_SECRET environment variable).")
            else:
                expected_key = self._ensure_setup_key()
                if not hmac.compare_digest(provided_key, expected_key):
                    self._record_failure_locked(client_id)
                    raise ValueError("Invalid setup key (see local /secrets/setup_key.txt).")

            salt = secrets.token_bytes(16)
            record = {
                "username": uname,
                "salt_b64": base64.b64encode(salt).decode("ascii"),
                "password_hash": _hash_password(pwd, salt),
                "created_at": int(time.time()),
            }
            _atomic_write_secret_file(self.auth_path, json.dumps(record, indent=2))
            try:
                self.setup_key_path.unlink()
            except OSError:
                pass
            self._clear_failures_locked(client_id)
            return self._create_session_locked(uname, remember_me=remember_me)

    def login(
        self,
        username: str,
        password: str,
        *,
        remember_me: bool = False,
        client_id: str = "local",
    ) -> Tuple[str, str]:
        with self._lock:
            self._check_rate_limit_locked(client_id)
            if not self.is_initialized():
                raise ValueError("Please complete first-run admin setup first.")
            rec = json.loads(self.auth_path.read_text(encoding="utf-8"))

        uname = (username or "").strip()
        pwd = password or ""
        if len(uname) > MAX_USERNAME_LENGTH or len(pwd) > MAX_PASSWORD_LENGTH:
            with self._lock:
                self._record_failure_locked(client_id)
            raise ValueError("Invalid username or password.")

        salt = base64.b64decode(rec["salt_b64"])
        candidate = _hash_password(pwd, salt)
        ok = hmac.compare_digest(uname, rec["username"]) and hmac.compare_digest(candidate, rec["password_hash"])
        with self._lock:
            if not ok:
                self._record_failure_locked(client_id)
                raise ValueError("Invalid username or password.")
            self._clear_failures_locked(client_id)
            return self._create_session_locked(uname, remember_me=remember_me)

    def _create_session_locked(self, username: str, *, remember_me: bool = False) -> Tuple[str, str]:
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        ttl = SESSION_TTL_REMEMBER_SECONDS if remember_me else SESSION_TTL_SHORT_SECONDS
        exp = time.time() + ttl
        sid_hash = _hash_sid(sid)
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

    def build_clear_cookie_header(self, *, secure: bool = False) -> str:
        parts = [
            f"{SESSION_COOKIE_NAME}=",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            "Max-Age=0",
        ]
        if secure:
            parts.append("Secure")
        return "; ".join(parts)
