import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/config/app_config.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../core/utils/formatters.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';
import '../../widgets/status_pill.dart';

class FindingDetailScreen extends ConsumerWidget {
  const FindingDetailScreen({
    super.key,
    required this.ruleCode,
    this.inspectionId,
    this.findingId,
  });

  final String ruleCode;
  final String? inspectionId;
  final String? findingId;

  Future<void> _openWithFallback(
    BuildContext context, {
    required String? primaryUrl,
    required String? fallbackUrl,
  }) async {
    final candidates = [primaryUrl, fallbackUrl]
        .whereType<String>()
        .where((u) => u.isNotEmpty)
        .toList();

    if (candidates.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('No regulatory link is attached to this finding.'),
        ),
      );
      return;
    }

    for (var i = 0; i < candidates.length; i++) {
      final uri = Uri.tryParse(candidates[i]);
      if (uri == null) continue;
      try {
        // Open inside an in-app Custom Tab instead of kicking the user out to Chrome.
        final ok = await launchUrl(uri, mode: LaunchMode.inAppBrowserView);
        if (ok) return;
      } catch (_) {
        try {
          final fallbackOk =
              await launchUrl(uri, mode: LaunchMode.platformDefault);
          if (fallbackOk) return;
        } catch (_) {
          // Fall through to backup URL
        }
      }
    }

    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Could not open link directly. Use Copy Link to open it manually.',
          ),
        ),
      );
    }
  }

  Future<void> _copyText(
    BuildContext context,
    String text,
    String toast,
  ) async {
    await Clipboard.setData(ClipboardData(text: text));
    unawaited(HapticFeedback.selectionClick());
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(toast)),
      );
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final colors = context.appColors;
    final state = ref.watch(appControllerProvider).state;
    final inspection =
        inspectionId != null ? state.inspectionsById[inspectionId] : null;

    Finding? finding;
    if (inspection != null) {
      for (final f in inspection.findings) {
        if (findingId != null &&
            findingId!.isNotEmpty &&
            f.id?.toString() == findingId) {
          finding = f;
          break;
        }
        if (f.ruleCode == ruleCode) {
          finding = f;
          break;
        }
      }
    }

    if (finding == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Finding Detail')),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: AppCard(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.description_outlined,
                    size: 30,
                    color: colors.textMuted,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Finding not found',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Return to the inspection report and tap a finding again.',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    }

    final meta = getComplianceStatusStyle(
      finding.status,
      colors: colors,
      ruleCode: finding.ruleCode,
    );
    final isPhysical =
        isPhysicalMeasurementRule(finding.ruleCode, finding.status);

    LegalSource? matchingSource;
    for (final s in inspection!.legalSources) {
      if (s.documentId != null && s.documentId == finding.citation?.documentId) {
        matchingSource = s;
        break;
      }
    }

    final sha256 =
        finding.citation?.documentSha256 ?? matchingSource?.documentSha256;
    final smartUrl = AppConfig.resolveAbsoluteUrl(
      finding.citation?.smartOpenUrl,
      baseUrl: state.apiBaseUrl,
    );
    final officialUrl = AppConfig.resolveAbsoluteUrl(
      finding.citation?.officialUrl,
      baseUrl: state.apiBaseUrl,
    );
    final mirrorUrl = AppConfig.resolveAbsoluteUrl(
      finding.citation?.mirrorUrl ?? matchingSource?.mirrorUrl,
      baseUrl: state.apiBaseUrl,
    );
    // Prefer direct public official PDF URL so the user isn't redirected
    // through a localhost backend tab on mobile.
    final primaryUrl = officialUrl ?? smartUrl;

    return Scaffold(
      appBar: AppBar(title: const Text('Finding Detail')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  StatusPill(meta: meta),
                  const SizedBox(height: AppSpacing.sm),
                  Text(
                    Formatters.humanizeRuleCode(finding.ruleCode),
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  if (finding.ruleCode != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      finding.ruleCode!,
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w500,
                        color: colors.textMuted,
                        letterSpacing: 0.3,
                      ),
                    ),
                  ],
                  if (isPhysical) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Container(
                      padding: const EdgeInsets.all(AppSpacing.sm),
                      decoration: BoxDecoration(
                        color: colors.status.warningBg,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(color: colors.status.warningBorder),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            Icons.straighten_rounded,
                            size: 16,
                            color: colors.status.warningText,
                          ),
                          const SizedBox(width: AppSpacing.xs),
                          Expanded(
                            child: Text(
                              '$kPhysicalMeasurementLabel — this is not a scan failure.',
                              style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w500,
                                color: colors.status.warningText,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _DetailSection(
                    label: 'OBSERVED VALUE',
                    value: Formatters.formatObservedValue(finding.observedValue),
                    bold: true,
                  ),
                  Divider(height: AppSpacing.lg, color: colors.border),
                  _DetailSection(
                    label: 'EXPECTED RULE',
                    value: finding.expectedRule ??
                        'No expected rule text provided.',
                  ),
                  Divider(height: AppSpacing.lg, color: colors.border),
                  _DetailSection(
                    label: 'RATIONALE',
                    value: finding.rationale ??
                        'No additional rationale recorded.',
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'STATUTORY CITATION & PROVENANCE',
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600,
                      color: colors.textMuted,
                      letterSpacing: 0.4,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    finding.citation?.documentTitle ??
                        'Regulatory source document',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Clause: ${finding.citation?.cite ?? 'Not specified'}',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  if (finding.citation?.pageStart != null) ...[
                    const SizedBox(height: 2),
                    Text(
                      'Page: ${finding.citation!.pageStart}',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          'SHA-256: ${Formatters.truncateSha256(sha256)}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                      if (sha256 != null && sha256.isNotEmpty)
                        TextButton.icon(
                          onPressed: () => _copyText(
                            context,
                            sha256,
                            'Full SHA-256 hash copied',
                          ),
                          icon: const Icon(Icons.copy_rounded, size: 15),
                          label: const Text('Copy'),
                          style: TextButton.styleFrom(
                            foregroundColor: colors.link,
                            visualDensity: VisualDensity.compact,
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  AppButton(
                    label: 'Open Official Source',
                    icon: Icons.open_in_new_rounded,
                    fullWidth: true,
                    onPressed: primaryUrl == null
                        ? null
                        : () => _openWithFallback(
                              context,
                              primaryUrl: primaryUrl,
                              fallbackUrl: mirrorUrl,
                            ),
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  AppButton(
                    label: 'Open Backup Copy',
                    icon: Icons.cloud_download_outlined,
                    variant: AppButtonVariant.outline,
                    fullWidth: true,
                    onPressed: mirrorUrl == null
                        ? null
                        : () => _openWithFallback(
                              context,
                              primaryUrl: mirrorUrl,
                              fallbackUrl: officialUrl,
                            ),
                  ),
                  if (primaryUrl != null) ...[
                    const SizedBox(height: 4),
                    Center(
                      child: TextButton.icon(
                        onPressed: () => _copyText(
                          context,
                          primaryUrl,
                          'Source link copied to clipboard',
                        ),
                        icon: const Icon(Icons.link_rounded, size: 16),
                        label: const Text('Copy source link'),
                        style: TextButton.styleFrom(
                          foregroundColor: colors.link,
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}

class _DetailSection extends StatelessWidget {
  const _DetailSection({
    required this.label,
    required this.value,
    this.bold = false,
  });

  final String label;
  final String value;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: TextStyle(
            fontSize: 11.5,
            fontWeight: FontWeight.w600,
            color: colors.textMuted,
            letterSpacing: 0.4,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          value,
          style: TextStyle(
            fontSize: 14,
            height: 1.45,
            fontWeight: bold ? FontWeight.w500 : FontWeight.w400,
            color: bold ? colors.text : colors.textSecondary,
          ),
        ),
      ],
    );
  }
}
