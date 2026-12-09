"""Declarative seed definitions for verified FSSAI and Legal Metrology obligations."""
from __future__ import annotations

from datetime import date
from typing import Any

_FOOD_CATEGORIES = ["packaged_food", "dairy", "edible_oil", "infant_food"]

_LM_APPLICABILITY: dict[str, Any] = {
    "all": [
        {"field": "net_quantity.base_g_or_ml", "gt": 10.0},
        {"field": "net_quantity.base_g_or_ml", "lte": 25000.0},
    ]
}

OBLIGATION_DEFINITIONS: list[dict[str, Any]] = [
    # --- FSSAI (Labelling and Display) Regulations, 2020 ---
    {
        "rule_code": "FSSAI_2020_REG_5_1_FOOD_NAME",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(1)",
        "valid_from": date(2020, 11, 17),
        "title": "Name of the Food",
        "description": "Every package of food shall carry the name of the food indicating its true nature.",
        "category": "mandatory_declaration",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "food_name",
            "expected": "True nature / common name of food must be declared (FSSAI Reg 5(1)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    {
        "rule_code": "FSSAI_2020_REG_5_2_INGREDIENTS_LIST",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(2)",
        "valid_from": date(2020, 11, 17),
        "title": "List of Ingredients",
        "description": "List of ingredients in descending order of composition by weight or volume (exempt for single-ingredient foods).",
        "category": "mandatory_declaration",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "ingredients",
            "expected": "List of ingredients must appear on label unless single-ingredient food (FSSAI Reg 5(2)).",
        },
        "applicability": {
            "all": [
                {"field": "product_category", "in": _FOOD_CATEGORIES},
                {
                    "not": {
                        "all": [
                            {"field": "is_single_ingredient", "exists": True},
                            {"field": "is_single_ingredient", "eq": True},
                        ]
                    }
                },
            ]
        },
    },
    {
        "rule_code": "FSSAI_2020_REG_5_3_NUTRITION_INFO",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(3)",
        "valid_from": date(2020, 11, 17),
        "title": "Nutritional Information Panel",
        "description": "Nutritional information per 100g/100ml or per single consumption pack.",
        "category": "nutrition",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "nutritional_info",
            "expected": "Nutritional information (energy, protein, carbohydrate, sugars, fat, sodium) required (FSSAI Reg 5(3)).",
        },
        "applicability": {
            "all": [
                {"field": "product_category", "in": _FOOD_CATEGORIES},
                {
                    "any": [
                        {"field": "pdp_area_cm2", "exists": False},
                        {"field": "pdp_area_cm2", "gte": 100.0},
                    ]
                },
            ]
        },
    },
    {
        "rule_code": "FSSAI_2020_REG_5_4_VEG_NONVEG_SYMBOL",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(4)",
        "valid_from": date(2020, 11, 17),
        "title": "Declaration regarding Veg or Non-Veg",
        "description": "Every package of food shall carry the prescribed Vegetarian or Non-Vegetarian symbol.",
        "category": "symbol",
        "severity": "error",
        "evaluator_type": "enum_in",
        "params": {
            "field": "veg_nonveg_status",
            "allowed": ["veg", "vegetarian", "non-veg", "non_veg", "non-vegetarian"],
            "expected": "Prescribed green Veg or brown Non-Veg symbol must be displayed (FSSAI Reg 5(4)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    {
        "rule_code": "FSSAI_2020_REG_5_8_LOT_BATCH_CODE",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(8)",
        "valid_from": date(2020, 11, 17),
        "title": "Lot / Code / Batch Identification",
        "description": "A batch number, code number, or lot number must be marked on the package.",
        "category": "traceability",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "batch_number",
            "expected": "Lot / Batch / Code number required for traceability (FSSAI Reg 5(8)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    {
        "rule_code": "FSSAI_2020_REG_5_9_DATE_MARKING",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(9)",
        "valid_from": date(2020, 11, 17),
        "title": "Date Marking (Date of Manufacture & Expiry / Use By)",
        "description": "Date of manufacture/packaging and Expiry/Use-By date must be declared.",
        "category": "date_marking",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "expiry_or_use_by_date",
            "expected": "Expiry / Use By date must be declared on the package (FSSAI Reg 5(9)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    {
        "rule_code": "FSSAI_2020_REG_5_11_FSSAI_LICENSE",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "5(11)",
        "valid_from": date(2020, 11, 17),
        "title": "FSSAI Logo and 14-Digit License Number",
        "description": "FSSAI logo and 14-digit license number of brand owner/manufacturer must appear.",
        "category": "licensing",
        "severity": "error",
        "evaluator_type": "regex",
        "params": {
            "field": "fssai_license_number",
            "pattern": r"\d{14}",
            "expected": "Valid 14-digit FSSAI license number (FSSAI Reg 5(11)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    {
        "rule_code": "FSSAI_2020_REG_6_3_PDP_NUMERAL_HEIGHT",
        "doc_title": "FSSAI Labelling and Display Regulations 2020",
        "cite": "6(3)",
        "valid_from": date(2020, 11, 17),
        "title": "FSSAI Minimum Numeral & Letter Height by PDP Area",
        "description": "Height of numerals and letters on PDP must meet Table thresholds based on PDP area.",
        "category": "typography",
        "severity": "warning",
        "evaluator_type": "table_lookup",
        "params": {
            "key": "pdp_area_cm2",
            "measure": "numeral_height_mm",
            "bands": [[100.0, 1.0], [500.0, 2.0], [2500.0, 4.0], [None, 6.0]],
            "operator": ">=",
            "unit": "mm",
            "expected": "FSSAI Reg 6(3): <=100cm²: 1mm; 100-500cm²: 2mm; 500-2500cm²: 4mm; >2500cm²: 6mm.",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
    # --- Legal Metrology (Packaged Commodities) Rules, 2011 ---
    {
        "rule_code": "LM_2011_RULE_6_1_B_GENERIC_NAME",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "6(1)(b)",
        "valid_from": date(2011, 4, 1),
        "title": "Common or Generic Name of Commodity",
        "description": "Common or generic name of the commodity contained in the package.",
        "category": "mandatory_declaration",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "generic_name",
            "expected": "Common or generic name of commodity required (LM Rule 6(1)(b)).",
        },
        "applicability": _LM_APPLICABILITY,
    },
    {
        "rule_code": "LM_2011_RULE_6_1_C_NET_QUANTITY",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "6(1)(c)",
        "valid_from": date(2011, 4, 1),
        "title": "Net Quantity Declaration",
        "description": "Net quantity in terms of standard unit of weight, measure, or number.",
        "category": "net_quantity",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "net_quantity.value",
            "expected": "Net quantity in standard SI units or count required (LM Rule 6(1)(c)).",
        },
        "applicability": _LM_APPLICABILITY,
    },
    {
        "rule_code": "LM_2011_RULE_6_1_E_RETAIL_SALE_PRICE",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "6(1)(e)",
        "valid_from": date(2011, 4, 1),
        "title": "Maximum Retail Price (MRP inclusive of all taxes)",
        "description": "Retail sale price in prescribed MRP format inclusive of all taxes.",
        "category": "pricing",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "mrp",
            "expected": "Maximum Retail Price (MRP inclusive of all taxes) required (LM Rule 6(1)(e)).",
        },
        "applicability": _LM_APPLICABILITY,
    },
    {
        "rule_code": "LM_2011_RULE_6_2_CONSUMER_CARE",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "6(2)",
        "valid_from": date(2011, 4, 1),
        "title": "Consumer Complaint Contact Details",
        "description": "Name, address, telephone number, and email (if available) for consumer complaints.",
        "category": "consumer_care",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "consumer_care_contact",
            "expected": "Consumer care name, address, and phone/email required (LM Rule 6(2)).",
        },
        "applicability": _LM_APPLICABILITY,
    },
    {
        "rule_code": "LM_2011_RULE_7_2_NUMERAL_HEIGHT",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "7(2)",
        "valid_from": date(2011, 4, 1),
        "title": "LM Minimum Numeral Height on Principal Display Panel",
        "description": "Numeral height on PDP must comply with First Schedule / Table I (normal containers).",
        "category": "typography",
        "severity": "warning",
        "evaluator_type": "table_lookup",
        "params": {
            "key": "net_quantity.base_g_or_ml",
            "measure": "numeral_height_mm",
            "bands": [[200.0, 1.0], [500.0, 2.0], [None, 4.0]],
            "operator": ">=",
            "unit": "mm",
            "expected": "LM Rule 7(2) Table I: <=200g/ml: 1mm; 200-500g/ml: 2mm; >500g/ml: 4mm.",
        },
        "applicability": {
            "all": [
                {"field": "net_quantity.unit_kind", "in": ["weight", "volume"]},
                {"field": "net_quantity.base_g_or_ml", "gt": 10.0},
                {"field": "net_quantity.base_g_or_ml", "lte": 25000.0},
                {
                    "not": {
                        "all": [
                            {"field": "is_blown_or_molded", "exists": True},
                            {"field": "is_blown_or_molded", "eq": True},
                        ]
                    }
                },
            ]
        },
    },
    {
        "rule_code": "LM_2011_RULE_12_6_NO_QUALIFIED_QUANTITY",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "12(6)",
        "valid_from": date(2011, 4, 1),
        "title": "Prohibition of Exaggerated or Ambiguous Quantity Phrases",
        "description": "Net quantity must not use words like 'minimum', 'not less than', 'average', 'about', or 'approximately'.",
        "category": "net_quantity",
        "severity": "error",
        "evaluator_type": "forbidden_phrases",
        "params": {
            "field": "net_quantity.raw_text",
            "banned_phrases": ["minimum", "not less than", "average", "about", "approximately"],
            "expected": "LM Rule 12(6): No ambiguous qualifiers ('minimum', 'average', 'about', etc.) in net quantity.",
        },
        "applicability": _LM_APPLICABILITY,
    },
    {
        "rule_code": "LM_2011_RULE_13_2_3_SI_UNITS",
        "doc_title": "Legal Metrology (Packaged Commodities) Rules 2011",
        "cite": "13(1)",
        "valid_from": date(2011, 4, 1),
        "title": "Standard International System (SI) Units for Net Quantity",
        "description": "Units of weight or volume must use standard SI units (g, kg, ml, l, N, U).",
        "category": "net_quantity",
        "severity": "error",
        "evaluator_type": "enum_in",
        "params": {
            "field": "net_quantity.unit",
            "allowed": ["g", "gm", "gram", "grams", "kg", "kilogram", "ml", "millilitre", "l", "litre", "liter", "n", "u"],
            "expected": "LM Rule 13: Standard SI units (g, kg, ml, l, N, U) required.",
        },
        "applicability": _LM_APPLICABILITY,
    },
    # --- FSSAI (Packaging) Regulations, 2018 ---
    {
        "rule_code": "FSSAI_PACKAGING_2018_REG_3_1_FOOD_GRADE",
        "doc_title": "FSSAI Packaging Regulations 2018",
        "cite": "3(1)",
        "valid_from": date(2018, 12, 24),
        "title": "Food-Grade Packaging Material Compliance",
        "description": "Packaging material in direct contact with food must be of food-grade quality.",
        "category": "packaging_safety",
        "severity": "error",
        "evaluator_type": "presence",
        "params": {
            "field": "packaging_material",
            "expected": "Packaging material must be declared / verified as food-grade (FSSAI Packaging Reg 3(1)).",
        },
        "applicability": {"field": "product_category", "in": _FOOD_CATEGORIES},
    },
]