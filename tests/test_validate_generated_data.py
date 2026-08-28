from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.validate_generated_data import validate_generated_data


class GeneratedDataValidationTests(unittest.TestCase):
    def make_site(self, root: Path, *, dimension: str = "L-MM") -> None:
        (root / "config").mkdir(parents=True)
        (root / "data" / "generated").mkdir(parents=True)
        (root / "config" / "size-chart-view.yaml").write_text(
            """excel_source:
  match_data_path: data/generated/size-match.json
match_sources:
  - name: ALL
    columns: MODEL,L-MM,W-MM,H-MM,SIZE
size_reference:
  data_path: data/generated/size-ref.json
""",
            encoding="utf-8",
        )
        split_name = "size-match-001-all-001-acura-a1b2c3d4e5f6.json"
        manifest = {
            "format_version": 3,
            "columns": ["MODEL", "L-MM", "W-MM", "H-MM", "SIZE"],
            "sources": [
                {
                    "name": "ALL",
                    "columns": ["MODEL", "L-MM", "W-MM", "H-MM", "SIZE"],
                    "record_count": 1,
                    "make_groups": [
                        {"make": "Acura", "records_path": split_name, "record_count": 1}
                    ],
                }
            ],
        }
        source = {
            "name": "ALL",
            "make": "Acura",
            "columns": manifest["columns"],
            "records": [
                {
                    "values": {
                        "MODEL": "ADX",
                        dimension: "4719",
                        "W-MM": "1842",
                        "H-MM": "1621",
                        "SIZE": "YL",
                    }
                }
            ],
        }
        reference = {
            "headers": ["型号", "长_mm", "宽_mm", "高_mm"],
            "rows": [{"型号": "YL", "长_mm": "5000", "宽_mm": "2000", "高_mm": "1800"}],
        }
        (root / "data" / "generated" / "size-match.json").write_text(json.dumps(manifest), encoding="utf-8")
        (root / "data" / "generated" / split_name).write_text(json.dumps(source), encoding="utf-8")
        (root / "data" / "generated" / "size-ref.json").write_text(json.dumps(reference), encoding="utf-8")

    def test_accepts_split_payload_matching_the_view_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_site(root)
            summary = validate_generated_data(root)
            self.assertEqual(summary, {"sources": 1, "records": 1, "reference_rows": 1})

    def test_rejects_old_dimension_fields_when_config_requires_mm(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.make_site(root, dimension="L-IN")
            with self.assertRaisesRegex(ValueError, "L-MM"):
                validate_generated_data(root)


if __name__ == "__main__":
    unittest.main()
