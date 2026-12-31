import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/utils/errors.dart';
import '../../data/models/app_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';
import '../../widgets/brand_logo.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key, this.isModal = false});

  final bool isModal;

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  bool _isRegister = false;
  bool _obscurePassword = true;
  bool _busy = false;
  bool _googleBusy = false;
  String _role = 'consumer';
  String? _error;

  final _nameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _orgCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    final existing = ref.read(appControllerProvider).state.userAccount;
    if (existing != null && !existing.isGuest) {
      _nameCtrl.text = existing.name;
      _emailCtrl.text = existing.email;
      _orgCtrl.text = existing.organization ?? '';
      _role = existing.role;
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    _orgCtrl.dispose();
    super.dispose();
  }

  Future<void> _routeAfterAuth({
    required UserAccount account,
    required bool forceOnboarding,
    required String successMessage,
  }) async {
    final notifier = ref.read(appControllerProvider);
    final profileRepo = ref.read(profileRepositoryProvider);
    notifier.setAccount(account, authenticated: true);

    var needsHealthSetup = forceOnboarding;
    try {
      final profile = await profileRepo.getProfile(
        useMockApi: notifier.state.useMockApi,
      );
      if (profile.profileCompleted) {
        notifier.setHealthProfile(profile);
        needsHealthSetup = false;
      } else {
        notifier.setHealthProfile(null);
        needsHealthSetup = true;
      }
    } catch (_) {
      // Offline or transient error: keep forceOnboarding decision.
    }

    unawaited(HapticFeedback.mediumImpact());
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(successMessage)),
    );
    if (needsHealthSetup) {
      context.go('/profile?onboarding=true');
    } else if (widget.isModal && context.canPop()) {
      context.pop();
    } else {
      context.go('/');
    }
  }

  Future<void> _submit() async {
    final email = _emailCtrl.text.trim();
    final password = _passwordCtrl.text;
    final name = _nameCtrl.text.trim();

    if (!email.contains('@') || !email.contains('.')) {
      setState(() => _error = 'Please enter a valid email address.');
      return;
    }
    if (_isRegister && name.isEmpty) {
      setState(() => _error = 'Please enter your full name.');
      return;
    }
    if (password.length < 8) {
      setState(
        () => _error = 'Password must be at least 8 characters long.',
      );
      return;
    }

    setState(() {
      _busy = true;
      _error = null;
    });

    final authRepo = ref.read(authRepositoryProvider);
    final useMock = ref.read(appControllerProvider).state.useMockApi;

    try {
      UserAccount account;
      var autoLoggedIn = false;

      if (_isRegister) {
        try {
          account = await authRepo.register(
            name: name,
            email: email,
            password: password,
            role: _role,
            organization: _orgCtrl.text,
            useMockApi: useMock,
          );
        } catch (regErr) {
          final regInfo = normalizeApiError(regErr);
          if (regInfo.statusCode == 409) {
            // Email already exists -> log in directly if password matches.
            try {
              account = await authRepo.login(
                email: email,
                password: password,
                useMockApi: useMock,
              );
              autoLoggedIn = true;
            } catch (loginErr) {
              final loginInfo = normalizeApiError(loginErr);
              if (loginInfo.statusCode == 401) {
                if (mounted) {
                  setState(
                    () => _error =
                        'An account with this email already exists. Enter the right password or switch to Sign In.',
                  );
                }
                return;
              }
              rethrow;
            }
          } else {
            rethrow;
          }
        }
      } else {
        account = await authRepo.login(
          email: email,
          password: password,
          useMockApi: useMock,
        );
      }

      await _routeAfterAuth(
        account: account,
        forceOnboarding: _isRegister && !autoLoggedIn,
        successMessage: autoLoggedIn
            ? 'Account already exists — signed you in!'
            : _isRegister
                ? 'Account created! Now set up your health & allergy profile.'
                : 'Welcome back, ${account.name}!',
      );
    } catch (err) {
      final info = normalizeApiError(err);
      if (mounted) setState(() => _error = info.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _signInWithGoogle() async {
    if (_busy || _googleBusy) return;
    setState(() {
      _googleBusy = true;
      _error = null;
    });

    final authRepo = ref.read(authRepositoryProvider);
    final useMock = ref.read(appControllerProvider).state.useMockApi;

    try {
      final account = await authRepo.signInWithGoogle(
        useMockApi: useMock,
        role: _role,
      );
      if (account == null) return; // User dismissed picker.

      await _routeAfterAuth(
        account: account,
        forceOnboarding: false,
        successMessage: 'Signed in with Google as ${account.email}.',
      );
    } catch (err) {
      final info = normalizeApiError(err);
      if (mounted) setState(() => _error = info.message);
    } finally {
      if (mounted) setState(() => _googleBusy = false);
    }
  }

  Future<void> _signOut() async {
    await ref.read(authRepositoryProvider).logout();
    final notifier = ref.read(appControllerProvider);
    notifier.setAccount(null, authenticated: false);
    notifier.setHealthProfile(null);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Signed out cleanly.')),
    );
    context.go('/welcome');
  }

  void _continueAsGuest() {
    unawaited(HapticFeedback.lightImpact());
    ref.read(appControllerProvider).setAccount(
          const UserAccount(
            name: 'Guest',
            email: '',
            role: 'consumer',
            isGuest: true,
          ),
          authenticated: false,
        );
    if (widget.isModal && context.canPop()) {
      context.pop();
    } else {
      context.go('/');
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final state = ref.watch(appControllerProvider).state;

    return Scaffold(
      appBar: widget.isModal
          ? AppBar(title: const Text('Email Sign In'))
          : null,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AppSpacing.lg),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Center(child: BrandLogo(size: 72, borderRadius: 18)),
                const SizedBox(height: AppSpacing.md),
                Text(
                  'LabelCompliance',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                        color: colors.isDark ? Colors.white : BrandColors.navy,
                      ),
                ),
                const SizedBox(height: 4),
                Text(
                  state.useMockApi
                      ? 'Demo mode active — real email auth syncs when connected to backend'
                      : 'Secure email login backed by FastAPI + PostgreSQL',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: AppSpacing.lg),
                AppCard(
                  padding: const EdgeInsets.all(AppSpacing.lg),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SegmentedButton<bool>(
                        segments: const [
                          ButtonSegment(
                            value: false,
                            label: Text('Sign In'),
                            icon: Icon(Icons.login_rounded),
                          ),
                          ButtonSegment(
                            value: true,
                            label: Text('Sign Up'),
                            icon: Icon(Icons.person_add_alt_1_rounded),
                          ),
                        ],
                        selected: {_isRegister},
                        onSelectionChanged: (s) => setState(() {
                          _isRegister = s.first;
                          _error = null;
                        }),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      if (_error != null) ...[
                        Container(
                          width: double.infinity,
                          margin: const EdgeInsets.only(bottom: AppSpacing.sm),
                          padding: const EdgeInsets.all(AppSpacing.sm),
                          decoration: BoxDecoration(
                            color: colors.status.dangerBg,
                            borderRadius: BorderRadius.circular(AppRadius.md),
                            border: Border.all(
                              color: colors.status.dangerBorder,
                            ),
                          ),
                          child: Text(
                            _error!,
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w500,
                              color: colors.status.dangerText,
                            ),
                          ),
                        ),
                      ],
                      if (_isRegister) ...[
                        TextField(
                          controller: _nameCtrl,
                          textCapitalization: TextCapitalization.words,
                          decoration: const InputDecoration(
                            labelText: 'Full name',
                            prefixIcon: Icon(Icons.person_outline_rounded),
                          ),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        SegmentedButton<String>(
                          segments: const [
                            ButtonSegment(
                              value: 'consumer',
                              label: Text('Consumer'),
                            ),
                            ButtonSegment(
                              value: 'inspector',
                              label: Text('Inspector'),
                            ),
                          ],
                          selected: {_role},
                          onSelectionChanged: (s) =>
                              setState(() => _role = s.first),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        if (_role == 'inspector') ...[
                          TextField(
                            controller: _orgCtrl,
                            decoration: const InputDecoration(
                              labelText: 'Department / Org (optional)',
                              prefixIcon: Icon(Icons.business_outlined),
                            ),
                          ),
                          const SizedBox(height: AppSpacing.sm),
                        ],
                      ],
                      TextField(
                        controller: _emailCtrl,
                        keyboardType: TextInputType.emailAddress,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: 'Email address',
                          hintText: 'you@example.com',
                          prefixIcon: Icon(Icons.email_outlined),
                        ),
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      TextField(
                        controller: _passwordCtrl,
                        obscureText: _obscurePassword,
                        onSubmitted: (_) => unawaited(_submit()),
                        decoration: InputDecoration(
                          labelText: 'Password (min 8 chars)',
                          prefixIcon: const Icon(Icons.lock_outline_rounded),
                          suffixIcon: IconButton(
                            icon: Icon(
                              _obscurePassword
                                  ? Icons.visibility_outlined
                                  : Icons.visibility_off_outlined,
                            ),
                            onPressed: () => setState(
                              () => _obscurePassword = !_obscurePassword,
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(height: AppSpacing.md),
                      AppButton(
                        label: _isRegister ? 'Sign Up & Continue' : 'Sign In',
                        icon: _isRegister
                            ? Icons.person_add_alt_1_rounded
                            : Icons.login_rounded,
                        variant: AppButtonVariant.accent,
                        fullWidth: true,
                        loading: _busy,
                        onPressed: _googleBusy ? null : _submit,
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      Row(
                        children: [
                          Expanded(child: Divider(color: colors.border)),
                          Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AppSpacing.sm,
                            ),
                            child: Text(
                              'OR',
                              style: Theme.of(context).textTheme.labelSmall,
                            ),
                          ),
                          Expanded(child: Divider(color: colors.border)),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.sm),
                      AppButton(
                        label: 'Continue with Google',
                        icon: Icons.g_mobiledata_rounded,
                        variant: AppButtonVariant.outline,
                        fullWidth: true,
                        loading: _googleBusy,
                        onPressed: _busy ? null : _signInWithGoogle,
                      ),
                      const SizedBox(height: AppSpacing.xs),
                      AppButton(
                        label: 'Continue as Guest',
                        variant: AppButtonVariant.outline,
                        fullWidth: true,
                        onPressed: (_busy || _googleBusy)
                            ? null
                            : _continueAsGuest,
                      ),
                      if (state.userAccount != null &&
                          !state.userAccount!.isGuest) ...[
                        const SizedBox(height: AppSpacing.xs),
                        AppButton(
                          label: 'Sign Out',
                          icon: Icons.logout_rounded,
                          variant: AppButtonVariant.danger,
                          fullWidth: true,
                          onPressed: _signOut,
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
