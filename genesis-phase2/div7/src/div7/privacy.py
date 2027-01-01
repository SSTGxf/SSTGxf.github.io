"""Value level privacy scan for Division VII portfolio data. Phase II.

Phase I rejected forbidden key names. That does not stop a private value
sitting inside a free text field, a Windows path in a locator, or a
credential in a URL query string, all of which validated clean in Phase I.
This module scans string values. Findings name the path and the kind of
match only, the matched value is never echoed back, so a report about a
leak does not become a second copy of the leak.

Pure standard library, no network, no file system.
"""
from __future__ import annotations

import re
from typing import Any

_PATTERNS = (
    ("email-address", re.compile(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("ipv4-address", re.compile(
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("mac-address", re.compile(
        r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")),
    ("windows-absolute-path", re.compile(
        r"(?<![A-Za-z])[A-Za-z]:[\\/]")),
    ("unc-path", re.compile(r"\\\\[^\s\\]+\\")),
    ("home-path", re.compile(r"(?:^|[\s\"'(])~[/\\]")),
    ("unix-home-path", re.compile(r"/(?:home|Users)/[^/\s]+/")),
    ("url-credential", re.compile(
        r"[?&](?:token|api[_-]?key|access[_-]?token|password|secret|"
        r"auth|credential|signature|sig)=",
        re.IGNORECASE)),
    ("bearer-token", re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

# Strings that look like an IPv4 address but are version numbers in the
# contracts, for example a driver version, are the caller's problem to
# allowlist by path. The scan stays strict by default, a false positive
# blocks a public export, it never leaks one.


def scan_privacy(obj: Any, path: str = "$") -> list[dict]:
    """Return findings shaped {path, kind}. Values are never included."""
    findings: list[dict] = []
    if isinstance(obj, dict):
        for key in sorted(obj, key=str):
            findings.extend(scan_privacy(obj[key], f"{path}.{key}"))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            findings.extend(scan_privacy(value, f"{path}[{i}]"))
    elif isinstance(obj, str):
        for kind, pattern in _PATTERNS:
            if pattern.search(obj):
                findings.append({"path": path, "kind": kind})
    return findings


def is_windows_or_unc_path(value: str) -> bool:
    """True for drive letter, UNC, or backslash separated local paths."""
    if not isinstance(value, str):
        return False
    if re.match(r"^[A-Za-z]:", value):
        return True
    if value.startswith("\\\\"):
        return True
    return "\\" in value
