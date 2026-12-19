"""Network destination checks for user-supplied URLs (basic SSRF protection)."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


def validate_public_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Only public http:// and https:// URLs without embedded credentials are allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and internal network destinations are blocked")
    try:
        addresses = [ipaddress.ip_address(host)] if _is_ip(host) else [
            ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        ]
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not verify destination host: {host}") from exc
    if not addresses or any(not addr.is_global for addr in addresses):
        raise ValueError("Local, private, and reserved IP destinations are blocked")
    return url


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False
