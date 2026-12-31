import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/theme/status_style.dart';
import '../../../data/models/inspection_models.dart';

class KpiStrip extends StatelessWidget {
  const KpiStrip({super.key, required this.findings});

  final List<Finding> findings;

  @override
  Widget build(BuildContext context) {
    final p = context.appColors.status;
    var passed = 0;
    var violations = 0;
    var review = 0;
    var na = 0;

    for (final f in findings) {
      switch (normalizeComplianceStatus(f.status)) {
        case ComplianceStatus.compliant:
          passed++;
          break;
        case ComplianceStatus.nonCompliant:
          violations++;
          break;
        case ComplianceStatus.needsReview:
          review++;
          break;
        case ComplianceStatus.notApplicable:
          na++;
          break;
      }
    }

    final tiles = [
      ('Passed', passed, p.successText, p.successBg, p.successBorder),
      ('Violations', violations, p.dangerText, p.dangerBg, p.dangerBorder),
      ('Review', review, p.warningText, p.warningBg, p.warningBorder),
      ('N/A', na, p.neutralText, p.neutralBg, p.neutralBorder),
    ];

    return Row(
      children: tiles.asMap().entries.map((entry) {
        final (label, count, fg, bg, border) = entry.value;
        return Expanded(
          child: Padding(
            padding: EdgeInsets.only(left: entry.key == 0 ? 0 : AppSpacing.xs),
            child: Semantics(
              label: '$label: $count',
              child: Container(
                padding: const EdgeInsets.symmetric(
                  vertical: AppSpacing.sm,
                  horizontal: 4,
                ),
                decoration: BoxDecoration(
                  color: bg,
                  borderRadius: BorderRadius.circular(AppRadius.md),
                  border: Border.all(color: border),
                ),
                child: Column(
                  children: [
                    Text(
                      '$count',
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w700,
                        color: fg,
                        letterSpacing: -0.3,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                        color: fg,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        );
      }).toList(),
    );
  }
}
