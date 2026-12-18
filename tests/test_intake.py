import pytest

from pipeline.core.config import load_config
from pipeline.phase1_knowledge.step1_intake.intake import read_week_row
from pipeline.phase1_knowledge.step2_research.research import build_research_prompt
from pipeline.phase1_knowledge.utils import parse_week_cell


def test_parse_week_cell():
    assert parse_week_cell("Week 3: Agents and tools") == (3, "Agents and tools")
    assert parse_week_cell("12 - Capstone") == (12, "Capstone")
    with pytest.raises(ValueError):
        parse_week_cell("Orientation")


def test_read_week_row_uses_defaults(excel_file):
    inputs = read_week_row(excel_file, 3, load_config())
    assert inputs.program_name == "Great Learning Program"
    assert inputs.week_number == 3 and inputs.week_name == "Agents and tools"
    assert inputs.product_window == "six months"   # default when the cell is empty
    assert inputs.today == "2026-12-18"


def test_read_week_row_other_row_and_missing_week(excel_file):
    assert read_week_row(excel_file, 4, load_config()).product_window == "3 months"
    with pytest.raises(ValueError, match="No row for week 9"):
        read_week_row(excel_file, 9, load_config())


def test_research_prompt_has_all_fields_filled(excel_file):
    inputs = read_week_row(excel_file, 3, load_config())
    prompt = build_research_prompt(inputs)
    assert "{{" not in prompt and "<!--" not in prompt
    assert "Build a tool-using agent" in prompt and "six months" in prompt
