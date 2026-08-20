from __future__ import annotations

import unittest

from tools.export_xlsx_sources import normalize_match_rows, normalize_size_reference, rounded_integer


class MeasurementNormalizationTests(unittest.TestCase):
    def test_rounds_half_up_instead_of_bankers_rounding(self) -> None:
        self.assertEqual(rounded_integer("1840.5"), "1841")
        self.assertEqual(rounded_integer("-1.5"), "-2")

    def test_current_match_rows_are_integer_millimetres(self) -> None:
        [record] = normalize_match_rows(
            "ALL",
            [
                {
                    "MAKE": "Acura",
                    "MODEL": "ADX",
                    "YEAR": "2025-2026",
                    "结构": "SUV",
                    "L-MM": "4719.32",
                    "W-MM": "1841.5",
                    "H-MM": "1620.52",
                    "T-MM": "5082.54",
                    "自动长度余量": "106.7",
                    "确认尺码": "YL",
                    "长度余量": "106.68",
                }
            ],
        )

        self.assertEqual(
            {key: record["values"][key] for key in ("L-MM", "W-MM", "H-MM", "T-MM", "长度余量")},
            {"L-MM": "4719", "W-MM": "1842", "H-MM": "1621", "T-MM": "5083", "长度余量": "107"},
        )

    def test_legacy_match_rows_are_converted_and_legacy_fields_removed(self) -> None:
        [record] = normalize_match_rows(
            "ALL",
            [
                {
                    "MAKE": "Acura",
                    "MODEL": "ADX",
                    "L-IN": "185.8",
                    "W-IN": "72.5",
                    "H-IN": "63.8",
                    "L-CM": "471.932",
                    "W-CM": "184.15",
                    "H-CM": "162.052",
                    "确认尺码": "YL",
                    "长度余量": "4.2",
                }
            ],
        )

        self.assertEqual(record["values"]["L-MM"], "4719")
        self.assertEqual(record["values"]["长度余量"], "107")
        self.assertFalse({"L-IN", "L-CM"} & record["values"].keys())

    def test_size_reference_dimensions_are_exported_as_integer_mm(self) -> None:
        payload = normalize_size_reference(
            ["内部尺码", "长_in", "宽_in", "高_in"],
            [{"内部尺码": "2S", "长_in": "142", "宽_in": "67", "高_in": "62"}],
        )

        self.assertEqual(payload["headers"], ["型号", "长_mm", "宽_mm", "高_mm"])
        self.assertEqual(
            {key: payload["rows"][0][key] for key in ("长_mm", "宽_mm", "高_mm")},
            {"长_mm": "3607", "宽_mm": "1702", "高_mm": "1575"},
        )


if __name__ == "__main__":
    unittest.main()
