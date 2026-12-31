import 'package:flutter_test/flutter_test.dart';
import 'package:label_compliance_scanner/data/fixtures/mock_fixtures.dart';
import 'package:label_compliance_scanner/data/models/inspection_models.dart';

void main() {
  group('InspectionResponse parsing & serialization', () {
    test('round-trips NEEDS_REVIEW + AVOID payload through toJson/fromJson', () {
      final parsed =
          InspectionResponse.fromJson(mockInspectionNeedsReviewAvoidJson);
      expect(parsed.inspectionId, '1042');
      expect(parsed.overallStatus, 'NEEDS_REVIEW');
      expect(parsed.personalAdvisory?.overallFit, 'AVOID');
      expect(parsed.findings.length, 8);
      expect(parsed.legalSources.length, 2);

      final roundTrip = InspectionResponse.fromJson(parsed.toJson());
      expect(roundTrip.inspectionId, '1042');
      expect(roundTrip.overallStatus, 'NEEDS_REVIEW');
      expect(roundTrip.personalAdvisory?.overallFit, 'AVOID');
      expect(roundTrip.findings.length, 8);
      expect(roundTrip.cachedAtIso, isNotNull);
    });

    test('parses COMPLIANT + NO_PROFILE mock payload', () {
      final parsed =
          InspectionResponse.fromJson(mockInspectionCompliantNoProfileJson);
      expect(parsed.overallStatus, 'COMPLIANT');
      expect(parsed.personalAdvisory?.overallFit, 'NO_PROFILE');
      expect(parsed.findings.length, 3);
    });

    test('tolerates missing optional fields and unexpected keys', () {
      final parsed = InspectionResponse.fromJson({
        'inspection_id': 99,
        'overall_status': 'NON_COMPLIANT',
        'findings': [
          {
            'status': 'NON_COMPLIANT',
            'observed_value': 42,
            'extra_backend_field': 'ignored',
          },
        ],
        'unknown_top_level_key': true,
      });

      expect(parsed.inspectionId, '99');
      expect(parsed.productName, isNull);
      expect(parsed.findings.first.observedValue, 42);
      expect(parsed.findings.first.ruleCode, isNull);
      expect(parsed.personalAdvisory, isNull);
      expect(parsed.legalSources, isEmpty);
    });

    test('maps passed_quality and quality_issues aliases', () {
      final parsed = InspectionResponse.fromJson({
        'inspection_id': 'abc-123',
        'overall_status': 'NEEDS_REVIEW',
        'view_quality': [
          {
            'view': 'nutrition',
            'passed_quality': false,
            'quality_issues': ['Too blurry'],
          },
        ],
      });

      expect(parsed.viewQuality.length, 1);
      expect(parsed.viewQuality.first.view, 'nutrition');
      expect(parsed.viewQuality.first.passed, isFalse);
      expect(parsed.viewQuality.first.issues, ['Too blurry']);
    });

    test('parses and serializes HealthProfile cleanly', () {
      final profile = HealthProfile.fromJson({
        'dietary_preference': 'vegan',
        'allergens': ['milk', 'soy'],
        'health_conditions': ['diabetes_low_sugar'],
        'custom_avoid_list': ['Palm oil'],
        'other_allergies': 'Mustard',
        'profile_completed': true,
      });
      expect(profile.hasAnyRestriction, isTrue);
      expect(profile.toJson()['consent_accepted'], isTrue);
      expect(profile.allergens, ['milk', 'soy']);
    });

    test('throws FormatException when inspection_id is missing', () {
      expect(
        () => InspectionResponse.fromJson({'overall_status': 'COMPLIANT'}),
        throwsFormatException,
      );
    });
  });
}
