# SSTGxf Engineering Lab

<p align="center">
  <img src="https://img.shields.io/badge/TYPE-Portfolio-17b8a6?style=for-the-badge" alt="TYPE Portfolio" />
  <img src="https://img.shields.io/badge/HOST-GitHub%20Pages-64748b?style=for-the-badge" alt="HOST GitHub Pages" />
  <img src="https://img.shields.io/badge/WEB-HTML-2563eb?style=for-the-badge" alt="WEB HTML" />
  <img src="https://img.shields.io/badge/FOCUS-GPU%20research-22c55e?style=for-the-badge" alt="FOCUS GPU research" />
</p>

[Explore the portfolio](https://sstgxf.github.io/) for projects, hardware details and benchmark results.


## Technical portfolio v2

- The [live portfolio](https://sstgxf.github.io/) includes a technical profile for every public repository, recent workflow/release metadata, hardware benchmarks, evidence links and explicit limitations.
- `data/projects.json` holds the reviewed technical profiles. Update it when new documented test evidence becomes available.
- `data/github.json` is an automatically refreshed public-only snapshot. Private repositories are excluded. Workflow conclusions are reported separately from hardware validation.
- `data/fermi-telemetry.json` contains only aggregate NVIDIA sensor observations derived from an operator-supplied 2026-12-28 HWiNFO capture. `scripts/summarize_fermi.py` reproduces the summary from a compatible CSV. The raw capture is not published.

Local validation:

```sh
python3 scripts/refresh_snapshot.py --render-only
python3 scripts/refresh_snapshot.py --check
python3 -m unittest discover -s scripts -p test_snapshot.py
```

The scheduled Pages workflow refreshes the public metadata and regenerates the static HTML. Curated performance figures remain dated and must be updated using documented evidence.
