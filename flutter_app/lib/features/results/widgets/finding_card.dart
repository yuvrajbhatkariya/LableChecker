import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../../core/theme/app_tokens.dart';
import '../../../core/theme/status_style.dart';
import '../../../core/utils/formatters.dart';
import '../../../data/models/inspection_models.dart';
import '../../../widgets/app_card.dart';
import '../../../widgets/status_pill.dart';

class FindingCard extends StatefulWidget {
  const FindingCard({
    super.key,
    required this.finding,
    required this.onOpenDetail,
    this.initiallyExpanded = false,
  });

  final Finding finding;
  final VoidCallback onOpenDetail;
  final bool initiallyExpanded;

  @override
  State<FindingCard> createState() => _FindingCardState();
}

class _FindingCardState extends State<FindingCard> {
  late bool _expanded = widget.initiallyExpanded;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final meta = getComplianceStatusStyle(
      widget.finding.status,
      colors: colors,
      ruleCode: widget.finding.ruleCode,
    );
    final isPhysical = isPhysicalMeasurementRule(
      widget.finding.ruleCode,
      widget.finding.status,
    );
    final title = Formatters.humanizeRuleCode(widget.finding.ruleCode);

    return AppCard(
      padding: EdgeInsets.zero,
      borderColor: _expanded ? meta.borderColor : colors.border,
      child: Column(
        children: [
          InkWell(
            borderRadius: BorderRadius.circular(AppRadius.card),
            onTap: () {
              unawaited(HapticFeedback.selectionClick());
              setState(() => _expanded = !_expanded);
            },
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            StatusPill(
                              meta: meta,
                              compact: true,
                              labelOverride: isPhysical
                                  ? 'Physical check'
                                  : meta.shortLabel,
                            ),
                            if (widget.finding.citation?.cite != null) ...[
                              const SizedBox(width: AppSpacing.xs),
                              Expanded(
                                child: Text(
                                  widget.finding.citation!.cite!,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ),
                            ],
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          title,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        if (isPhysical) ...[
                          const SizedBox(height: 6),
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AppSpacing.xs,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: colors.status.warningBg,
                              borderRadius: BorderRadius.circular(AppRadius.sm),
                              border: Border.all(
                                color: colors.status.warningBorder,
                              ),
                            ),
                            child: Row(
                              children: [
                                Icon(
                                  Icons.straighten_rounded,
                                  size: 14,
                                  color: colors.status.warningText,
                                ),
                                const SizedBox(width: 6),
                                Expanded(
                                  child: Text(
                                    '$kPhysicalMeasurementLabel (not a scan failure)',
                                    style: TextStyle(
                                      fontSize: 12,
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
                  const SizedBox(width: AppSpacing.xs),
                  Icon(
                    _expanded
                        ? Icons.keyboard_arrow_up_rounded
                        : Icons.keyboard_arrow_down_rounded,
                    color: colors.textMuted,
                  ),
                ],
              ),
            ),
          ),
          AnimatedCrossFade(
            duration: const Duration(milliseconds: 220),
            crossFadeState: _expanded
                ? CrossFadeState.showSecond
                : CrossFadeState.showFirst,
            firstChild: const SizedBox.shrink(),
            secondChild: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(AppSpacing.md),
              decoration: BoxDecoration(
                border: Border(top: BorderSide(color: colors.border)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _FieldBlock(
                    label: 'OBSERVED ON LABEL',
                    value: Formatters.formatObservedValue(
                      widget.finding.observedValue,
                    ),
                    bold: true,
                  ),
                  if (widget.finding.expectedRule != null) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _FieldBlock(
                      label: 'EXPECTED RULE',
                      value: widget.finding.expectedRule!,
                    ),
                  ],
                  if (widget.finding.rationale != null) ...[
                    const SizedBox(height: AppSpacing.sm),
                    _FieldBlock(
                      label: 'RATIONALE',
                      value: widget.finding.rationale!,
                    ),
                  ],
                  const SizedBox(height: AppSpacing.sm),
                  TextButton.icon(
                    onPressed: () {
                      unawaited(HapticFeedback.lightImpact());
                      widget.onOpenDetail();
                    },
                    icon: const Icon(Icons.arrow_forward_rounded, size: 17),
                    label: const Text('View Citation & Provenance'),
                    style: TextButton.styleFrom(
                      foregroundColor: colors.link,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 4,
                        vertical: 6,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _FieldBlock extends StatelessWidget {
  const _FieldBlock({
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
        const SizedBox(height: 2),
        Text(
          value,
          style: TextStyle(
            fontSize: 14,
            height: 1.4,
            fontWeight: bold ? FontWeight.w500 : FontWeight.w400,
            color: bold ? colors.text : colors.textSecondary,
          ),
        ),
      ],
    );
  }
}
