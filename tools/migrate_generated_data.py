from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    from .export_xlsx_sources import clean, parse_yaml_config, write_json, write_match_payloads
except ImportError:  # Direct script execution adds tools/ rather than the repository root to sys.path.
    from export_xlsx_sources import clean, parse_yaml_config, write_json, write_match_payloads


ROOT = Path(__file__).resolve().parents[1]
COMPACT_RECORD_FIELDS = ("make", "model", "year", "years", "construct", "cab", "bed", "type", "size", "values")


def compact_existing_record(record: dict[str, Any]) -> dict[str, Any]:
    compact = {key: record.get(key) for key in COMPACT_RECORD_FIELDS if key in record}
    values = dict(compact.get("values") or {})
    final_size = clean(values.get("确认尺码") or compact.get("size"))
    auto_size = clean(values.get("自动尺码"))
    auto_margin = clean(values.get("自动长度余量"))
    if not clean(values.get("长度余量")) and final_size and final_size == auto_size and auto_margin:
        values["长度余量"] = auto_margin
    compact["values"] = values
    return compact


def load_existing_records(manifest_path: Path, source: dict[str, Any]) -> list[dict[str, Any]]:
    inline_records = source.get("records") or []
    if inline_records:
        return inline_records
    records_paths = []
    if source.get("records_path"):
        records_paths.append(str(source["records_path"]))
    records_paths.extend(
        str(group["records_path"])
        for group in source.get("make_groups") or []
        if isinstance(group, dict) and group.get("records_path")
    )
    records: list[dict[str, Any]] = []
    for records_path in records_paths:
        payload = json.loads((manifest_path.parent / records_path).read_text(encoding="utf-8"))
        records.extend(payload.get("records") or [])
    return records


def migrate_match_data(input_path: Path, output_path: Path, config_path: Path) -> dict[str, Any]:
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    config = parse_yaml_config(config_path)
    configured_sources = {
        str(source["name"]): source
        for source in config.get("match_sources") or []
    }
    migrated_sources: list[dict[str, Any]] = []
    all_columns: list[str] = []
    for source in payload.get("sources") or []:
        name = str(source.get("name") or "")
        configured = configured_sources.get(name)
        if not configured:
            continue
        columns = [column.strip() for column in str(configured.get("columns") or "").split(",") if column.strip()]
        for column in columns:
            if column not in all_columns:
                all_columns.append(column)
        migrated_sources.append(
            {
                "name": name,
                "label": configured.get("label", source.get("label", name)),
                "sheet": configured.get("sheet", source.get("sheet", name)),
                "columns": columns,
                "records": [compact_existing_record(record) for record in load_existing_records(input_path, source)],
            }
        )
    missing = [name for name in configured_sources if name not in {source["name"] for source in migrated_sources}]
    if missing:
        raise ValueError(f"input JSON is missing configured sources: {missing}")
    return write_match_payloads(output_path, all_columns, migrated_sources)


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate a legacy monolithic match JSON into lazy source-and-make shards.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "generated" / "size-match.json")
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "size-chart-view.yaml")
    parser.add_argument("--reference-input", type=Path)
    parser.add_argument("--reference-output", type=Path, default=ROOT / "data" / "generated" / "size-ref.json")
    args = parser.parse_args()

    manifest = migrate_match_data(args.input.resolve(), args.output.resolve(), args.config.resolve())
    if args.reference_input:
        reference = json.loads(args.reference_input.resolve().read_text(encoding="utf-8"))
        write_json(args.reference_output.resolve(), reference)
    print(
        f"Migrated {sum(int(source['record_count']) for source in manifest['sources'])} records "
        f"into {sum(len(source.get('make_groups') or []) for source in manifest['sources'])} make shards."
    )


if __name__ == "__main__":
    main()
