import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/utils/errors.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  late final TextEditingController _urlCtrl;
  bool _testingConnection = false;
  String? _connectionStatus;
  bool? _connectionOk;

  @override
  void initState() {
    super.initState();
    _urlCtrl = TextEditingController(
      text: ref.read(appControllerProvider).state.apiBaseUrl,
    );
  }

  @override
  void dispose() {
    _urlCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;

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

            // Backend & Mock Mode
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Demo Mock API Mode',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            Text(
                              'Run full UI with sample payloads and local mock PDFs.',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                      Switch(
                        value: state.useMockApi,
                        onChanged: notifier.setUseMockApi,
                      ),
                    ],
                  ),
                  Divider(height: AppSpacing.lg, color: colors.border),
                  Text(
                    'Backend Base URL',
                    style: Theme.of(context).textTheme.labelMedium,
                  ),
                  const SizedBox(height: 6),
                  TextField(
                    controller: _urlCtrl,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                      hintText: 'http://10.0.2.2:8000',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Android Emulator: http://10.0.2.2:8000 · USB Phone (with adb reverse): http://127.0.0.1:8000',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xs,
                    children: [
                      ActionChip(
                        label: const Text('Emulator'),
                        onPressed: () {
                          _urlCtrl.text = 'http://10.0.2.2:8000';
                          notifier.setApiBaseUrl(_urlCtrl.text);
                        },
                      ),
                      ActionChip(
                        label: const Text('USB Phone'),
                        onPressed: () {
                          _urlCtrl.text = 'http://127.0.0.1:8000';
                          notifier.setApiBaseUrl(_urlCtrl.text);
                        },
                      ),
                      ActionChip(
                        label: const Text('Wi-Fi LAN'),
                        onPressed: () {
                          _urlCtrl.text = 'http://192.168.43.158:8000';
                          notifier.setApiBaseUrl(_urlCtrl.text);
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  AppButton(
                    label: 'Save Server URL',
                    compact: true,
                    fullWidth: true,
                    onPressed: () {
                      notifier.setApiBaseUrl(_urlCtrl.text);
                      setState(() {
                        _connectionStatus = null;
                        _connectionOk = null;
                      });
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('Server URL saved.')),
                      );
                    },
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  AppButton(
                    label: 'Test Backend Connection',
                    icon: Icons.wifi_tethering_rounded,
                    variant: AppButtonVariant.outline,
                    compact: true,
                    fullWidth: true,
                    loading: _testingConnection,
                    onPressed: () async {
                      notifier.setApiBaseUrl(_urlCtrl.text);
                      setState(() {
                        _testingConnection = true;
                        _connectionStatus = null;
                        _connectionOk = null;
                      });
                      try {
                        final ok =
                            await ref.read(apiClientProvider).checkHealth();
                        if (!mounted) return;
                        setState(() {
                          _connectionOk = ok;
                          _connectionStatus = ok
                              ? 'Connected to backend at ${notifier.state.apiBaseUrl}'
                              : 'Server responded with an unexpected status.';
                        });
                      } catch (err) {
                        if (!mounted) return;
                        final info = normalizeApiError(err);
                        setState(() {
                          _connectionOk = false;
                          _connectionStatus = info.message;
                        });
                      } finally {
                        if (mounted) {
                          setState(() => _testingConnection = false);
                        }
                      }
                    },
                  ),
                  if (_connectionStatus != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(AppSpacing.sm),
                      decoration: BoxDecoration(
                        color: (_connectionOk ?? false)
                            ? colors.status.successBg
                            : colors.status.dangerBg,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(
                          color: (_connectionOk ?? false)
                              ? colors.status.successBorder
                              : colors.status.dangerBorder,
                        ),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            (_connectionOk ?? false)
                                ? Icons.check_circle_rounded
                                : Icons.error_outline_rounded,
                            size: 16,
                            color: (_connectionOk ?? false)
                                ? colors.status.successText
                                : colors.status.dangerText,
                          ),
                          const SizedBox(width: AppSpacing.xs),
                          Expanded(
                            child: Text(
                              _connectionStatus!,
                              style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w500,
                                color: (_connectionOk ?? false)
                                    ? colors.status.successText
                                    : colors.status.dangerText,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                  if (state.useMockApi) ...[
                    Divider(height: AppSpacing.lg, color: colors.border),
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Simulate Targeted Retake',
                                style: Theme.of(context).textTheme.titleMedium,
                              ),
                              Text(
                                'Next mock scan flags only the Nutrition photo as blurry/glare to test single-slot retake.',
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ],
                          ),
                        ),
                        Switch(
                          value: state.simulateQualityFailure,
                          onChanged: notifier.setSimulateQualityFailure,
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),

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
              'X-User-Id: ${state.userId ?? "generating…"}',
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
