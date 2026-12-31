import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/utils/errors.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

class AnalyzingScreen extends ConsumerStatefulWidget {
  const AnalyzingScreen({super.key});

  @override
  ConsumerState<AnalyzingScreen> createState() => _AnalyzingScreenState();
}

class _AnalyzingScreenState extends ConsumerState<AnalyzingScreen> {
  static const List<String> _steps = [
    'Checking photo quality',
    'Extracting label facts',
    'Checking FSSAI & Legal Metrology rules',
    'Matching your profile',
  ];

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance
        .addPostFrameCallback((_) => unawaited(_runAnalysis()));
  }

  Future<void> _runAnalysis() async {
    final notifier = ref.read(appControllerProvider);
    final repo = ref.read(inspectionsRepositoryProvider);
    final photos = notifier.state.orderedPhotos;

    if (photos.isEmpty) {
      notifier.setUploadError(
        const ApiErrorInfo(
          kind: ApiErrorKind.validation,
          message: 'Please capture at least one label photo before analyzing.',
          retryable: false,
        ),
      );
      return;
    }

    final token = notifier.beginSubmission();
    try {
      final result = await repo.createInspection(
        photos: photos,
        useMockApi: notifier.state.useMockApi,
        simulateQualityFailure: notifier.state.simulateQualityFailure,
        productName: notifier.state.productName,
        productCategory: notifier.state.productCategory,
        pdpAreaCm2: notifier.state.packAreaCm2,
        cancelToken: token,
        onStepChange: notifier.setAnalyzingStep,
      );
      notifier.storeInspection(result);
      notifier.setSimulateQualityFailure(false);
      if (result.viewQuality.any((v) => !v.passed)) {
        notifier.setQualityFailures(result.viewQuality);
      }
      notifier.endSubmission();
      unawaited(HapticFeedback.mediumImpact());
      if (mounted) {
        context.pushReplacement('/results/${result.inspectionId}');
      }
    } catch (err) {
      final info = normalizeApiError(err);
      notifier.setUploadError(info);
      if (info.kind == ApiErrorKind.qualityGate &&
          info.failedViews.isNotEmpty) {
        notifier.setQualityFailures(info.failedViews);
        notifier.setSimulateQualityFailure(false);
      }
      notifier.endSubmission();
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final err = state.lastUploadError;

    return PopScope(
      canPop: false,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Analyzing Label'),
          automaticallyImplyLeading: false,
        ),
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: err != null
                  ? AppCard(
                      padding: const EdgeInsets.all(AppSpacing.lg),
                      child: Column(
                        children: [
                          Container(
                            width: 56,
                            height: 56,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: colors.status.dangerBg,
                              border: Border.all(
                                color: colors.status.dangerBorder,
                              ),
                            ),
                            child: Icon(
                              err.kind == ApiErrorKind.qualityGate
                                  ? Icons.camera_alt_outlined
                                  : err.kind == ApiErrorKind.timeout
                                      ? Icons.schedule_rounded
                                      : Icons.error_outline_rounded,
                              size: 28,
                              color: colors.status.dangerText,
                            ),
                          ),
                          const SizedBox(height: AppSpacing.md),
                          Text(
                            err.kind == ApiErrorKind.qualityGate
                                ? 'Photo Retake Needed'
                                : err.kind == ApiErrorKind.timeout
                                    ? 'Request Timed Out'
                                    : err.kind == ApiErrorKind.cancelled
                                        ? 'Scan Cancelled'
                                        : 'Could Not Complete Scan',
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          const SizedBox(height: AppSpacing.xs),
                          Text(
                            err.message,
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.bodyMedium,
                          ),
                          if (err.failedViews.isNotEmpty) ...[
                            const SizedBox(height: AppSpacing.md),
                            ...err.failedViews.map(
                              (v) => Container(
                                width: double.infinity,
                                margin: const EdgeInsets.only(
                                  bottom: AppSpacing.xs,
                                ),
                                padding: const EdgeInsets.all(AppSpacing.sm),
                                decoration: BoxDecoration(
                                  color: colors.surfaceMuted,
                                  borderRadius:
                                      BorderRadius.circular(AppRadius.md),
                                  border: Border.all(color: colors.border),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'VIEW: ${v.view.toUpperCase()}',
                                      style: Theme.of(context)
                                          .textTheme
                                          .labelMedium
                                          ?.copyWith(color: colors.text),
                                    ),
                                    const SizedBox(height: 4),
                                    ...v.issues.map(
                                      (i) => Text(
                                        '• $i',
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall,
                                      ),
                                    ),
                                    const SizedBox(height: AppSpacing.xs),
                                    AppButton(
                                      label: 'Retake ${v.view} photo',
                                      icon: Icons.replay_rounded,
                                      fullWidth: true,
                                      compact: true,
                                      onPressed: () {
                                        final slot =
                                            CaptureViewSlotX.tryParse(v.view);
                                        if (slot != null) {
                                          notifier.setActiveSlot(slot);
                                        }
                                        context.pop();
                                      },
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                          const SizedBox(height: AppSpacing.md),
                          if (err.retryable) ...[
                            AppButton(
                              label: 'Retry Analysis',
                              icon: Icons.refresh_rounded,
                              fullWidth: true,
                              loading: state.isSubmitting,
                              onPressed: _runAnalysis,
                            ),
                            const SizedBox(height: AppSpacing.xs),
                          ],
                          AppButton(
                            label: 'Back to Photos',
                            variant: AppButtonVariant.outline,
                            fullWidth: true,
                            onPressed: () => context.pop(),
                          ),
                          const SizedBox(height: AppSpacing.sm),
                          Text(
                            'All captured photos remain safely saved on your device.',
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ),
                    )
                  : AppCard(
                      padding: const EdgeInsets.all(AppSpacing.lg),
                      child: Column(
                        children: [
                          CircularProgressIndicator(color: colors.link),
                          const SizedBox(height: AppSpacing.md),
                          Text(
                            'Auditing your product label',
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          const SizedBox(height: AppSpacing.xs),
                          Text(
                            'Verdicts are verified deterministically against Indian statutory regulations.',
                            textAlign: TextAlign.center,
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                          const SizedBox(height: AppSpacing.md),
                          ..._steps.asMap().entries.map((entry) {
                            final idx = entry.key;
                            final label = entry.value;
                            final done = idx < state.analyzingStep;
                            final active = idx == state.analyzingStep;

                            return Container(
                              margin: const EdgeInsets.only(
                                bottom: AppSpacing.xs,
                              ),
                              padding: const EdgeInsets.all(AppSpacing.sm),
                              decoration: BoxDecoration(
                                color: active
                                    ? colors.surfaceMuted
                                    : Colors.transparent,
                                borderRadius:
                                    BorderRadius.circular(AppRadius.md),
                                border: Border.all(
                                  color: active
                                      ? colors.borderStrong
                                      : Colors.transparent,
                                ),
                              ),
                              child: Row(
                                children: [
                                  if (done)
                                    Icon(
                                      Icons.check_circle_rounded,
                                      size: 20,
                                      color: colors.status.successText,
                                    )
                                  else if (active)
                                    SizedBox(
                                      width: 20,
                                      height: 20,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2.2,
                                        color: colors.link,
                                      ),
                                    )
                                  else
                                    Icon(
                                      Icons.circle_outlined,
                                      size: 20,
                                      color: colors.textMuted,
                                    ),
                                  const SizedBox(width: AppSpacing.sm),
                                  Expanded(
                                    child: Text(
                                      label,
                                      style: TextStyle(
                                        fontSize: 14,
                                        fontWeight: active
                                            ? FontWeight.w600
                                            : FontWeight.w400,
                                        color: done
                                            ? colors.status.successText
                                            : active
                                                ? colors.text
                                                : colors.textMuted,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            );
                          }),
                          const SizedBox(height: AppSpacing.md),
                          AppButton(
                            label: 'Cancel',
                            icon: Icons.close_rounded,
                            variant: AppButtonVariant.outline,
                            fullWidth: true,
                            onPressed: () {
                              notifier.cancelSubmission();
                              context.pop();
                            },
                          ),
                        ],
                      ),
                    ),
            ),
          ),
        ),
      ),
    );
  }
}
