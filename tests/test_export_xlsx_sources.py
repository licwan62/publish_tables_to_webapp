from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.export_xlsx_sources import (
    normalize_match_rows,
    normalize_size_reference,
    rounded_integer,
    write_match_payloads,
)
from tools.migrate_generated_data import compact_existing_record, load_existing_records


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

    def test_auto_margin_fills_only_when_final_and_auto_size_match(self) -> None:
        records = normalize_match_rows(
            "ALL",
            [
                {
                    "MAKE": "Audi",
                    "MODEL": "A4",
                    "L-MM": "4700",
                    "自动尺码": "2XL",
                    "确认尺码": "2XL",
                    "自动长度余量": "279.4",
                    "长度余量": "",
                },
                {
                    "MAKE": "Audi",
                    "MODEL": "A5",
                    "L-MM": "4700",
                    "自动尺码": "2XL",
                    "确认尺码": "3XL",
                    "自动长度余量": "279.4",
                    "长度余量": "",
                },
            ],
        )

        self.assertEqual(records[0]["values"]["长度余量"], "279")
        self.assertFalse(records[1]["values"].get("长度余量"))

    def test_auto_size_is_used_when_no_confirmed_size_column_exists(self) -> None:
        [record] = normalize_match_rows(
            "新分析0831",
            [
                {
                    "MAKE": "Acura",
                    "MODEL": "ADX",
                    "自动尺码": "YL",
                    "自动长度余量": "131",
                    "销量合计": "40,266",
                }
            ],
        )

        self.assertEqual(record["size"], "YL")
        self.assertEqual(record["values"]["SIZE"], "YL")
        self.assertEqual(record["values"]["长度余量"], "131")
        self.assertEqual(record["values"]["销量合计"], "40266")

    def test_missing_sales_total_is_exported_as_an_empty_value(self) -> None:
        [record] = normalize_match_rows("TM", [{"MAKE": "Ford", "MODEL": "F-150"}])

        self.assertIn("销量合计", record["values"])
        self.assertEqual(record["values"]["销量合计"], "")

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

    def test_match_payload_is_split_into_content_addressed_make_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "size-match.json"
            sources = [
                {
                    "name": "ALL",
                    "label": "全尺码匹配表",
                    "sheet": "全尺码匹配表",
                    "columns": ["MODEL", "L-MM", "SIZE"],
                    "records": [
                        {"make": "Acura", "values": {"MODEL": "ADX", "L-MM": "4719", "SIZE": "YL"}},
                        {"make": "ACURA", "values": {"MODEL": "TLX", "L-MM": "4943", "SIZE": "2XL"}},
                        {"make": "Audi", "values": {"MODEL": "A4", "L-MM": "4762", "SIZE": "2XL"}},
                    ],
                },
                {
                    "name": "TM-拆分",
                    "label": "TM-拆分尺码匹配",
                    "sheet": "TM-拆分尺码匹配",
                    "columns": ["MODEL", "L-MM", "SIZE"],
                    "records": [{"make": "Ford", "values": {"MODEL": "F-150", "L-MM": "5900", "SIZE": "T1"}}],
                },
            ]

            manifest = write_match_payloads(output, ["MODEL", "L-MM", "SIZE"], sources)

            self.assertEqual(manifest["format_version"], 3)
            self.assertNotIn("records", manifest["sources"][0])
            self.assertNotIn("records_path", manifest["sources"][0])
            self.assertEqual(manifest["sources"][0]["record_count"], 3)
            self.assertEqual([group["make"] for group in manifest["sources"][0]["make_groups"]], ["Acura", "Audi"])
            self.assertEqual(manifest["sources"][0]["make_groups"][0]["record_count"], 2)
            for source in manifest["sources"]:
                shard_total = 0
                for group in source["make_groups"]:
                    self.assertRegex(group["records_path"], r"-[0-9a-f]{12}\.json$")
                    split_payload = json.loads((output.parent / group["records_path"]).read_text(encoding="utf-8"))
                    self.assertEqual(split_payload["make"], group["make"])
                    self.assertEqual(len(split_payload["records"]), group["record_count"])
                    shard_total += group["record_count"]
                self.assertEqual(shard_total, source["record_count"])

    def test_legacy_record_compaction_keeps_search_fields_and_fills_safe_margin(self) -> None:
        compact = compact_existing_record(
            {
                "make": "Audi",
                "model": "A4",
                "year": "2020",
                "years": [2020],
                "construct": "Wagon",
                "cab": "",
                "bed": "",
                "type": "Wagon",
                "size": "2XL",
                "values": {"自动尺码": "2XL", "确认尺码": "2XL", "自动长度余量": "279", "长度余量": ""},
                "searchText": "redundant generated search text",
                "directory": "ALL",
            }
        )

        self.assertEqual(compact["values"]["长度余量"], "279")
        self.assertNotIn("searchText", compact)
        self.assertNotIn("directory", compact)

    def test_migration_reads_existing_source_shards(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shard_path = root / "size-match-001-all.json"
            shard_path.write_text(
                json.dumps({"name": "ALL", "records": [{"make": "Acura", "values": {"MODEL": "ADX"}}]}),
                encoding="utf-8",
            )
            records = load_existing_records(
                root / "size-match.json",
                {"name": "ALL", "records_path": shard_path.name},
            )
            self.assertEqual(records[0]["make"], "Acura")


if __name__ == "__main__":
    unittest.main()
