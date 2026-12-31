import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../core/utils/formatters.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';
import '../../widgets/status_pill.dart';

class HistoryScreen extends ConsumerStatefulWidget {
  const HistoryScreen({super.key});

  @override
  ConsumerState<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends ConsumerState<HistoryScreen> {
  final TextEditingController _searchCtrl = TextEditingController();
  int _tab = 0; // 0 = Scans, 1 = Authority Reports
  String _statusFilter = 'ALL';

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final query = _searchCtrl.text.trim().toLowerCase();

    final scans = state.inspectionsById.values.toList().reversed.where((item) {
      final matchFilter = _statusFilter == 'ALL' ||
          normalizeComplianceStatus(item.overallStatus).name.toUpperCase() ==
              _statusFilter ||
          item.overallStatus.toUpperCase() == _statusFilter;
      final matchQuery = query.isEmpty ||
          (item.productName ?? '').toLowerCase().contains(query) ||
          item.inspectionId.toLowerCase().contains(query);
      return matchFilter && matchQuery;
    }).toList();

    final complaints = state.authorityReports.where((r) {
      if (query.isEmpty) return true;
      return r.productName.toLowerCase().contains(query) ||
          r.authority.toLowerCase().contains(query) ||
          (r.inspectionId ?? '').toLowerCase().contains(query);
    }).toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('History'),
        actions: [
          if (state.inspectionsById.isNotEmpty && _tab == 0)
            IconButton(
              tooltip: 'Clear cached scans',
              icon: const Icon(Icons.delete_sweep_outlined),
              onPressed: () async {
                final ok = await showDialog<bool>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    title: const Text('Clear scan history?'),
                    content: const Text(
                      'This removes locally cached inspection reports and PDFs from this device.',
                    ),
                    actions: [
                      TextButton(
                        onPressed: () => Navigator.of(ctx).pop(false),
                        child: const Text('Cancel'),
                      ),
                      TextButton(
                        onPressed: () => Navigator.of(ctx).pop(true),
                        child: const Text('Clear'),
                      ),
                    ],
                  ),
                );
                if (ok == true) await notifier.clearCachedReports();
              },
            ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Container(
              color: colors.surface,
              padding: const EdgeInsets.fromLTRB(
                AppSpacing.md,
                AppSpacing.sm,
                AppSpacing.md,
                AppSpacing.sm,
              ),
              child: Column(
                children: [
                  SegmentedButton<int>(
                    segments: [
                      ButtonSegment(
                        value: 0,
                        label: Text('Scans (${state.inspectionsById.length})'),
                        icon: const Icon(Icons.fact_check_outlined),
                      ),
                      ButtonSegment(
                        value: 1,
                        label: Text(
                          'Complaints (${state.authorityReports.length})',
                        ),
                        icon: const Icon(Icons.gavel_outlined),
                      ),
                    ],
                    selected: {_tab},
                    onSelectionChanged: (s) => setState(() => _tab = s.first),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: _searchCtrl,
                    onChanged: (_) => setState(() {}),
                    decoration: InputDecoration(
                      hintText: _tab == 0
                          ? 'Search product name or ID…'
                          : 'Search authority reports…',
                      prefixIcon: const Icon(Icons.search_rounded),
                      suffixIcon: _searchCtrl.text.isEmpty
                          ? null
                          : IconButton(
                              icon: const Icon(Icons.close_rounded),
                              onPressed: () {
                                _searchCtrl.clear();
                                setState(() {});
                              },
                            ),
                    ),
                  ),
                  if (_tab == 0) ...[
                    const SizedBox(height: AppSpacing.xs),
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          ('ALL', 'All'),
                          ('NON_COMPLIANT', 'Non-Compliant'),
                          ('NEEDS_REVIEW', 'Needs Review'),
                          ('COMPLIANT', 'Compliant'),
                        ].map((entry) {
                          final selected = _statusFilter == entry.$1;
                          return Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: ChoiceChip(
                              label: Text(entry.$2),
                              selected: selected,
                              onSelected: (_) {
                                unawaited(HapticFeedback.selectionClick());
                                setState(() => _statusFilter = entry.$1);
                              },
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                  ],
                ],
              ),
            ),
            Divider(height: 1, color: colors.border),
            Expanded(
              child: _tab == 0
                  ? (scans.isEmpty
                      ? _EmptyHistory(
                          icon: Icons.history_rounded,
                          title: 'No matching scans',
                          subtitle:
                              'Scan a packaged food label to save its report and PDF offline here.',
                          actionLabel: 'Scan Product',
                          onAction: () => context.push('/capture'),
                        )
                      : ListView.separated(
                          padding: const EdgeInsets.all(AppSpacing.md),
                          itemCount: scans.length,
                          separatorBuilder: (_, _) =>
                              const SizedBox(height: AppSpacing.sm),
                          itemBuilder: (ctx, i) {
                            final item = scans[i];
                            final statMeta = getComplianceStatusStyle(
                              item.overallStatus,
                              colors: colors,
                            );
                            final advMeta = getAdvisoryStatusStyle(
                              item.personalAdvisory?.overallFit,
                              colors: colors,
                            );
                            final savedDate = item.cachedAtIso != null
                                ? Formatters.formatShortDate(
                                    DateTime.tryParse(item.cachedAtIso!),
                                  )
                                : '';

                            return AppCard(
                              padding: EdgeInsets.zero,
                              child: InkWell(
                                borderRadius:
                                    BorderRadius.circular(AppRadius.card),
                                onTap: () => context
                                    .push('/results/${item.inspectionId}'),
                                child: Padding(
                                  padding: const EdgeInsets.all(AppSpacing.md),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        children: [
                                          Expanded(
                                            child: Text(
                                              item.productName ??
                                                  'Inspection #${item.inspectionId}',
                                              style: Theme.of(context)
                                                  .textTheme
                                                  .titleMedium,
                                            ),
                                          ),
                                          IconButton(
                                            tooltip: 'Remove from history',
                                            visualDensity:
                                                VisualDensity.compact,
                                            icon: Icon(
                                              Icons.close_rounded,
                                              size: 18,
                                              color: colors.textMuted,
                                            ),
                                            onPressed: () => notifier
                                                .deleteInspection(
                                                  item.inspectionId,
                                                ),
                                          ),
                                        ],
                                      ),
                                      Text(
                                        'ID #${item.inspectionId}${savedDate.isNotEmpty ? ' · $savedDate' : ''} · ${item.findings.length} checks',
                                        style: Theme.of(context)
                                            .textTheme
                                            .bodySmall,
                                      ),
                                      const SizedBox(height: AppSpacing.xs),
                                      Wrap(
                                        spacing: 6,
                                        runSpacing: 6,
                                        children: [
                                          StatusPill(
                                            meta: statMeta,
                                            compact: true,
                                          ),
                                          StatusPill(
                                            meta: advMeta,
                                            compact: true,
                                            labelOverride:
                                                'Fit: ${advMeta.label}',
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            );
                          },
                        ))
                  : (complaints.isEmpty
                      ? _EmptyHistory(
                          icon: Icons.gavel_outlined,
                          title: 'No authority reports yet',
                          subtitle:
                              'Draft or log complaints for FSSAI, Legal Metrology, or NCH 1915.',
                          actionLabel: 'Report a Product',
                          onAction: () => context.push('/report-authority'),
                        )
                      : ListView.separated(
                          padding: const EdgeInsets.all(AppSpacing.md),
                          itemCount: complaints.length,
                          separatorBuilder: (_, _) =>
                              const SizedBox(height: AppSpacing.sm),
                          itemBuilder: (ctx, i) {
                            final r = complaints[i];
                            final date = Formatters.formatShortDate(
                              DateTime.tryParse(r.createdAtIso),
                            );
                            return AppCard(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Icon(
                                        Icons.gavel_rounded,
                                        size: 18,
                                        color: colors.accent,
                                      ),
                                      const SizedBox(width: 6),
                                      Expanded(
                                        child: Text(
                                          r.productName,
                                          style: Theme.of(context)
                                              .textTheme
                                              .titleMedium,
                                        ),
                                      ),
                                      IconButton(
                                        tooltip: 'Delete report record',
                                        visualDensity: VisualDensity.compact,
                                        icon: Icon(
                                          Icons.delete_outline_rounded,
                                          size: 18,
                                          color: colors.textMuted,
                                        ),
                                        onPressed: () => notifier
                                            .deleteAuthorityReport(r.id),
                                      ),
                                    ],
                                  ),
                                  Text(
                                    '${r.authority}${date.isNotEmpty ? ' · $date' : ''}',
                                    style: Theme.of(context)
                                        .textTheme
                                        .labelMedium
                                        ?.copyWith(color: colors.accent),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    r.summary,
                                    maxLines: 3,
                                    overflow: TextOverflow.ellipsis,
                                    style:
                                        Theme.of(context).textTheme.bodyMedium,
                                  ),
                                ],
                              ),
                            );
                          },
                        )),
            ),
          ],
        ),
      ),
    );
  }
}

class _EmptyHistory extends StatelessWidget {
  const _EmptyHistory({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.actionLabel,
    required this.onAction,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final String actionLabel;
  final VoidCallback onAction;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 44, color: colors.textMuted),
            const SizedBox(height: AppSpacing.sm),
            Text(title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(
              subtitle,
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: actionLabel,
              variant: AppButtonVariant.accent,
              compact: true,
              onPressed: onAction,
            ),
          ],
        ),
      ),
    );
  }
}
