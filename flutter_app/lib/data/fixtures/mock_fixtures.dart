import '../models/inspection_models.dart';

/// Matches `app/advisory/personalizer.py` options exactly.
const HealthProfileOptions defaultProfileOptions = HealthProfileOptions(
  dietaryPreferences: [
    ProfileOption(code: 'any', label: 'No dietary restriction'),
    ProfileOption(code: 'veg', label: 'Vegetarian'),
    ProfileOption(code: 'vegan', label: 'Vegan (no dairy, egg, honey)'),
    ProfileOption(code: 'egg_free', label: 'Egg-Free'),
    ProfileOption(code: 'jain', label: 'Jain (no non-veg or root vegetables)'),
  ],
  allergens: [
    ProfileOption(code: 'milk', label: 'Milk / Dairy'),
    ProfileOption(code: 'wheat_gluten', label: 'Wheat / Barley / Gluten'),
    ProfileOption(code: 'peanuts', label: 'Peanuts'),
    ProfileOption(code: 'tree_nuts', label: 'Tree Nuts (Almond, Cashew, etc.)'),
    ProfileOption(code: 'soy', label: 'Soy / Soya'),
    ProfileOption(code: 'egg', label: 'Egg'),
    ProfileOption(code: 'fish', label: 'Fish'),
    ProfileOption(code: 'crustaceans', label: 'Shellfish / Crustaceans'),
    ProfileOption(code: 'sulphites', label: 'Sulphites'),
  ],
  healthConditions: [
    ProfileOption(code: 'diabetes_low_sugar', label: 'Diabetes / Low Sugar'),
    ProfileOption(
      code: 'hypertension_low_sodium',
      label: 'Hypertension / Low Sodium',
    ),
    ProfileOption(
      code: 'heart_low_fat',
      label: 'Heart Health / Low Sat & Trans Fat',
    ),
    ProfileOption(code: 'celiac_gluten_free', label: 'Celiac / Gluten-Free'),
    ProfileOption(code: 'lactose_intolerant', label: 'Lactose Intolerant'),
    ProfileOption(code: 'caffeine_sensitive', label: 'Caffeine Sensitive'),
  ],
);

const Map<String, dynamic> mockInspectionNeedsReviewAvoidJson = {
  'inspection_id': 1042,
  'product_name': 'Roasted Almonds & Malt Choco Bites',
  'product_category': 'packaged_food',
  'overall_status': 'NEEDS_REVIEW',
  'report_pdf_url': '/api/v1/inspections/1042/report.pdf',
  'extracted_facts': {
    'product_name': 'Roasted Almonds & Malt Choco Bites',
    'veg_nonveg_status': 'veg',
    'net_quantity': '150 g',
    'mrp': '₹195.00 (incl. of all taxes)',
    'fssai_license': '10018022007412',
    'ingredients':
        'Sugar, Cocoa Butter, Milk Solids, Roasted Almonds (14%), Barley Malt Extract, Soy Lecithin (INS 322), Iodised Salt.',
    'allergens_declared': ['milk', 'tree_nuts', 'soy'],
  },
  'personal_advisory': {
    'profile_configured': true,
    'overall_fit': 'AVOID',
    'advisor_mode': 'hybrid_deterministic_plus_llm',
    'summary':
        'Contains declared Milk Solids and hidden Barley Malt (gluten) plus Soy Lecithin (INS 322), which conflict with your allergy profile.',
    'alerts': [
      {
        'type': 'ALLERGEN',
        'severity': 'high',
        'trigger': 'milk',
        'matched_terms': ['Milk Solids'],
        'message':
            'Label explicitly lists Milk Solids, which matches your Milk / Dairy allergen.',
        'source': 'deterministic',
      },
      {
        'type': 'ALLERGEN',
        'severity': 'high',
        'trigger': 'wheat_gluten',
        'matched_terms': ['Barley Malt Extract'],
        'message':
            'Barley Malt Extract is a gluten-containing derivative that may trigger reactions.',
        'source': 'llm',
      },
      {
        'type': 'ALLERGEN',
        'severity': 'medium',
        'trigger': 'soy',
        'matched_terms': ['Soy Lecithin (INS 322)'],
        'message': 'Contains emulsifier INS 322 derived from soy.',
        'source': 'deterministic',
      },
    ],
    'disclaimer':
        'Informational label-matching advisory based on your self-reported profile; not medical advice. Always verify the physical package before consumption.',
  },
  'findings': [
    {
      'id': 1,
      'rule_code': 'allergen_declaration_bold_contrast',
      'clause_id': 214,
      'status': 'NON_COMPLIANT',
      'observed_value': 'Barley malt listed inline without allergen callout',
      'expected_rule':
          'Cereals containing gluten (wheat, rye, barley, oats) must be declared in the allergen statement alongside milk, tree nuts, and soy.',
      'rationale':
          'The allergen summary lists milk, almond, and soy, but omits barley derived from Barley Malt Extract in the ingredients list.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(14) — Declaration of Allergens',
        'page_start': 18,
        'smart_open_url': '/api/v1/documents/1/open?page=18',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 2,
      'rule_code': 'pdp_area_cm2',
      'clause_id': 88,
      'status': 'NEEDS_REVIEW',
      'observed_value': 'Not measurable from uncalibrated 2D photo',
      'expected_rule':
          'Principal Display Panel (PDP) area determines mandatory minimum numeral height under Legal Metrology Rules 2011.',
      'rationale':
          'Photo scale cannot verify exact physical width and height of the front panel without a calibrated reference ruler.',
      'citation': {
        'document_id': 2,
        'document_title': 'Legal Metrology (Packaged Commodities) Rules, 2011',
        'cite': 'Rule 7(1) & Table I — Size of Letters and Numerals',
        'page_start': 9,
        'smart_open_url': '/api/v1/documents/2/open?page=9',
        'official_url':
            'https://consumeraffairs.nic.in/sites/default/files/file-uploads/latestnews/LMPC_Rules_2011.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1LMPC-2011-Mirror-Example/view',
      },
    },
    {
      'id': 3,
      'rule_code': 'numeral_height_mm',
      'clause_id': 89,
      'status': 'NEEDS_REVIEW',
      'observed_value': 'Est. ~1.8–2.2 mm (uncalibrated)',
      'expected_rule':
          'Minimum numeral height must be ≥ 2.0 mm for PDP area between 50 cm² and 100 cm².',
      'rationale':
          'Perspective distortion and lack of physical scale prevent an automated pass/fail verdict on exact millimeter font height.',
      'citation': {
        'document_id': 2,
        'document_title': 'Legal Metrology (Packaged Commodities) Rules, 2011',
        'cite': 'Rule 7(2) — Minimum Height of Numerals',
        'page_start': 10,
        'smart_open_url': '/api/v1/documents/2/open?page=10',
        'official_url':
            'https://consumeraffairs.nic.in/sites/default/files/file-uploads/latestnews/LMPC_Rules_2011.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1LMPC-2011-Mirror-Example/view',
      },
    },
    {
      'id': 4,
      'rule_code': 'fssai_license_presence',
      'clause_id': 101,
      'status': 'COMPLIANT',
      'observed_value': '10018022007412 (14 digits)',
      'expected_rule':
          'Valid 14-digit FSSAI license number displayed with the FSSAI logo on the label.',
      'rationale':
          'A 14-digit FSSAI license number was detected clearly near the manufacturer block.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(7) — FSSAI Logo & License Number',
        'page_start': 12,
        'smart_open_url': '/api/v1/documents/1/open?page=12',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 5,
      'rule_code': 'veg_nonveg_logo',
      'clause_id': 104,
      'status': 'COMPLIANT',
      'observed_value': 'Green dot inside green square (Veg)',
      'expected_rule':
          'Vegetarian food must display a green filled circle inside a square outline.',
      'rationale': 'Compliant green vegetarian symbol detected on the front panel.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(4) — Declaration of Veg or Non-Veg',
        'page_start': 11,
        'smart_open_url': '/api/v1/documents/1/open?page=11',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 6,
      'rule_code': 'net_quantity_unit',
      'clause_id': 92,
      'status': 'COMPLIANT',
      'observed_value': '150 g',
      'expected_rule':
          'Net quantity must be expressed in standard metric SI units (g/kg/ml/L).',
      'rationale':
          'Metric weight declaration "150 g" conforms to standard unit format.',
      'citation': {
        'document_id': 2,
        'document_title': 'Legal Metrology (Packaged Commodities) Rules, 2011',
        'cite': 'Rule 6(1)(c) — Net Quantity',
        'page_start': 6,
        'smart_open_url': '/api/v1/documents/2/open?page=6',
        'official_url':
            'https://consumeraffairs.nic.in/sites/default/files/file-uploads/latestnews/LMPC_Rules_2011.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1LMPC-2011-Mirror-Example/view',
      },
    },
    {
      'id': 7,
      'rule_code': 'nutrition_table_per_100g',
      'clause_id': 119,
      'status': 'COMPLIANT',
      'observed_value':
          'Energy, Protein, Carb, Total/Added Sugars, Total/Sat/Trans Fat, Sodium present',
      'expected_rule':
          'Mandatory nutrition facts panel declared per 100 g/ml and per serve with %RDA.',
      'rationale':
          'All mandatory nutrients and %RDA values were readable from the nutrition photo.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(3) — Nutritional Information',
        'page_start': 8,
        'smart_open_url': '/api/v1/documents/1/open?page=8',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 8,
      'rule_code': 'infant_nutrition_warning',
      'clause_id': 301,
      'status': 'NOT_APPLICABLE',
      'observed_value': 'Category: packaged_food',
      'expected_rule':
          'Applies exclusively to infant milk substitutes and infant foods.',
      'rationale': 'Product is not classified as infant nutrition.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 7 — Specific Requirements for Infant Foods',
        'page_start': 27,
        'smart_open_url': '/api/v1/documents/1/open?page=27',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
  ],
  'legal_sources': [
    {
      'document_id': 1,
      'title': 'FSS (Labelling and Display) Regulations, 2020',
      'notification_number': 'F.No. 1-94/FSSAI/SP(Labelling)/2014(Pt-2)',
      'document_sha256':
          '4a9f2d8c7b1e3058d24c91fa0e6b7c8d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b',
      'official_url':
          'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
      'mirror_url':
          'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      'smart_open_url': '/api/v1/documents/1/open',
    },
    {
      'document_id': 2,
      'title': 'Legal Metrology (Packaged Commodities) Rules, 2011',
      'notification_number': 'G.S.R. 202(E)',
      'document_sha256':
          '9c1e5b2a8d4f6072a13b84ce9f5d2a7c8b6e4f3a2d1c0b9a8f7e6d5c4b3a2910',
      'official_url':
          'https://consumeraffairs.nic.in/sites/default/files/file-uploads/latestnews/LMPC_Rules_2011.pdf',
      'mirror_url':
          'https://drive.google.com/file/d/1LMPC-2011-Mirror-Example/view',
      'smart_open_url': '/api/v1/documents/2/open',
    },
  ],
};

const Map<String, dynamic> mockInspectionCompliantNoProfileJson = {
  'inspection_id': 1039,
  'product_name': 'Organic Rolled Oats',
  'product_category': 'packaged_food',
  'overall_status': 'COMPLIANT',
  'report_pdf_url': '/api/v1/inspections/1039/report.pdf',
  'personal_advisory': {
    'profile_configured': false,
    'overall_fit': 'NO_PROFILE',
    'advisor_mode': 'none',
    'summary':
        'No personal health profile configured. Set up your profile for tailored allergy and dietary alerts.',
    'alerts': <Map<String, dynamic>>[],
    'disclaimer':
        'Informational label-matching advisory based on your self-reported profile; not medical advice.',
  },
  'findings': [
    {
      'id': 11,
      'rule_code': 'fssai_license_presence',
      'status': 'COMPLIANT',
      'observed_value': '11221333000419',
      'expected_rule': '14-digit FSSAI license number displayed clearly.',
      'rationale': 'License detected and properly formatted.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(7)',
        'page_start': 12,
        'smart_open_url': '/api/v1/documents/1/open?page=12',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 12,
      'rule_code': 'veg_nonveg_logo',
      'status': 'COMPLIANT',
      'observed_value': 'Veg symbol present',
      'expected_rule': 'Green vegetarian symbol on the principal display panel.',
      'rationale': 'Green vegetarian symbol verified.',
      'citation': {
        'document_id': 1,
        'document_title': 'FSS (Labelling and Display) Regulations, 2020',
        'cite': 'Reg. 5(4)',
        'page_start': 11,
        'smart_open_url': '/api/v1/documents/1/open?page=11',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      },
    },
    {
      'id': 13,
      'rule_code': 'claims_substantiation_organic',
      'status': 'COMPLIANT',
      'observed_value': 'Jaivik Bharat logo detected',
      'expected_rule':
          'Organic claims must carry Jaivik Bharat logo per FSSAI Advertising & Claims 2018.',
      'rationale':
          'Both FSSAI organic claim disclosure and Jaivik Bharat certification mark are visible.',
      'citation': {
        'document_id': 3,
        'document_title': 'FSS (Advertising and Claims) Regulations, 2018',
        'cite': 'Reg. 7 — Conditional Claims',
        'page_start': 14,
        'smart_open_url': '/api/v1/documents/3/open?page=14',
        'official_url':
            'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Advertising_Claims.pdf',
        'mirror_url':
            'https://drive.google.com/file/d/1FSSAI-Claims-2018-Mirror-Example/view',
      },
    },
  ],
  'legal_sources': [
    {
      'document_id': 1,
      'title': 'FSS (Labelling and Display) Regulations, 2020',
      'document_sha256':
          '4a9f2d8c7b1e3058d24c91fa0e6b7c8d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b',
      'official_url':
          'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Labelling_Display_18_09_2024.pdf',
      'mirror_url':
          'https://drive.google.com/file/d/1FSSAI-Labelling-2020-Mirror-Example/view',
      'smart_open_url': '/api/v1/documents/1/open',
    },
    {
      'document_id': 3,
      'title': 'FSS (Advertising and Claims) Regulations, 2018',
      'document_sha256':
          '7e2c9a1b4f08d3c6e5a7b9f1d2c3e4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1',
      'official_url':
          'https://www.fssai.gov.in/upload/uploadfiles/files/Compendium_Advertising_Claims.pdf',
      'mirror_url':
          'https://drive.google.com/file/d/1FSSAI-Claims-2018-Mirror-Example/view',
      'smart_open_url': '/api/v1/documents/3/open',
    },
  ],
};

const List<ViewQualityResult> mockNutritionQualityFailure = [
  ViewQualityResult(
    view: 'nutrition',
    passed: false,
    issues: [
      'Excessive glare/overexposure (11.4% > 8.0%). Tilt slightly to avoid reflection.',
      'Image appears blurry (sharpness 52.3 < 80.0). Hold steady and tap to focus.',
    ],
  ),
];

const Map<String, Map<String, dynamic>> mockInspectionsById = {
  '1042': mockInspectionNeedsReviewAvoidJson,
  '1039': mockInspectionCompliantNoProfileJson,
};
