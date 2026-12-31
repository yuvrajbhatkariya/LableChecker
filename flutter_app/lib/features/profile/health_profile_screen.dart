import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/utils/errors.dart';
import '../../data/fixtures/mock_fixtures.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

class HealthProfileScreen extends ConsumerStatefulWidget {
  const HealthProfileScreen({super.key, this.isOnboarding = false});

  /// When `true` (shown right after Sign Up), adds a Step 2 header,
  /// "Skip for now", and navigates to Home (`/`) once saved.
  final bool isOnboarding;

  @override
  ConsumerState<HealthProfileScreen> createState() =>
      _HealthProfileScreenState();
}

class _HealthProfileScreenState extends ConsumerState<HealthProfileScreen> {
  HealthProfileOptions _options = defaultProfileOptions;
  String _diet = 'any';
  final Set<String> _allergens = {};
  final Set<String> _conditions = {};
  final List<String> _customAvoid = [];

  final TextEditingController _customAvoidCtrl = TextEditingController();
  final TextEditingController _otherAllergiesCtrl = TextEditingController();
  final TextEditingController _otherNotesCtrl = TextEditingController();

  bool _loading = true;
  bool _saving = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  @override
  void dispose() {
    _customAvoidCtrl.dispose();
    _otherAllergiesCtrl.dispose();
    _otherNotesCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final repo = ref.read(profileRepositoryProvider);
    final useMock = ref.read(appControllerProvider).state.useMockApi;
    try {
      final opts = await repo.getOptions(useMockApi: useMock);
      final profile = await repo.getProfile(useMockApi: useMock);
      if (!mounted) return;
      setState(() {
        _options = opts;
        _diet = profile.dietaryPreference;
        _allergens
          ..clear()
          ..addAll(profile.allergens);
        _conditions
          ..clear()
          ..addAll(profile.healthConditions);
        _customAvoid
          ..clear()
          ..addAll(profile.customAvoidList);
        _otherAllergiesCtrl.text = profile.otherAllergies ?? '';
        _otherNotesCtrl.text = profile.otherHealthNotes ?? '';
      });
    } catch (err) {
      if (mounted) setState(() => _error = normalizeApiError(err).message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _addCustomAvoid() {
    final trimmed = _customAvoidCtrl.text.trim();
    if (trimmed.isEmpty) return;
    final exists =
        _customAvoid.any((e) => e.toLowerCase() == trimmed.toLowerCase());
    if (!exists) {
      setState(() => _customAvoid.add(trimmed));
      unawaited(HapticFeedback.selectionClick());
    }
    _customAvoidCtrl.clear();
  }

  Future<void> _save() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    final repo = ref.read(profileRepositoryProvider);
    final notifier = ref.read(appControllerProvider);
    final payload = HealthProfile(
      dietaryPreference: _diet,
      allergens: _allergens.toList(),
      healthConditions: _conditions.toList(),
      customAvoidList: List<String>.from(_customAvoid),
      otherAllergies: _otherAllergiesCtrl.text.trim().isEmpty
          ? null
          : _otherAllergiesCtrl.text.trim(),
      otherHealthNotes: _otherNotesCtrl.text.trim().isEmpty
          ? null
          : _otherNotesCtrl.text.trim(),
      profileCompleted: true,
    );

    try {
      final saved =
          await repo.saveProfile(payload, useMockApi: notifier.state.useMockApi);
      notifier.setHealthProfile(saved);
      unawaited(HapticFeedback.mediumImpact());
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              widget.isOnboarding
                  ? 'All set! Your personalized alerts are now active.'
                  : 'Health profile saved. Sent securely via X-User-Id on every scan.',
            ),
          ),
        );
        if (widget.isOnboarding) {
          context.go('/');
        }
      }
    } catch (err) {
      if (mounted) setState(() => _error = normalizeApiError(err).message);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _clearProfile() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Clear Health Profile?'),
        content: const Text(
          'This removes your saved dietary preferences, allergens, and custom avoid-ingredients from this device and the server.',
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
    if (confirm != true) return;

    final repo = ref.read(profileRepositoryProvider);
    final notifier = ref.read(appControllerProvider);
    try {
      await repo.deleteProfile(useMockApi: notifier.state.useMockApi);
      notifier.setHealthProfile(null);
      if (!mounted) return;
      setState(() {
        _diet = 'any';
        _allergens.clear();
        _conditions.clear();
        _customAvoid.clear();
        _otherAllergiesCtrl.clear();
        _otherNotesCtrl.clear();
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Health profile cleared.')),
      );
    } catch (err) {
      if (mounted) setState(() => _error = normalizeApiError(err).message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final userId = ref.watch(appControllerProvider).state.userId;

    return Scaffold(
      appBar: AppBar(
        title: Text(
          widget.isOnboarding
              ? 'Step 2 of 2: Health Profile'
              : 'Health & Allergy Profile',
        ),
        automaticallyImplyLeading: !widget.isOnboarding,
        actions: [
          if (widget.isOnboarding)
            TextButton(
              onPressed: () => context.go('/'),
              child: const Text('Skip'),
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SafeArea(
              child: ListView(
                padding: const EdgeInsets.all(AppSpacing.md),
                children: [
                  if (widget.isOnboarding) ...[
                    AppCard(
                      elevated: false,
                      backgroundColor: colors.surfaceMuted,
                      borderColor: colors.borderStrong,
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(
                            Icons.health_and_safety_outlined,
                            color: BrandColors.teal,
                            size: 26,
                          ),
                          const SizedBox(width: AppSpacing.sm),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Personalize your food alerts',
                                  style: Theme.of(context).textTheme.titleSmall,
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  'Tell us any allergies, dietary preferences, or health conditions so every scan warns you automatically. You can edit this anytime.',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: AppSpacing.md),
                  ],
                  if (_error != null) ...[
                    Container(
                      margin: const EdgeInsets.only(bottom: AppSpacing.sm),
                      padding: const EdgeInsets.all(AppSpacing.sm),
                      decoration: BoxDecoration(
                        color: colors.status.dangerBg,
                        borderRadius: BorderRadius.circular(AppRadius.md),
                        border: Border.all(color: colors.status.dangerBorder),
                      ),
                      child: Text(
                        _error!,
                        style: TextStyle(color: colors.status.dangerText),
                      ),
                    ),
                  ],

                  // Dietary Preference
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Dietary Preference',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: AppSpacing.xs),
                        Wrap(
                          spacing: AppSpacing.xs,
                          runSpacing: AppSpacing.xs,
                          children: _options.dietaryPreferences.map((opt) {
                            final selected = _diet == opt.code;
                            return ChoiceChip(
                              label: Text(opt.label),
                              selected: selected,
                              onSelected: (_) {
                                unawaited(HapticFeedback.selectionClick());
                                setState(() => _diet = opt.code);
                              },
                            );
                          }).toList(),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),

                  // Allergens
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Allergens',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          'Select any allergens to flag separately from legal compliance.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: AppSpacing.xs),
                        Wrap(
                          spacing: AppSpacing.xs,
                          runSpacing: AppSpacing.xs,
                          children: _options.allergens.map((opt) {
                            final selected = _allergens.contains(opt.code);
                            return FilterChip(
                              label: Text(opt.label),
                              selected: selected,
                              onSelected: (on) {
                                unawaited(HapticFeedback.selectionClick());
                                setState(() {
                                  if (on) {
                                    _allergens.add(opt.code);
                                  } else {
                                    _allergens.remove(opt.code);
                                  }
                                });
                              },
                            );
                          }).toList(),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        TextField(
                          controller: _otherAllergiesCtrl,
                          maxLines: 2,
                          decoration: const InputDecoration(
                            labelText: 'Other allergies (optional)',
                            hintText: 'e.g. mustard/rai, sesame/til',
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),

                  // Health Conditions
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Health Conditions',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: AppSpacing.xs),
                        Wrap(
                          spacing: AppSpacing.xs,
                          runSpacing: AppSpacing.xs,
                          children: _options.healthConditions.map((opt) {
                            final selected = _conditions.contains(opt.code);
                            return FilterChip(
                              label: Text(opt.label),
                              selected: selected,
                              onSelected: (on) {
                                unawaited(HapticFeedback.selectionClick());
                                setState(() {
                                  if (on) {
                                    _conditions.add(opt.code);
                                  } else {
                                    _conditions.remove(opt.code);
                                  }
                                });
                              },
                            );
                          }).toList(),
                        ),
                        const SizedBox(height: AppSpacing.sm),
                        TextField(
                          controller: _otherNotesCtrl,
                          maxLines: 2,
                          decoration: const InputDecoration(
                            labelText: 'Additional health notes (optional)',
                            hintText: 'e.g. avoiding artificial sweeteners',
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),

                  // Custom Avoid Ingredients
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Custom Avoid Ingredients',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: AppSpacing.xs),
                        Row(
                          children: [
                            Expanded(
                              child: TextField(
                                controller: _customAvoidCtrl,
                                textInputAction: TextInputAction.done,
                                onSubmitted: (_) => _addCustomAvoid(),
                                decoration: const InputDecoration(
                                  hintText: 'e.g. Palm oil, Maltodextrin',
                                ),
                              ),
                            ),
                            const SizedBox(width: AppSpacing.xs),
                            AppButton(
                              label: 'Add',
                              compact: true,
                              onPressed: _addCustomAvoid,
                            ),
                          ],
                        ),
                        if (_customAvoid.isNotEmpty) ...[
                          const SizedBox(height: AppSpacing.sm),
                          Wrap(
                            spacing: AppSpacing.xs,
                            runSpacing: AppSpacing.xs,
                            children: _customAvoid
                                .map(
                                  (item) => InputChip(
                                    label: Text(item),
                                    onDeleted: () => setState(
                                      () => _customAvoid.remove(item),
                                    ),
                                  ),
                                )
                                .toList(),
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),

                  AppButton(
                    label: widget.isOnboarding
                        ? 'Save & Start Scanning'
                        : 'Save Health Profile',
                    icon: Icons.check_circle_outline_rounded,
                    fullWidth: true,
                    loading: _saving,
                    onPressed: _save,
                  ),
                  if (!widget.isOnboarding) ...[
                    const SizedBox(height: AppSpacing.xs),
                    AppButton(
                      label: 'Clear Profile Data',
                      icon: Icons.delete_outline_rounded,
                      variant: AppButtonVariant.danger,
                      fullWidth: true,
                      onPressed: _clearProfile,
                    ),
                  ],
                  const SizedBox(height: AppSpacing.md),
                  Text(
                    'Anonymous Device ID (X-User-Id): ${userId ?? "generating…"}',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  Text(
                    'Informational only — not medical advice. Always verify the physical package.',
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
