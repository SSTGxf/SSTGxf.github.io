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
