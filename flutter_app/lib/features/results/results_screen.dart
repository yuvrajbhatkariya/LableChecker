import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../core/utils/errors.dart';
import '../../core/utils/formatters.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';
import '../../widgets/precedence_help_dialog.dart';
import '../../widgets/skeleton_loader.dart';
import '../../widgets/status_pill.dart';
import 'widgets/finding_card.dart';
import 'widgets/kpi_strip.dart';
import 'widgets/personal_advisory_card.dart';

class ResultsScreen extends ConsumerStatefulWidget {
  const ResultsScreen({super.key, required this.inspectionId});

  final String inspectionId;

  @override
  ConsumerState<ResultsScreen> createState() => _ResultsScreenState();
}

class _ResultsScreenState extends ConsumerState<ResultsScreen> {
  bool _loading = false;
  bool _recomputing = false;
  bool _pdfBusy = false;
  ApiErrorInfo? _error;
  bool _showCompliant = false;

  @override
  void initState() {
    super.initState();
    final cached = ref
        .read(appControllerProvider)
        .state
        .inspectionsById[widget.inspectionId];
    if (cached == null) {
      unawaited(_fetch());
    }
  }

  Future<void> _fetch({bool recompute = false}) async {
    setState(() {
      if (recompute) {
        _recomputing = true;
      } else {
        _loading = true;
      }
      _error = null;
    });
    final notifier = ref.read(appControllerProvider);
    final repo = ref.read(inspectionsRepositoryProvider);
    try {
      final result = await repo.getInspectionById(
        widget.inspectionId,
        useMockApi: notifier.state.useMockApi,
        recomputeAdvisory: recompute,
      );
      notifier.storeInspection(result);
      if (recompute && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Personal advisory refreshed against your profile.'),
          ),
        );
      }
    } catch (err) {
      final info = normalizeApiError(err);
      if (mounted) {
        if (recompute) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(info.message)),
          );
        } else {
          setState(() => _error = info);
        }
      }
    } finally {
      if (mounted) {
        setState(() {
          _loading = false;
          _recomputing = false;
        });
      }
    }
  }

  Future<void> _handlePdfAction(
    InspectionResponse inspection, {
    required bool share,
  }) async {
    setState(() => _pdfBusy = true);
    try {
      final repo = ref.read(inspectionsRepositoryProvider);
      final useMock = ref.read(appControllerProvider).state.useMockApi;
      final file = await repo.downloadOrGetCachedPdf(
        inspection,
        useMockApi: useMock,
      );
      unawaited(HapticFeedback.lightImpact());
      if (share) {
        await Share.shareXFiles(
          [XFile(file.path, mimeType: 'application/pdf')],
          subject:
              'Compliance Report #${inspection.inspectionId} — ${inspection.productName ?? 'Product'}',
        );
      } else {
        final result = await OpenFilex.open(file.path, type: 'application/pdf');
        if (result.type != ResultType.done && mounted) {
          // Graceful fallback to share sheet if no PDF viewer is installed
          await Share.shareXFiles(
            [XFile(file.path, mimeType: 'application/pdf')],
            subject: 'Compliance Report #${inspection.inspectionId}',
          );
        }
      }
    } catch (err) {
      if (mounted) {
        final info = normalizeApiError(err);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(info.message)),
        );
      }
    } finally {
      if (mounted) setState(() => _pdfBusy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final inspection = ref
        .watch(appControllerProvider)
        .state
        .inspectionsById[widget.inspectionId];

    if (_loading && inspection == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Compliance Report')),
        body: const ResultsSkeleton(),
      );
    }

    if (_error != null && inspection == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Compliance Report')),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(AppSpacing.md),
            child: AppCard(
              padding: const EdgeInsets.all(AppSpacing.lg),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.error_outline_rounded,
                    size: 36,
                    color: colors.status.dangerText,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  Text(
                    'Could not load report',
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    _error!.message,
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: AppSpacing.md),
                  AppButton(
                    label: 'Retry',
                    icon: Icons.refresh_rounded,
                    fullWidth: true,
                    onPressed: _fetch,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  AppButton(
                    label: 'Back Home',
                    variant: AppButtonVariant.outline,
                    fullWidth: true,
                    onPressed: () => context.go('/'),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    }

    if (inspection == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Compliance Report')),
        body: const SizedBox.shrink(),
      );
    }

    final overallMeta = getComplianceStatusStyle(
      inspection.overallStatus,
      colors: colors,
    );

    final violations = <Finding>[];
    final review = <Finding>[];
    final others = <Finding>[];

    for (final f in inspection.findings) {
      final status = normalizeComplianceStatus(f.status);
      if (status == ComplianceStatus.nonCompliant) {
        violations.add(f);
      } else if (status == ComplianceStatus.needsReview) {
        review.add(f);
      } else {
        others.add(f);
      }
    }
    final actionRequired = [...violations, ...review];

    void openDetail(Finding f, int index) {
      final ruleCode = f.ruleCode ?? 'finding_$index';
      final idParam = f.id?.toString() ?? '';
      context.push(
        '/finding/${Uri.encodeComponent(ruleCode)}?inspectionId=${Uri.encodeComponent(inspection.inspectionId)}&findingId=${Uri.encodeComponent(idParam)}',
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Compliance Report'),
        actions: [
          IconButton(
            tooltip: 'Share PDF Report',
            icon: const Icon(Icons.share_rounded),
            onPressed: _pdfBusy
                ? null
                : () => _handlePdfAction(inspection, share: true),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            // CARD 1: Statutory Compliance Verdict Banner
            AppCard(
              backgroundColor: overallMeta.backgroundColor,
              borderColor: overallMeta.borderColor,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          'STATUTORY COMPLIANCE VERDICT',
                          style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: overallMeta.textColor,
                            letterSpacing: 0.4,
                          ),
                        ),
                      ),
                      IconButton(
                        icon: Icon(
                          Icons.help_outline_rounded,
                          size: 19,
                          color: overallMeta.textColor,
                        ),
                        tooltip: 'How overall verdict is determined',
                        visualDensity: VisualDensity.compact,
                        onPressed: () => showPrecedenceHelpDialog(context),
                      ),
                    ],
                  ),
                  Text(
                    inspection.productName ??
                        'Inspection #${inspection.inspectionId}',
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    'ID #${inspection.inspectionId}${inspection.productCategory != null ? ' · ${inspection.productCategory!.replaceAll('_', ' ')}' : ''}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      StatusPill(meta: overallMeta),
                      AppButton(
                        label: 'Open PDF',
                        icon: Icons.picture_as_pdf_outlined,
                        variant: AppButtonVariant.outline,
                        compact: true,
                        loading: _pdfBusy,
                        onPressed: () =>
                            _handlePdfAction(inspection, share: false),
                      ),
                      AppButton(
                        label: 'Share',
                        icon: Icons.ios_share_rounded,
                        variant: AppButtonVariant.outline,
                        compact: true,
                        onPressed: _pdfBusy
                            ? null
                            : () => _handlePdfAction(inspection, share: true),
                      ),
                      AppButton(
                        label: 'Report Issue',
                        icon: Icons.gavel_outlined,
                        variant: AppButtonVariant.secondary,
                        compact: true,
                        onPressed: () => context.push(
                          '/report-authority?inspectionId=${Uri.encodeComponent(inspection.inspectionId)}',
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            KpiStrip(findings: inspection.findings),
            const SizedBox(height: AppSpacing.md),
            // CARD 2: Separate Personal Health & Allergy Fit
            PersonalAdvisoryCard(
              advisory: inspection.personalAdvisory,
              onEditProfile: () => context.push('/profile'),
              onRecompute: () => _fetch(recompute: true),
              recomputing: _recomputing,
            ),
            const SizedBox(height: AppSpacing.lg),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Action Required',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                Text(
                  '${actionRequired.length} item${actionRequired.length == 1 ? '' : 's'}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            if (actionRequired.isEmpty)
              AppCard(
                elevated: false,
                borderColor: colors.borderStrong,
                child: Row(
                  children: [
                    Icon(
                      Icons.check_circle_rounded,
                      color: colors.status.successText,
                    ),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Text(
                        'No statutory violations or items requiring review were flagged.',
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              )
            else
              ...actionRequired.asMap().entries.map(
                    (entry) => Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                      child: FindingCard(
                        finding: entry.value,
                        initiallyExpanded: entry.key == 0,
                        onOpenDetail: () => openDetail(entry.value, entry.key),
                      ),
                    ),
                  ),
            if (others.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              AppCard(
                padding: EdgeInsets.zero,
                child: Column(
                  children: [
                    InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.card),
                      onTap: () {
                        unawaited(HapticFeedback.selectionClick());
                        setState(() => _showCompliant = !_showCompliant);
                      },
                      child: Padding(
                        padding: const EdgeInsets.all(AppSpacing.md),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                'Passed & Not Applicable (${others.length})',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                            ),
                            Icon(
                              _showCompliant
                                  ? Icons.keyboard_arrow_up_rounded
                                  : Icons.keyboard_arrow_down_rounded,
                              color: colors.textMuted,
                            ),
                          ],
                        ),
                      ),
                    ),
                    if (_showCompliant)
                      ...others.asMap().entries.map((entry) {
                        final f = entry.value;
                        final meta = getComplianceStatusStyle(
                          f.status,
                          colors: colors,
                        );
                        return InkWell(
                          onTap: () => openDetail(f, entry.key),
                          child: Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AppSpacing.md,
                              vertical: AppSpacing.sm,
                            ),
                            decoration: BoxDecoration(
                              border: Border(
                                top: BorderSide(color: colors.border),
                              ),
                            ),
                            child: Row(
                              children: [
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        Formatters.humanizeRuleCode(f.ruleCode),
                                        style: TextStyle(
                                          fontSize: 14,
                                          fontWeight: FontWeight.w500,
                                          color: colors.text,
                                        ),
                                      ),
                                      if (f.citation?.cite != null)
                                        Text(
                                          f.citation!.cite!,
                                          style: Theme.of(context)
                                              .textTheme
                                              .bodySmall,
                                        ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: AppSpacing.xs),
                                StatusPill(meta: meta, compact: true),
                              ],
                            ),
                          ),
                        );
                      }),
                  ],
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}
