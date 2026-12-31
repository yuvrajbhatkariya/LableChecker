import 'package:go_router/go_router.dart';

import '../features/account/account_screen.dart';
import '../features/admin/admin_panel_screen.dart';
import '../features/analyzing/analyzing_screen.dart';
import '../features/auth/login_screen.dart';
import '../features/authority/report_authority_screen.dart';
import '../features/capture/capture_screen.dart';
import '../features/finding_detail/finding_detail_screen.dart';
import '../features/guide/guide_screen.dart';
import '../features/history/history_screen.dart';
import '../features/home/home_screen.dart';
import '../features/profile/health_profile_screen.dart';
import '../features/results/results_screen.dart';
import '../features/settings/settings_screen.dart';
import 'main_shell.dart';

final appRouter = GoRouter(
  initialLocation: '/',
  routes: [
    ShellRoute(
      builder: (context, state, child) => MainShell(
        location: state.uri.path,
        child: child,
      ),
      routes: [
        GoRoute(
          path: '/',
          builder: (context, state) => const HomeScreen(),
        ),
        GoRoute(
          path: '/history',
          builder: (context, state) => const HistoryScreen(),
        ),
        GoRoute(
          path: '/guide',
          builder: (context, state) => const GuideScreen(),
        ),
        GoRoute(
          path: '/account',
          builder: (context, state) => const AccountScreen(),
        ),
      ],
    ),
    GoRoute(
      path: '/welcome',
      builder: (context, state) => const LoginScreen(isModal: false),
    ),
    GoRoute(
      path: '/login',
      builder: (context, state) => const LoginScreen(isModal: true),
    ),
    GoRoute(
      path: '/capture',
      builder: (context, state) => const CaptureScreen(),
    ),
    GoRoute(
      path: '/analyzing',
      builder: (context, state) => const AnalyzingScreen(),
    ),
    GoRoute(
      path: '/profile',
      builder: (context, state) => HealthProfileScreen(
        isOnboarding: state.uri.queryParameters['onboarding'] == 'true',
      ),
    ),
    GoRoute(
      path: '/settings',
      builder: (context, state) => const SettingsScreen(),
    ),
    GoRoute(
      path: '/admin',
      builder: (context, state) => const AdminPanelScreen(),
    ),
    GoRoute(
      path: '/report-authority',
      builder: (context, state) => ReportAuthorityScreen(
        inspectionId: state.uri.queryParameters['inspectionId'],
      ),
    ),
    GoRoute(
      path: '/results/:id',
      builder: (context, state) {
        final id = state.pathParameters['id'] ?? '';
        return ResultsScreen(inspectionId: id);
      },
    ),
    GoRoute(
      path: '/finding/:ruleCode',
      builder: (context, state) {
        final ruleCode = state.pathParameters['ruleCode'] ?? '';
        final inspectionId = state.uri.queryParameters['inspectionId'];
        final findingId = state.uri.queryParameters['findingId'];
        return FindingDetailScreen(
          ruleCode: ruleCode,
          inspectionId: inspectionId,
          findingId: findingId,
        );
      },
    ),
  ],
);
