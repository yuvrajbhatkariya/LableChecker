"""Coverage and integrity validator for parsed regulatory clauses."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


def validate(
    clauses: list[dict[str, Any]],
    pages: list[dict[str, Any]],
    *,
    rule_range: tuple[int, int] | None = None,
    n_schedules: int | None = None,
) -> list[str]:
    """Return a list of validation errors; empty list means clean."""
    errs: list[str] = []

    rules = [r for r in clauses if r.get("level") == "rule"]
    nums = sorted(
        {
            int(m.group())
            for r in rules
            if (m := re.match(r"^\d+", str(r.get("cite", ""))))
        }
    )
    if nums:
        missing = [n for n in range(nums[0], nums[-1] + 1) if n not in nums]
        if missing:
            errs.append(f"missing rule numbers: {missing}")
        if rule_range and (nums[0], nums[-1]) != rule_range:
            errs.append(f"rule range {nums[0]}-{nums[-1]} != {rule_range}")

    scheds = [r for r in clauses if r.get("level") == "schedule"]
    if n_schedules is not None and len(scheds) != n_schedules:
        errs.append(f"{len(scheds)} schedules, expected {n_schedules}")

    dupes = [
        key
        for key, count in Counter(
            (r.get("cite"), r.get("page_start")) for r in clauses
        ).items()
        if count > 1
    ]
    if dupes:
        errs.append(f"duplicate (cite, page_start): {dupes}")

    all_cites = {str(r.get("cite", "")) for r in clauses}
    empty_leaf_rules = [
        r["cite"]
        for r in rules
        if not (r.get("text") or "").strip()
        and not any(
            c.startswith(f"{r['cite']}(") or c.startswith(f"{r['cite']} ")
            for c in all_cites
        )
    ]
    if empty_leaf_rules:
        errs.append(f"empty leaf rules: {empty_leaf_rules}")

    bad_pages = [
        p["page"]
        for p in pages
        if p.get("kind") in {"ocr_review", "ocr_failed", "mixed_review", "garbled"}
    ]
    if bad_pages:
        errs.append(f"pages excluded from parse: {bad_pages}")

    flagged = [
        r["cite"]
        for r in clauses
        if re.search(
            r"\[ILLEGIBLE\]|\\text\{|\$[^$]+\$",
            json.dumps(r, ensure_ascii=False),
        )
    ]
    if flagged:
        errs.append(f"illegible/LaTeX markers in: {flagged}")

    leaks = [
        r["cite"]
        for r in clauses
        if r.get("kind") != "table" and "|" in (r.get("text") or "")
    ]
    if leaks:
        errs.append(f"table markup leaked into prose: {leaks}")

    bad_tables = [
        r["cite"]
        for r in clauses
        if r.get("kind") == "table"
        and not str(r.get("parent_cite", "")).startswith("Schedule VII")
        and (
            not r.get("headers")
            or len(r.get("rows") or []) == 0
            or (len(r.get("rows") or []) == 1 and len(r.get("headers") or []) < 4)
        )
    ]
    if bad_tables:
        errs.append(f"degenerate or headerless tables: {bad_tables}")

    return errs


def _parse_range(spec: str | None) -> tuple[int, int] | None:
    if not spec:
        return None
    start_s, end_s = spec.split("-", 1)
    return (int(start_s.strip()), int(end_s.strip()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate parsed_clauses.json against page_routing.json.")
    parser.add_argument("--clauses-json", type=Path, required=True)
    parser.add_argument("--page-json", type=Path, required=True)
    parser.add_argument("--rule-range", default=None, help="Expected rule range, e.g. 1-34")
    parser.add_argument("--expected-schedules", type=int, default=None)
    args = parser.parse_args(argv)

    clauses = json.loads(args.clauses_json.read_text(encoding="utf-8"))
    pages = json.loads(args.page_json.read_text(encoding="utf-8"))
    errs = validate(
        clauses,
        pages,
        rule_range=_parse_range(args.rule_range),
        n_schedules=args.expected_schedules,
    )
    if errs:
        for err in errs:
            print(f"VALIDATION ERROR: {err}")
        return 1
    print(f"VALIDATION PASSED ({len(clauses)} records across {len(pages)} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())