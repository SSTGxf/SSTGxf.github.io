#!/usr/bin/env python3
"""Build local portfolio data from a bundle, offline. Phase II.

Usage,
  python tools/build_portfolio.py examples/bundle.synthetic.json
  python tools/build_portfolio.py bundle.json --audience public-draft
  python tools/build_portfolio.py bundle.json --out build/portfolio.local.json
  python tools/build_portfolio.py bundle.json --profile-out profile/profile-draft.local.json

The default audience is local. A local build includes the profile
draft and is marked local_only, publishable false. A public-draft
build withholds the profile, private-local and internal projects,
and claims below reproduced-local, and is blocked outright by a
privacy value finding. Nothing here touches the network, and no
audience produces a publishable document, publication stays a human
decision outside this tool.

Exit code 0 when the build is valid, 1 when gates block it,
2 on usage or read errors.
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from div7.portfolio_data import build_portfolio_data, prepare_profile  # noqa: E402


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle")
    parser.add_argument("--audience", choices=("local", "public-draft"),
                        default="local")
    parser.add_argument("--out", help="write portfolio data JSON here")
    parser.add_argument("--profile-out",
                        help="prepare a local only profile draft here, "
                             "the name must end in .local.json")
    parser.add_argument("--display-name", default="Local Draft")
    parser.add_argument("--headline",
                        default="Draft headline, not for publication")
    parser.add_argument("--summary",
                        default="Local only profile draft prepared from "
                                "the bundle. Replace locally, do not "
                                "publish from this file.")
    parser.add_argument("--created-at", default="2027-01-01T00:00:00Z")
    args = parser.parse_args(argv[1:])

    if args.profile_out and not args.profile_out.endswith(".local.json"):
        print("profile output must end in .local.json, a profile draft "
              "is local only by construction", file=sys.stderr)
        return 2
    try:
        bundle = json.loads(pathlib.Path(args.bundle).read_text(
            encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read bundle, {exc}", file=sys.stderr)
        return 2

    document = build_portfolio_data(bundle, audience=args.audience)
    if args.profile_out:
        prepared = prepare_profile(
            bundle, display_name=args.display_name,
            headline=args.headline, summary=args.summary,
            created_at=args.created_at)
        if not prepared["valid"]:
            print(json.dumps(prepared, indent=2, sort_keys=True),
                  file=sys.stderr)
            return 1
        out = pathlib.Path(args.profile_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(prepared["profile"], indent=2) + "\n",
                       encoding="utf-8")
        document["profile_prepared"] = {
            "path": str(out), "visibility": "private-local",
            "publishable": False,
            "project_ids": prepared["profile"]["project_ids"]}

    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if args.out:
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out} audience={args.audience} "
              f"valid={document['valid']} "
              f"projects={len(document['projects'])} "
              f"excluded={len(document['excluded'])}")
    else:
        print(text, end="")
    return 0 if document["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
