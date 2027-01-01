import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/config/app_config.dart';
import '../../core/theme/app_tokens.dart';
import '../../core/theme/status_style.dart';
import '../../core/utils/errors.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

/// Native in-app Admin Panel backed by `/api/v1/admin/*` (requires role=='admin').
class AdminPanelScreen extends ConsumerStatefulWidget {
  const AdminPanelScreen({super.key});

  @override
  ConsumerState<AdminPanelScreen> createState() => _AdminPanelScreenState();
}

class _AdminPanelScreenState extends ConsumerState<AdminPanelScreen>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 5, vsync: this);

  bool _loading = true;
  String? _error;

  Map<String, dynamic>? _overview;
  List<Map<String, dynamic>> _users = const [];
  List<Map<String, dynamic>> _inspections = const [];
  List<Map<String, dynamic>> _auditLogs = const [];
  final TextEditingController _userSearchCtrl = TextEditingController();
  late final TextEditingController _serverUrlCtrl;
  bool _testingConnection = false;
  String? _connectionStatus;
  bool? _connectionOk;

  @override
  void initState() {
    super.initState();
    _serverUrlCtrl = TextEditingController(
      text: ref.read(appControllerProvider).state.apiBaseUrl,
    );
    unawaited(_loadAll());
  }

  @override
  void dispose() {
    _tabs.dispose();
    _userSearchCtrl.dispose();
    _serverUrlCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final dio = ref.read(apiClientProvider).dio;
    try {
      final results = await Future.wait([
        dio.get<Map<String, dynamic>>('/api/v1/admin/overview'),
        dio.get<Map<String, dynamic>>(
          '/api/v1/admin/users',
          queryParameters: {'q': _userSearchCtrl.text.trim()},
        ),
        dio.get<Map<String, dynamic>>('/api/v1/admin/inspections'),
        dio.get<Map<String, dynamic>>('/api/v1/admin/audit-logs'),
      ]);
      if (!mounted) return;
      setState(() {
        _overview = results[0].data;
        _users = _mapList(results[1].data?['items']);
        _inspections = _mapList(results[2].data?['items']);
        _auditLogs = _mapList(results[3].data?['items']);
      });
    } catch (err) {
      if (!mounted) return;
      final info = normalizeApiError(err);
      setState(() {
        _error = info.statusCode == 401 || info.statusCode == 403
            ? 'Admin access required. Sign in with an account promoted to role="admin".'
            : info.message;
      });
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _searchUsers() async {
    final dio = ref.read(apiClientProvider).dio;
    try {
      final res = await dio.get<Map<String, dynamic>>(
        '/api/v1/admin/users',
        queryParameters: {'q': _userSearchCtrl.text.trim()},
      );
      if (mounted) setState(() => _users = _mapList(res.data?['items']));
    } catch (_) {}
  }

  List<Map<String, dynamic>> _mapList(Object? raw) {
    if (raw is! List) return const [];
    return raw.whereType<Map<String, dynamic>>().toList();
  }

  Future<void> _openWebConsole() async {
    final base = ref.read(appControllerProvider).state.apiBaseUrl;
    final uri = Uri.tryParse('$base/admin');
    if (uri == null) return;
    try {
      await launchUrl(uri, mode: LaunchMode.inAppBrowserView);
    } catch (_) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }

  Future<void> _showUserDetail(String userId) async {
    final dio = ref.read(apiClientProvider).dio;
    try {
      final res = await dio.get<Map<String, dynamic>>(
        '/api/v1/admin/users/${Uri.encodeComponent(userId)}',
      );
      final data = res.data;
      if (!mounted || data == null) return;
      final user = (data['user'] as Map<String, dynamic>?) ?? {};
      final prof = data['health_profile'] as Map<String, dynamic>?;
      final scans = _mapList(data['recent_inspections']);

      await showModalBottomSheet<void>(
        context: context,
        isScrollControlled: true,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
        builder: (ctx) => DraggableScrollableSheet(
          expand: false,
          initialChildSize: 0.65,
          maxChildSize: 0.92,
          builder: (_, scrollCtrl) => ListView(
            controller: scrollCtrl,
            padding: const EdgeInsets.all(AppSpacing.lg),
            children: [
              Text(
                (user['name'] as String?) ?? 'User',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              Text(
                (user['email'] as String?)?.isNotEmpty == true
                    ? user['email'] as String
                    : 'Guest ID: $userId',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.md),
              AppCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Health & Allergy Profile',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 8),
                    if (prof == null)
                      Text(
                        'No health profile submitted yet.',
                        style: Theme.of(context).textTheme.bodySmall,
                      )
                    else ...[
                      Text('Diet: ${prof['dietary_preference'] ?? 'any'}'),
                      const SizedBox(height: 4),
                      Text(
                        'Allergens: ${((prof['allergens'] as List?) ?? []).join(', ').ifEmpty('None')}',
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Conditions: ${((prof['health_conditions'] as List?) ?? []).join(', ').ifEmpty('None')}',
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Custom avoid: ${((prof['custom_avoid_list'] as List?) ?? []).join(', ').ifEmpty('None')}',
                      ),
                      if (prof['other_health_notes'] != null) ...[
                        const SizedBox(height: 4),
                        Text('Notes: ${prof['other_health_notes']}'),
                      ],
                    ],
                  ],
                ),
              ),
              const SizedBox(height: AppSpacing.md),
              Text(
                'Recent Scans (${scans.length})',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 8),
              if (scans.isEmpty)
                Text(
                  'No scans yet.',
                  style: Theme.of(context).textTheme.bodySmall,
                )
              else
                ...scans.map(
                  (s) => ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(
                      (s['product_name'] as String?) ??
                          'Inspection #${s['inspection_id']}',
                    ),
                    subtitle: Text('${s['overall_status']}'),
                    trailing: const Icon(Icons.chevron_right_rounded),
                    onTap: () {
                      Navigator.of(ctx).pop();
                      context.push('/results/${s['inspection_id']}');
                    },
                  ),
                ),
            ],
          ),
        ),
      );
    } catch (err) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(normalizeApiError(err).message)),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Admin Panel'),
        actions: [
          IconButton(
            tooltip: 'Open Web Admin Console',
            icon: const Icon(Icons.open_in_browser_rounded),
            onPressed: _openWebConsole,
          ),
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loadAll,
          ),
        ],
        bottom: TabBar(
          controller: _tabs,
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          labelColor: colors.isDark ? Colors.white : BrandColors.navy,
          indicatorColor: BrandColors.teal,
          tabs: const [
            Tab(text: 'Overview'),
            Tab(text: 'Users'),
            Tab(text: 'Scans'),
            Tab(text: 'Logs'),
            Tab(text: 'Server'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabs,
        children: [
          _wrapDataTab(colors, _buildOverview(colors)),
          _wrapDataTab(colors, _buildUsers(colors)),
          _wrapDataTab(colors, _buildInspections(colors)),
          _wrapDataTab(colors, _buildLogs(colors)),
          _buildServerSettings(colors),
        ],
      ),
    );
  }

  Widget _wrapDataTab(AppSemanticColors colors, Widget child) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.lg),
          child: AppCard(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  Icons.admin_panel_settings_outlined,
                  size: 40,
                  color: colors.status.dangerText,
                ),
                const SizedBox(height: 10),
                Text(
                  _error!,
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.bodyMedium,
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  children: [
                    FilledButton(
                      onPressed: _loadAll,
                      child: const Text('Retry'),
                    ),
                    OutlinedButton(
                      onPressed: () => _tabs.animateTo(4),
                      child: const Text('Server Settings'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      );
    }
    return child;
  }

  Widget _buildServerSettings(AppSemanticColors colors) {
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;

    void applyPreset(String url) {
      _serverUrlCtrl.text = url;
      notifier.setApiBaseUrl(url);
      setState(() {
        _connectionStatus = null;
        _connectionOk = null;
      });
    }

    return ListView(
      padding: const EdgeInsets.all(AppSpacing.md),
      children: [
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Active Backend Server',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 4),
              Text(
                'Admin-only override. Regular users and guests always use ${AppConfig.defaultApiBaseUrl}.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.sm),
              TextField(
                controller: _serverUrlCtrl,
                keyboardType: TextInputType.url,
                decoration: const InputDecoration(
                  labelText: 'Server Base URL',
                  hintText: AppConfig.defaultApiBaseUrl,
                ),
              ),
              const SizedBox(height: AppSpacing.xs),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xs,
                children: [
                  ActionChip(
                    avatar: const Icon(Icons.cloud_done_outlined, size: 16),
                    label: const Text('Render Live'),
                    onPressed: () => applyPreset(AppConfig.defaultApiBaseUrl),
                  ),
                  ActionChip(
                    label: const Text('Emulator'),
                    onPressed: () => applyPreset(AppConfig.localEmulatorUrl),
                  ),
                  ActionChip(
                    label: const Text('USB Phone'),
                    onPressed: () => applyPreset(AppConfig.localUsbUrl),
                  ),
                  ActionChip(
                    label: const Text('Wi-Fi LAN'),
                    onPressed: () => applyPreset('http://192.168.43.158:8000'),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              AppButton(
                label: 'Save Server URL',
                icon: Icons.save_outlined,
                compact: true,
                fullWidth: true,
                onPressed: () {
                  notifier.setApiBaseUrl(_serverUrlCtrl.text);
                  setState(() {
                    _connectionStatus = null;
                    _connectionOk = null;
                  });
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(
                        'Server URL saved: ${notifier.state.apiBaseUrl}',
                      ),
                    ),
                  );
                },
              ),
              const SizedBox(height: AppSpacing.xs),
              AppButton(
                label: 'Test Server Connection',
                icon: Icons.wifi_tethering_rounded,
                variant: AppButtonVariant.outline,
                compact: true,
                fullWidth: true,
                loading: _testingConnection,
                onPressed: () async {
                  notifier.setApiBaseUrl(_serverUrlCtrl.text);
                  setState(() {
                    _testingConnection = true;
                    _connectionStatus = null;
                    _connectionOk = null;
                  });
                  try {
                    final ok = await ref.read(apiClientProvider).checkHealth();
                    if (!mounted) return;
                    setState(() {
                      _connectionOk = ok;
                      _connectionStatus = ok
                          ? 'Connected to ${notifier.state.apiBaseUrl}'
                          : 'Server responded with an unexpected status.';
                    });
                  } catch (err) {
                    if (!mounted) return;
                    setState(() {
                      _connectionOk = false;
                      _connectionStatus = normalizeApiError(err).message;
                    });
                  } finally {
                    if (mounted) setState(() => _testingConnection = false);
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
              const SizedBox(height: AppSpacing.xs),
              AppButton(
                label: 'Open Web Admin Console',
                icon: Icons.open_in_browser_rounded,
                variant: AppButtonVariant.accent,
                compact: true,
                fullWidth: true,
                onPressed: _openWebConsole,
              ),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.md),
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
                          'Admin QA only: preview UI using offline mock payloads.',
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
                            'Next mock scan flags Nutrition photo for retake.',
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
      ],
    );
  }

  Widget _buildOverview(AppSemanticColors colors) {
    final kpis = (_overview?['kpis'] as Map<String, dynamic>?) ?? {};
    final topRules = _mapList(_overview?['top_failed_rules']);
    final corpus = (_overview?['corpus'] as Map<String, dynamic>?) ?? {};
    final docs = _mapList(corpus['documents']);

    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.md),
        children: [
          GridView.count(
            crossAxisCount: 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 1.65,
            children: [
              _kpiCard('Users', '${kpis['total_users'] ?? 0}', BrandColors.teal),
              _kpiCard(
                'Health Profiles',
                '${kpis['total_health_profiles'] ?? 0}',
                BrandColors.navy,
              ),
              _kpiCard(
                'Total Scans',
                '${kpis['total_inspections'] ?? 0}',
                BrandColors.navy,
              ),
              _kpiCard(
                'Non-Compliant',
                '${kpis['non_compliant_scans'] ?? 0}',
                const Color(0xFFB91C1C),
              ),
              _kpiCard(
                'Needs Review',
                '${kpis['needs_review_scans'] ?? 0}',
                const Color(0xFFB45309),
              ),
              _kpiCard(
                'Compliant',
                '${kpis['compliant_scans'] ?? 0}',
                const Color(0xFF15803D),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Top Flagged Rule Codes',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                if (topRules.isEmpty)
                  Text(
                    'No flagged rule findings yet.',
                    style: Theme.of(context).textTheme.bodySmall,
                  )
                else
                  ...topRules.map(
                    (r) => Padding(
                      padding: const EdgeInsets.symmetric(vertical: 4),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text(
                              '${r['rule_code']}',
                              style: const TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                          Text(
                            '${r['non_compliant']} fail · ${r['needs_review']} review',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Regulatory Coverage',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 10),
                ...docs.map((d) {
                  final verified = (d['verified'] as num?)?.toDouble() ?? 0;
                  final covered = (d['covered'] as num?)?.toDouble() ?? 0;
                  final ratio = verified > 0 ? (covered / verified) : 0.0;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${d['title']}',
                          style: const TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 4),
                        LinearProgressIndicator(
                          value: ratio.clamp(0.0, 1.0),
                          color: BrandColors.teal,
                          backgroundColor: colors.surfaceMuted,
                          minHeight: 7,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '${covered.toInt()} covered / ${verified.toInt()} verified clauses',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _kpiCard(String label, String value, Color accent) {
    return AppCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(label, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 4),
          Text(
            value,
            style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.w800,
              color: accent,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildUsers(AppSemanticColors colors) {
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.md),
        children: [
          TextField(
            controller: _userSearchCtrl,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => unawaited(_searchUsers()),
            decoration: InputDecoration(
              hintText: 'Search users by name or email…',
              prefixIcon: const Icon(Icons.search_rounded),
              suffixIcon: IconButton(
                icon: const Icon(Icons.arrow_forward_rounded),
                onPressed: _searchUsers,
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          if (_users.isEmpty)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: Text('No users found.')),
            )
          else
            ..._users.map((u) {
              final hasProfile = u['has_health_profile'] == true;
              final allergens = (u['allergens'] as List?)?.length ?? 0;
              return Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  padding: EdgeInsets.zero,
                  child: ListTile(
                    onTap: () => _showUserDetail('${u['user_id']}'),
                    leading: CircleAvatar(
                      backgroundColor: BrandColors.navy,
                      foregroundColor: Colors.white,
                      child: Text(
                        ('${u['name'] ?? 'U'}').isNotEmpty
                            ? ('${u['name']}')[0].toUpperCase()
                            : 'U',
                      ),
                    ),
                    title: Text('${u['name']} (${u['role']})'),
                    subtitle: Text(
                      '${(u['email'] as String?)?.isNotEmpty == true ? u['email'] : 'Guest'} · ${u['scan_count'] ?? 0} scans${hasProfile ? ' · $allergens allergens' : ''}',
                    ),
                    trailing: const Icon(Icons.chevron_right_rounded),
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _buildInspections(AppSemanticColors colors) {
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView.builder(
        padding: const EdgeInsets.all(AppSpacing.md),
        itemCount: _inspections.length,
        itemBuilder: (ctx, i) {
          final item = _inspections[i];
          final meta = getComplianceStatusStyle(
            item['overall_status'] as String?,
            colors: colors,
          );
          return Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              padding: EdgeInsets.zero,
              child: ListTile(
                onTap: () => context.push('/results/${item['inspection_id']}'),
                leading: Icon(meta.icon, color: meta.textColor),
                title: Text('${item['product_name']}'),
                subtitle: Text(
                  '${meta.label} · ${item['owner_name']} · #${item['inspection_id']}',
                ),
                trailing: const Icon(Icons.chevron_right_rounded),
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildLogs(AppSemanticColors colors) {
    return RefreshIndicator(
      onRefresh: _loadAll,
      child: ListView.builder(
        padding: const EdgeInsets.all(AppSpacing.md),
        itemCount: _auditLogs.length,
        itemBuilder: (ctx, i) {
          final r = _auditLogs[i];
          return Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${r['action']}',
                          style: const TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 13,
                          ),
                        ),
                      ),
                      Text(
                        '${r['entity_type'] ?? ''}',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                  ),
                  const SizedBox(height: 2),
                  Text(
                    'By ${r['actor']} · ${r['created_at'] ?? ''}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

extension on String {
  String ifEmpty(String fallback) => isEmpty ? fallback : this;
}
