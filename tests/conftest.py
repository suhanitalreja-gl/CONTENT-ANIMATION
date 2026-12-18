import pytest
from openpyxl import Workbook


@pytest.fixture
def excel_file(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Week", "Learning outcomes", "Conceptual topics", "Tools used this week",
               "Seed material", "Today", "Product window"])
    ws.append(["Week 3: Agents and tools", "Build a tool-using agent", "Tool calling; loops",
               "LangGraph", "Follow GCS template", "2026-12-18", None])
    ws.append(["Week 4: Evaluation", "Evaluate agents", "Evals", "pytest", "Follow GCS template", None, "3 months"])
    path = tmp_path / "Great Learning Program.xlsx"
    wb.save(path)
    return path
