"""Regression and golden tests for Legal Metrology (Packaged Commodities) Rules, 2011."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.ingestion.hierarchy import flatten, parse
from app.ingestion.page_router import _split_markdown_tables
from scripts.validate_clauses import validate

LM_CLAUSES = Path("build/lm2011/parsed_clauses.json")
LM_PAGES = Path("build/lm2011/page_routing.json")


def test_clause_i_after_h_ii_is_alpha_sibling() -> None:
    blocks = [
        {
            "page": 39,
            "text": (
                "2. Definitions:-\n"
                '(h) "principal display panel" means:-\n'
                "(i) all information at one place; or\n"
                "(ii) pre-printed information at one place;\n"
                '(i) "quantity" means weight, measure or number;\n'
                '(j) "retail dealer" means a dealer.\n'
            ),
        }
    ]
    cites = [r["cite"] for r in flatten(parse(blocks))]
    assert "2(h)(i)" in cites
    assert "2(h)(ii)" in cites
    assert "2(i)" in cites
    assert cites.count("2(h)(i)") == 1


def test_proviso_upper_alpha_siblings_b_and_c_do_not_nest_under_a_ii() -> None:
    blocks = [
        {
            "page": 45,
            "text": (
                "CHAPTER II\n"
                "6. Declarations.- (1) Every package shall bear-\n"
                "(g) such other matter:\n"
                "Provided that --\n"
                "(A) no declaration as to month and year on--\n"
                "(i) bidi;\n"
                "(ii) LPG cylinder;\n"
                "(B) packaging material not exhausted;\n"
                "(C) no declaration as to retail sale price on\n"
                "(i) bidi;\n"
                "(ii) LPG cylinder.\n"
            ),
        }
    ]
    cites = [r["cite"] for r in flatten(parse(blocks))]
    assert "6(1)(g) proviso 1(A)(i)" in cites
    assert "6(1)(g) proviso 1(B)" in cites
    assert "6(1)(g) proviso 1(C)(i)" in cites
    assert cites.count("6(1)(g) proviso 1(A)(i)") == 1


def test_wrapped_crossref_subrule_does_not_create_duplicate_subrule() -> None:
    blocks = [
        {
            "page": 69,
            "text": (
                "CHAPTER VI\n"
                "28. Registration of shorter address.-\n"
                "(1) It shall be lawful to apply in addition to the address referred to in sub-rule\n"
                "(2) of rule 27.\n"
                "(2) The Director may register such shorter address.\n"
            ),
        }
    ]
    records = flatten(parse(blocks))
    cites = [r["cite"] for r in records]
    assert cites.count("28(2)") == 1
    r1 = next(r for r in records if r["cite"] == "28(1)")
    assert "sub-rule (2) of rule 27." in r1["text"]


def test_ordinal_schedules_and_sequential_parts() -> None:
    blocks = [
        {
            "page": 72,
            "text": (
                "34. Repeal and savings.- (1) Repealed.\n"
                "THE FIRST SCHEDULE\n"
                "[See Rule 2(e)]\n"
                "1. Maximum permissible errors.\n"
                "THE SIXTH SCHEDULE\n"
                "(See Rule 19)\n"
                "1. Equipments required- (1) The Director shall be provided.\n"
                "2. Working standards.-(1) Ordinarily working standards.\n"
                "3. (1) If empty tare packages are available.\n"
                "4. Determination of liquid contents.-(1) If specific gravity.\n"
                "5. Verification of length.-(1) The sample shall be selected.\n"
                "6. Verification of commodities packed by number.- The Director shall take packages.\n"
                "7. Checking of other declarations.- (1) The declarations made.\n"
            ),
        }
    ]
    records = flatten(parse(blocks))
    scheds = [r["cite"] for r in records if r["level"] == "schedule"]
    vi_parts = [r["cite"] for r in records if r["cite"].startswith("Schedule VI.") and r["level"] == "schedule_section"]
    assert scheds == ["Schedule I", "Schedule VI"]
    assert vi_parts == [
        "Schedule VI.1",
        "Schedule VI.2",
        "Schedule VI.3",
        "Schedule VI.4",
        "Schedule VI.5",
        "Schedule VI.6",
        "Schedule VI.7",
    ]


def test_split_markdown_tables_joins_wrapped_rows_and_unpiped_headers() -> None:
    sample = (
        "Sl. No. | Quantity Declared | Error\n"
        ":--- | :--- | :---\n"
        "| (i) | in units of length | 2% up to 10m and\n"
        "1% thereafter. |\n"
        "(ii) | by number | 2% of declared quantity.\n"
    )
    prose, tables = _split_markdown_tables(sample, page_number=73)
    assert "|" not in prose
    assert len(tables) == 1
    assert len(tables[0]["rows"]) == 3
    assert "1% thereafter." in tables[0]["rows"][1][2]


@pytest.mark.skipif(not LM_CLAUSES.is_file() or not LM_PAGES.is_file(), reason="LM 2011 build not present")
def test_lm2011_golden_build() -> None:
    clauses = json.loads(LM_CLAUSES.read_text(encoding="utf-8"))
    pages = json.loads(LM_PAGES.read_text(encoding="utf-8"))
    by_cite = {r["cite"]: r for r in clauses}

    assert validate(clauses, pages, rule_range=(1, 34), n_schedules=7) == []
    assert "ten gram" in by_cite["26(a)"]["text"].casefold()
    assert "2(i)" in by_cite
    assert "Schedule VI.6" in by_cite
    assert "8(2) [Table 1]" not in by_cite
    assert any(
        r["kind"] == "table" and str(r.get("parent_cite", "")).startswith("7")
        for r in clauses
    )

    sched2_tables = [
        r for r in clauses
        if r.get("kind") == "table" and str(r.get("parent_cite", "")).startswith("Schedule II")
    ]
    all_rows = [row for tbl in sched2_tables for row in (tbl.get("rows") or [])]
    flat_text = "\n".join(" ".join(str(c or "") for c in row) for row in all_rows)
    assert "Baby food" in flat_text
    assert "Mineral water and drinking water" in flat_text
    assert "litre, 3 litre, 4 litre and 5 litre." in flat_text