// Strictly typed, tolerant Dart models matching the FastAPI Label Compliance
// backend. Optional fields default gracefully so missing keys or extra
// backend properties never crash the app.
//
// HARD RULE: Zero client-side compliance logic. Never compute pass/fail,
// license validity, or unit conversions here.

enum CaptureViewSlot { front, back, nutrition, side }

extension CaptureViewSlotX on CaptureViewSlot {
  String get wireName => name;

  String get label => switch (this) {
        CaptureViewSlot.front => 'Front',
        CaptureViewSlot.back => 'Back',
        CaptureViewSlot.nutrition => 'Nutrition',
        CaptureViewSlot.side => 'Side',
      };

  String get title => switch (this) {
        CaptureViewSlot.front => 'Front Panel',
        CaptureViewSlot.back => 'Back Panel',
        CaptureViewSlot.nutrition => 'Nutrition Table',
        CaptureViewSlot.side => 'Side / Date Panel',
      };

  String get tip => switch (this) {
        CaptureViewSlot.front =>
          'Center the product name, veg/non-veg dot, and net quantity.',
        CaptureViewSlot.back =>
          'Capture ingredients, allergen statement, FSSAI license, and manufacturer address.',
        CaptureViewSlot.nutrition =>
          'Keep the nutrition grid flat and evenly lit so all numbers are sharp.',
        CaptureViewSlot.side =>
          'Capture MRP, batch number, mfg/expiry dates, and consumer care details.',
      };

  String get shortHint => switch (this) {
        CaptureViewSlot.front ||
        CaptureViewSlot.side =>
          'Tilt slightly to avoid glare',
        CaptureViewSlot.back ||
        CaptureViewSlot.nutrition =>
          'Fill frame with the text panel',
      };

  static CaptureViewSlot? tryParse(String? raw) {
    final norm = (raw ?? '').trim().toLowerCase();
    for (final slot in CaptureViewSlot.values) {
      if (slot.name == norm) return slot;
    }
    return null;
  }
}

const int kMinInspectionPhotos = 3;
const int kMaxInspectionPhotos = 6;

const List<String> kDefaultViewLabels = [
  'front',
  'back',
  'nutrition',
  'side',
  'extra1',
  'extra2',
];

String viewLabelForIndex(int index) {
  if (index >= 0 && index < kDefaultViewLabels.length) {
    return kDefaultViewLabels[index];
  }
  return 'view_${index + 1}';
}

String displayViewLabelForIndex(int index) => switch (index) {
      0 => 'Front',
      1 => 'Back',
      2 => 'Nutrition',
      3 => 'Side',
      _ => 'Extra ${index - 3}',
    };

class CapturedPhoto {
  const CapturedPhoto({
    required this.slot,
    required this.path,
    required this.width,
    required this.height,
    required this.fileName,
    required this.capturedAt,
    this.viewName,
  });

  final CaptureViewSlot slot;
  final String path;
  final int width;
  final int height;
  final String fileName;
  final DateTime capturedAt;
  final String? viewName;
}

class Citation {
  const Citation({
    this.documentId,
    this.documentTitle,
    this.cite,
    this.pageStart,
    this.smartOpenUrl,
    this.officialUrl,
    this.mirrorUrl,
    this.documentSha256,
  });

  final int? documentId;
  final String? documentTitle;
  final String? cite;
  final int? pageStart;
  final String? smartOpenUrl;
  final String? officialUrl;
  final String? mirrorUrl;
  final String? documentSha256;

  factory Citation.fromJson(Map<String, dynamic> json) => Citation(
        documentId: _asInt(json['document_id']),
        documentTitle: _asString(json['document_title']),
        cite: _asString(json['cite']),
        pageStart: _asInt(json['page_start']),
        smartOpenUrl: _asString(json['smart_open_url']),
        officialUrl: _asString(json['official_url']),
        mirrorUrl: _asString(json['mirror_url']),
        documentSha256: _asString(json['document_sha256']),
      );

  Map<String, dynamic> toJson() => {
        'document_id': documentId,
        'document_title': documentTitle,
        'cite': cite,
        'page_start': pageStart,
        'smart_open_url': smartOpenUrl,
        'official_url': officialUrl,
        'mirror_url': mirrorUrl,
        'document_sha256': documentSha256,
      };
}

class LegalSourceClause {
  const LegalSourceClause({
    this.cite,
    this.pageStart,
    this.smartOpenUrl,
  });

  final String? cite;
  final int? pageStart;
  final String? smartOpenUrl;

  factory LegalSourceClause.fromJson(Map<String, dynamic> json) =>
      LegalSourceClause(
        cite: _asString(json['cite']),
        pageStart: _asInt(json['page_start']),
        smartOpenUrl: _asString(json['smart_open_url']),
      );

  Map<String, dynamic> toJson() => {
        'cite': cite,
        'page_start': pageStart,
        'smart_open_url': smartOpenUrl,
      };
}

class LegalSource {
  const LegalSource({
    this.documentId,
    this.title,
    this.notificationNumber,
    this.documentSha256,
    this.officialUrl,
    this.mirrorUrl,
    this.smartOpenUrl,
    this.citedClauses = const [],
  });

  final int? documentId;
  final String? title;
  final String? notificationNumber;
  final String? documentSha256;
  final String? officialUrl;
  final String? mirrorUrl;
  final String? smartOpenUrl;
  final List<LegalSourceClause> citedClauses;

  factory LegalSource.fromJson(Map<String, dynamic> json) {
    final rawClauses = json['cited_clauses'];
    return LegalSource(
      documentId: _asInt(json['document_id']),
      title: _asString(json['title']),
      notificationNumber: _asString(json['notification_number']),
      documentSha256: _asString(json['document_sha256']),
      officialUrl: _asString(json['official_url']),
      mirrorUrl: _asString(json['mirror_url']),
      smartOpenUrl: _asString(json['smart_open_url']),
      citedClauses: rawClauses is List
          ? rawClauses
              .whereType<Map<String, dynamic>>()
              .map(LegalSourceClause.fromJson)
              .toList()
          : const [],
    );
  }

  Map<String, dynamic> toJson() => {
        'document_id': documentId,
        'title': title,
        'notification_number': notificationNumber,
        'document_sha256': documentSha256,
        'official_url': officialUrl,
        'mirror_url': mirrorUrl,
        'smart_open_url': smartOpenUrl,
        'cited_clauses': citedClauses.map((c) => c.toJson()).toList(),
      };
}

class Finding {
  const Finding({
    this.id,
    this.ruleCode,
    this.clauseId,
    required this.status,
    this.observedValue,
    this.expectedRule,
    this.rationale,
    this.evidence = const {},
    this.citation,
  });

  final int? id;
  final String? ruleCode;
  final int? clauseId;
  final String status;
  final Object? observedValue;
  final String? expectedRule;
  final String? rationale;
  final Map<String, dynamic> evidence;
  final Citation? citation;

  factory Finding.fromJson(Map<String, dynamic> json) {
    final rawCitation = json['citation'];
    final rawEvidence = json['evidence'];
    return Finding(
      id: _asInt(json['id']),
      ruleCode: _asString(json['rule_code']),
      clauseId: _asInt(json['clause_id']),
      status: _asString(json['status']) ?? 'NOT_APPLICABLE',
      observedValue: json['observed_value'],
      expectedRule: _asString(json['expected_rule']),
      rationale: _asString(json['rationale']),
      evidence: rawEvidence is Map<String, dynamic> ? rawEvidence : const {},
      citation: rawCitation is Map<String, dynamic>
          ? Citation.fromJson(rawCitation)
          : null,
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'rule_code': ruleCode,
        'clause_id': clauseId,
        'status': status,
        'observed_value': observedValue,
        'expected_rule': expectedRule,
        'rationale': rationale,
        'evidence': evidence,
        'citation': citation?.toJson(),
      };
}

class AdvisoryAlert {
  const AdvisoryAlert({
    this.type,
    this.severity,
    this.trigger,
    this.matchedTerms = const [],
    this.message,
    this.source,
  });

  final String? type;
  final String? severity;
  final String? trigger;
  final List<String> matchedTerms;
  final String? message;
  final String? source;

  factory AdvisoryAlert.fromJson(Map<String, dynamic> json) {
    final rawTerms = json['matched_terms'];
    return AdvisoryAlert(
      type: _asString(json['type']),
      severity: _asString(json['severity']),
      trigger: _asString(json['trigger']),
      matchedTerms: rawTerms is List
          ? rawTerms.map((e) => e.toString()).where((s) => s.isNotEmpty).toList()
          : const [],
      message: _asString(json['message']),
      source: _asString(json['source']),
    );
  }

  Map<String, dynamic> toJson() => {
        'type': type,
        'severity': severity,
        'trigger': trigger,
        'matched_terms': matchedTerms,
        'message': message,
        'source': source,
      };
}

class PersonalAdvisory {
  const PersonalAdvisory({
    this.profileConfigured,
    this.profileUpdatedAt,
    required this.overallFit,
    this.advisorMode,
    this.summary,
    this.alerts = const [],
    this.disclaimer,
  });

  final bool? profileConfigured;
  final String? profileUpdatedAt;
  final String overallFit;
  final String? advisorMode;
  final String? summary;
  final List<AdvisoryAlert> alerts;
  final String? disclaimer;

  factory PersonalAdvisory.fromJson(Map<String, dynamic> json) {
    final rawAlerts = json['alerts'];
    return PersonalAdvisory(
      profileConfigured: json['profile_configured'] is bool
          ? json['profile_configured'] as bool
          : null,
      profileUpdatedAt: _asString(json['profile_updated_at']),
      overallFit: _asString(json['overall_fit']) ?? 'NO_PROFILE',
      advisorMode: _asString(json['advisor_mode']),
      summary: _asString(json['summary']),
      alerts: rawAlerts is List
          ? rawAlerts
              .whereType<Map<String, dynamic>>()
              .map(AdvisoryAlert.fromJson)
              .toList()
          : const [],
      disclaimer: _asString(json['disclaimer']),
    );
  }

  Map<String, dynamic> toJson() => {
        'profile_configured': profileConfigured,
        'profile_updated_at': profileUpdatedAt,
        'overall_fit': overallFit,
        'advisor_mode': advisorMode,
        'summary': summary,
        'alerts': alerts.map((a) => a.toJson()).toList(),
        'disclaimer': disclaimer,
      };
}

class ViewQualityResult {
  const ViewQualityResult({
    required this.view,
    required this.passed,
    this.issues = const [],
  });

  final String view;
  final bool passed;
  final List<String> issues;

  factory ViewQualityResult.fromJson(Map<String, dynamic> json) {
    final passedVal = json['passed'] ?? json['passed_quality'];
    final issuesVal = json['issues'] ?? json['quality_issues'];
    return ViewQualityResult(
      view: _asString(json['view']) ?? 'unknown',
      passed: passedVal is bool ? passedVal : true,
      issues: issuesVal is List
          ? issuesVal.map((e) => e.toString()).where((s) => s.isNotEmpty).toList()
          : const [],
    );
  }

  Map<String, dynamic> toJson() => {
        'view': view,
        'passed': passed,
        'issues': issues,
      };
}

class InspectionResponse {
  const InspectionResponse({
    required this.inspectionId,
    this.productName,
    this.productCategory,
    required this.overallStatus,
    this.extractedFacts = const {},
    this.findings = const [],
    this.legalSources = const [],
    this.personalAdvisory,
    this.reportPdfUrl,
    this.viewQuality = const [],
    this.cachedAtIso,
  });

  final String inspectionId;
  final String? productName;
  final String? productCategory;
  final String overallStatus;
  final Map<String, dynamic> extractedFacts;
  final List<Finding> findings;
  final List<LegalSource> legalSources;
  final PersonalAdvisory? personalAdvisory;
  final String? reportPdfUrl;
  final List<ViewQualityResult> viewQuality;
  final String? cachedAtIso;

  factory InspectionResponse.fromJson(Map<String, dynamic> json) {
    final rawId = json['inspection_id'];
    if (rawId == null || rawId.toString().trim().isEmpty) {
      throw const FormatException('Missing required field: inspection_id');
    }

    final rawFindings = json['findings'];
    final rawSources = json['legal_sources'];
    final rawAdvisory = json['personal_advisory'];
    final rawFacts = json['extracted_facts'];
    final rawQuality = json['view_quality'];

    return InspectionResponse(
      inspectionId: rawId.toString(),
      productName: _asString(json['product_name']),
      productCategory: _asString(json['product_category']),
      overallStatus: _asString(json['overall_status']) ?? 'NEEDS_REVIEW',
      extractedFacts: rawFacts is Map<String, dynamic> ? rawFacts : const {},
      findings: rawFindings is List
          ? rawFindings
              .whereType<Map<String, dynamic>>()
              .map(Finding.fromJson)
              .toList()
          : const [],
      legalSources: rawSources is List
          ? rawSources
              .whereType<Map<String, dynamic>>()
              .map(LegalSource.fromJson)
              .toList()
          : const [],
      personalAdvisory: rawAdvisory is Map<String, dynamic>
          ? PersonalAdvisory.fromJson(rawAdvisory)
          : null,
      reportPdfUrl: _asString(json['report_pdf_url']),
      viewQuality: rawQuality is List
          ? rawQuality
              .whereType<Map<String, dynamic>>()
              .map(ViewQualityResult.fromJson)
              .toList()
          : const [],
      cachedAtIso: _asString(json['cached_at_iso']),
    );
  }

  Map<String, dynamic> toJson() => {
        'inspection_id': inspectionId,
        'product_name': productName,
        'product_category': productCategory,
        'overall_status': overallStatus,
        'extracted_facts': extractedFacts,
        'findings': findings.map((f) => f.toJson()).toList(),
        'legal_sources': legalSources.map((s) => s.toJson()).toList(),
        'personal_advisory': personalAdvisory?.toJson(),
        'report_pdf_url': reportPdfUrl,
        'view_quality': viewQuality.map((q) => q.toJson()).toList(),
        'cached_at_iso': cachedAtIso ?? DateTime.now().toIso8601String(),
      };
}

class ProfileOption {
  const ProfileOption({required this.code, required this.label});

  final String code;
  final String label;

  factory ProfileOption.fromJson(Map<String, dynamic> json) => ProfileOption(
        code: _asString(json['code']) ?? '',
        label: _asString(json['label']) ?? '',
      );
}

class HealthProfileOptions {
  const HealthProfileOptions({
    required this.dietaryPreferences,
    required this.allergens,
    required this.healthConditions,
  });

  final List<ProfileOption> dietaryPreferences;
  final List<ProfileOption> allergens;
  final List<ProfileOption> healthConditions;

  factory HealthProfileOptions.fromJson(Map<String, dynamic> json) {
    List<ProfileOption> parseList(Object? raw) => raw is List
        ? raw
            .whereType<Map<String, dynamic>>()
            .map(ProfileOption.fromJson)
            .where((o) => o.code.isNotEmpty)
            .toList()
        : const [];

    return HealthProfileOptions(
      dietaryPreferences: parseList(json['dietary_preferences']),
      allergens: parseList(json['allergens']),
      healthConditions: parseList(json['health_conditions']),
    );
  }
}

class HealthProfile {
  const HealthProfile({
    this.dietaryPreference = 'any',
    this.allergens = const [],
    this.healthConditions = const [],
    this.customAvoidList = const [],
    this.otherAllergies,
    this.otherHealthNotes,
    this.profileCompleted = false,
    this.updatedAt,
  });

  final String dietaryPreference;
  final List<String> allergens;
  final List<String> healthConditions;
  final List<String> customAvoidList;
  final String? otherAllergies;
  final String? otherHealthNotes;
  final bool profileCompleted;
  final String? updatedAt;

  bool get hasAnyRestriction =>
      dietaryPreference != 'any' ||
      allergens.isNotEmpty ||
      healthConditions.isNotEmpty ||
      customAvoidList.isNotEmpty ||
      (otherAllergies?.isNotEmpty ?? false) ||
      (otherHealthNotes?.isNotEmpty ?? false);

  factory HealthProfile.fromJson(Map<String, dynamic> json) {
    List<String> strList(Object? raw) => raw is List
        ? raw.map((e) => e.toString().trim()).where((s) => s.isNotEmpty).toList()
        : const [];

    return HealthProfile(
      dietaryPreference: _asString(json['dietary_preference']) ?? 'any',
      allergens: strList(json['allergens']),
      healthConditions: strList(json['health_conditions']),
      customAvoidList: strList(json['custom_avoid_list']),
      otherAllergies: _asString(json['other_allergies']),
      otherHealthNotes: _asString(json['other_health_notes']),
      profileCompleted: json['profile_completed'] == true,
      updatedAt: _asString(json['updated_at']),
    );
  }

  Map<String, dynamic> toJson() => {
        'dietary_preference': dietaryPreference,
        'allergens': allergens,
        'health_conditions': healthConditions,
        'custom_avoid_list': customAvoidList,
        'other_allergies': otherAllergies,
        'other_health_notes': otherHealthNotes,
        'consent_accepted': true,
      };
}

enum ApiErrorKind {
  network,
  timeout,
  validation,
  qualityGate,
  notFound,
  server,
  cancelled,
  unknown,
}

class ApiErrorInfo {
  const ApiErrorInfo({
    required this.kind,
    required this.message,
    required this.retryable,
    this.statusCode,
    this.failedViews = const [],
  });

  final ApiErrorKind kind;
  final String message;
  final bool retryable;
  final int? statusCode;
  final List<ViewQualityResult> failedViews;
}

String? _asString(Object? value) {
  if (value == null) return null;
  final str = value.toString().trim();
  return str.isEmpty ? null : str;
}

int? _asInt(Object? value) {
  if (value is int) return value;
  if (value is num) return value.toInt();
  if (value is String) return int.tryParse(value.trim());
  return null;
}
