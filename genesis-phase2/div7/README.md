# Division VII, Presentation and Shared Contracts

Genesis 2027. Local only work product. Nothing in this directory has
been published, and no GitHub write was made for it.

## What is here

`schemas/` holds one JSON Schema per contract, eleven in total.
`src/div7/contracts.py` holds the shared contract validators for
hardware, workload, benchmark, candidate, job, artifact and error.
`src/div7/portfolio.py` holds the portfolio project, evidence record,
benchmark record and profile draft validators, the derived validation
classification, and cross record bundle validation.
`examples/` holds synthetic examples only, with invented hardware and
invented numbers. They prove shape, nothing else.
`profile/profile-draft.local.json` is a placeholder profile draft. It
is private-local and not publishable by construction.
`tests/` holds the offline test suite. `tools/validate.py` validates a
bundle file and prints the derived classification.

## Run it

```
python3 -m compileall -q src tests tools
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 tools/validate.py examples/bundle.synthetic.json
```

Standard library only. No network, no package install, no PC access.

## Rules that are enforced in code

Classification is derived from provenance, never accepted as asserted.
A benchmark summary must match its raw samples or the record is
unverified. A champion candidate needs a benchmark record classified
reproduced-local or better. Private fields such as serial numbers,
addresses and credentials are rejected in every contract. A
private-local artifact cannot carry a public URL, and a private-local
project cannot carry a public repository URL. The profile draft schema
fixes visibility to private-local and publishable to false.

See CLASSIFICATION.md for the tier definitions and downgrade rules.

## Phase II, portfolio data build, local only

Phase II lives at `D:\SSTGxf\genesis-phase2\div7` on the PC. Phase I at
`D:\SSTGxf\genesis-overhaul\div7` is preserved untouched. See
INVENTORY.md for every Phase I file, its destination, runtime,
dependencies and conflicts. Schema version stays 1.0.0, package
version is 1.1.0, standard library only, no network, no GitHub write,
nothing published. Example data is synthetic and unverified as
evidence, the profile draft is private and local.

`src/div7/portfolio_data.py` consumes the derived classification.
`build_portfolio_data(bundle, "local")` includes every project with
its derived classification, publishability, per claim classification
and reasons, withholds private-local artifact locators and
private-local repository URLs, and includes the profile draft marked
private-local, publishable false. The document itself is local_only
and never publishable. The `"public-draft"` audience keeps only
projects whose publishability is exactly publishable and only claims
at reproduced-local or better, withholds the profile, private-local
and internal projects, and is blocked by any privacy value finding
from `src/div7/privacy.py`, which scans string values for email and
IP addresses, Windows and UNC paths, and credential URL parameters,
and never echoes the matched value.

```
python tools/build_portfolio.py examples/bundle.synthetic.json --out build/portfolio.local.json --profile-out profile/profile-draft.local.json
python tools/build_portfolio.py examples/bundle.synthetic.json --audience public-draft
```

The synthetic bundle builds a valid local document whose only project
is synthetic and draft-only, and a public-draft document with zero
projects, which is the correct result for invented data. A profile
can only be prepared to a path ending in `.local.json`.
