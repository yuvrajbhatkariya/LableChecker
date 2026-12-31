import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

/// User-facing Settings screen.
/// All server URL / localhost / connection testing controls live exclusively
/// inside the Admin Panel → Server tab; regular users always use the live
/// Render HTTPS backend.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final isAdmin = state.userAccount?.role == 'admin';

    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            // Appearance
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Appearance',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  SegmentedButton<ThemeMode>(
                    segments: const [
                      ButtonSegment(
                        value: ThemeMode.system,
                        label: Text('System'),
                        icon: Icon(Icons.brightness_auto_outlined),
                      ),
                      ButtonSegment(
                        value: ThemeMode.light,
                        label: Text('Light'),
                        icon: Icon(Icons.light_mode_outlined),
                      ),
                      ButtonSegment(
                        value: ThemeMode.dark,
                        label: Text('Dark'),
                        icon: Icon(Icons.dark_mode_outlined),
                      ),
                    ],
                    selected: {state.themeMode},
                    onSelectionChanged: (selection) =>
                        notifier.setThemeMode(selection.first),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),

            // Admin-only shortcut for server check / localhost override
            if (isAdmin) ...[
              AppCard(
                padding: EdgeInsets.zero,
                child: ListTile(
                  onTap: () => context.push('/admin'),
                  leading: Icon(
                    Icons.admin_panel_settings_rounded,
                    color: colors.isDark ? BrandColors.cameraCyan : BrandColors.navy,
                  ),
                  title: const Text('Admin Panel & Server Settings'),
                  subtitle: Text('Active server: ${state.apiBaseUrl}'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                ),
              ),
              const SizedBox(height: AppSpacing.md),
            ],

            // Offline Cache
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Offline Cache',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${state.inspectionsById.length} inspection reports cached locally for offline viewing.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  AppButton(
                    label: 'Clear Cached Reports & PDFs',
                    icon: Icons.delete_sweep_outlined,
                    variant: AppButtonVariant.danger,
                    compact: true,
                    fullWidth: true,
                    onPressed: () async {
                      await notifier.clearCachedReports();
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('Cached reports and PDFs cleared.'),
                          ),
                        );
                      }
                    },
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            Text(
              'Device ID: ${state.userId ?? "generating…"}',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}
