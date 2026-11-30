import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest

from request_auditor import (RequestAuditor, REQUIRED_COLUMNS,
                             DISCLOSURE_RATE_OUTLIER_FACTOR)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(REPO, "registry_cli.py")
SAMPLE = os.path.join(REPO, "data", "samples",
                      "published_request_report_sample.csv")

HEADER = REQUIRED_COLUMNS


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for r in rows:
            w.writerow(r)


def run_cli(data_dir, *args):
    return subprocess.run(
        [sys.executable, CLI, "--data-dir", data_dir] + list(args),
        capture_output=True, text=True, timeout=60)


# Hand-computed fixture: overall rate 90/300 = 0.30, overall accounts
# per request 1000/300 = 3.33. Alpha's rate 0.50 > 0.30 * 1.5 = 0.45;
# Gamma's accounts per request 6.0 > 3.33 * 1.5 = 5.0; Beta is plain.
FIXTURE = [
    ["2025-H1", "Criminal", "Alpha", 100, 200, 10, 40, 20, 30],
    ["2025-H1", "Criminal", "Beta", 100, 200, 5, 15, 30, 50],
    ["2025-H1", "Criminal", "Gamma", 100, 600, 5, 15, 30, 50],
    ["2025-H1", "Criminal", "TOTAL", 300, 1000, 20, 70, 80, 130],
]


class TestRequestAuditor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.a = RequestAuditor(os.path.join(self.tmp, "records.json"),
                                os.path.join(self.tmp, "log.json"))
        self.csv_path = os.path.join(self.tmp, "fixture.csv")

    def test_import_tallies_to_hand_computed_totals(self):
        write_csv(self.csv_path, FIXTURE)
        n = self.a.import_csv(self.csv_path, source_label="fixture")
        self.assertEqual(n, 4)
        s = self.a.summary()
        self.assertEqual(s["record_count"], 3)
        self.assertEqual(s["published_total_rows"], 1)
        t = s["by_period"]["2025-H1"]
        self.assertEqual(t["requests_received"], 300)
        self.assertEqual(t["accounts_specified"], 1000)
        self.assertEqual(t["disclosed"], 90)
        self.assertAlmostEqual(t["disclosure_rate"], 0.30)

    def test_rates_arithmetic(self):
        write_csv(self.csv_path, FIXTURE)
        self.a.import_csv(self.csv_path, source_label="fixture")
        rates = {r["jurisdiction"]: r for r in self.a.rates()}
        self.assertAlmostEqual(rates["Alpha"]["disclosure_rate"], 0.50)
        self.assertAlmostEqual(rates["Alpha"]["accounts_per_request"],
                               2.0)
        self.assertAlmostEqual(rates["Gamma"]["accounts_per_request"],
                               6.0)
        self.assertNotIn("TOTAL", rates)

    def test_every_record_carries_source_label(self):
        write_csv(self.csv_path, FIXTURE)
        self.a.import_csv(self.csv_path, source_label="fixture-label")
        for r in self.a.rates():
            self.assertEqual(r["source"], "fixture-label")
        self.assertEqual(self.a.summary()["source"], "fixture-label")

    def test_planted_divergences_raise_exactly_expected_flags(self):
        write_csv(self.csv_path, FIXTURE)
        self.a.import_csv(self.csv_path, source_label="fixture")
        flags = self.a.flags()
        self.assertEqual(len(flags), 2)
        by_kind = {f["kind"]: f for f in flags}
        self.assertEqual(by_kind["disclosure_rate_outlier"]
                         ["jurisdiction"], "Alpha")
        self.assertEqual(by_kind["disclosure_rate_outlier"]["threshold"],
                         DISCLOSURE_RATE_OUTLIER_FACTOR)
        self.assertEqual(by_kind["accounts_per_request_outlier"]
                         ["jurisdiction"], "Gamma")

    def test_uniform_fixture_raises_no_flags(self):
        rows = [["2025-H1", "Criminal", j, 100, 200, 5, 15, 30, 50]
                for j in ("Alpha", "Beta", "Gamma")]
        write_csv(self.csv_path, rows)
        self.a.import_csv(self.csv_path, source_label="uniform")
        self.assertEqual(self.a.flags(), [])

    def test_period_change_flag(self):
        rows = [
            ["2025-H1", "Criminal", "Alpha", 100, 200, 5, 15, 30, 50],
            ["2025-H2", "Criminal", "Alpha", 200, 400, 10, 30, 60, 100],
        ]
        write_csv(self.csv_path, rows)
        self.a.import_csv(self.csv_path, source_label="periods")
        flags = self.a.flags()
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["kind"], "requests_period_change")
        self.assertAlmostEqual(flags[0]["value"], 100.0)

    def test_malformed_row_fails_loudly_and_imports_nothing(self):
        rows = [FIXTURE[0],
                ["2025-H1", "Criminal", "Beta", "many", 200, 5, 15, 30,
                 50]]
        write_csv(self.csv_path, rows)
        with self.assertRaises(ValueError) as ctx:
            self.a.import_csv(self.csv_path, source_label="bad")
        self.assertIn("row 3", str(ctx.exception))
        self.assertEqual(self.a.records, [])
        self.assertEqual(self.a.summary()["record_count"], 0)

    def test_negative_count_rejected(self):
        rows = [["2025-H1", "Criminal", "Alpha", -5, 200, 5, 15, 30, 50]]
        write_csv(self.csv_path, rows)
        with self.assertRaises(ValueError):
            self.a.import_csv(self.csv_path)
        self.assertEqual(self.a.records, [])

    def test_missing_column_rejected(self):
        p = os.path.join(self.tmp, "short.csv")
        with open(p, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["period", "category", "jurisdiction"])
            w.writerow(["2025-H1", "Criminal", "Alpha"])
        with self.assertRaises(ValueError) as ctx:
            self.a.import_csv(p)
        self.assertIn("missing required columns", str(ctx.exception))

    def test_audit_appends_dated_log_record(self):
        write_csv(self.csv_path, FIXTURE)
        self.a.import_csv(self.csv_path, source_label="fixture")
        raised = self.a.audit()
        self.assertEqual(len(raised), 2)
        with open(os.path.join(self.tmp, "log.json")) as f:
            log = json.load(f)
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["record_count"], 3)
        self.assertEqual(log[0]["flags_raised"], 2)
        self.assertIn("run_at", log[0])
        self.assertIn("DISCLOSURE_RATE_OUTLIER_FACTOR",
                      log[0]["thresholds"])


class TestRequestsCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.csv_path = os.path.join(self.tmp, "fixture.csv")
        write_csv(self.csv_path, FIXTURE)

    def test_cli_flow(self):
        r = run_cli(self.tmp, "requests", "import", "--csv",
                    self.csv_path, "--source", "fixture")
        self.assertIn("imported 4 records", r.stdout)
        r = run_cli(self.tmp, "requests", "summary")
        self.assertIn("300 requests", r.stdout)
        self.assertIn("source: fixture", r.stdout)
        r = run_cli(self.tmp, "requests", "flags")
        self.assertIn("disclosure_rate_outlier", r.stdout)
        self.assertIn("accounts_per_request_outlier", r.stdout)
        self.assertIn("audit run recorded", r.stdout)
        self.assertTrue(os.path.exists(
            os.path.join(self.tmp, "request_audit_log.json")))

    def test_cli_malformed_import_reports_error(self):
        bad = os.path.join(self.tmp, "bad.csv")
        write_csv(bad, [["2025-H1", "Criminal", "Alpha", "many", 200,
                         5, 15, 30, 50]])
        r = run_cli(self.tmp, "requests", "import", "--csv", bad)
        self.assertIn("error:", r.stdout)
        r = run_cli(self.tmp, "requests", "summary")
        self.assertIn("records: 0 counted", r.stdout)

    def test_bundled_sample_imports_and_raises_one_flag(self):
        r = run_cli(self.tmp, "requests", "import", "--csv", SAMPLE,
                    "--source", "sample")
        self.assertIn("imported 20 records", r.stdout)
        r = run_cli(self.tmp, "requests", "summary")
        self.assertIn("records: 16 counted, 4 published-total rows "
                      "excluded", r.stdout)
        r = run_cli(self.tmp, "requests", "flags")
        flag_lines = [ln for ln in r.stdout.splitlines()
                      if ln.startswith("FLAG ")]
        self.assertEqual(len(flag_lines), 1)
        self.assertIn("Brazil", flag_lines[0])
        self.assertIn("disclosure_rate_outlier", flag_lines[0])


if __name__ == "__main__":
    unittest.main()
