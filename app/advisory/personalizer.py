"""Deterministic consumer allergy, dietary, and health-condition label advisory engine.

Always kept strictly separate from statutory compliance verdicts (FSSAI / Legal Metrology).
"""
from __future__ import annotations

import re
from typing import Any

ADVISORY_DISCLAIMER = (
    "Informational label-matching advisory based on your self-reported profile; "
    "not medical advice. Always verify the physical package before consumption."
)

DIETARY_OPTIONS: dict[str, str] = {
    "any": "No dietary restriction",
    "veg": "Vegetarian",
    "vegan": "Vegan (no dairy, egg, honey)",
    "egg_free": "Egg-Free",
    "jain": "Jain (no non-veg or root vegetables)",
}

ALLERGEN_OPTIONS: dict[str, str] = {
    "milk": "Milk / Dairy",
    "wheat_gluten": "Wheat / Gluten",
    "peanuts": "Peanuts",
    "tree_nuts": "Tree Nuts (Almond, Cashew, Walnut, etc.)",
    "soy": "Soy / Soya",
    "egg": "Egg",
    "fish": "Fish",
    "crustaceans": "Shellfish / Crustaceans",
    "sulphites": "Sulphites",
}

HEALTH_CONDITION_OPTIONS: dict[str, str] = {
    "diabetes_low_sugar": "Diabetes / Low Sugar",
    "hypertension_low_sodium": "Hypertension / Low Sodium",
    "heart_low_fat": "Heart Health / Low Saturated & Trans Fat",
    "celiac_gluten_free": "Celiac / Gluten-Free",
    "lactose_intolerant": "Lactose Intolerant",
    "caffeine_sensitive": "Caffeine Sensitive",
}

ALLERGEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "milk": (
        "milk",
        "milk solids",
        "dairy",
        "whey",
        "casein",
        "caseinate",
        "lactose",
        "butter",
        "ghee",
        "paneer",
        "cheese",
        "cream",
        "curd",
        "yogurt",
        "yoghurt",
        "skimmed milk",
        "toned milk",
    ),
    "wheat_gluten": (
        "wheat",
        "gluten",
        "maida",
        "atta",
        "barley",
        "rye",
        "malt",
        "semolina",
        "suji",
        "sooji",
        "rava",
        "dalia",
        "triticale",
        "spelt",
    ),
    "peanuts": ("peanut", "peanuts", "groundnut", "groundnuts", "arachis"),
    "tree_nuts": (
        "tree nut",
        "tree nuts",
        "almond",
        "almonds",
        "cashew",
        "cashews",
        "walnut",
        "walnuts",
        "pistachio",
        "pistachios",
        "hazelnut",
        "hazelnuts",
        "pecan",
        "pecans",
        "macadamia",
        "pine nut",
        "brazil nut",
    ),
    "soy": ("soy", "soya", "soybean", "soybeans", "soya bean", "soy lecithin", "tofu", "edamame"),
    "egg": ("egg", "eggs", "albumen", "egg white", "egg yolk", "ovalbumin", "mayonnaise"),
    "fish": ("fish", "salmon", "tuna", "anchovy", "sardine", "mackerel", "cod", "fish oil"),
    "crustaceans": ("crustacean", "crustaceans", "shrimp", "prawn", "prawns", "crab", "lobster", "krill"),
    "sulphites": (
        "sulphite",
        "sulphites",
        "sulfite",
        "sulfites",
        "sulphur dioxide",
        "sulfur dioxide",
        "metabisulphite",
        "metabisulfite",
        "ins 220",
        "ins 221",
        "ins 222",
        "ins 223",
        "ins 224",
    ),
}

_ANIMAL_NONVEG_TERMS: tuple[str, ...] = (
    "chicken",
    "mutton",
    "beef",
    "pork",
    "meat",
    "fish",
    "prawn",
    "shrimp",
    "gelatin",
    "gelatine",
    "lard",
    "tallow",
    "anchovy",
)

_VEGAN_EXCLUDED_TERMS: tuple[str, ...] = (
    *ALLERGEN_SYNONYMS["milk"],
    *ALLERGEN_SYNONYMS["egg"],
    *_ANIMAL_NONVEG_TERMS,
    "honey",
    "beeswax",
    "carmine",
    "shellac",
)

_JAIN_EXCLUDED_TERMS: tuple[str, ...] = (
    *_ANIMAL_NONVEG_TERMS,
    *ALLERGEN_SYNONYMS["egg"],
    "onion",
    "garlic",
    "potato",
    "potatoes",
    "ginger",
    "carrot",
    "carrots",
    "beetroot",
    "radish",
    "turnip",
    "sweet potato",
    "shallot",
    "leek",
    "honey",
    "yeast",
)

_SUGAR_TERMS: tuple[str, ...] = (
    "sugar",
    "sucrose",
    "glucose",
    "fructose",
    "dextrose",
    "maltose",
    "maltodextrin",
    "invert sugar",
    "corn syrup",
    "high fructose",
    "jaggery",
    "liquid glucose",
    "caramel",
)

_SODIUM_TERMS: tuple[str, ...] = (
    "salt",
    "iodized salt",
    "iodised salt",
    "common salt",
    "sodium",
    "monosodium glutamate",
    "msg",
    "ins 621",
    "baking soda",
    "sodium bicarbonate",
)

_HIGH_FAT_TERMS: tuple[str, ...] = (
    "palm oil",
    "palmolein",
    "hydrogenated vegetable oil",
    "partially hydrogenated",
    "vanaspati",
    "shortening",
    "butter",
    "ghee",
    "cream",
    "lard",
)

_CAFFEINE_TERMS: tuple[str, ...] = (
    "coffee",
    "soluble coffee",
    "caffeine",
    "espresso",
    "tea",
    "green tea",
    "black tea",
    "matcha",
    "guarana",
    "yerba mate",
    "cocoa",
    "chocolate",
)


def _normalize_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        return [str(v).strip() for v in value if v is not None and str(v).strip()]
    return []


def _find_term_matches(corpus_items: list[str], terms: tuple[str, ...]) -> list[str]:
    """Match terms using word boundaries against extracted label text segments."""
    matched: list[str] = []
    joined = " | ".join(item.lower() for item in corpus_items if item)
    if not joined:
        return matched
    for term in terms:
        pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, joined):
            matched.append(term)
    return matched


def _read_numeric(mapping: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        val = mapping.get(key)
        if val is None:
            continue
        try:
            return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _build_label_corpus(facts: dict[str, Any]) -> tuple[list[str], bool]:
    """Collect searchable label strings and flag whether enough content was extracted."""
    ingredients = _normalize_list(facts.get("ingredients"))
    allergens_declared = _normalize_list(facts.get("allergens_declared"))
    suspected_allergens = _normalize_list(facts.get("suspected_allergens"))
    generic_name = str(facts.get("generic_name") or "").strip()
    product_name = str(facts.get("product_name") or facts.get("food_name") or "").strip()

    corpus: list[str] = []
    corpus.extend(ingredients)
    corpus.extend(allergens_declared)
    corpus.extend(suspected_allergens)
    if generic_name:
        corpus.append(generic_name)
    if product_name:
        corpus.append(product_name)

    has_substance = bool(ingredients or allergens_declared or suspected_allergens or generic_name)
    return corpus, has_substance


def evaluate_personal_advisory(
    facts: dict[str, Any],
    profile: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deterministically compare extracted label facts against a user's health profile."""
    if not profile:
        return {
            "profile_configured": False,
            "profile_updated_at": None,
            "overall_fit": "NO_PROFILE",
            "alerts": [],
            "disclaimer": ADVISORY_DISCLAIMER,
        }

    diet = str(profile.get("dietary_preference") or "any").strip().lower()
    allergens = [a.strip().lower() for a in _normalize_list(profile.get("allergens"))]
    conditions = [c.strip().lower() for c in _normalize_list(profile.get("health_conditions"))]
    custom_avoid = _normalize_list(profile.get("custom_avoid_list"))
    other_allergies_raw = str(profile.get("other_allergies") or "").strip()
    other_health_notes = str(profile.get("other_health_notes") or "").strip()
    other_allergy_terms = [
        part.strip()
        for part in re.split(r"[,;\n]+", other_allergies_raw)
        if part.strip()
    ]

    has_restrictions = bool(
        diet != "any"
        or allergens
        or conditions
        or custom_avoid
        or other_allergy_terms
        or other_health_notes
    )
    if not has_restrictions:
        return {
            "profile_configured": True,
            "profile_updated_at": profile.get("updated_at"),
            "overall_fit": "SUITABLE",
            "alerts": [],
            "disclaimer": ADVISORY_DISCLAIMER,
        }

    corpus, has_substance = _build_label_corpus(facts)
    veg_status = str(facts.get("veg_nonveg_status") or "").strip().lower()
    nutr = facts.get("nutritional_info")
    nutr_dict: dict[str, Any] = nutr if isinstance(nutr, dict) else {}

    alerts: list[dict[str, Any]] = []

    # 1. Allergens (FSSAI Reg 5(14) groups)
    for allergen in allergens:
        synonyms = ALLERGEN_SYNONYMS.get(allergen, (allergen,))
        hits = _find_term_matches(corpus, synonyms)
        if hits:
            label = ALLERGEN_OPTIONS.get(allergen, allergen)
            alerts.append(
                {
                    "type": "ALLERGEN",
                    "severity": "high",
                    "trigger": allergen,
                    "matched_terms": hits[:5],
                    "message": (
                        f"Allergen alert ({label}): label mentions {', '.join(hits[:3])}."
                    ),
                }
            )

    # 2. Dietary preference
    if diet == "veg":
        nonveg_hits = _find_term_matches(corpus, _ANIMAL_NONVEG_TERMS)
        if veg_status == "non_veg" or nonveg_hits:
            alerts.append(
                {
                    "type": "DIET",
                    "severity": "high",
                    "trigger": "veg",
                    "matched_terms": nonveg_hits or ["non_veg symbol"],
                    "message": "Not suitable for Vegetarian profile (non-vegetarian product/ingredients detected).",
                }
            )
    elif diet == "vegan":
        vegan_hits = _find_term_matches(corpus, _VEGAN_EXCLUDED_TERMS)
        if veg_status == "non_veg" or vegan_hits:
            alerts.append(
                {
                    "type": "DIET",
                    "severity": "high",
                    "trigger": "vegan",
                    "matched_terms": vegan_hits[:5] or ["non_veg symbol"],
                    "message": (
                        f"Not suitable for Vegan profile (detected: {', '.join((vegan_hits or ['non-veg'])[:3])})."
                    ),
                }
            )
    elif diet == "egg_free":
        egg_hits = _find_term_matches(corpus, ALLERGEN_SYNONYMS["egg"])
        if egg_hits:
            alerts.append(
                {
                    "type": "DIET",
                    "severity": "high",
                    "trigger": "egg_free",
                    "matched_terms": egg_hits[:5],
                    "message": f"Not suitable for Egg-Free profile (detected: {', '.join(egg_hits[:3])}).",
                }
            )
    elif diet == "jain":
        jain_hits = _find_term_matches(corpus, _JAIN_EXCLUDED_TERMS)
        if veg_status == "non_veg" or jain_hits:
            alerts.append(
                {
                    "type": "DIET",
                    "severity": "high",
                    "trigger": "jain",
                    "matched_terms": jain_hits[:5] or ["non_veg symbol"],
                    "message": (
                        f"Not suitable for Jain profile (detected: {', '.join((jain_hits or ['non-veg'])[:3])})."
                    ),
                }
            )

    # 3. Health conditions
    for cond in conditions:
        if cond == "lactose_intolerant":
            hits = _find_term_matches(corpus, ALLERGEN_SYNONYMS["milk"])
            if hits:
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "high",
                        "trigger": cond,
                        "matched_terms": hits[:5],
                        "message": f"Lactose / Dairy alert: label mentions {', '.join(hits[:3])}.",
                    }
                )
        elif cond == "celiac_gluten_free":
            hits = _find_term_matches(corpus, ALLERGEN_SYNONYMS["wheat_gluten"])
            if hits:
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "high",
                        "trigger": cond,
                        "matched_terms": hits[:5],
                        "message": f"Gluten / Celiac alert: label mentions {', '.join(hits[:3])}.",
                    }
                )
        elif cond == "caffeine_sensitive":
            hits = _find_term_matches(corpus, _CAFFEINE_TERMS)
            if hits:
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "medium",
                        "trigger": cond,
                        "matched_terms": hits[:5],
                        "message": f"Caffeine notice: product contains {', '.join(hits[:3])}.",
                    }
                )
        elif cond == "diabetes_low_sugar":
            sugar_val = _read_numeric(
                nutr_dict,
                "added_sugars_g",
                "total_sugars_g",
                "sugars_g",
                "sugar_g",
            )
            sugar_hits = _find_term_matches(corpus, _SUGAR_TERMS)
            if (sugar_val is not None and sugar_val >= 10.0) or sugar_hits:
                detail = (
                    f"declared sugars {sugar_val:g}g/100g"
                    if sugar_val is not None and sugar_val >= 10.0
                    else f"ingredients include {', '.join(sugar_hits[:3])}"
                )
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "medium",
                        "trigger": cond,
                        "matched_terms": sugar_hits[:5],
                        "message": f"Sugar caution for Diabetes / Low-Sugar profile ({detail}).",
                    }
                )
        elif cond == "hypertension_low_sodium":
            sodium_val = _read_numeric(nutr_dict, "sodium_mg", "sodium_mg_per_100g_or_ml")
            salt_hits = _find_term_matches(corpus, _SODIUM_TERMS)
            if (sodium_val is not None and sodium_val >= 400.0) or salt_hits:
                detail = (
                    f"declared sodium {sodium_val:g}mg/100g"
                    if sodium_val is not None and sodium_val >= 400.0
                    else f"ingredients include {', '.join(salt_hits[:3])}"
                )
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "medium",
                        "trigger": cond,
                        "matched_terms": salt_hits[:5],
                        "message": f"Sodium caution for Hypertension / Low-Sodium profile ({detail}).",
                    }
                )
        elif cond == "heart_low_fat":
            sat_fat = _read_numeric(nutr_dict, "saturated_fat_g")
            trans_fat = _read_numeric(nutr_dict, "trans_fat_g")
            energy = _read_numeric(nutr_dict, "energy_kcal_per_100g_or_ml", "energy_kcal")
            fat_hits = _find_term_matches(corpus, _HIGH_FAT_TERMS)
            high_nutr = (
                (sat_fat is not None and sat_fat >= 5.0)
                or (trans_fat is not None and trans_fat > 0.2)
                or (energy is not None and energy >= 450.0)
            )
            if high_nutr or fat_hits:
                reasons: list[str] = []
                if sat_fat is not None and sat_fat >= 5.0:
                    reasons.append(f"saturated fat {sat_fat:g}g")
                if trans_fat is not None and trans_fat > 0.2:
                    reasons.append(f"trans fat {trans_fat:g}g")
                if energy is not None and energy >= 450.0:
                    reasons.append(f"energy {energy:g} kcal/100g")
                if fat_hits:
                    reasons.append(f"ingredients include {', '.join(fat_hits[:3])}")
                alerts.append(
                    {
                        "type": "HEALTH_CONDITION",
                        "severity": "medium",
                        "trigger": cond,
                        "matched_terms": fat_hits[:5],
                        "message": f"Fat/Calorie caution for Heart Health profile ({'; '.join(reasons)}).",
                    }
                )

    # 4. Custom avoid list
    for item in custom_avoid:
        hits = _find_term_matches(corpus, (item,))
        if hits:
            alerts.append(
                {
                    "type": "CUSTOM_AVOID",
                    "severity": "medium",
                    "trigger": item,
                    "matched_terms": hits,
                    "message": f"Matches your custom avoid item: '{item}'.",
                }
            )
    # 4b. Direct Tier-1 safety net for comma-separated "Other allergies"
    for item in other_allergy_terms:
        hits = _find_term_matches(corpus, (item,))
        if hits:
            alerts.append(
                {
                    "type": "ALLERGEN",
                    "severity": "high",
                    "trigger": item.lower(),
                    "matched_terms": hits,
                    "message": f"Other allergy alert: label mentions '{item}'.",
                }
            )

    # 5. Compute overall personal fit safely (never falsely mark SUITABLE on unreadable labels)
    severities = {a["severity"] for a in alerts}
    if "high" in severities:
        overall_fit = "AVOID"
    elif "medium" in severities:
        overall_fit = "CAUTION"
    elif not has_substance:
        overall_fit = "VERIFY_MANUALLY"
        alerts.append(
            {
                "type": "DATA_INCOMPLETE",
                "severity": "info",
                "trigger": "missing_ingredients",
                "matched_terms": [],
                "message": (
                    "Ingredients and allergen declarations could not be read clearly from the uploaded photos. "
                    "Verify the physical package before consuming."
                ),
            }
        )
    else:
        overall_fit = "SUITABLE"

    return {
        "profile_configured": True,
        "profile_updated_at": profile.get("updated_at"),
        "overall_fit": overall_fit,
        "alerts": alerts,
        "disclaimer": ADVISORY_DISCLAIMER,
    }