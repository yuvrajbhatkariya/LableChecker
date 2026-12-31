import 'package:flutter_test/flutter_test.dart';
import 'package:label_compliance_scanner/core/theme/app_tokens.dart';
import 'package:label_compliance_scanner/core/theme/status_style.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  group('status-to-style mapping (Regulatory Trust palette)', () {
    test('maps statutory statuses to exact Regulatory Trust verdict colors', () {
      final nonCompliant = getComplianceStatusStyle('NON_COMPLIANT');
      expect(nonCompliant.textColor, const Color(0xFFB91C1C));
      expect(nonCompliant.backgroundColor, const Color(0xFFFEF2F2));
      expect(nonCompliant.icon, Icons.cancel_rounded);

      final needsReview = getComplianceStatusStyle('NEEDS_REVIEW');
      expect(needsReview.textColor, const Color(0xFFB45309));
      expect(needsReview.backgroundColor, const Color(0xFFFFFBEB));
      expect(needsReview.icon, Icons.error_rounded);

      final compliant = getComplianceStatusStyle('COMPLIANT');
      expect(compliant.textColor, const Color(0xFF15803D));
      expect(compliant.backgroundColor, const Color(0xFFECFDF5));
      expect(compliant.icon, Icons.check_circle_rounded);

      final na = getComplianceStatusStyle('NOT_APPLICABLE');
      expect(na.textColor, const Color(0xFF475569));
      expect(na.backgroundColor, const Color(0xFFF1F5F9));
      expect(na.icon, Icons.remove_circle_rounded);
    });

    test('maps personal advisory fit independently with icons', () {
      expect(getAdvisoryStatusStyle('AVOID').textColor, const Color(0xFFB91C1C));
      expect(
        getAdvisoryStatusStyle('CAUTION').textColor,
        const Color(0xFFB45309),
      );
      expect(
        getAdvisoryStatusStyle('SUITABLE').textColor,
        const Color(0xFF15803D),
      );
      expect(getAdvisoryStatusStyle('MATCH').textColor, const Color(0xFF15803D));
      expect(
        getAdvisoryStatusStyle('NO_PROFILE').textColor,
        const Color(0xFF475569),
      );
    });

    test('uses distinct dark-mode tokens', () {
      final dark = getComplianceStatusStyle(
        'NON_COMPLIANT',
        colors: AppSemanticColors.dark,
      );
      expect(
        dark.backgroundColor,
        isNot(AppSemanticColors.light.status.dangerBg),
      );
      expect(dark.icon, Icons.cancel_rounded);
    });

    test('labels physical measurement rules as requiring physical check', () {
      expect(isPhysicalMeasurementRule('pdp_area_cm2', 'NEEDS_REVIEW'), isTrue);
      expect(
        isPhysicalMeasurementRule('numeral_height_mm', 'NEEDS_REVIEW'),
        isTrue,
      );
      expect(isPhysicalMeasurementRule('pdp_area_cm2', 'COMPLIANT'), isFalse);
      expect(
        isPhysicalMeasurementRule('fssai_license_presence', 'NEEDS_REVIEW'),
        isFalse,
      );

      final meta = getComplianceStatusStyle(
        'NEEDS_REVIEW',
        ruleCode: 'pdp_area_cm2',
      );
      expect(meta.label, kPhysicalMeasurementLabel);
      expect(meta.semanticsLabel, contains(kPhysicalMeasurementLabel));
    });
  });
}
