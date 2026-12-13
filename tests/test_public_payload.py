import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_public_payload as b
from normalization_utils import parse_date_like
from verify_public_endpoint import assert_kpi_dates_not_older, assert_source_dates_not_older


class PublicPayloadTests(unittest.TestCase):
    def test_calendar_dates(self):
        for date in ["2026-12-01", "2026-12-01 00:00:00", "01/12/2026", "1 dicembre 2026"]:
            self.assertEqual(parse_date_like(date), "2026-12-01")
        self.assertEqual(parse_date_like("2026-02-29"), "")

    def test_securities(self):
        frame = pd.DataFrame([
            ["2026-08-31", "2027-01-10", "2026-01-01", "IT0000000000", 40],
            ["2026-09-30", "2026-09-30", "2026-01-01", "IT0000000001", 10],
            ["2026-09-30", "2026-12-01", "2026-01-01", "IT0000000002 (3)", 12],
            ["2026-09-30", "2026-12-01", "2026-01-01", "IT0000000002", 12],
            ["2026-09-30", "2027-01-01", "2026-01-01", "IT0000000003", 15],
            ["2026-09-30", "2027-01-01", "2026-11-01", "IT0000000004", 14],
            ["2026-09-30", "2027-01-01", "2026-01-01", "SURE", 13],
            ["2026-09-30", "2032-01-01", "2026-01-01", "NGEU ago.2021/set.2051", 15],
            ["2026-09-30", "2026-12-01", "", "IT0000000002", 1],
        ], columns=["snapshot_date", "maturity_date", "issue_date", "security_id", "amount_eur_revalued"])
        frame["currency"] = ["EUR"] * 4 + ["USD"] + ["EUR"] * 3 + ["14"]
        rows, date = b.outstanding_securities(frame)
        self.assertEqual(date, "2026-09-30")
        self.assertEqual(rows["maturity_quarter"].tolist(), ["Q4", "Q1"])
        self.assertEqual(rows["amount_eur_revalued_num"].sum(), 27)
        self.assertEqual(rows["security_id"].tolist(), ["IT0000000002", "IT0000000003"])
        frame.loc[2, "amount_eur_revalued"] = 20
        with self.assertRaises(ValueError):
            b.outstanding_securities(frame)

    def test_composition(self):
        def series(code, value):
            return dict(series_id=code, label=code, official_label=code,
                        points=[b.point_from_value("2026-08-31", value)])

        key = "debt_by_instrument"
        codes = b.COMPOSITION_CODES[key]
        self.assertIn(b.EU_LOANS_CODE, codes)
        self.assertFalse(any(".F2PO." in c for c in codes))
        rows = [series(c, v) for c, v in zip(codes, [10, 5, 10, 65, 5, 5])]
        stock = series(b.TOTAL_DEBT_CODE, 100)
        stock["points"].append(b.point_from_value("2026-09-30", 105))
        result = b.latest_composition([stock] + rows, key)
        self.assertEqual(sum(r["share_percent"] for r in result), 100)
        self.assertEqual({r["date"] for r in result}, {"2026-08-31"})
        with self.assertRaises(ValueError):
            b.latest_composition([stock] + rows[:-1], key)
        rows[0]["points"][0][1] = 20
        with self.assertRaises(ValueError):
            b.latest_composition([stock] + rows, key)

    def test_non_monetary_units(self):
        for code, unit in [(b.DEBT_TO_GDP_CODE, "percent_gdp"), (b.AVERAGE_LIFE_CODE, "years")]:
            series = b.normalize_units(dict(series_id=code, points=[["2025-12-31", 7.9, 0.008]],
                                          latest_value_mln_eur=7.9, latest_value_bln_eur=0.008))
            self.assertEqual(series["latest_value_" + unit], 7.9)
            self.assertNotIn("latest_value_bln_eur", series)
            self.assertEqual(len(series["points"][0]), 2)

    def test_public_dates_required(self):
        with self.assertRaises(AssertionError):
            assert_kpi_dates_not_older({"kpis": [{"id": "total_debt", "date": "2026-09-30"}]}, {})
        with self.assertRaises(AssertionError):
            assert_source_dates_not_older({"meta": {"latest_bankitalia_date": "2026-09-30"}}, {})
