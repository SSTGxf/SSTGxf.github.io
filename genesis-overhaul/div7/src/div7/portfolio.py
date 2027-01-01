"""Division VII portfolio records and validation classification.

Classification is derived from provenance, never accepted as asserted.
A record may carry asserted_classification for audit, the derived value
is the only one presentation code may display, and a mismatch is
reported as a downgrade with reasons.
"""
from __future__ import annotations

import statistics
from typing import Any

from .contracts import (
    CLASS_RANK, CLASSIFICATIONS, COMMON, COMMON_REQUIRED, _base, _bool,
    _common, _enum, _err, _id, _num, _scalar_map, _str, _str_list, _time,
    parse_time, validate as validate_contract,
)

VISIBILITY = {"public-draft", "internal", "private-local"}


def _asserted(rec, errors):
    if rec.get("asserted_classification") is not None:
        _enum(rec, "asserted_classification", set(CLASSIFICATIONS), errors)


# ---------------------------------------------------------- evidence record
def validate_evidence(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "project_id", "kind", "source", "captured_at", "artifact_id",
        "hardware_id", "description", "author", "verifier",
        "asserted_classification",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "project_id", "kind", "source", "captured_at", "description"},
            errors):
        return errors
    _common(rec, errors)
    _id(rec, "project_id", errors)
    _enum(rec, "kind", {"log", "screenshot", "video", "test-report",
                        "benchmark", "manual-note"}, errors)
    _enum(rec, "source", {"physical", "synthetic", "manual"}, errors)
    _time(rec, "captured_at", errors)
    for key in ("artifact_id", "hardware_id"):
        if rec.get(key) is not None:
            _id(rec, key, errors)
    _str(rec, "description", errors, max_len=4000)
    _str(rec, "author", errors, max_len=128)
    _str(rec, "verifier", errors, max_len=128)
    _asserted(rec, errors)
    if rec.get("source") == "physical" and rec.get("kind") == "manual-note":
        _err(errors, "$.source",
             "a manual note cannot claim a physical source",
             "INCONSISTENT_RECORD")
    return errors


def classify_evidence(rec: dict, artifact: dict | None = None,
                      hardware: dict | None = None) -> dict:
    """Derive the evidence classification with auditable reasons."""
    reasons: list[str] = []
    errors = validate_evidence(rec)
    if errors:
        return {"classification": "unverified", "publishable": False,
                "reasons": ["record fails validation"]}
    if rec["source"] == "synthetic":
        reasons.append("source is synthetic")
        derived = "synthetic"
    elif rec["kind"] == "manual-note" or rec["source"] == "manual":
        reasons.append("manual evidence only, no captured artifact proof")
        derived = "claimed"
    elif not rec.get("artifact_id") or artifact is None:
        reasons.append("no linked artifact with a hash")
        derived = "claimed"
    elif artifact.get("classification") == "private-local":
        reasons.append("artifact is private-local, evidence stays local")
        derived = "reproduced-local"
    elif rec["source"] == "physical" and hardware is not None and \
            hardware.get("physical") is True:
        derived = "physical-validated"
        reasons.append("physical source, hashed artifact, physical hardware")
        if rec.get("verifier") and rec.get("author") and \
                rec["verifier"] != rec["author"]:
            derived = "independently-reproduced"
            reasons.append("verifier differs from author")
    else:
        derived = "reproduced-local"
        reasons.append("hashed artifact, physical hardware not established")
    asserted = rec.get("asserted_classification")
    if asserted and CLASS_RANK[asserted] > CLASS_RANK[derived]:
        reasons.append(
            f"asserted {asserted} downgraded to derived {derived}")
    return {"classification": derived,
            "publishable": CLASS_RANK[derived] >= CLASS_RANK[
                "reproduced-local"]
            and not (artifact and artifact.get(
                "classification") == "private-local"),
            "reasons": reasons}


# -------------------------------------------------------- benchmark record
def validate_benchmark_record(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "benchmark_id", "candidate_id", "hardware_ids", "source",
        "started_at", "finished_at", "repetitions_completed", "samples",
        "summary", "environment", "artifact_id", "author", "verifier",
        "asserted_classification",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "benchmark_id", "hardware_ids", "source", "started_at",
            "finished_at", "repetitions_completed", "samples", "summary",
            "environment"}, errors):
        return errors
    _common(rec, errors)
    _id(rec, "benchmark_id", errors)
    if rec.get("candidate_id") is not None:
        _id(rec, "candidate_id", errors)
    hardware = _str_list(rec, "hardware_ids", errors, ids=True)
    if hardware is not None and not hardware:
        _err(errors, "$.hardware_ids", "at least one hardware id required")
    _enum(rec, "source", {"physical", "synthetic", "manual"}, errors)
    started, finished = _time(rec, "started_at", errors), _time(
        rec, "finished_at", errors)
    if started and finished and finished <= started:
        _err(errors, "$.finished_at", "finished must be after started",
             "INCONSISTENT_RECORD")
    _num(rec, "repetitions_completed", errors, lo=0, hi=10000, integer=True)
    _scalar_map(rec, "environment", errors)
    if rec.get("artifact_id") is not None:
        _id(rec, "artifact_id", errors)
    _str(rec, "author", errors, max_len=128)
    _str(rec, "verifier", errors, max_len=128)
    _asserted(rec, errors)

    samples = rec.get("samples")
    summary = rec.get("summary")
    if samples is not None:
        if not isinstance(samples, dict) or not samples:
            _err(errors, "$.samples",
                 "samples must map metric name to a list of numbers")
            samples = None
        else:
            for metric, values in samples.items():
                if not isinstance(values, list) or not values or any(
                        isinstance(v, bool) or not isinstance(v, (int, float))
                        for v in values):
                    _err(errors, f"$.samples.{metric}",
                         "must be a non empty list of numbers")
                elif rec.get("repetitions_completed") is not None and \
                        len(values) != rec["repetitions_completed"]:
                    _err(errors, f"$.samples.{metric}",
                         "sample count must equal repetitions_completed",
                         "INCONSISTENT_RECORD")
    if summary is not None:
        if not isinstance(summary, dict) or not summary:
            _err(errors, "$.summary", "summary must map metric to stats")
        elif samples:
            for metric, stats in summary.items():
                values = samples.get(metric)
                if values is None or not isinstance(stats, dict):
                    _err(errors, f"$.summary.{metric}",
                         "summary metric has no matching samples")
                    continue
                expected = {
                    "mean": statistics.fmean(values),
                    "median": statistics.median(values),
                    "min": min(values), "max": max(values),
                }
                for field, want in expected.items():
                    got = stats.get(field)
                    if not isinstance(got, (int, float)) or isinstance(
                            got, bool):
                        _err(errors, f"$.summary.{metric}.{field}",
                             "missing or non numeric stat", "MISSING_FIELD")
                    elif abs(got - want) > max(1e-9, abs(want) * 1e-6):
                        _err(errors, f"$.summary.{metric}.{field}",
                             "stat does not match raw samples",
                             "INCONSISTENT_RECORD")
                extra = set(stats) - set(expected)
                if extra:
                    _err(errors, f"$.summary.{metric}",
                         f"unknown stats {sorted(extra)}", "UNKNOWN_FIELD")
            for metric in samples:
                if metric not in summary:
                    _err(errors, f"$.summary.{metric}",
                         "missing summary for sampled metric",
                         "MISSING_FIELD")
    return errors


def classify_benchmark_record(rec: dict, artifact: dict | None = None,
                              hardware: list[dict] | None = None) -> dict:
    reasons: list[str] = []
    if validate_benchmark_record(rec):
        return {"classification": "unverified", "publishable": False,
                "reasons": ["record fails validation, including any "
                            "summary versus raw sample mismatch"]}
    if rec["source"] == "synthetic":
        derived = "synthetic"
        reasons.append("source is synthetic, ceiling is synthetic")
    elif rec["source"] == "manual":
        derived = "claimed"
        reasons.append("manual source, no captured run")
    elif rec["repetitions_completed"] < 3:
        derived = "claimed"
        reasons.append("fewer than 3 repetitions, variance not established")
    elif not rec.get("artifact_id") or artifact is None:
        derived = "claimed"
        reasons.append("no linked artifact with a hash for the raw run")
    elif not hardware or any(h.get("physical") is not True for h in hardware):
        derived = "reproduced-local"
        reasons.append("hashed run with 3 or more repetitions, physical "
                       "hardware not established for every device")
    elif not rec["environment"].get("os") or not rec["environment"].get(
            "driver_version"):
        derived = "reproduced-local"
        reasons.append("environment lacks os or driver_version")
    else:
        derived = "physical-validated"
        reasons.append("physical hardware, hashed artifact, 3 or more "
                       "repetitions, os and driver recorded")
        if rec.get("verifier") and rec.get("author") and \
                rec["verifier"] != rec["author"]:
            derived = "independently-reproduced"
            reasons.append("verifier differs from author")
    asserted = rec.get("asserted_classification")
    if asserted and CLASS_RANK[asserted] > CLASS_RANK[derived]:
        reasons.append(
            f"asserted {asserted} downgraded to derived {derived}")
    private = bool(artifact and artifact.get(
        "classification") == "private-local")
    if private:
        reasons.append("artifact is private-local, record stays local")
    return {"classification": derived,
            "publishable": CLASS_RANK[derived] >= CLASS_RANK[
                "reproduced-local"] and not private,
            "reasons": reasons}


# ---------------------------------------------------------- portfolio project
def validate_project(rec: Any) -> list[dict]:
    errors: list[dict] = []
    allowed = COMMON | {
        "slug", "title", "summary", "status", "visibility", "tags",
        "repository_url", "evidence_ids", "benchmark_record_ids", "claims",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "slug", "title", "summary", "status", "visibility", "claims"},
            errors):
        return errors
    _common(rec, errors)
    from .contracts import _SLUG
    _str(rec, "slug", errors, pattern=_SLUG, max_len=128)
    _str(rec, "title", errors, max_len=256)
    _str(rec, "summary", errors, max_len=4000)
    _enum(rec, "status", {"concept", "in-progress", "usable",
                          "maintained", "archived"}, errors)
    _enum(rec, "visibility", VISIBILITY, errors)
    _str_list(rec, "tags", errors)
    url = _str(rec, "repository_url", errors, max_len=1024)
    if url and not url.startswith("https://"):
        _err(errors, "$.repository_url", "must be an https URL or omitted",
             "UNSAFE_PATH")
    if rec.get("visibility") == "private-local" and url:
        _err(errors, "$.repository_url",
             "private-local project cannot carry a public repository URL",
             "PRIVATE_FIELD_FORBIDDEN")
    _str_list(rec, "evidence_ids", errors, ids=True)
    _str_list(rec, "benchmark_record_ids", errors, ids=True)
    claims = rec.get("claims")
    if claims is not None:
        if not isinstance(claims, list):
            _err(errors, "$.claims", "claims must be a list")
        else:
            for i, claim in enumerate(claims):
                if not isinstance(claim, dict) or set(claim) - {
                        "text", "evidence_ids", "benchmark_record_ids"}:
                    _err(errors, f"$.claims[{i}]", "invalid claim object")
                    continue
                if not isinstance(claim.get("text"), str) or not claim["text"]:
                    _err(errors, f"$.claims[{i}].text",
                         "claim text required", "MISSING_FIELD")
                for key in ("evidence_ids", "benchmark_record_ids"):
                    value = claim.get(key, [])
                    if not isinstance(value, list) or any(
                            not isinstance(v, str) for v in value):
                        _err(errors, f"$.claims[{i}].{key}",
                             "must be a list of ids")
    return errors


def classify_project(project: dict, evidence_classes: dict[str, str],
                     benchmark_classes: dict[str, str]) -> dict:
    """Per claim class is the weakest linked record. No link, no claim."""
    reasons: list[str] = []
    if validate_project(project):
        return {"classification": "unverified", "publishability": "private-only",
                "claims": [], "reasons": ["project fails validation"]}
    claim_results = []
    for claim in project["claims"]:
        linked = [evidence_classes[i] for i in claim.get("evidence_ids", [])
                  if i in evidence_classes]
        linked += [benchmark_classes[i] for i in claim.get(
            "benchmark_record_ids", []) if i in benchmark_classes]
        missing = [i for i in claim.get("evidence_ids", [])
                   if i not in evidence_classes]
        missing += [i for i in claim.get("benchmark_record_ids", [])
                    if i not in benchmark_classes]
        if missing:
            derived = "unverified"
            reasons.append(f"claim references unknown records {missing}")
        elif not linked:
            derived = "claimed"
            reasons.append("claim has no linked evidence or benchmark record")
        else:
            derived = min(linked, key=lambda c: CLASS_RANK[c])
        claim_results.append({"text": claim["text"],
                              "classification": derived})
    weakest = min((c["classification"] for c in claim_results),
                  key=lambda c: CLASS_RANK[c], default="claimed")
    if project["visibility"] == "private-local":
        publishability = "private-only"
        reasons.append("visibility is private-local")
    elif weakest in ("unverified", "claimed"):
        publishability = "draft-only"
        reasons.append(f"weakest claim is {weakest}")
    elif weakest == "synthetic":
        publishability = "draft-only"
        reasons.append("weakest claim is synthetic, label it synthetic "
                       "and keep it a draft until physical evidence lands")
    else:
        publishability = "publishable"
        reasons.append(f"weakest claim is {weakest}")
    return {"classification": weakest, "publishability": publishability,
            "claims": claim_results, "reasons": reasons}


# ------------------------------------------------------------- profile draft
def validate_profile_draft(rec: Any) -> list[dict]:
    """Local only by construction. There is no publishable profile here."""
    errors: list[dict] = []
    allowed = COMMON | {
        "display_name", "headline", "summary", "project_ids",
        "visibility", "publishable",
    }
    if not _base(rec, allowed, COMMON_REQUIRED | {
            "display_name", "headline", "summary", "project_ids",
            "visibility", "publishable"}, errors):
        return errors
    _common(rec, errors)
    _str(rec, "display_name", errors, max_len=128)
    _str(rec, "headline", errors, max_len=256)
    _str(rec, "summary", errors, max_len=4000)
    _str_list(rec, "project_ids", errors, ids=True)
    if rec.get("visibility") != "private-local":
        _err(errors, "$.visibility",
             "profile draft visibility must be private-local",
             "PRIVATE_FIELD_FORBIDDEN")
    _bool(rec, "publishable", errors)
    if rec.get("publishable") is not False:
        _err(errors, "$.publishable",
             "profile draft publishable must be false",
             "PRIVATE_FIELD_FORBIDDEN")
    return errors


PORTFOLIO_VALIDATORS = {
    "evidence-record": validate_evidence,
    "benchmark-record": validate_benchmark_record,
    "portfolio-project": validate_project,
    "profile-draft": validate_profile_draft,
}


def validate_bundle(bundle: dict) -> dict:
    """Cross record checks over a dict of kind to list of records.

    Kinds use contract names plus evidence-record, benchmark-record,
    portfolio-project and profile-draft. Returns errors, classifications
    and per project publishability. References must resolve, a champion
    candidate needs a benchmark record classified reproduced-local or
    better, and no private-local artifact may back a publishable claim.
    """
    errors: list[dict] = []
    by_kind: dict[str, dict[str, dict]] = {}
    all_validators = dict(PORTFOLIO_VALIDATORS)
    for kind, records in bundle.items():
        by_kind[kind] = {}
        for rec in records:
            if kind in all_validators:
                rec_errors = all_validators[kind](rec)
            else:
                rec_errors = validate_contract(kind, rec)
            for error in rec_errors:
                errors.append({**error, "path": f"{kind}.{rec.get('id', '?')}"
                               f"{error['path'][1:]}"})
            if isinstance(rec, dict) and rec.get("id"):
                if rec["id"] in by_kind[kind]:
                    _err(errors, f"{kind}.{rec['id']}", "duplicate id",
                         "DUPLICATE_ENTRY")
                by_kind[kind][rec["id"]] = rec

    def ref(kind, target_kind, rec, field, required=False):
        target = rec.get(field)
        if target is None:
            return None
        found = by_kind.get(target_kind, {}).get(target)
        if found is None:
            _err(errors, f"{kind}.{rec.get('id')}.{field}",
                 f"references unknown {target_kind} {target}",
                 "UNKNOWN_REFERENCE")
        return found

    for rec in bundle.get("benchmark", []):
        ref("benchmark", "workload", rec, "workload_id")
        for hid in rec.get("hardware_ids", []):
            ref("benchmark", "hardware", {**rec, "hardware_ids": hid},
                "hardware_ids")
    for rec in bundle.get("job", []):
        ref("job", "hardware", rec, "hardware_id")
        ref("job", "candidate", rec, "candidate_id")
        ref("job", "benchmark", rec, "benchmark_id")
        ref("job", "error", rec, "error_id")
    for rec in bundle.get("candidate", []):
        ref("candidate", "portfolio-project", rec, "project_id")
        ref("candidate", "artifact", rec, "patch_artifact_id")
        ref("candidate", "benchmark-record", rec, "benchmark_record_id")

    evidence_classes, benchmark_classes = {}, {}
    for rec in bundle.get("evidence-record", []):
        ref("evidence-record", "portfolio-project", rec, "project_id")
        artifact = ref("evidence-record", "artifact", rec, "artifact_id")
        hardware = ref("evidence-record", "hardware", rec, "hardware_id")
        evidence_classes[rec["id"]] = classify_evidence(
            rec, artifact, hardware)
    for rec in bundle.get("benchmark-record", []):
        ref("benchmark-record", "benchmark", rec, "benchmark_id")
        ref("benchmark-record", "candidate", rec, "candidate_id")
        artifact = ref("benchmark-record", "artifact", rec, "artifact_id")
        hardware = [by_kind.get("hardware", {}).get(h)
                    for h in rec.get("hardware_ids", [])]
        if any(h is None for h in hardware):
            _err(errors, f"benchmark-record.{rec.get('id')}.hardware_ids",
                 "references unknown hardware", "UNKNOWN_REFERENCE")
            hardware = [h for h in hardware if h]
        benchmark_classes[rec["id"]] = classify_benchmark_record(
            rec, artifact, hardware)

    for rec in bundle.get("candidate", []):
        if rec.get("status") == "champion" and rec.get("benchmark_record_id"):
            result = benchmark_classes.get(rec["benchmark_record_id"])
            if result and CLASS_RANK[result["classification"]] < CLASS_RANK[
                    "reproduced-local"]:
                _err(errors, f"candidate.{rec['id']}.benchmark_record_id",
                     "champion requires reproduced-local or better, got "
                     + result["classification"], "MISSING_EVIDENCE")

    projects = {}
    ev = {k: v["classification"] for k, v in evidence_classes.items()}
    bm = {k: v["classification"] for k, v in benchmark_classes.items()}
    for rec in bundle.get("portfolio-project", []):
        projects[rec["id"]] = classify_project(rec, ev, bm)
    for rec in bundle.get("profile-draft", []):
        for pid in rec.get("project_ids", []):
            if pid not in by_kind.get("portfolio-project", {}):
                _err(errors, f"profile-draft.{rec.get('id')}.project_ids",
                     f"references unknown portfolio-project {pid}",
                     "UNKNOWN_REFERENCE")

    return {"valid": not errors, "errors": errors,
            "evidence": evidence_classes, "benchmark_records": benchmark_classes,
            "projects": projects}
