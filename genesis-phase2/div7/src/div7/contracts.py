"""Division VII shared contracts. Genesis 2027.

Pure standard library validators for hardware, workload, benchmark,
candidate, job, artifact and error records, plus the portfolio records in
portfolio.py. No network, no file system, no third party dependency.

Every validator returns a list of error dicts shaped like the error
contract. An empty list means valid. Validators never mutate input and
never trust a self asserted classification, that is derived in
portfolio.py.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = "1.0.0"

_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{1,127}$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CODE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")

# Keys that must never appear in a shared or publishable record. This is a
# hard privacy gate, not a style rule. Serials, addresses and credentials
# stay local and out of every contract in this package.
FORBIDDEN_KEYS = frozenset({
    "serial", "serial_number", "mac", "mac_address", "ip", "ip_address",
    "hostname", "host_name", "email", "phone", "address", "home_address",
    "password", "token", "secret", "api_key", "credential", "credentials",
    "private_key", "sin", "ssn", "date_of_birth", "dob",
})

CLASSIFICATIONS = (
    "unverified", "claimed", "synthetic",
    "reproduced-local", "physical-validated", "independently-reproduced",
)
CLASS_RANK = {name: i for i, name in enumerate(CLASSIFICATIONS)}


class ContractError(ValueError):
    """Raised by assert_valid. Carries the structured error list."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__("; ".join(
            f"{e['path']}: {e['message']}" for e in errors))


def _err(errors, path, message, code="VALIDATION_FAILED"):
    errors.append({
        "code": code, "category": "validation", "message": message,
        "path": path, "retryable": False,
    })


def _scan_forbidden(obj: Any, path: str, errors: list) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                _err(errors, f"{path}.{key}",
                     "forbidden private field in shared contract",
                     "PRIVATE_FIELD_FORBIDDEN")
            _scan_forbidden(value, f"{path}.{key}", errors)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            _scan_forbidden(value, f"{path}[{i}]", errors)


def _base(rec: Any, allowed: set, required: set, errors: list) -> bool:
    if not isinstance(rec, dict):
        _err(errors, "$", "record must be an object")
        return False
    _scan_forbidden(rec, "$", errors)
    for key in sorted(set(rec) - allowed):
        _err(errors, f"$.{key}", "unknown field", "UNKNOWN_FIELD")
    for key in sorted(required - set(rec)):
        _err(errors, f"$.{key}", "missing required field", "MISSING_FIELD")
    version = rec.get("schema_version")
    if version is not None and version != SCHEMA_VERSION:
        _err(errors, "$.schema_version",
             f"unsupported schema_version, expected {SCHEMA_VERSION}",
             "UNSUPPORTED_VERSION")
    return True


def _str(rec, key, errors, *, pattern=None, min_len=1, max_len=512):
    value = rec.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not (min_len <= len(value) <= max_len):
        _err(errors, f"$.{key}", f"must be a string of {min_len} to {max_len} chars")
        return None
    if pattern is not None and not pattern.match(value):
        _err(errors, f"$.{key}", "does not match required pattern")
    return value


def _id(rec, key, errors):
    return _str(rec, key, errors, pattern=_ID, min_len=2, max_len=128)


def _enum(rec, key, values, errors):
    value = rec.get(key)
    if value is not None and value not in values:
        _err(errors, f"$.{key}", f"must be one of {sorted(values)}")
    return value


def _num(rec, key, errors, *, lo=None, hi=None, integer=False):
    value = rec.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _err(errors, f"$.{key}", "must be a number")
        return None
    if integer and not isinstance(value, int):
        _err(errors, f"$.{key}", "must be an integer")
    if not math.isfinite(value):
        _err(errors, f"$.{key}", "must be finite")
    if lo is not None and value < lo:
        _err(errors, f"$.{key}", f"must be at least {lo}")
    if hi is not None and value > hi:
        _err(errors, f"$.{key}", f"must be at most {hi}")
    return value


def _bool(rec, key, errors):
    value = rec.get(key)
    if value is not None and not isinstance(value, bool):
        _err(errors, f"$.{key}", "must be a boolean")
    return value


def parse_time(value: Any):
    """Parse an ISO 8601 timestamp with timezone. Returns None if invalid."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _time(rec, key, errors):
    value = rec.get(key)
    if value is None:
        return None
    parsed = parse_time(value)
    if parsed is None:
        _err(errors, f"$.{key}", "must be ISO 8601 with timezone")
    return parsed


def _str_list(rec, key, errors, *, ids=False, max_items=256):
    value = rec.get(key)
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > max_items:
        _err(errors, f"$.{key}", "must be a list")
        return None
    seen = set()
    for i, item in enumerate(value):
        if not isinstance(item, str) or not item:
            _err(errors, f"$.{key}[{i}]", "must be a non empty string")
        elif ids and not _ID.match(item):
            _err(errors, f"$.{key}[{i}]", "must be a valid id")
        elif item in seen:
            _err(errors, f"$.{key}[{i}]", "duplicate entry", "DUPLICATE_ENTRY")
        seen.add(item)
    return value


def _scalar_map(rec, key, errors):
    value = rec.get(key)
    if value is None:
        return None
    if not isinstance(value, dict) or len(value) > 128:
        _err(errors, f"$.{key}", "must be an object of scalar values")
        return None
    for k, v in value.items():
        if not isinstance(v, (str, int, float, bool)) or (
                isinstance(v, float) and not math.isfinite(v)):
            _err(errors, f"$.{key}.{k}", "value must be a finite scalar")
    return value


COMMON = {"schema_version", "id", "created_at"}
COMMON_REQUIRED = {"schema_version", "id", "created_at"}


def _common(rec, errors):
    _id(rec, "id", errors)
    _time(rec, "created_at", errors)


# ---------------------------------------------------------------- hardware
def validate_hardware(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "kind", "vendor", "model", "architecture", "memory_bytes",
        "compute_units", "driver_version", "firmware_version",
        "power_limit_w", "physical", "notes",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "kind", "vendor", "model", "physical"}, errors):
        return errors
    _common(rec, errors)
    _enum(rec, "kind", {"cpu", "gpu", "npu", "memory", "storage",
                        "network", "system", "simulated"}, errors)
    _str(rec, "vendor", errors, max_len=128)
    _str(rec, "model", errors, max_len=256)
    _str(rec, "architecture", errors, max_len=128)
    _num(rec, "memory_bytes", errors, lo=0, integer=True)
    _num(rec, "compute_units", errors, lo=0, integer=True)
    _str(rec, "driver_version", errors, max_len=128)
    _str(rec, "firmware_version", errors, max_len=128)
    _num(rec, "power_limit_w", errors, lo=0, hi=100000)
    _bool(rec, "physical", errors)
    _str(rec, "notes", errors, max_len=2000)
    if rec.get("kind") == "simulated" and rec.get("physical") is True:
        _err(errors, "$.physical", "simulated hardware cannot be physical",
             "INCONSISTENT_RECORD")
    return errors


# ---------------------------------------------------------------- workload
def validate_workload(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "name", "kind", "version", "entrypoint", "parameters",
        "dataset_ref", "deterministic", "timeout_s",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "name", "kind", "version", "deterministic"}, errors):
        return errors
    _common(rec, errors)
    _str(rec, "name", errors, max_len=256)
    _enum(rec, "kind", {"training", "inference", "render", "compute",
                        "io", "gameplay", "synthetic", "other"}, errors)
    _str(rec, "version", errors, pattern=_VERSION, max_len=32)
    entry = _str(rec, "entrypoint", errors, max_len=512)
    if entry and (entry.startswith(("/", "~")) or ".." in entry.split("/")
                  or "\\" in entry or re.match(r"^[A-Za-z]:", entry)):
        _err(errors, "$.entrypoint",
             "entrypoint must be a relative path without parent traversal",
             "UNSAFE_PATH")
    _scalar_map(rec, "parameters", errors)
    _str(rec, "dataset_ref", errors, max_len=512)
    _bool(rec, "deterministic", errors)
    _num(rec, "timeout_s", errors, lo=1, hi=86400 * 7)
    return errors


# ---------------------------------------------------------------- benchmark
def validate_benchmark(rec: Any) -> list[dict]:
    """A benchmark definition, not a result. Results are benchmark records."""
    errors: list[dict] = []
    allowed = COMMON | {
        "name", "workload_id", "hardware_ids", "metrics",
        "repetitions", "warmup_repetitions", "methodology",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "name", "workload_id", "hardware_ids", "metrics",
            "repetitions", "methodology"}, errors):
        return errors
    _common(rec, errors)
    _str(rec, "name", errors, max_len=256)
    _id(rec, "workload_id", errors)
    hardware = _str_list(rec, "hardware_ids", errors, ids=True)
    if hardware is not None and not hardware:
        _err(errors, "$.hardware_ids", "at least one hardware id required")
    _num(rec, "repetitions", errors, lo=1, hi=10000, integer=True)
    _num(rec, "warmup_repetitions", errors, lo=0, hi=10000, integer=True)
    _str(rec, "methodology", errors, max_len=4000)
    metrics = rec.get("metrics")
    if metrics is not None:
        if not isinstance(metrics, list) or not metrics:
            _err(errors, "$.metrics", "at least one metric required")
        else:
            names = set()
            for i, metric in enumerate(metrics):
                if not isinstance(metric, dict) or set(metric) - {
                        "name", "unit", "direction"}:
                    _err(errors, f"$.metrics[{i}]", "invalid metric object")
                    continue
                for field in ("name", "unit", "direction"):
                    if field not in metric:
                        _err(errors, f"$.metrics[{i}].{field}",
                             "missing required field", "MISSING_FIELD")
                if metric.get("direction") not in ("higher-better", "lower-better"):
                    _err(errors, f"$.metrics[{i}].direction",
                         "must be higher-better or lower-better")
                if metric.get("name") in names:
                    _err(errors, f"$.metrics[{i}].name", "duplicate metric",
                         "DUPLICATE_ENTRY")
                names.add(metric.get("name"))
    return errors


# ---------------------------------------------------------------- candidate
def validate_candidate(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "project_id", "parent_id", "summary", "status", "parameters",
        "patch_artifact_id", "benchmark_record_id",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "project_id", "summary", "status"}, errors):
        return errors
    _common(rec, errors)
    _id(rec, "project_id", errors)
    if rec.get("parent_id") is not None:
        _id(rec, "parent_id", errors)
        if rec.get("parent_id") == rec.get("id"):
            _err(errors, "$.parent_id", "candidate cannot be its own parent",
                 "INCONSISTENT_RECORD")
    _str(rec, "summary", errors, max_len=2000)
    _enum(rec, "status", {"proposed", "screened", "validated",
                          "rejected", "champion"}, errors)
    _scalar_map(rec, "parameters", errors)
    if rec.get("patch_artifact_id") is not None:
        _id(rec, "patch_artifact_id", errors)
    if rec.get("benchmark_record_id") is not None:
        _id(rec, "benchmark_record_id", errors)
    if rec.get("status") in ("validated", "champion") and not rec.get(
            "benchmark_record_id"):
        _err(errors, "$.benchmark_record_id",
             "validated or champion candidate requires a benchmark record",
             "MISSING_EVIDENCE")
    return errors


# ---------------------------------------------------------------- job
def validate_job(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "kind", "status", "hardware_id", "candidate_id", "benchmark_id",
        "attempt", "started_at", "finished_at", "error_id", "artifact_ids",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "kind", "status", "hardware_id", "attempt"}, errors):
        return errors
    _common(rec, errors)
    _enum(rec, "kind", {"benchmark", "training", "build", "test",
                        "capture", "other"}, errors)
    _enum(rec, "status", {"queued", "running", "succeeded", "failed",
                          "cancelled"}, errors)
    _id(rec, "hardware_id", errors)
    for key in ("candidate_id", "benchmark_id", "error_id"):
        if rec.get(key) is not None:
            _id(rec, key, errors)
    _num(rec, "attempt", errors, lo=1, hi=1000, integer=True)
    started = _time(rec, "started_at", errors)
    finished = _time(rec, "finished_at", errors)
    created = parse_time(rec.get("created_at"))
    if started and created and started < created:
        _err(errors, "$.started_at", "started before created",
             "INCONSISTENT_RECORD")
    if finished and started and finished < started:
        _err(errors, "$.finished_at", "finished before started",
             "INCONSISTENT_RECORD")
    status = rec.get("status")
    if status in ("succeeded", "failed", "cancelled") and not rec.get("finished_at"):
        _err(errors, "$.finished_at", "terminal job requires finished_at",
             "MISSING_FIELD")
    if status == "failed" and not rec.get("error_id"):
        _err(errors, "$.error_id", "failed job requires error_id",
             "MISSING_FIELD")
    if status == "succeeded" and rec.get("error_id"):
        _err(errors, "$.error_id", "succeeded job cannot carry an error",
             "INCONSISTENT_RECORD")
    _str_list(rec, "artifact_ids", errors, ids=True)
    return errors


# ---------------------------------------------------------------- artifact
def validate_artifact(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "kind", "locator", "sha256", "size_bytes", "media_type",
        "classification", "provenance",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "kind", "locator", "sha256", "size_bytes", "classification"},
            errors):
        return errors
    _common(rec, errors)
    _enum(rec, "kind", {"log", "screenshot", "video", "report", "patch",
                        "binary", "dataset", "checkpoint", "other"}, errors)
    locator = _str(rec, "locator", errors, max_len=1024)
    _str(rec, "sha256", errors, pattern=_SHA256, min_len=64, max_len=64)
    _num(rec, "size_bytes", errors, lo=0, integer=True)
    _str(rec, "media_type", errors, max_len=128)
    _enum(rec, "classification",
          {"public", "internal", "private-local"}, errors)
    _str(rec, "provenance", errors, max_len=2000)
    if locator:
        # Phase II, Phase I accepted a Windows drive path and a URL
        # carrying a credential query parameter as a locator.
        if re.search(r"[?&](?:token|api[_-]?key|access[_-]?token|"
                     r"password|secret|auth|credential|signature|sig)=",
                     locator, re.IGNORECASE):
            _err(errors, "$.locator",
                 "locator URL must not carry a credential parameter",
                 "PRIVATE_FIELD_FORBIDDEN")
        if locator.startswith(("/", "~")) or ".." in locator.split("/") \
                or "\\" in locator or re.match(r"^[A-Za-z]:", locator):
            _err(errors, "$.locator",
                 "locator must be relative or an https URL, no local paths",
                 "UNSAFE_PATH")
        if rec.get("classification") == "private-local" and locator.startswith(
                ("http://", "https://")):
            _err(errors, "$.locator",
                 "private-local artifact cannot have a public URL",
                 "PRIVATE_FIELD_FORBIDDEN")
        if locator.startswith("http://"):
            _err(errors, "$.locator", "plain http locator is not allowed",
                 "UNSAFE_PATH")
    return errors


# ---------------------------------------------------------------- error
def validate_error(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = {
        "schema_version", "id", "code", "category", "message", "path",
        "retryable", "occurred_at", "job_id", "context",
    }
    if not _base(rec, allowed, {
            "schema_version", "code", "category", "message", "retryable"},
            errors):
        return errors
    if rec.get("id") is not None:
        _id(rec, "id", errors)
    _str(rec, "code", errors, pattern=_CODE, min_len=3, max_len=64)
    _enum(rec, "category", {"validation", "hardware", "workload",
                            "benchmark", "job", "artifact", "internal"},
          errors)
    _str(rec, "message", errors, max_len=2000)
    _str(rec, "path", errors, max_len=512)
    _bool(rec, "retryable", errors)
    _time(rec, "occurred_at", errors)
    if rec.get("job_id") is not None:
        _id(rec, "job_id", errors)
    _scalar_map(rec, "context", errors)
    return errors


VALIDATORS = {
    "hardware": validate_hardware,
    "workload": validate_workload,
    "benchmark": validate_benchmark,
    "candidate": validate_candidate,
    "job": validate_job,
    "artifact": validate_artifact,
    "error": validate_error,
}


def validate(kind: str, rec: Any) -> list[dict]:
    if kind not in VALIDATORS:
        return [{"code": "UNKNOWN_CONTRACT", "category": "validation",
                 "message": f"unknown contract kind {kind!r}",
                 "path": "$", "retryable": False}]
    return VALIDATORS[kind](rec)


def assert_valid(kind: str, rec: Any) -> Any:
    errors = validate(kind, rec)
    if errors:
        raise ContractError(errors)
    return rec
