import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from div7.contracts import VALIDATORS  # noqa: E402
from div7.portfolio import PORTFOLIO_VALIDATORS  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
KINDS = sorted(set(VALIDATORS) | set(PORTFOLIO_VALIDATORS))


class SchemaExampleTests(unittest.TestCase):
    def test_schema_per_kind(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                path = ROOT / "schemas" / f"{kind}.schema.json"
                schema = json.loads(path.read_text())
                self.assertEqual(schema["title"], kind)
                self.assertFalse(schema["additionalProperties"])
                self.assertTrue(schema["required"])
                self.assertLessEqual(set(schema["required"]),
                                     set(schema["properties"]))

    def test_example_per_kind_validates_and_covers_required(self):
        validators = {**VALIDATORS, **PORTFOLIO_VALIDATORS}
        for kind in KINDS:
            with self.subTest(kind=kind):
                example = json.loads(
                    (ROOT / "examples" / f"{kind}.example.json").read_text())
                schema = json.loads(
                    (ROOT / "schemas" / f"{kind}.schema.json").read_text())
                self.assertEqual(validators[kind](example), [])
                self.assertLessEqual(set(schema["required"]), set(example))
                self.assertLessEqual(set(example),
                                     set(schema["properties"]))

    def test_no_private_keys_in_examples(self):
        from div7.contracts import FORBIDDEN_KEYS
        text = (ROOT / "examples" / "bundle.synthetic.json").read_text()
        bundle = json.loads(text)
        stack = [bundle]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                self.assertFalse(
                    {k.lower() for k in item} & FORBIDDEN_KEYS)
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)


if __name__ == "__main__":
    unittest.main()
