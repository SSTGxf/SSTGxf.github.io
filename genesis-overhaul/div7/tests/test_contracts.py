import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from div7 import validate, assert_valid, ContractError  # noqa: E402
from div7.contracts import VALIDATORS  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
BUNDLE = json.loads((ROOT / "examples" / "bundle.synthetic.json").read_text())


def example(kind):
    return copy.deepcopy(BUNDLE[kind][0])


class ContractTests(unittest.TestCase):
    def test_all_shared_examples_valid(self):
        for kind in VALIDATORS:
            with self.subTest(kind=kind):
                self.assertEqual(validate(kind, example(kind)), [])

    def test_unknown_kind(self):
        self.assertEqual(validate("nope", {})[0]["code"], "UNKNOWN_CONTRACT")

    def test_unknown_and_missing_fields(self):
        rec = example("hardware")
        rec["surprise"] = 1
        del rec["model"]
        codes = {e["code"] for e in validate("hardware", rec)}
        self.assertIn("UNKNOWN_FIELD", codes)
        self.assertIn("MISSING_FIELD", codes)

    def test_private_fields_rejected_anywhere(self):
        for field in ("serial_number", "mac_address", "email", "token"):
            rec = example("workload")
            rec["parameters"] = {field: "x"}
            with self.subTest(field=field):
                codes = {e["code"] for e in validate("workload", rec)}
                self.assertIn("PRIVATE_FIELD_FORBIDDEN", codes)

    def test_wrong_version_and_bad_time(self):
        rec = example("job")
        rec["schema_version"] = "9.9.9"
        rec["created_at"] = "yesterday"
        self.assertGreaterEqual(len(validate("job", rec)), 2)

    def test_simulated_hardware_not_physical(self):
        rec = example("hardware")
        rec["kind"] = "simulated"
        self.assertTrue(validate("hardware", rec))

    def test_workload_entrypoint_traversal_rejected(self):
        rec = example("workload")
        rec["entrypoint"] = "../outside.py"
        self.assertTrue(validate("workload", rec))

    def test_benchmark_needs_metric_and_hardware(self):
        rec = example("benchmark")
        rec["metrics"] = []
        rec["hardware_ids"] = []
        self.assertGreaterEqual(len(validate("benchmark", rec)), 2)

    def test_champion_candidate_needs_record(self):
        rec = example("candidate")
        rec["status"] = "champion"
        del rec["benchmark_record_id"]
        codes = {e["code"] for e in validate("candidate", rec)}
        self.assertIn("MISSING_EVIDENCE", codes)

    def test_failed_job_needs_error_and_finish(self):
        rec = example("job")
        rec["status"] = "failed"
        del rec["finished_at"]
        self.assertGreaterEqual(len(validate("job", rec)), 2)

    def test_job_time_order(self):
        rec = example("job")
        rec["finished_at"] = "2027-01-01T00:00:30Z"
        self.assertTrue(validate("job", rec))

    def test_private_artifact_cannot_have_public_url(self):
        rec = example("artifact")
        rec["classification"] = "private-local"
        rec["locator"] = "https://example.invalid/log.txt"
        codes = {e["code"] for e in validate("artifact", rec)}
        self.assertIn("PRIVATE_FIELD_FORBIDDEN", codes)

    def test_artifact_hash_shape(self):
        rec = example("artifact")
        rec["sha256"] = "not-a-hash"
        self.assertTrue(validate("artifact", rec))

    def test_error_contract_shape(self):
        rec = example("error")
        rec["code"] = "lowercase"
        self.assertTrue(validate("error", rec))
        for error in validate("hardware", {}):
            self.assertEqual(set(error),
                             {"code", "category", "message", "path",
                              "retryable"})

    def test_assert_valid_raises_structured(self):
        with self.assertRaises(ContractError) as ctx:
            assert_valid("hardware", {})
        self.assertTrue(ctx.exception.errors)


if __name__ == "__main__":
    unittest.main()
