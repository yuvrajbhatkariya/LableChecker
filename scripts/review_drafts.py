"""CLI tool to inspect, validate, approve, or retire draft Obligations."""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.db.models import AuditLog, Clause, Obligation
from app.db.session import create_db_engine

KNOWN_FIELDS: set[str] = {
    "product_category",
    "pack_type",
    "is_imported",
    "is_single_ingredient",
    "is_blown_or_molded",
    "pdp_area_cm2",
    "min_text_height_mm",
    "numeral_height_mm",
    "veg_symbol_size_mm",
    "food_name",
    "product_name",
    "generic_name",
    "ingredients",
    "allergens_declared",
    "suspected_allergens",
    "veg_nonveg_status",
    "veg_status",
    "net_quantity",
    "net_quantity.value",
    "net_quantity.unit",
    "net_quantity.unit_kind",
    "net_quantity.base_g_or_ml",
    "net_quantity.raw_text",
    "mrp",
    "fssai_license_number",
    "fssai_license_no",
    "manufacturer_or_brand_address",
    "consumer_care_contact",
    "batch_number",
    "batch_or_lot_no",
    "mfg_or_pkg_date",
    "expiry_or_use_by_date",
    "expiry_or_best_before_date",
    "nutritional_info",
    "has_nutrition_panel",
    "energy_kcal_per_100g_or_ml",
    "packaging_material",
    "country_of_origin",
    "claims_made",
}

ALLOWED_EVALUATORS: set[str] = {
    "presence",
    "enum_in",
    "regex",
    "compare",
    "table_lookup",
    "forbidden_phrases",
}


def _collect_field_warnings(ob: Obligation) -> list[str]:
    """Flag potential schema mismatches in LLM-drafted evaluator params."""
    warnings: list[str] = []
    if ob.evaluator_type not in ALLOWED_EVALUATORS:
        warnings.append(f"Unsupported evaluator_type={ob.evaluator_type!r}")

    params = ob.params if isinstance(ob.params, dict) else {}
    for k in ("field", "field_path", "path", "target_field", "key", "measure"):
        val = params.get(k)
        if isinstance(val, str) and val.strip() and val.strip() not in KNOWN_FIELDS:
            warnings.append(f"params.{k}={val!r} is not in KNOWN_FIELDS")
    return warnings


async def list_drafts(*, limit: int = 20) -> None:
    """Print pending draft obligations and their linked clause context."""
    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            stmt = (
                select(Obligation, Clause)
                .outerjoin(Clause, Clause.id == Obligation.clause_id)
                .where(Obligation.status == "draft")
                .order_by(Obligation.id.asc())
                .limit(limit)
            )
            rows = (await session.execute(stmt)).all()

            if not rows:
                print("No obligations with status='draft'.")
                return

            for ob, clause in rows:
                cite = clause.cite if clause else "N/A"
                clause_preview = ((clause.text or "") if clause else "").replace("\n", " ").strip()[:160]
                warns = _collect_field_warnings(ob)

                print(f"\n[ID={ob.id}] {ob.rule_code} | evaluator={ob.evaluator_type} | cite={cite}")
                print(f"  Title:  {ob.title}")
                print(f"  Params: {json.dumps(ob.params or {}, ensure_ascii=False)}")
                print(f"  App:    {json.dumps(ob.applicability or {}, ensure_ascii=False)}")
                if clause_preview:
                    print(f"  Clause: {clause_preview}...")
                for w in warns:
                    print(f"  WARN:   {w}")
    finally:
        await engine.dispose()


async def set_draft_status(
    *,
    rule_codes: list[str],
    new_status: str,
    actor: str = "yuvraj",
    force: bool = False,
) -> None:
    """Promote ('verified' + active) or retire ('retired' + inactive) draft obligations."""
    normalized = [c.strip().upper() for c in rule_codes if c.strip()]
    if not normalized:
        raise ValueError("Provide at least one rule_code.")

    is_active = new_status == "verified"

    engine = create_db_engine(settings.database_url)
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            stmt = select(Obligation).where(Obligation.rule_code.in_(normalized))
            obs = (await session.execute(stmt)).scalars().all()
            found_codes = {o.rule_code for o in obs}
            missing = [c for c in normalized if c not in found_codes]
            if missing:
                raise RuntimeError(f"Rule codes not found in obligations: {missing}")

            for ob in obs:
                if new_status == "verified":
                    warns = _collect_field_warnings(ob)
                    if warns and not force:
                        raise RuntimeError(
                            f"Refusing to promote {ob.rule_code} due to warnings: {warns}. "
                            "Fix params or pass --force."
                        )

                ob.status = new_status
                ob.is_active = is_active
                session.add(
                    AuditLog(
                        actor=actor,
                        action=f"obligation_{new_status}",
                        entity_type="obligation",
                        entity_id=ob.rule_code,
                        details={"status": new_status, "is_active": is_active},
                    )
                )

            await session.commit()
            print(f"Updated {len(obs)} obligation(s) -> status={new_status!r}, is_active={is_active}.")
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Review and promote or retire draft obligations.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List draft obligations and field warnings.")
    p_list.add_argument("--limit", type=int, default=20)

    p_approve = sub.add_parser("approve", help="Promote draft rule_codes to verified and active.")
    p_approve.add_argument("rule_codes", nargs="+")
    p_approve.add_argument("--actor", type=str, default="yuvraj")
    p_approve.add_argument("--force", action="store_true")

    p_retire = sub.add_parser("retire", help="Mark draft rule_codes as retired and inactive.")
    p_retire.add_argument("rule_codes", nargs="+")
    p_retire.add_argument("--actor", type=str, default="yuvraj")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.command == "list":
        asyncio.run(list_drafts(limit=args.limit))
    elif args.command == "approve":
        asyncio.run(
            set_draft_status(
                rule_codes=args.rule_codes,
                new_status="verified",
                actor=args.actor,
                force=args.force,
            )
        )
    elif args.command == "retire":
        asyncio.run(
            set_draft_status(
                rule_codes=args.rule_codes,
                new_status="retired",
                actor=args.actor,
            )
        )


if __name__ == "__main__":
    main()