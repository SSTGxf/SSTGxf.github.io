#!/usr/bin/env python3
"""Validate a bundle JSON file offline and print derived classification.

Usage, python3 tools/validate.py examples/bundle.synthetic.json
Exit code 0 when valid, 1 when invalid, 2 on usage or read errors.
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from div7 import validate_bundle  # noqa: E402


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    try:
        bundle = json.loads(pathlib.Path(argv[1]).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read bundle, {exc}", file=sys.stderr)
        return 2
    result = validate_bundle(bundle)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
