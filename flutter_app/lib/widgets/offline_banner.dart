import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';

class OfflineBanner extends StatelessWidget {
  const OfflineBanner({
    super.key,
    required this.isOffline,
    required this.isMockMode,
  });

  final bool isOffline;
  final bool isMockMode;

  @override
  Widget build(BuildContext context) {
    if (!isOffline && !isMockMode) return const SizedBox.shrink();
    final colors = context.appColors;

    final bg = isOffline ? colors.status.warningBg : colors.surfaceMuted;
    final border =
        isOffline ? colors.status.warningBorder : colors.borderStrong;
    final fg = isOffline ? colors.status.warningText : colors.textSecondary;

    return Semantics(
      liveRegion: true,
      child: Container(
        margin: const EdgeInsets.only(bottom: AppSpacing.sm),
        padding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.sm,
          vertical: AppSpacing.xs,
        ),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(AppRadius.md),
          border: Border.all(color: border),
        ),
        child: Row(
          children: [
            Icon(
              isOffline ? Icons.cloud_off_rounded : Icons.science_outlined,
              size: 16,
              color: fg,
            ),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Text(
                isOffline
                    ? 'You are offline. Cached reports and PDFs still open; live scans require internet.'
                    : 'Demo Mock Mode active — sample payloads & mock PDFs work without a backend.',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w500,
                  color: fg,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
