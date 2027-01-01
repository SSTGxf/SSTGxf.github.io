"""Portfolio data build. Division VII, Genesis Phase II.

Phase I derived a validation classification and a publishability for
every project, then nothing consumed them. This module is the consumer.
It turns a validated bundle into deterministic portfolio data for one
audience, applying the classification and privacy gates at build time:

local
    Every project, with its derived classification, publishability,
    per claim classification and reasons. Private-local artifact
    locators and private-local project repository URLs are withheld
    even here. The prepared profile draft is included, marked
    private-local and publishable false. The whole document is marked
    local_only and is never publishable as a document.

public-draft
    Only projects whose publishability is exactly "publishable", only
    claims classified reproduced-local or better, no profile draft,
    no private-local or internal project, no private-local artifact
    locator. A privacy value finding in anything that would be
    included blocks the build instead of being silently redacted,
    because silent redaction of a claim changes what the claim says.

Classification shown is always the derived value. Asserted values are
carried only inside the downgrade reasons Phase I already produced.
No timestamps are generated, the input bundle hash identifies the
build, so the same bundle builds byte identical data offline.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .contracts import CLASS_RANK
from .portfolio import validate_bundle, validate_profile_draft
from .privacy import scan_privacy

AUDIENCES = ("local", "public-draft")
_MIN_PUBLIC = CLASS_RANK["reproduced-local"]


def bundle_hash(bundle: dict) -> str:
    canonical = json.dumps(bundle, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _artifact_view(artifact: dict | None) -> dict | None:
    if artifact is None:
        return None
    view = {"id": artifact.get("id"), "kind": artifact.get("kind"),
            "sha256": artifact.get("sha256"),
            "classification": artifact.get("classification")}
    if artifact.get("classification") == "private-local":
        view["locator_withheld"] = "private-local"
    else:
        view["locator"] = artifact.get("locator")
    return view


def _record_views(bundle, result):
    artifacts = {r["id"]: r for r in bundle.get("artifact", [])
                 if isinstance(r, dict) and r.get("id")}
    evidence = {}
    for rec in bundle.get("evidence-record", []):
        if not isinstance(rec, dict) or not rec.get("id"):
            continue
        derived = result["evidence"].get(rec["id"], {})
        evidence[rec["id"]] = {
            "id": rec["id"], "kind": rec.get("kind"),
            "source": rec.get("source"),
            "classification": derived.get("classification", "unverified"),
            "publishable": bool(derived.get("publishable")),
            "reasons": derived.get("reasons", []),
            "artifact": _artifact_view(artifacts.get(rec.get("artifact_id"))),
        }
    benchmarks = {}
    for rec in bundle.get("benchmark-record", []):
        if not isinstance(rec, dict) or not rec.get("id"):
            continue
        derived = result["benchmark_records"].get(rec["id"], {})
        benchmarks[rec["id"]] = {
            "id": rec["id"], "source": rec.get("source"),
            "repetitions_completed": rec.get("repetitions_completed"),
            "summary": rec.get("summary"),
            "classification": derived.get("classification", "unverified"),
            "publishable": bool(derived.get("publishable")),
            "reasons": derived.get("reasons", []),
            "artifact": _artifact_view(artifacts.get(rec.get("artifact_id"))),
        }
    return evidence, benchmarks


def build_portfolio_data(bundle: Any, audience: str = "local") -> dict:
    """Build portfolio data. Returns a document dict, never raises on
    malformed input, the errors list says why a build is not usable."""
    if audience not in AUDIENCES:
        return {"valid": False, "audience": audience,
                "errors": [{"code": "UNKNOWN_AUDIENCE",
                            "message": f"audience must be one of {AUDIENCES}"}],
                "projects": []}
    if not isinstance(bundle, dict):
        return {"valid": False, "audience": audience,
                "errors": [{"code": "VALIDATION_FAILED",
                            "message": "bundle must be an object"}],
                "projects": []}

    result = validate_bundle(bundle)
    evidence, benchmarks = _record_views(bundle, result)
    errors = list(result["errors"])
    projects_out = []
    excluded = []

    for rec in sorted(
            (r for r in bundle.get("portfolio-project", [])
             if isinstance(r, dict) and r.get("id")),
            key=lambda r: r["id"]):
        derived = result["projects"].get(rec["id"], {})
        claims = []
        for claim in derived.get("claims", []):
            entry = {"text": claim["text"],
                     "classification": claim["classification"]}
            if audience == "public-draft" and CLASS_RANK[
                    claim["classification"]] < _MIN_PUBLIC:
                excluded.append({"project_id": rec["id"],
                                 "claim": claim["text"],
                                 "reason": "claim below reproduced-local"})
                continue
            claims.append(entry)
        project = {
            "id": rec["id"], "slug": rec.get("slug"),
            "title": rec.get("title"), "summary": rec.get("summary"),
            "status": rec.get("status"), "visibility": rec.get("visibility"),
            "tags": rec.get("tags", []),
            "classification": derived.get("classification", "unverified"),
            "publishability": derived.get("publishability", "private-only"),
            "reasons": derived.get("reasons", []),
            "claims": claims,
            "evidence": [evidence[i] for i in rec.get("evidence_ids", [])
                         if i in evidence],
            "benchmark_records": [
                benchmarks[i] for i in rec.get("benchmark_record_ids", [])
                if i in benchmarks],
        }
        if rec.get("visibility") != "private-local" and rec.get(
                "repository_url"):
            project["repository_url"] = rec["repository_url"]
        if audience == "public-draft":
            if project["publishability"] != "publishable":
                excluded.append({
                    "project_id": rec["id"],
                    "reason": "publishability is "
                              + project["publishability"]})
                continue
            if not claims:
                excluded.append({"project_id": rec["id"],
                                 "reason": "no claim at reproduced-local "
                                           "or better"})
                continue
        projects_out.append(project)

    document = {
        "schema": "div7.portfolio-data/1",
        "audience": audience,
        "local_only": audience == "local",
        "publishable": False,
        "input_bundle_sha256": bundle_hash(bundle),
        "projects": projects_out,
        "excluded": excluded,
    }
    if audience == "local":
        profiles = [r for r in bundle.get("profile-draft", [])
                    if isinstance(r, dict)]
        document["profile_drafts"] = [
            {**p, "visibility": "private-local", "publishable": False}
            for p in profiles]
    else:
        document["profile_drafts"] = []
        if bundle.get("profile-draft"):
            excluded.append({"profile_draft": "withheld",
                             "reason": "profile drafts are local only"})

    findings = scan_privacy(
        {"projects": projects_out,
         **({"profile_drafts": document["profile_drafts"]}
            if audience == "local" else {})})
    document["privacy_findings"] = findings
    if findings and audience == "public-draft":
        errors.append({
            "code": "PRIVATE_FIELD_FORBIDDEN",
            "message": "privacy value findings block a public-draft "
                       "build, fix the source records, nothing was "
                       "silently redacted",
            "findings": findings})
    document["errors"] = errors
    document["valid"] = not errors
    if audience == "public-draft" and document["valid"]:
        # A clean public-draft document may be shown as a draft. It is
        # still not a publication, that decision stays with a human.
        document["publishable"] = False
        document["draft_only"] = True
    return document


def prepare_profile(bundle: dict, display_name: str, headline: str,
                    summary: str, created_at: str,
                    profile_id: str = "profile.local-draft") -> dict:
    """Prepare a local only profile draft from a bundle's projects.

    Visibility and publishable are forced, there is no argument that
    makes this publishable. Project ids are taken from the bundle so
    the draft cannot reference a project that does not exist.
    """
    project_ids = sorted(
        r["id"] for r in bundle.get("portfolio-project", [])
        if isinstance(r, dict) and r.get("id"))
    profile = {
        "schema_version": "1.0.0",
        "id": profile_id,
        "created_at": created_at,
        "display_name": display_name,
        "headline": headline,
        "summary": summary,
        "project_ids": project_ids,
        "visibility": "private-local",
        "publishable": False,
    }
    errors = validate_profile_draft(profile)
    findings = scan_privacy(profile)
    return {"valid": not errors and not findings, "profile": profile,
            "errors": errors, "privacy_findings": findings}
