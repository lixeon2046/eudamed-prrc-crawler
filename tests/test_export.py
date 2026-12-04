"""Unit tests for Excel/CSV export (v1.1)."""
import csv
import os
import shutil
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed.export import NO_PRRC, build_rows, export_csv, export_excel  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ACTORS = [
    {"uuid": "a", "srn": "CN-MF-1", "name": "Alpha", "city": "Ningbo",
     "postalZone": "315000", "country": "CN"},
    {"uuid": "b", "srn": "CN-MF-2", "name": "Beta", "city": "Suzhou",
     "postalZone": "215000", "country": "CN"},
    {"uuid": "c", "srn": "CN-MF-3", "name": "Gamma", "city": "Berlin",
     "postalZone": "10115", "country": "DE"},
]
RECORDS = {
    "a": {"uuid": "a", "prrc": [
        {"name": "San Zhang", "telephone": "1", "email": "a@example.com"},
        {"name": "Si Li", "telephone": "2", "email": "b@example.com"},
    ]},
    "b": {"uuid": "b", "prrc": []},
}


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.join(HERE, "_runs", "export_{}_{}".format(os.getpid(), time.time_ns()))
        os.makedirs(self.tmp, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_rows_one_row_per_prrc(self):
        rows = build_rows(RECORDS, ACTORS, with_region=True)
        self.assertEqual(len(rows), 4)
        by_srn = {}
        for row in rows:
            by_srn.setdefault(row["srn"], []).append(row)
        self.assertEqual(len(by_srn["CN-MF-1"]), 2)
        self.assertEqual(by_srn["CN-MF-2"][0]["prrc_name"], NO_PRRC)
        self.assertEqual(by_srn["CN-MF-3"][0]["prrc_name"], "(not fetched)")
        # Germany is not mapped through a Chinese postal prefix.
        self.assertEqual(by_srn["CN-MF-3"][0]["_region"], "Overseas")

    def test_summary_counts_actors_and_persons(self):
        path = os.path.join(self.tmp, "out.xlsx")
        export_excel(RECORDS, ACTORS, path, with_region=True)
        from openpyxl import load_workbook
        workbook = load_workbook(path)
        self.assertIn("Summary 统计", workbook.sheetnames)
        summary = workbook["Summary 统计"]
        values = {row[0]: (row[1], row[2]) for row in summary.iter_rows(min_row=2,
                                                                       values_only=True)}
        self.assertEqual(values["Total 合计"], (3, 2))
        self.assertEqual(values["华东 East China"], (2, 2))
        self.assertEqual(values["境外? Overseas"], (1, 0))

    def test_csv_is_utf8_sig_and_has_headers(self):
        path = os.path.join(self.tmp, "out.csv")
        export_csv(RECORDS, ACTORS, path, with_region=False)
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0][0], "Actor ID / SRN")
        self.assertEqual(len(rows), 1 + 4)

    def test_split_writes_parts(self):
        path = os.path.join(self.tmp, "split.xlsx")
        written = export_excel(RECORDS, ACTORS, path, with_region=True, split_rows=2)
        self.assertEqual(len(written), 2)
        self.assertTrue(written[0].endswith("_part01.xlsx"))
        self.assertTrue(all(os.path.exists(item) for item in written))


if __name__ == "__main__":
    unittest.main()
