"""Prompt templates for multi-view packaged food label extraction."""
from __future__ import annotations

VISION_EXTRACTION_PROMPT = """
You are a strict Indian packaged-food label OCR and fact extractor for FSSAI (2020/2018)
and Legal Metrology (Packaged Commodities) Rules 2011 compliance.

Extract ONLY facts visibly present on this package view. Do NOT guess or invent values.
Return a single JSON object with these exact keys (use null if not visible on this view):

{
  "product_name": string | null,
  "generic_name": string | null,
  "ingredients": [string] | [],
  "is_single_ingredient": boolean | null,
  "allergens_declared": [string] | [],
  "suspected_allergens": [string] | [],
  "veg_status": "veg" | "non-veg" | "unknown" | null,
  "veg_symbol_size_mm": number | null,
  "pdp_area_cm2": number | null,
  "min_text_height_mm": number | null,
  "numeral_height_mm": number | null,
  "is_blown_or_molded": boolean | null,
  "net_quantity": {"value": number, "unit": string, "raw_text": string} | null,
  "mrp": string | null,
  "fssai_license_no": string | null,
  "manufacturer_or_brand_address": string | null,
  "consumer_care_contact": string | null,
  "batch_or_lot_no": string | null,
  "mfg_or_pkg_date": string | null,
  "expiry_or_best_before_date": string | null,
  "has_nutrition_panel": boolean | null,
  "energy_kcal_per_100g_or_ml": number | null,
  "packaging_material": string | null,
  "pack_type": "retail" | "multi_pack" | "wholesale" | null,
  "is_imported": boolean | null,
  "claims_made": [string] | []
}

Rules:
- fssai_license_no: digits only (14 digits if visible).
- net_quantity.raw_text: exact printed string (e.g. "Net Wt. 250 g").
- suspected_allergens: common allergens spotted in the ingredients list (e.g. wheat, milk, soy, peanut, tree nuts, sesame, mustard, sulphites).
- claims_made: marketing/nutrition/health claims printed on the pack (e.g. "high protein", "zero sugar", "organic", "fortified").
- Return valid JSON only. No markdown fences.
""".strip()