import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/theme/status_style.dart';
import '../../../data/models/inspection_models.dart';
import '../../../widgets/app_button.dart';
import '../../../widgets/app_card.dart';
import '../../../widgets/status_pill.dart';

class PersonalAdvisoryCard extends StatelessWidget {
  const PersonalAdvisoryCard({
    super.key,
    this.advisory,
    this.onEditProfile,
    this.onRecompute,
    this.recomputing = false,
  });

  final PersonalAdvisory? advisory;
  final VoidCallback? onEditProfile;
  final VoidCallback? onRecompute;
  final bool recomputing;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final meta = getAdvisoryStatusStyle(advisory?.overallFit, colors: colors);
    final alerts = advisory?.alerts ?? const [];

    return Semantics(
      label: 'Personal Health and Allergy Fit. ${meta.semanticsLabel}',
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'PERSONAL HEALTH & ALLERGY FIT',
                        style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.w600,
                          color: colors.textMuted,
                          letterSpacing: 0.4,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        'Separate from statutory verdict',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.xs),
                StatusPill(meta: meta),
              ],
            ),
            if (advisory?.advisorMode != null &&
                advisory!.advisorMode != 'none') ...[
              const SizedBox(height: 6),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: colors.surfaceMuted,
                  borderRadius: BorderRadius.circular(AppRadius.pill),
                ),
                child: Text(
                  'Mode: ${advisory!.advisorMode!.replaceAll('_', ' ')}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.xs),
            Text(
              advisory?.summary ??
                  'Set up your dietary preferences and allergies for tailored alerts.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            if (alerts.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              ...alerts.map((alert) {
                final high = alert.severity == 'high';
                final med = alert.severity == 'medium';
                final fg = high
                    ? colors.status.dangerText
                    : med
                        ? colors.status.warningText
                        : colors.textSecondary;
                final bg = high
                    ? colors.status.dangerBg
                    : med
                        ? colors.status.warningBg
                        : colors.surfaceMuted;
                final border = high
                    ? colors.status.dangerBorder
                    : med
                        ? colors.status.warningBorder
                        : colors.border;

                return Container(
                  margin: const EdgeInsets.only(bottom: AppSpacing.xs),
                  padding: const EdgeInsets.all(AppSpacing.sm),
                  decoration: BoxDecoration(
                    color: bg,
                    borderRadius: BorderRadius.circular(AppRadius.md),
                    border: Border.all(color: border),
                  ),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(
                        high
                            ? Icons.error_rounded
                            : med
                                ? Icons.warning_amber_rounded
                                : Icons.info_outline_rounded,
                        size: 16,
                        color: fg,
                      ),
                      const SizedBox(width: AppSpacing.xs),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              alert.message ??
                                  alert.trigger ??
                                  'Check ingredient declaration',
                              style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w500,
                                color: fg,
                              ),
                            ),
                            if (alert.matchedTerms.isNotEmpty) ...[
                              const SizedBox(height: 2),
                              Text(
                                'Matched: ${alert.matchedTerms.join(', ')}',
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              }),
            ],
            if (advisory?.disclaimer != null) ...[
              const SizedBox(height: 4),
              Text(
                advisory!.disclaimer!,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
            if (onEditProfile != null || onRecompute != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xs,
                children: [
                  if (onEditProfile != null)
                    AppButton(
                      label: meta.code == 'NO_PROFILE'
                          ? 'Set Up Health Profile'
                          : 'Edit Profile',
                      icon: Icons.favorite_outline_rounded,
                      variant: AppButtonVariant.secondary,
                      compact: true,
                      onPressed: onEditProfile,
                    ),
                  if (onRecompute != null)
                    AppButton(
                      label: 'Re-check Fit',
                      icon: Icons.refresh_rounded,
                      variant: AppButtonVariant.outline,
                      compact: true,
                      loading: recomputing,
                      onPressed: onRecompute,
                    ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}
