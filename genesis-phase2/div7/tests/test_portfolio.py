import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from div7 import (  # noqa: E402
    classify_benchmark_record, classify_evidence, classify_project,
    validate_benchmark_record, validate_bundle, validate_profile_draft,
    validate_project,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "examples" / "bundle.synthetic.json").read_text())


def example(kind):
    return copy.deepcopy(BUNDLE[kind][0])


def physical_record():
    rec = example("benchmark-record")
    rec["source"] = "physical"
    rec.pop("asserted_classification", None)
    return rec


class ClassificationTests(unittest.TestCase):
    def test_synthetic_ceiling_and_downgrade(self):
        result = classify_benchmark_record(
            example("benchmark-record"), example("artifact"),
            [example("hardware")])
        self.assertEqual(result["classification"], "synthetic")
        self.assertTrue(any("downgraded" in r for r in result["reasons"]))

    def test_physical_validated(self):
        result = classify_benchmark_record(
            physical_record(), example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"], "physical-validated")
        self.assertTrue(result["publishable"])

    def test_independent_requires_distinct_verifier(self):
        rec = physical_record()
        rec["verifier"] = "example-author"
        result = classify_benchmark_record(
            rec, example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"], "physical-validated")
        rec["verifier"] = "another-person"
        result = classify_benchmark_record(
            rec, example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"],
                         "independently-reproduced")

    def test_few_repetitions_is_claimed(self):
        rec = physical_record()
        rec["repetitions_completed"] = 2
        rec["samples"] = {"throughput": [100.0, 102.0]}
        rec["summary"] = {"throughput": {
            "mean": 101.0, "median": 101.0, "min": 100.0, "max": 102.0}}
        result = classify_benchmark_record(
            rec, example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"], "claimed")
        self.assertFalse(result["publishable"])

    def test_missing_artifact_is_claimed(self):
        result = classify_benchmark_record(
            physical_record(), None, [example("hardware")])
        self.assertEqual(result["classification"], "claimed")

    def test_missing_environment_drops_to_reproduced_local(self):
        rec = physical_record()
        rec["environment"] = {"os": "example-os"}
        result = classify_benchmark_record(
            rec, example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"], "reproduced-local")

    def test_summary_mismatch_is_unverified(self):
        rec = physical_record()
        rec["summary"]["throughput"]["mean"] = 999.0
        self.assertTrue(validate_benchmark_record(rec))
        result = classify_benchmark_record(
            rec, example("artifact"), [example("hardware")])
        self.assertEqual(result["classification"], "unverified")

    def test_sample_count_mismatch_invalid(self):
        rec = physical_record()
        rec["samples"]["throughput"] = [100.0]
        self.assertTrue(validate_benchmark_record(rec))

    def test_manual_evidence_is_claimed(self):
        rec = example("evidence-record")
        rec.update(kind="manual-note", source="manual")
        result = classify_evidence(rec, example("artifact"),
                                   example("hardware"))
        self.assertEqual(result["classification"], "claimed")

    def test_private_artifact_blocks_publishable(self):
        artifact = example("artifact")
        artifact["classification"] = "private-local"
        result = classify_benchmark_record(
            physical_record(), artifact, [example("hardware")])
        self.assertFalse(result["publishable"])


class ProjectAndBundleTests(unittest.TestCase):
    def test_example_bundle_valid_and_synthetic(self):
        result = validate_bundle(copy.deepcopy(BUNDLE))
        self.assertTrue(result["valid"], result["errors"])
        project = result["projects"]["proj.example"]
        self.assertEqual(project["classification"], "synthetic")
        self.assertEqual(project["publishability"], "draft-only")

    def test_claim_without_evidence_is_claimed(self):
        project = example("portfolio-project")
        project["claims"] = [{"text": "Unsupported claim."}]
        result = classify_project(project, {}, {})
        self.assertEqual(result["classification"], "claimed")
        self.assertEqual(result["publishability"], "draft-only")

    def test_unknown_reference_is_unverified(self):
        project = example("portfolio-project")
        project["claims"] = [{"text": "x", "evidence_ids": ["ev.missing"]}]
        result = classify_project(project, {}, {})
        self.assertEqual(result["classification"], "unverified")

    def test_private_project_never_publishable(self):
        project = example("portfolio-project")
        project["visibility"] = "private-local"
        result = classify_project(
            project, {"ev.example-1": "physical-validated"},
            {"bmr.example-1": "physical-validated"})
        self.assertEqual(result["publishability"], "private-only")

    def test_private_project_rejects_public_url(self):
        project = example("portfolio-project")
        project["visibility"] = "private-local"
        project["repository_url"] = "https://example.invalid/repo"
        self.assertTrue(validate_project(project))

    def test_bundle_unknown_reference(self):
        bundle = copy.deepcopy(BUNDLE)
        bundle["job"][0]["hardware_id"] = "hw.missing"
        result = validate_bundle(bundle)
        self.assertFalse(result["valid"])
        self.assertIn("UNKNOWN_REFERENCE",
                      {e["code"] for e in result["errors"]})

    def test_champion_needs_reproduced_or_better(self):
        bundle = copy.deepcopy(BUNDLE)
        bundle["candidate"][0]["status"] = "champion"
        result = validate_bundle(bundle)
        self.assertFalse(result["valid"])
        self.assertIn("MISSING_EVIDENCE",
                      {e["code"] for e in result["errors"]})

    def test_profile_draft_local_only(self):
        self.assertEqual(validate_profile_draft(
            example("profile-draft")), [])
        for field, value in (("visibility", "public-draft"),
                             ("publishable", True)):
            rec = example("profile-draft")
            rec[field] = value
            with self.subTest(field=field):
                self.assertTrue(validate_profile_draft(rec))

    def test_local_profile_file_matches_schema_rules(self):
        rec = json.loads(
            (ROOT / "profile" / "profile-draft.local.json").read_text())
        self.assertEqual(validate_profile_draft(rec), [])
        self.assertFalse(rec["publishable"])


if __name__ == "__main__":
    unittest.main()
