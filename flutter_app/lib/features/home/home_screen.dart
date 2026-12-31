import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../data/fixtures/mock_fixtures.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_card.dart';
import '../../widgets/brand_logo.dart';
import '../../widgets/offline_banner.dart';
import '../../widgets/status_pill.dart';

/// Modern Home Dashboard blending:
/// - Spotify: greeting header, top filter pills, 2-column quick-access grid, horizontal carousels
/// - Rapido: instant "Search ID or Scan" launch bar at thumb reach
/// - Instagram: circular Story-style quick-check highlights
/// - PDF Scanner: prominent dark-navy + teal Scan CTA with view counter
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  final TextEditingController _idController = TextEditingController();
  String _chipFilter = 'All';

  static const _highlights = [
    (
      'FSSAI No.',
      Icons.badge_outlined,
      '14-digit licence number printed with the FSSAI logo near the manufacturer block.',
    ),
    (
      'Veg Mark',
      Icons.circle_outlined,
      'Green filled dot (veg) or brown triangle (non-veg) inside a square border on the front panel.',
    ),
    (
      'Allergens',
      Icons.warning_amber_rounded,
      'Mandatory callouts for milk, gluten cereals (wheat/barley), peanuts, tree nuts, soy, egg, fish & sulphites.',
    ),
    (
      'MRP & Qty',
      Icons.sell_outlined,
      'Net quantity in metric SI units (g/kg/ml/L) plus MRP inclusive of all taxes and unit sale price.',
    ),
    (
      'Dates',
      Icons.event_available_outlined,
      'Clear Mfg/Pkg date, batch/lot number, and Expiry or Best Before declaration.',
    ),
    (
      'Claims',
      Icons.verified_outlined,
      'Terms like "Organic" (Jaivik Bharat), "Low Sugar", or "High Protein" require legal substantiation.',
    ),
  ];

  @override
  void dispose() {
    _idController.dispose();
    super.dispose();
  }

  void _openLookupId() {
    final trimmed = _idController.text.trim();
    if (trimmed.isEmpty) {
      context.push('/capture');
      return;
    }
    unawaited(HapticFeedback.lightImpact());
    context.push('/results/${Uri.encodeComponent(trimmed)}');
  }

  void _showHighlightSheet(String title, IconData icon, String detail) {
    final colors = context.appColors;
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: colors.accentSoft,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(icon, color: colors.accent, size: 22),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: Text(
                      title,
                      style: Theme.of(ctx).textTheme.titleLarge,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(detail, style: Theme.of(ctx).textTheme.bodyMedium),
              const SizedBox(height: AppSpacing.md),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: BrandColors.teal,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(vertical: 13),
                  ),
                  onPressed: () {
                    Navigator.of(ctx).pop();
                    context.push('/capture');
                  },
                  icon: const Icon(Icons.document_scanner_rounded, size: 19),
                  label: const Text('Scan This Panel Now'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  String _timeGreeting() {
    final hour = DateTime.now().hour;
    if (hour < 12) return 'Good morning';
    if (hour < 17) return 'Good afternoon';
    return 'Good evening';
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final isOffline = ref.watch(isOfflineProvider).valueOrNull ?? false;

    final allCached = state.inspectionsById.values.toList().reversed.toList();
    final samples = [
      InspectionResponse.fromJson(mockInspectionNeedsReviewAvoidJson),
      InspectionResponse.fromJson(mockInspectionCompliantNoProfileJson),
    ];

    final filteredScans = allCached.where((item) {
      if (_chipFilter == 'All') return true;
      final st = normalizeComplianceStatus(item.overallStatus);
      if (_chipFilter == 'Alerts') {
        return st == ComplianceStatus.nonCompliant ||
            st == ComplianceStatus.needsReview;
      }
      if (_chipFilter == 'Passed') {
        return st == ComplianceStatus.compliant;
      }
      return true;
    }).toList();

    final firstName = state.userAccount?.isGuest == true
        ? null
        : state.userAccount?.name.split(' ').first;

    void openSample(InspectionResponse sample) {
      notifier.storeInspection(sample);
      context.push('/results/${sample.inspectionId}');
    }

    return Scaffold(
      appBar: AppBar(
        titleSpacing: AppSpacing.md,
        title: Row(
          children: [
            const BrandLogo(size: 32, borderRadius: 8),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'LabelCompliance',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                  ),
                  Text(
                    firstName != null
                        ? '${_timeGreeting()}, $firstName'
                        : _timeGreeting(),
                    style: const TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w400,
                      color: Color(0xFF94A3B8),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Settings & Server',
            icon: const Icon(Icons.tune_rounded),
            onPressed: () => context.push('/settings'),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: InkWell(
              customBorder: const CircleBorder(),
              onTap: () => context.go('/account'),
              child: CircleAvatar(
                radius: 16,
                backgroundColor: BrandColors.teal,
                child: Text(
                  state.userAccount?.initials ?? 'U',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: Colors.white,
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.md,
            AppSpacing.sm,
            AppSpacing.md,
            AppSpacing.xl,
          ),
          children: [
            OfflineBanner(isOffline: isOffline, isMockMode: state.useMockApi),

            // 1. Spotify-style Filter Pills
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: ['All', 'Alerts', 'Passed'].map((label) {
                  final selected = _chipFilter == label;
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.pill),
                      onTap: () {
                        unawaited(HapticFeedback.selectionClick());
                        setState(() => _chipFilter = label);
                      },
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 180),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 7,
                        ),
                        decoration: BoxDecoration(
                          color: selected
                              ? BrandColors.teal
                              : colors.surfaceMuted,
                          borderRadius: BorderRadius.circular(AppRadius.pill),
                          border: Border.all(
                            color: selected
                                ? BrandColors.teal
                                : colors.borderStrong,
                          ),
                        ),
                        child: Text(
                          label,
                          style: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                            color: selected ? Colors.white : colors.text,
                          ),
                        ),
                      ),
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: AppSpacing.sm),

            // 2. Rapido-style instant "Scan or Enter Inspection ID" action bar
            Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                color: colors.surface,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: colors.borderStrong),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.04),
                    blurRadius: 10,
                    offset: const Offset(0, 3),
                  ),
                ],
              ),
              child: Row(
                children: [
                  const SizedBox(width: 8),
                  Icon(Icons.search_rounded, color: colors.textMuted, size: 21),
                  const SizedBox(width: 6),
                  Expanded(
                    child: TextField(
                      controller: _idController,
                      onSubmitted: (_) => _openLookupId(),
                      decoration: InputDecoration(
                        filled: false,
                        border: InputBorder.none,
                        enabledBorder: InputBorder.none,
                        focusedBorder: InputBorder.none,
                        contentPadding:
                            const EdgeInsets.symmetric(vertical: 10),
                        hintText: state.useMockApi
                            ? 'Enter ID (1042) or tap Scan'
                            : 'Search inspection ID or Scan',
                        hintStyle: TextStyle(
                          fontSize: 13.5,
                          color: colors.textMuted,
                        ),
                      ),
                    ),
                  ),
                  FilledButton.icon(
                    onPressed: _openLookupId,
                    style: FilledButton.styleFrom(
                      backgroundColor: BrandColors.navy,
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 10,
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    icon: const Icon(Icons.document_scanner_rounded, size: 17),
                    label: Text(
                      state.photos.isNotEmpty
                          ? 'Resume (${state.photos.length}/6)'
                          : 'Scan',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(height: AppSpacing.md),

            // 3. Spotify-style 2-column compact Quick Access Grid (6 tiles)
            GridView.count(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              crossAxisCount: 2,
              childAspectRatio: 3.1,
              mainAxisSpacing: 8,
              crossAxisSpacing: 8,
              children: [
                _QuickGridTile(
                  icon: Icons.document_scanner_rounded,
                  iconBg: BrandColors.teal,
                  label: 'Scan (3–6 Photos)',
                  onTap: () => context.push('/capture'),
                ),
                _QuickGridTile(
                  icon: Icons.favorite_rounded,
                  iconBg: const Color(0xFFBE185D),
                  label: 'Allergy Profile',
                  onTap: () => context.push('/profile'),
                ),
                _QuickGridTile(
                  icon: Icons.menu_book_rounded,
                  iconBg: BrandColors.navy,
                  label: 'FSSAI Law Guide',
                  onTap: () => context.go('/guide'),
                ),
                _QuickGridTile(
                  icon: Icons.gavel_rounded,
                  iconBg: const Color(0xFFB45309),
                  label: 'Report Violation',
                  onTap: () => context.push('/report-authority'),
                ),
                _QuickGridTile(
                  icon: Icons.history_rounded,
                  iconBg: const Color(0xFF475569),
                  label: 'History (${allCached.length})',
                  onTap: () => context.go('/history'),
                ),
                _QuickGridTile(
                  icon: Icons.analytics_outlined,
                  iconBg: const Color(0xFF0F766E),
                  label: 'Demo #1042',
                  onTap: () => openSample(samples.first),
                ),
              ],
            ),

            const SizedBox(height: AppSpacing.lg),

            // 4. Instagram-style Story Highlight Circles ("Quick Label Checks")
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Quick Label Checks',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                TextButton(
                  onPressed: () => context.go('/guide'),
                  style: TextButton.styleFrom(
                    foregroundColor: colors.accent,
                    visualDensity: VisualDensity.compact,
                  ),
                  child: const Text('See guide'),
                ),
              ],
            ),
            const SizedBox(height: 6),
            SizedBox(
              height: 88,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: _highlights.length,
                separatorBuilder: (_, _) => const SizedBox(width: 14),
                itemBuilder: (ctx, i) {
                  final h = _highlights[i];
                  return GestureDetector(
                    onTap: () => _showHighlightSheet(h.$1, h.$2, h.$3),
                    child: SizedBox(
                      width: 64,
                      child: Column(
                        children: [
                          Container(
                            width: 60,
                            height: 60,
                            padding: const EdgeInsets.all(2.5),
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: BrandColors.teal,
                                width: 2.2,
                              ),
                            ),
                            child: Container(
                              decoration: BoxDecoration(
                                color: colors.surface,
                                shape: BoxShape.circle,
                              ),
                              child: Icon(
                                h.$2,
                                color: colors.isDark
                                    ? Colors.white
                                    : BrandColors.navy,
                                size: 24,
                              ),
                            ),
                          ),
                          const SizedBox(height: 5),
                          Text(
                            h.$1,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w600,
                              color: colors.text,
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),

            const SizedBox(height: AppSpacing.md),

            // 5. Spotify-style Horizontal Carousel: Recently Scanned
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  filteredScans.isNotEmpty
                      ? 'Recently Scanned'
                      : 'Explore Sample Reports',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                if (allCached.isNotEmpty)
                  TextButton(
                    onPressed: () => context.go('/history'),
                    style: TextButton.styleFrom(
                      foregroundColor: colors.accent,
                      visualDensity: VisualDensity.compact,
                    ),
                    child: const Text('All'),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 156,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount:
                    filteredScans.isNotEmpty ? filteredScans.length : samples.length,
                separatorBuilder: (_, _) => const SizedBox(width: 12),
                itemBuilder: (ctx, i) {
                  final item =
                      filteredScans.isNotEmpty ? filteredScans[i] : samples[i];
                  final statMeta = getComplianceStatusStyle(
                    item.overallStatus,
                    colors: colors,
                  );
                  final advMeta = getAdvisoryStatusStyle(
                    item.personalAdvisory?.overallFit,
                    colors: colors,
                  );
                  return SizedBox(
                    width: 240,
                    child: AppCard(
                      padding: EdgeInsets.zero,
                      child: InkWell(
                        borderRadius: BorderRadius.circular(AppRadius.card),
                        onTap: () {
                          notifier.storeInspection(item);
                          context.push('/results/${item.inspectionId}');
                        },
                        child: Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Container(
                                    padding: const EdgeInsets.all(8),
                                    decoration: BoxDecoration(
                                      color: statMeta.backgroundColor,
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: Icon(
                                      statMeta.icon,
                                      size: 18,
                                      color: statMeta.textColor,
                                    ),
                                  ),
                                  const Spacer(),
                                  Text(
                                    '#${item.inspectionId}',
                                    style: Theme.of(context).textTheme.bodySmall,
                                  ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              Text(
                                item.productName ??
                                    'Inspection #${item.inspectionId}',
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              const Spacer(),
                              Wrap(
                                spacing: 6,
                                runSpacing: 4,
                                children: [
                                  StatusPill(meta: statMeta, compact: true),
                                  StatusPill(
                                    meta: advMeta,
                                    compact: true,
                                    labelOverride: advMeta.shortLabel,
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  );
                },
              ),
            ),

            const SizedBox(height: AppSpacing.lg),

            // 6. PDF Scanner-style Compact "How It Works" banner
            AppCard(
              backgroundColor: BrandColors.navy,
              child: Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: const Icon(
                      Icons.picture_as_pdf_rounded,
                      color: BrandColors.cameraCyan,
                      size: 26,
                    ),
                  ),
                  const SizedBox(width: 14),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Official PDF Audit Reports',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                            color: Colors.white,
                          ),
                        ),
                        SizedBox(height: 2),
                        Text(
                          'Export clause-level evidence with clickable FSSAI & Legal Metrology citations.',
                          style: TextStyle(
                            fontSize: 12,
                            color: Color(0xFFCBD5E1),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _QuickGridTile extends StatelessWidget {
  const _QuickGridTile({
    required this.icon,
    required this.iconBg,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final Color iconBg;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Material(
      color: colors.surface,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(12),
        child: Container(
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: colors.border),
          ),
          child: Row(
            children: [
              Container(
                width: 46,
                height: double.infinity,
                decoration: BoxDecoration(
                  color: iconBg,
                  borderRadius: const BorderRadius.horizontal(
                    left: Radius.circular(11),
                  ),
                ),
                child: Icon(icon, color: Colors.white, size: 20),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  label,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: colors.text,
                  ),
                ),
              ),
              const SizedBox(width: 6),
            ],
          ),
        ),
      ),
    );
  }
}
