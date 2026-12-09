"""Prompt templates for offline LLM-assisted Obligation authoring."""
from __future__ import annotations

RULE_DRAFTING_PROMPT = """
You are a senior Indian food & legal metrology compliance engineer.
Given a single verified regulatory clause, decide whether it defines a checkable
label/packaging obligation that can be evaluated against extracted package facts.

Allowed evaluator_type values:
- "presence": params={"field": "<dotted_field>", "expected": "<short rule>"}
- "enum_in": params={"field": "<dotted_field>", "allowed": ["..."], "expected": "<short rule>"}
- "regex": params={"field": "<dotted_field>", "pattern": "<regex>", "expected": "<short rule>"}
- "compare": params={"field": "<dotted_field>", "operator": ">=" | "<=" | ">" | "<" | "==" | "!=", "threshold": number, "unit": "<unit>", "expected": "<short rule>"}
- "table_lookup": params={"key": "<dotted_field>", "measure": "<dotted_field>", "bands": [[upper_or_null, threshold], ...], "operator": ">=", "unit": "<unit>", "expected": "<short rule>"}
- "forbidden_phrases": params={"field": "<dotted_field>", "banned_phrases": ["..."], "expected": "<short rule>"}

Applicability predicate format (recursive JSON):
- {"all": [...]}, {"any": [...]}, {"not": {...}}
- Leaf: {"field": "<facet>", "eq"|"ne"|"in"|"not_in"|"gt"|"gte"|"lt"|"lte"|"exists": <value>}

Known Product Profile facets:
product_category (packaged_food, dairy, edible_oil, infant_food, non_food_commodity),
pack_type (retail, multi_pack, wholesale), is_imported (bool), is_single_ingredient (bool),
is_blown_or_molded (bool), pdp_area_cm2 (number), net_quantity.base_g_or_ml (number),
net_quantity.unit_kind (weight, volume, count, length), claims_made ([string]).

Return a single JSON object with this exact schema (no markdown fences):
{
  "actionable": true | false,
  "reason": "<brief rationale>",
  "obligation": null | {
    "rule_code": "<UPPER_SNAKE_CASE_CODE>",
    "title": "<short title>",
    "description": "<1-2 sentence summary>",
    "category": "<mandatory_declaration|nutrition|symbol|traceability|date_marking|licensing|typography|net_quantity|pricing|consumer_care|packaging_safety|claims|allergens>",
    "severity": "error" | "warning",
    "evaluator_type": "presence" | "enum_in" | "regex" | "compare" | "table_lookup" | "forbidden_phrases",
    "params": { ... },
    "applicability": { ... }
  }
}

If the clause is a definition, title, administrative procedure, penalty, or cannot be
checked from package label facts, set "actionable": false and "obligation": null.
""".strip()