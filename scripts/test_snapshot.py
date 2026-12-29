"""Offline regression checks for the committed public portfolio snapshot."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from refresh_snapshot import DATA, INDEX, PROFILES, refresh, render


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(DATA.read_text(encoding="utf-8"))
        self.source = INDEX.read_text(encoding="utf-8")

    def test_static_render_idempotent(self):
        self.assertEqual(render(self.source, self.data), self.source)
        self.assertIn(f"<!-- snapshot:count:start -->{len(self.data['repos'])}<!-- snapshot:count:end -->", self.source)
        self.assertEqual(self.source.count('class="card catalog-card"'), len(self.data["repos"]))
        self.assertIn("866.424 GFLOPS", self.source)
        self.assertIn("75.96 FPS", self.source)
        self.assertIn("8,399 tokens/s", self.source)
        self.assertNotIn("Loading GitHub data", self.source)

    def test_public_filter_and_escape(self):
        public = dict(self.data["repos"][0], name="test", private=False, owner={"login":"SSTGxf"}, visibility="public", default_branch="main", html_url="https://github.com/SSTGxf/test")
        private = dict(public, name="private", private=True, visibility="private")
        other_owner = dict(public, name="foreign", owner={"login":"other"})
        commit = {"sha":"123456789", "html_url":"https://github.com/SSTGxf/test/commit/123456789", "commit":{"committer":{"date":"2026-12-20T00:00:00Z"},"message":"Fix <script>"}}
        with patch("refresh_snapshot.get", side_effect=[[public,private,other_owner],{"workflow_runs":[]},[],[commit]]):
            snapshot = refresh()
        self.assertEqual([r["name"] for r in snapshot["repos"]], ["test"])
        self.assertEqual(len(snapshot["activity"]), 1)
        self.assertIn("Fix &lt;script&gt;", render(self.source, snapshot))

    def test_all_visible_projects_have_curated_details(self):
        catalog = json.loads(PROFILES.read_text(encoding="utf-8"))["projects"]
        for repo in self.data["repos"]:
            if repo["name"] not in catalog:
                self.assertIn(f'id="project-{repo["name"].lower()}"', self.source)
                continue
            p = catalog[repo["name"]]
            self.assertTrue(p["architecture"])
            self.assertTrue(p["features"])
            self.assertTrue(p["metrics"])
            self.assertTrue(p["validation"])
            self.assertTrue(p["limitations"])
            self.assertTrue(p["sources"])
            self.assertIn(f'id="project-{repo["name"].lower()}"', self.source)
        self.assertIn("42,015 tok/s", self.source)
        self.assertIn("999.8 MHz", self.source)
        self.assertIn("459.27 s", self.source)
        self.assertIn("44.1 FPS", self.source)
        self.assertNotIn("10.0.0.233", self.source)
        self.assertNotIn("Loading GitHub data", self.source)

    def test_latest_workflows_and_releases(self):
        repo = next(r for r in self.data["repos"] if r["name"] == "Trinity-Network")
        self.assertTrue(repo["recent_runs"])
        self.assertTrue(repo["latest_release"])
        self.assertIn(repo["recent_runs"][0]["url"], self.source)
        self.assertIn(repo["latest_release"]["url"], self.source)

    def test_telemetry_aggregate_has_no_raw_rows(self):
        from refresh_snapshot import ROOT
        aggregate = json.loads((ROOT/"data"/"fermi-telemetry.json").read_text(encoding="utf-8"))
        self.assertEqual(aggregate["samples"], 4294)
        self.assertEqual(aggregate["peak_core_mhz"], 999.8)
        self.assertEqual(aggregate["peak_clock_at_least_90_percent_load_samples"], 43)
        self.assertAlmostEqual(aggregate["final_405_mhz_observed_seconds"], 459.267)
        self.assertNotIn("rows", aggregate)
        self.assertNotIn("timestamp", aggregate)

    def test_failed_refresh_preserves_file(self):
        before = DATA.read_bytes()
        with patch("refresh_snapshot.get", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                refresh()
        self.assertEqual(DATA.read_bytes(), before)

    def test_reject_nonpublic_snapshot(self):
        self.data["repos"][0]["visibility"] = "private"
        with self.assertRaises(ValueError):
            render(self.source, self.data)


if __name__ == "__main__":
    unittest.main()
