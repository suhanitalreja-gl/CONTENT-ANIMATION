"""Stage 1.1: read one week's row from the Excel file into WeekInputs."""

import json
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from pipeline.core.config import load_config
from pipeline.core.files import week_dir, write_text
from pipeline.core.logging import log_event, logged_node
from pipeline.core.state import PipelineState, WeekInputs
from pipeline.phase1_knowledge.utils import parse_week_cell

REQUIRED = ["week", "learning_outcomes", "conceptual_topics", "tools", "seed_material"]


def _cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    return str(value).strip()


def _program_name(excel_path: Path, sheet_title: str, row: dict[str, str], cfg: dict) -> str:
    source = cfg.get("program_name", {}) or {}
    kind = source.get("type", "filename")
    if kind == "sheet":
        return sheet_title
    if kind == "column":
        col = (source.get("column") or "").strip().lower()
        if not row.get(col):
            raise ValueError(f"Program name column {source.get('column')!r} is empty or missing")
        return row[col]
    return excel_path.stem


def read_week_row(excel_path: str | Path, week: int, cfg: dict) -> WeekInputs:
    excel_path = Path(excel_path)
    xcfg = cfg["excel"]
    wb = load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb[xcfg["sheet"]] if xcfg.get("sheet") else wb.active
    rows = list(ws.iter_rows(values_only=True))
    header_idx = xcfg.get("header_row", 1) - 1
    headers = [_cell_text(h).lower() for h in rows[header_idx]]

    columns = {field: heading.lower() for field, heading in xcfg["columns"].items()}
    missing_cols = [columns[f] for f in REQUIRED if columns[f] not in headers]
    if missing_cols:
        raise ValueError(f"Excel headings not found: {missing_cols}. Found: {headers}")

    for raw in rows[header_idx + 1:]:
        row = {headers[i]: _cell_text(v) for i, v in enumerate(raw) if i < len(headers)}
        if not row.get(columns["week"]):
            continue
        number, name = parse_week_cell(row[columns["week"]])
        if number != week:
            continue

        def get(field: str) -> str:
            return row.get(columns[field], "") if columns.get(field) else ""

        empty = [xcfg["columns"][f] for f in REQUIRED if not get(f)]
        if empty:
            raise ValueError(f"Week {week} row has empty required cells: {empty}")
        defaults = xcfg.get("defaults", {})
        return WeekInputs(
            program_name=_program_name(excel_path, ws.title, row, cfg),
            week_number=number,
            week_name=name or f"Week {number}",
            week_label=row[columns["week"]],
            learning_outcomes=get("learning_outcomes"),
            conceptual_topics=get("conceptual_topics"),
            tools=get("tools"),
            seed_material=get("seed_material"),
            today=get("today") or date.today().isoformat(),
            product_window=get("product_window") or defaults.get("product_window", "six months"),
        )
    raise ValueError(f"No row for week {week} in {excel_path.name}")


@logged_node("intake")
def intake_node(state: PipelineState) -> dict:
    cfg = load_config()
    inputs = read_week_row(state.excel_path, state.week, cfg)
    out = week_dir(cfg.get("output_root", "."), inputs.program_name, inputs.week_number, inputs.week_name)
    log_path = str(out / "logs" / f"{state.run_id}.jsonl")
    write_text(out / "inputs.json", json.dumps(inputs.model_dump(), indent=2, ensure_ascii=False))
    log_event(log_path, "intake", "inputs", "ok", program=inputs.program_name, week=inputs.week_number)
    return {"inputs": inputs, "out_dir": str(out), "log_path": log_path}
