import 'package:material_ui/material_ui.dart';

import 'app_tokens.dart';

enum ComplianceStatus { compliant, nonCompliant, needsReview, notApplicable }

enum AdvisoryFitStatus {
  suitable,
  match,
  caution,
  avoid,
  verifyManually,
  noProfile,
}

enum StatusTone { success, danger, warning, neutral }

class StatusStyleMeta {
  const StatusStyleMeta({
    required this.code,
    required this.label,
    required this.shortLabel,
    required this.tone,
    required this.icon,
    required this.textColor,
    required this.backgroundColor,
    required this.borderColor,
    required this.semanticsLabel,
  });

  final String code;
  final String label;
  final String shortLabel;
  final StatusTone tone;
  final IconData icon;
  final Color textColor;
  final Color backgroundColor;
  final Color borderColor;
  final String semanticsLabel;
}

const String kPhysicalMeasurementLabel = 'Requires physical measurement on pack';

const Set<String> _physicalMeasurementRules = {
  'pdp_area_cm2',
  'numeral_height_mm',
  'font_size_mm',
  'letter_height_mm',
  'declaration_font_height',
  'net_qty_numeral_height',
  'lm_numeral_height_mm',
  'fssai_logo_height_mm',
  'veg_symbol_size_mm',
};

ComplianceStatus normalizeComplianceStatus(String? raw) {
  final val = (raw ?? '').trim().toUpperCase();
  if (val == 'COMPLIANT' || val == 'PASS' || val == 'PASSED') {
    return ComplianceStatus.compliant;
  }
  if (val == 'NON_COMPLIANT' ||
      val == 'FAIL' ||
      val == 'FAILED' ||
      val == 'VIOLATION') {
    return ComplianceStatus.nonCompliant;
  }
  if (val == 'NEEDS_REVIEW' ||
      val == 'REVIEW' ||
      val == 'WARNING' ||
      val == 'MANUAL_REVIEW') {
    return ComplianceStatus.needsReview;
  }
  return ComplianceStatus.notApplicable;
}

AdvisoryFitStatus normalizeAdvisoryFitStatus(String? raw) {
  final val = (raw ?? '').trim().toUpperCase();
  return switch (val) {
    'AVOID' => AdvisoryFitStatus.avoid,
    'CAUTION' => AdvisoryFitStatus.caution,
    'VERIFY_MANUALLY' => AdvisoryFitStatus.verifyManually,
    'MATCH' => AdvisoryFitStatus.match,
    'SUITABLE' => AdvisoryFitStatus.suitable,
    _ => AdvisoryFitStatus.noProfile,
  };
}

/// Returns true when a rule requires a physical ruler/caliper check on pack
/// and must be labeled "Requires physical measurement on pack" rather than a
/// scan failure.
bool isPhysicalMeasurementRule(String? ruleCode, String? status) {
  if (ruleCode == null || status == null) return false;
  if (normalizeComplianceStatus(status) != ComplianceStatus.needsReview) {
    return false;
  }
  final norm = ruleCode.trim().toLowerCase();
  if (_physicalMeasurementRules.contains(norm)) return true;
  return norm.contains('pdp_area') ||
      norm.contains('numeral_height') ||
      norm.contains('font_height') ||
      norm.contains('_cm2') ||
      norm.contains('_mm');
}

(Color, Color, Color) _colorsForTone(StatusTone tone, StatusPaletteColors p) =>
    switch (tone) {
      StatusTone.danger => (p.dangerText, p.dangerBg, p.dangerBorder),
      StatusTone.warning => (p.warningText, p.warningBg, p.warningBorder),
      StatusTone.success => (p.successText, p.successBg, p.successBorder),
      StatusTone.neutral => (p.neutralText, p.neutralBg, p.neutralBorder),
    };

StatusStyleMeta getComplianceStatusStyle(
  String? rawStatus, {
  AppSemanticColors colors = AppSemanticColors.light,
  String? ruleCode,
}) {
  final status = normalizeComplianceStatus(rawStatus);
  final physical = isPhysicalMeasurementRule(ruleCode, rawStatus);

  switch (status) {
    case ComplianceStatus.nonCompliant:
      final (fg, bg, border) = _colorsForTone(StatusTone.danger, colors.status);
      return StatusStyleMeta(
        code: 'NON_COMPLIANT',
        label: 'Non-Compliant',
        shortLabel: 'Violation',
        tone: StatusTone.danger,
        icon: Icons.cancel_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Statutory status: Non-Compliant violation',
      );
    case ComplianceStatus.needsReview:
      final (fg, bg, border) = _colorsForTone(StatusTone.warning, colors.status);
      return StatusStyleMeta(
        code: 'NEEDS_REVIEW',
        label: physical ? kPhysicalMeasurementLabel : 'Needs Review',
        shortLabel: physical ? 'Physical check' : 'Needs Review',
        tone: StatusTone.warning,
        icon: physical ? Icons.straighten_rounded : Icons.error_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: physical
            ? 'Statutory status: Needs Review. $kPhysicalMeasurementLabel'
            : 'Statutory status: Needs Review',
      );
    case ComplianceStatus.compliant:
      final (fg, bg, border) = _colorsForTone(StatusTone.success, colors.status);
      return StatusStyleMeta(
        code: 'COMPLIANT',
        label: 'Compliant',
        shortLabel: 'Passed',
        tone: StatusTone.success,
        icon: Icons.check_circle_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Statutory status: Compliant',
      );
    case ComplianceStatus.notApplicable:
      final (fg, bg, border) = _colorsForTone(StatusTone.neutral, colors.status);
      return StatusStyleMeta(
        code: 'NOT_APPLICABLE',
        label: 'Not Applicable',
        shortLabel: 'N/A',
        tone: StatusTone.neutral,
        icon: Icons.remove_circle_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Statutory status: Not Applicable',
      );
  }
}

StatusStyleMeta getAdvisoryStatusStyle(
  String? rawFit, {
  AppSemanticColors colors = AppSemanticColors.light,
}) {
  final fit = normalizeAdvisoryFitStatus(rawFit);

  switch (fit) {
    case AdvisoryFitStatus.avoid:
      final (fg, bg, border) = _colorsForTone(StatusTone.danger, colors.status);
      return StatusStyleMeta(
        code: 'AVOID',
        label: 'Avoid',
        shortLabel: 'Avoid',
        tone: StatusTone.danger,
        icon: Icons.block_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: Avoid this product',
      );
    case AdvisoryFitStatus.caution:
      final (fg, bg, border) = _colorsForTone(StatusTone.warning, colors.status);
      return StatusStyleMeta(
        code: 'CAUTION',
        label: 'Caution',
        shortLabel: 'Caution',
        tone: StatusTone.warning,
        icon: Icons.warning_amber_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: Exercise caution',
      );
    case AdvisoryFitStatus.verifyManually:
      final (fg, bg, border) = _colorsForTone(StatusTone.warning, colors.status);
      return StatusStyleMeta(
        code: 'VERIFY_MANUALLY',
        label: 'Verify Manually',
        shortLabel: 'Verify',
        tone: StatusTone.warning,
        icon: Icons.help_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: Verify package manually',
      );
    case AdvisoryFitStatus.match:
      final (fg, bg, border) = _colorsForTone(StatusTone.success, colors.status);
      return StatusStyleMeta(
        code: 'MATCH',
        label: 'Match',
        shortLabel: 'Match',
        tone: StatusTone.success,
        icon: Icons.verified_user_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: Matches your profile',
      );
    case AdvisoryFitStatus.suitable:
      final (fg, bg, border) = _colorsForTone(StatusTone.success, colors.status);
      return StatusStyleMeta(
        code: 'SUITABLE',
        label: 'Suitable',
        shortLabel: 'Suitable',
        tone: StatusTone.success,
        icon: Icons.verified_user_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: Suitable for your profile',
      );
    case AdvisoryFitStatus.noProfile:
      final (fg, bg, border) = _colorsForTone(StatusTone.neutral, colors.status);
      return StatusStyleMeta(
        code: 'NO_PROFILE',
        label: 'No Profile',
        shortLabel: 'No Profile',
        tone: StatusTone.neutral,
        icon: Icons.person_outline_rounded,
        textColor: fg,
        backgroundColor: bg,
        borderColor: border,
        semanticsLabel: 'Personal health advisory: No profile configured',
      );
  }
}

/// Informational copy ONLY for the help tooltip explaining backend worst-case
/// precedence. The app MUST NEVER compute or overwrite backend overall_status.
class WorstCasePrecedenceGuide {
  const WorstCasePrecedenceGuide._();

  static const String title = 'How the overall verdict is determined';
  static const String summary =
      'All compliance verdicts are computed by the server against FSSAI & Legal Metrology rules using worst-case precedence:';
  static const List<String> rules = [
    'Any NON_COMPLIANT finding → overall status is NON_COMPLIANT',
    'Else any NEEDS_REVIEW finding → overall status is NEEDS_REVIEW',
    'Else → overall status is COMPLIANT',
  ];
  static const String note =
      'Your Personal Health & Allergy Fit is evaluated completely separately. A product can be NEEDS_REVIEW statutorily while marked AVOID for your personal profile.';
}
