import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../state/providers.dart';
import '../../widgets/app_card.dart';

/// Instagram-inspired Profile & Personalisation screen:
/// - Avatar ring + role badge + 3 live counters (Scans / Alerts / Reports)
/// - Edit Profile / Health Profile quick buttons
/// - Grid vs List switcher showing saved scans cleanly
class AccountScreen extends ConsumerStatefulWidget {
  const AccountScreen({super.key});

  @override
  ConsumerState<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends ConsumerState<AccountScreen> {
  bool _gridView = true;

  Future<void> _logout() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Log out?'),
        content: const Text(
          'You will return to the Welcome screen to Sign In, Sign Up, or continue as Guest.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Log Out'),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    await ref.read(authRepositoryProvider).logout();
    final notifier = ref.read(appControllerProvider);
    notifier.setAccount(null, authenticated: false);
    notifier.setHealthProfile(null);
    if (!mounted) return;
    context.go('/welcome');
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final account = state.userAccount;
    final profile = state.healthProfile;
    final scans = state.inspectionsById.values.toList().reversed.toList();

    final alertCount = scans.where((s) {
      final st = normalizeComplianceStatus(s.overallStatus);
      return st == ComplianceStatus.nonCompliant ||
          st == ComplianceStatus.needsReview;
    }).length;

    final dietBadge = profile == null || !profile.hasAnyRestriction
        ? 'No allergy profile'
        : '${profile.dietaryPreference.toUpperCase()} • ${profile.allergens.length} allergens';

    return Scaffold(
      appBar: AppBar(
        title: Text(account?.name ?? 'Profile'),
        actions: [
          IconButton(
            tooltip: 'Settings',
            icon: const Icon(Icons.tune_rounded),
            onPressed: () => context.push('/settings'),
          ),
          IconButton(
            tooltip: account == null || account.isGuest
                ? 'Switch / Login'
                : 'Log out',
            icon: const Icon(Icons.logout_rounded),
            onPressed: _logout,
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            // Instagram-style Header Row
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(3),
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    border: Border.all(color: BrandColors.teal, width: 2.5),
                  ),
                  child: CircleAvatar(
                    radius: 34,
                    backgroundColor: BrandColors.navy,
                    child: Text(
                      account?.initials ?? 'LC',
                      style: const TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                        fontSize: 22,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.md),
                Expanded(
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                    children: [
                      _StatCol(value: '${scans.length}', label: 'Scans'),
                      _StatCol(value: '$alertCount', label: 'Alerts'),
                      _StatCol(
                        value: '${state.authorityReports.length}',
                        label: 'Reports',
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),

            // Bio & Badge
            Text(
              account?.name ?? 'Guest User',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 2),
            Text(
              account?.role == 'inspector'
                  ? 'Regulatory Inspector${account?.organization != null ? ' • ${account!.organization}' : ''}'
                  : 'Consumer • $dietBadge',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: AppSpacing.sm),

            // Action Buttons Row (Instagram Edit Profile / Share style)
            Row(
              children: [
                Expanded(
                  child: FilledButton(
                    onPressed: () => context.push('/login'),
                    style: FilledButton.styleFrom(
                      backgroundColor: BrandColors.navy,
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10),
                      ),
                    ),
                    child: Text(
                      account == null || account.isGuest
                          ? 'Sign In'
                          : 'Edit Account',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => context.push('/profile'),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: colors.text,
                      side: BorderSide(color: colors.borderStrong),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(10),
                      ),
                    ),
                    child: const Text('Health Profile'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.md),

            // Quick Personalisation / Authority rows
            AppCard(
              padding: EdgeInsets.zero,
              child: Column(
                children: [
                  ListTile(
                    onTap: () => context.push('/report-authority'),
                    leading: const Icon(
                      Icons.gavel_rounded,
                      color: BrandColors.teal,
                    ),
                    title: const Text('Report to Government Authority'),
                    subtitle: const Text('FSSAI FoSCoS · NCH 1915 · LM'),
                    trailing: const Icon(Icons.chevron_right_rounded),
                  ),
                  if (account?.role == 'admin') ...[
                    Divider(height: 1, color: colors.border),
                    ListTile(
                      onTap: () => context.push('/admin'),
                      leading: const Icon(
                        Icons.admin_panel_settings_rounded,
                        color: BrandColors.navy,
                      ),
                      title: const Text('Admin Panel'),
                      subtitle: const Text(
                        'Analytics, user profiles, inspections & audit logs',
                      ),
                      trailing: const Icon(Icons.chevron_right_rounded),
                    ),
                  ],
                  Divider(height: 1, color: colors.border),
                  Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AppSpacing.md,
                      vertical: 10,
                    ),
                    child: SegmentedButton<ThemeMode>(
                      segments: const [
                        ButtonSegment(
                          value: ThemeMode.system,
                          label: Text('System'),
                        ),
                        ButtonSegment(
                          value: ThemeMode.light,
                          label: Text('Light'),
                        ),
                        ButtonSegment(
                          value: ThemeMode.dark,
                          label: Text('Dark'),
                        ),
                      ],
                      selected: {state.themeMode},
                      onSelectionChanged: (s) => notifier.setThemeMode(s.first),
                    ),
                  ),
                  Divider(height: 1, color: colors.border),
                  ListTile(
                    onTap: _logout,
                    leading: Icon(
                      Icons.logout_rounded,
                      color: colors.status.dangerText,
                    ),
                    title: Text(
                      account == null || account.isGuest
                          ? 'Exit Guest / Log In'
                          : 'Log Out',
                      style: TextStyle(
                        color: colors.status.dangerText,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    subtitle: Text(
                      account == null || account.isGuest
                          ? 'Return to Sign In, Sign Up, or Guest screen'
                          : account.email,
                    ),
                    trailing: const Icon(Icons.chevron_right_rounded),
                  ),
                ],
              ),
            ),

            const SizedBox(height: AppSpacing.md),

            // Instagram-style Grid / List switcher for Saved Scans
            Row(
              children: [
                Text(
                  'Saved Scans',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const Spacer(),
                IconButton(
                  tooltip: 'Grid view',
                  onPressed: () => setState(() => _gridView = true),
                  icon: Icon(
                    Icons.grid_view_rounded,
                    color: _gridView ? colors.accent : colors.textMuted,
                  ),
                ),
                IconButton(
                  tooltip: 'List view',
                  onPressed: () => setState(() => _gridView = false),
                  icon: Icon(
                    Icons.view_list_rounded,
                    color: !_gridView ? colors.accent : colors.textMuted,
                  ),
                ),
              ],
            ),

            if (scans.isEmpty)
              AppCard(
                elevated: false,
                borderColor: colors.borderStrong,
                child: Column(
                  children: [
                    Icon(
                      Icons.document_scanner_outlined,
                      size: 32,
                      color: colors.textMuted,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Your scanned reports will appear here',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              )
            else if (_gridView)
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: scans.length,
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 3,
                  mainAxisSpacing: 8,
                  crossAxisSpacing: 8,
                  childAspectRatio: 0.92,
                ),
                itemBuilder: (ctx, i) {
                  final item = scans[i];
                  final meta = getComplianceStatusStyle(
                    item.overallStatus,
                    colors: colors,
                  );
                  return InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: () => context.push('/results/${item.inspectionId}'),
                    child: Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: meta.backgroundColor,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: meta.borderColor),
                      ),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(meta.icon, color: meta.textColor, size: 24),
                          const SizedBox(height: 6),
                          Text(
                            item.productName ?? '#${item.inspectionId}',
                            maxLines: 2,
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
              )
            else
              ...scans.map(
                (item) {
                  final meta = getComplianceStatusStyle(
                    item.overallStatus,
                    colors: colors,
                  );
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: AppCard(
                      padding: EdgeInsets.zero,
                      child: ListTile(
                        onTap: () =>
                            context.push('/results/${item.inspectionId}'),
                        leading: Icon(meta.icon, color: meta.textColor),
                        title: Text(
                          item.productName ?? 'Inspection #${item.inspectionId}',
                        ),
                        subtitle: Text(
                          '${meta.label} · #${item.inspectionId}',
                        ),
                        trailing: const Icon(Icons.chevron_right_rounded),
                      ),
                    ),
                  );
                },
              ),
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}

class _StatCol extends StatelessWidget {
  const _StatCol({required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Text(
          value,
          style: Theme.of(context).textTheme.titleLarge?.copyWith(
                fontWeight: FontWeight.w700,
              ),
        ),
        Text(label, style: Theme.of(context).textTheme.bodySmall),
      ],
    );
  }
}
