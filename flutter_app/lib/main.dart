import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import 'app/router.dart';
import 'core/theme/app_theme.dart';
import 'state/providers.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(
    const ProviderScope(
      child: LabelComplianceApp(),
    ),
  );
}

class LabelComplianceApp extends ConsumerStatefulWidget {
  const LabelComplianceApp({super.key});

  @override
  ConsumerState<LabelComplianceApp> createState() => _LabelComplianceAppState();
}

class _LabelComplianceAppState extends ConsumerState<LabelComplianceApp> {
  @override
  void initState() {
    super.initState();
    unawaited(_bootstrap());
  }

  Future<void> _bootstrap() async {
    final userId =
        await ref.read(userIdentityServiceProvider).getOrCreateUserId();
    final notifier = ref.read(appControllerProvider);
    await notifier.hydrate(userId);
    // First-launch gate: ask user to Sign In, Sign Up, or Continue as Guest
    // if they haven't chosen yet (or after signing out).
    if (mounted && notifier.state.userAccount == null) {
      appRouter.go('/welcome');
    }
  }

  @override
  Widget build(BuildContext context) {
    final themeMode = ref.watch(appControllerProvider).state.themeMode;

    return MaterialApp.router(
      title: 'Label Compliance Scanner',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.light(),
      darkTheme: AppTheme.dark(),
      themeMode: themeMode,
      routerConfig: appRouter,
    );
  }
}
