import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from div7 import build_portfolio_data, prepare_profile, scan_privacy, validate_bundle  # noqa: E402
from div7.contracts import validate  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "examples" / "bundle.synthetic.json").read_text())


def physical_bundle(visibility="public-draft", artifact_class="internal"):
    bundle = copy.deepcopy(BUNDLE)
    for kind in ("evidence-record", "benchmark-record"):
        bundle[kind][0]["source"] = "physical"
        bundle[kind][0].pop("asserted_classification", None)
    bundle["portfolio-project"][0]["visibility"] = visibility
    bundle["artifact"][0]["classification"] = artifact_class
    return bundle


class PrivacyScanTests(unittest.TestCase):
    def test_value_leaks_found_without_echoing_values(self):
        findings = scan_privacy({"summary": "mail a@example.com from "
                                            "192.0.2.7 see D:\\data\\x"})
        kinds = {f["kind"] for f in findings}
        self.assertTrue({"email-address", "ipv4-address",
                         "windows-absolute-path"} <= kinds)
        self.assertNotIn("a@example.com", json.dumps(findings))
        self.assertNotIn("192.0.2.7", json.dumps(findings))

    def test_clean_synthetic_bundle_has_no_findings(self):
        self.assertEqual(scan_privacy(BUNDLE), [])

    def test_windows_locator_and_credential_url_rejected(self):
        artifact = copy.deepcopy(BUNDLE["artifact"][0])
        artifact["locator"] = "D:\\runs\\secret.log"
        self.assertTrue(validate("artifact", artifact))
        artifact["locator"] = "https://example.invalid/x?token=abc"
        self.assertTrue(validate("artifact", artifact))


class BundleHardeningTests(unittest.TestCase):
    def test_malformed_bundles_are_errors_not_exceptions(self):
        for bundle in ({"hardware": {"id": "hw.1"}},
                       {"hardware": ["x"]},
                       {"evidence-record": [{"schema_version": "1.0.0"}]},
                       ["not-a-dict"], None):
            with self.subTest(bundle=type(bundle).__name__):
                self.assertFalse(validate_bundle(bundle)["valid"])

    def test_project_level_references_resolve(self):
        bundle = copy.deepcopy(BUNDLE)
        bundle["portfolio-project"][0]["evidence_ids"] = ["ev.missing"]
        result = validate_bundle(bundle)
        self.assertFalse(result["valid"])
        self.assertIn("UNKNOWN_REFERENCE",
                      {e["code"] for e in result["errors"]})

    def test_private_artifact_blocks_project_publishability(self):
        # Phase I regression, records said publishable false and the
        # project said publishable in the same result.
        result = validate_bundle(physical_bundle(
            artifact_class="private-local"))
        project = result["projects"]["proj.example"]
        self.assertEqual(project["publishability"], "private-only")
        self.assertFalse(result["evidence"]["ev.example-1"]["publishable"])
        self.assertFalse(
            result["benchmark_records"]["bmr.example-1"]["publishable"])

    def test_internal_visibility_is_not_publishable(self):
        result = validate_bundle(physical_bundle(visibility="internal"))
        self.assertEqual(result["projects"]["proj.example"]
                         ["publishability"], "internal-only")


class PortfolioDataTests(unittest.TestCase):
    def test_local_build_synthetic_is_draft_and_local_only(self):
        doc = build_portfolio_data(copy.deepcopy(BUNDLE), "local")
        self.assertTrue(doc["valid"], doc["errors"])
        self.assertTrue(doc["local_only"])
        self.assertFalse(doc["publishable"])
        project = doc["projects"][0]
        self.assertEqual(project["classification"], "synthetic")
        self.assertEqual(project["publishability"], "draft-only")
        self.assertEqual(doc["profile_drafts"][0]["visibility"],
                         "private-local")
        self.assertFalse(doc["profile_drafts"][0]["publishable"])

    def test_public_draft_withholds_synthetic_and_profile(self):
        doc = build_portfolio_data(copy.deepcopy(BUNDLE), "public-draft")
        self.assertTrue(doc["valid"], doc["errors"])
        self.assertEqual(doc["projects"], [])
        self.assertEqual(doc["profile_drafts"], [])
        self.assertFalse(doc["publishable"])

    def test_public_draft_includes_only_publishable_project(self):
        doc = build_portfolio_data(physical_bundle(), "public-draft")
        self.assertTrue(doc["valid"], doc["errors"])
        self.assertEqual(len(doc["projects"]), 1)
        self.assertEqual(doc["projects"][0]["classification"],
                         "physical-validated")
        self.assertEqual(doc["profile_drafts"], [])

    def test_private_artifact_locator_withheld_everywhere(self):
        bundle = physical_bundle(artifact_class="private-local")
        bundle["artifact"][0]["locator"] = "artifacts/private-run.log"
        doc = build_portfolio_data(bundle, "local")
        text = json.dumps(doc)
        self.assertNotIn("private-run.log", text)
        self.assertIn("locator_withheld", text)
        public = build_portfolio_data(bundle, "public-draft")
        self.assertEqual(public["projects"], [])

    def test_privacy_finding_blocks_public_draft(self):
        bundle = physical_bundle()
        bundle["portfolio-project"][0]["summary"] = \
            "reach the author at a@example.com"
        doc = build_portfolio_data(bundle, "public-draft")
        self.assertFalse(doc["valid"])
        self.assertNotIn("a@example.com",
                         json.dumps(doc["privacy_findings"]))

    def test_build_is_deterministic(self):
        one = build_portfolio_data(copy.deepcopy(BUNDLE), "local")
        two = build_portfolio_data(copy.deepcopy(BUNDLE), "local")
        self.assertEqual(json.dumps(one, sort_keys=True),
                         json.dumps(two, sort_keys=True))
        self.assertEqual(len(one["input_bundle_sha256"]), 64)


class PrepareProfileTests(unittest.TestCase):
    def test_profile_prepared_local_only_from_bundle(self):
        prepared = prepare_profile(
            copy.deepcopy(BUNDLE), "Local Draft", "Headline", "Summary",
            "2027-01-01T00:00:00Z")
        self.assertTrue(prepared["valid"], prepared)
        profile = prepared["profile"]
        self.assertEqual(profile["visibility"], "private-local")
        self.assertFalse(profile["publishable"])
        self.assertEqual(profile["project_ids"], ["proj.example"])

    def test_profile_with_private_value_is_not_valid(self):
        prepared = prepare_profile(
            copy.deepcopy(BUNDLE), "Local Draft", "Headline",
            "mail a@example.com", "2027-01-01T00:00:00Z")
        self.assertFalse(prepared["valid"])


if __name__ == "__main__":
    unittest.main()
