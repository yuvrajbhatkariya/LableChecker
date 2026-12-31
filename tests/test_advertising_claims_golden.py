import json
import subprocess
import sys
from pathlib import Path
import pytest

PDF_PATH = Path("FoodLaws/FssaiAdverticingClaimsCompendium2018.pdf")

@pytest.mark.skipif(not PDF_PATH.exists(), reason="Advertising & Claims Compendium PDF not present")
def test_advertising_claims_compendium_golden(tmp_path: Path) -> None:
    clauses_out = tmp_path / "clauses.json"
    pages_out = tmp_path / "pages.json"
    assets_out = tmp_path / "assets"
    cmd = [sys.executable, "-m", "scripts.ingest_pdf", str(PDF_PATH), "--clauses-json", str(clauses_out), "--json", str(pages_out), "--asset-dir", str(assets_out), "--validate"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"ingest_pdf failed:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}"
    clauses = json.loads(clauses_out.read_text(encoding="utf-8"))
    assert len(clauses) == 123
    schedules = [(c["cite"], c["page_start"]) for c in clauses if c.get("level") == "schedule"]
    assert schedules == [("Schedule I", 7), ("Schedule II", 10), ("Schedule IIA", 10), ("Schedule III", 12), ("Schedule IV", 13), ("Schedule V", 13)]
    sched1_tbl = next(c for c in clauses if c.get("cite") == "Schedule I [Table 1]")
    assert sched1_tbl["page_start"] == 7 and sched1_tbl["page_end"] == 9
    assert len(sched1_tbl.get("rows") or []) == 31 and len(sched1_tbl.get("headers") or []) == 4
    assert any(c.get("cite") == "12(1)(vi) [dup 2]" and c.get("page_start") == 6 for c in clauses)
