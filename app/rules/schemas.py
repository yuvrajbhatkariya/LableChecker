"""Pydantic schemas for structured label inputs and deterministic rule verdicts."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class VerdictStatus(str, Enum):
    """Deterministic evaluation outcome for a single obligation."""

    PASS = "PASS"
    FAIL = "FAIL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class VegStatus(str, Enum):
    """Food dietary mark status on package."""

    VEG = "veg"
    NON_VEG = "non_veg"
    NONE = "none"


class ContainerType(str, Enum):
    """Package/container printing or forming method."""

    NORMAL = "normal"
    BLOWN_MOULDED_PERFORATED = "blown_moulded_perforated"


class LabelFacts(BaseModel):
    """Normalized label attributes extracted from package views or test fixtures."""

    product_name: str | None = None
    is_single_ingredient: bool = False
    ingredients: list[str] = Field(default_factory=list)
    allergens_declared: list[str] = Field(default_factory=list)
    suspected_allergens: list[str] = Field(default_factory=list)

    veg_status: VegStatus = VegStatus.NONE
    veg_symbol_size_mm: float | None = None
    fssai_license_no: str | None = None
    manufacturer_or_brand_address: str | None = None
    batch_or_lot_no: str | None = None
    mfg_or_pkg_date: str | None = None
    expiry_or_best_before_date: str | None = None
    shelf_life_days: int | None = None

    package_surface_area_cm2: float | None = None
    pdp_area_cm2: float | None = None
    min_text_height_mm: float | None = None
    container_type: ContainerType = ContainerType.NORMAL

    has_nutrition_panel: bool = False
    energy_kcal_per_100g_or_ml: float | None = None
    protein_g: float | None = None
    carbohydrate_g: float | None = None
    fat_g: float | None = None
    exempt_nutrition_category: bool = False


class ClauseRef(BaseModel):
    """Database clause reference attached to a rule verdict."""

    clause_id: int | None = None
    document_sha256: str
    cite: str
    verification_status: str = "native_verified"


class RuleEvaluationResult(BaseModel):
    """Outcome of evaluating one deterministic obligation."""

    rule_code: str
    title: str
    status: VerdictStatus
    reason: str
    citation: ClauseRef
    unverified_clause_warning: bool = False


class ComplianceReport(BaseModel):
    """Aggregated compliance evaluation result for a product inspection."""

    overall_status: Literal["COMPLIANT", "NON_COMPLIANT", "NEEDS_REVIEW"]
    results: list[RuleEvaluationResult]
    passed_count: int
    failed_count: int
    needs_review_count: int