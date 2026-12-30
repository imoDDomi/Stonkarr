"""Sicherer HTTP-Client mit SSL-Auto-Konfiguration, SSRF-Schutz und Groessenlimits."""

from __future__ import annotations

import ipaddress
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import USER_AGENT

MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MiB Schutzgrenze
DEFAULT_TIMEOUT_SECONDS = 12.0


class UnsafeUrlError(ValueError):
    """Wird ausgeloest, wenn eine URL ein privates oder nicht erlaubtes Ziel adressiert."""


@dataclass
class HttpResponse:
    url: str
    status: int
    body: bytes
    content_type: str
    elapsed_ms: int

    def text(self, encoding: str = "utf-8") -> str:
        return self.body.decode(encoding, errors="replace")

    def json(self) -> Any:
        return json.loads(self.text())


@dataclass
class SseResponse:
    url: str
    status: int
    content_type: str
    elapsed_ms: int
    events: List[str]
    raw_body: bytes

    def text(self, encoding: str = "utf-8") -> str:
        return self.raw_body.decode(encoding, errors="replace")


def build_ssl_context() -> ssl.SSLContext:
    """Erstellt einen SSL-Kontext fuer Linux-Container und macOS."""
    paths = ssl.get_default_verify_paths()
    if paths.cafile and Path(paths.cafile).exists():
        return ssl.create_default_context()

    for candidate in (
        os.environ.get("SSL_CERT_FILE"),
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/etc/ssl/cert.pem",
        "/private/etc/ssl/cert.pem",
    ):
        if candidate and Path(candidate).exists():
            return ssl.create_default_context(cafile=candidate)

    return ssl.create_default_context()


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return bool(
        not ip_obj.is_global
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_url(url: str, *, allow_private: bool = False) -> urllib.parse.ParseResult:
    """Prueft Schema (nur http/https) und blockiert private, Loopback- und Link-Local-Ziele (T24)."""
    if "\\" in url or any(ord(c) < 33 or ord(c) == 127 for c in url):
        raise UnsafeUrlError("Invalid characters in URL.")
    try:
        parsed = urllib.parse.urlparse(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise UnsafeUrlError("Invalid URL or port.") from exc
    if parsed.scheme not in ("http", "https"):
        raise UnsafeUrlError(f"Nur http/https erlaubt, erhalten: {parsed.scheme!r}")
    if not parsed.hostname:
        raise UnsafeUrlError("Hostname fehlt in URL.")
    if parsed.username is not None or "%" in parsed.hostname:
        raise UnsafeUrlError("URL credentials and scoped hosts are not supported.")

    if allow_private:
        return parsed

    host = parsed.hostname.lower().strip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise UnsafeUrlError(f"Lokaler Hostname blockiert: {host}")

    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _is_disallowed_ip(ip_obj):
            raise UnsafeUrlError(f"Nicht-oeffentliche IP blockiert: {host}")
        return parsed

    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise UnsafeUrlError("Could not verify the public destination.") from exc
    if not infos:
        raise UnsafeUrlError("Could not verify the public destination.")

    for _, _, _, _, sockaddr in infos:
        try:
            ip_obj = ipaddress.ip_address(sockaddr[0])
        except ValueError as exc:
            raise UnsafeUrlError("Invalid destination address.") from exc
        if _is_disallowed_ip(ip_obj):
            raise UnsafeUrlError(f"Domain {host} loest auf interne IP {sockaddr[0]} auf.")

    return parsed


def validate_api_base(url: str) -> None:
    parsed = validate_public_url(url)
    if parsed.scheme != "https" or parsed.query or parsed.fragment or parsed.params:
        raise UnsafeUrlError("Use a public HTTPS API base URL without query parameters or fragments.")


def _authenticated(url: str, headers: Dict[str, str]) -> bool:
    if any(k.lower() in {"authorization", "cookie", "x-goog-api-key", "apca-api-key-id", "apca-api-secret-key"}
           for k in headers):
        return True
    # EODHD expects the credential in the query string instead of a header.
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    return any(k.lower() in {"api_token", "apikey", "api_key", "access_token"} for k in params)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_private: bool = False) -> None:
        super().__init__()
        self.allow_private = allow_private

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        absolute = urllib.parse.urljoin(req.full_url, newurl)
        if req.data is not None or _authenticated(req.full_url, dict(req.header_items())):
            raise UnsafeUrlError("Redirect blocked for authenticated request or request body.")
        if req.type == "https" and urllib.parse.urlparse(absolute).scheme != "https":
            raise UnsafeUrlError("HTTPS downgrade blocked.")
        validate_public_url(absolute, allow_private=self.allow_private)
        return super().redirect_request(req, fp, code, msg, headers, absolute)


def fetch_url(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Any] = None,
    raw_body: Optional[bytes] = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_RESPONSE_BYTES,
    validate_ssrf: bool = True,
    allow_private: bool = False,
) -> HttpResponse:
    """Fuehrt einen begrenzten HTTP(S)-Request aus und liefert Status, Inhalt und Latenz."""
    if validate_ssrf:
        validate_public_url(url, allow_private=allow_private)
    if _authenticated(url, headers or {}) and urllib.parse.urlparse(url).scheme != "https":
        raise UnsafeUrlError("API keys require HTTPS.")

    req_headers: Dict[str, str] = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/xml, application/rss+xml, text/xml, text/html;q=0.8, */*;q=0.5",
    }
    if headers:
        req_headers.update(headers)

    data: Optional[bytes] = raw_body
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    ssl_ctx = build_ssl_context()
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_ctx),
        _SafeRedirectHandler(allow_private=allow_private),
    )

    started = time.monotonic()
    try:
        with opener.open(request, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raw = raw[:max_bytes]
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return HttpResponse(
                url=resp.geturl(),
                status=int(getattr(resp, "status", 200)),
                body=raw,
                content_type=resp.headers.get("Content-Type", ""),
                elapsed_ms=elapsed_ms,
            )
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        body = b""
        try:
            body = exc.read(min(max_bytes, 64 * 1024))
        except Exception:
            pass
        return HttpResponse(
            url=url,
            status=int(exc.code),
            body=body,
            content_type=exc.headers.get("Content-Type", "") if exc.headers else "",
            elapsed_ms=elapsed_ms,
        )


def fetch_sse_stream(
    url: str,
    *,
    method: str = "POST",
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Any] = None,
    timeout: float = 75.0,
    total_timeout: float = 360.0,
    max_bytes: int = 8 * 1024 * 1024,
    validate_ssrf: bool = True,
    allow_private: bool = False,
    progress_label: str = "",
) -> SseResponse:
    """Liest eine SSRF-/TLS-gepruefte Server-Sent-Events-Antwort (oder JSON-Fallback) zeilenweise."""
    if validate_ssrf:
        validate_public_url(url, allow_private=allow_private)
    if _authenticated(url, headers or {}) and urllib.parse.urlparse(url).scheme != "https":
        raise UnsafeUrlError("API keys require HTTPS.")

    req_headers: Dict[str, str] = {
        "User-Agent": USER_AGENT,
        "Accept": "text/event-stream, application/json",
    }
    if headers:
        req_headers.update(headers)

    data: Optional[bytes] = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    ssl_ctx = build_ssl_context()
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_ctx),
        _SafeRedirectHandler(allow_private=allow_private),
    )

    started = time.monotonic()
    deadline = started + max(float(total_timeout), float(timeout))
    try:
        with opener.open(request, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            ctype = resp.headers.get("Content-Type", "") or ""
            final_url = resp.geturl()
            if "text/event-stream" in ctype.lower():
                events: List[str] = []
                total_read = 0
                last_log = started
                while True:
                    now_m = time.monotonic()
                    if now_m > deadline:
                        raise TimeoutError(
                            f"SSE stream exceeded total timeout of {int(total_timeout)}s ({len(events)} chunks received)"
                        )
                    if progress_label and (now_m - last_log) >= 30.0:
                        elapsed_s = max(1.0, now_m - started)
                        rate = len(events) / elapsed_s
                        print(
                            f"[llm] {progress_label} streaming... {int(elapsed_s)}s elapsed ({len(events)} chunks, ~{rate:.1f}/s)",
                            flush=True,
                        )
                        last_log = now_m
                    raw_line = resp.readline(256 * 1024)
                    if not raw_line:
                        break
                    total_read += len(raw_line)
                    if total_read > max_bytes:
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        if payload:
                            events.append(payload)
                elapsed_ms = int((time.monotonic() - started) * 1000)
                return SseResponse(
                    url=final_url,
                    status=status,
                    content_type=ctype,
                    elapsed_ms=elapsed_ms,
                    events=events,
                    raw_body=b"",
                )
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raw = raw[:max_bytes]
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return SseResponse(
                url=final_url,
                status=status,
                content_type=ctype,
                elapsed_ms=elapsed_ms,
                events=[],
                raw_body=raw,
            )
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        body = b""
        try:
            body = exc.read(min(max_bytes, 64 * 1024))
        except Exception:
            pass
        return SseResponse(
            url=url,
            status=int(exc.code),
            content_type=exc.headers.get("Content-Type", "") if exc.headers else "",
            elapsed_ms=elapsed_ms,
            events=[],
            raw_body=body,
        )
