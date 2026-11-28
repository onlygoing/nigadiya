from pathlib import Path

from app.cli import main
from app.service import run_check

ROOT = Path(__file__).resolve().parents[1]
CRITERIA = ROOT / "data" / "examples" / "criteria-demo-01.json"
PACKAGE = ROOT / "data" / "examples" / "DEMO-SET-01"


def test_run_check():
    report = run_check(CRITERIA, PACKAGE)
    assert report.criteria_set_id == "criteria-demo-01"
    assert len(report.rows) == 5


def test_cli_writes_exports(tmp_path):
    json_path = tmp_path / "report.json"
    md_path = tmp_path / "report.md"
    code = main(
        [
            "--criteria", str(CRITERIA),
            "--package", str(PACKAGE),
            "--json", str(json_path),
            "--markdown", str(md_path),
        ]
    )
    assert code == 0
    assert json_path.exists() and md_path.exists()
    assert "Confirm" in md_path.read_text(encoding="utf-8")
