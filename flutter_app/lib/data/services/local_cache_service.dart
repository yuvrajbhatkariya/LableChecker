import 'dart:convert';
import 'dart:io';

import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/app_models.dart';
import '../models/inspection_models.dart';

/// Persistent offline cache for:
/// - Saved inspection JSON reports
/// - Downloaded/generated PDF reports
/// - User health profile snapshot
/// - App preferences (theme mode, mock mode, custom backend URL)
class LocalCacheService {
  static const String _inspectionsKey = 'cached_inspections_v1';
  static const String _profileKey = 'cached_health_profile_v1';
  static const String _themeModeKey = 'app_theme_mode_v1';
  static const String _mockApiKey = 'app_mock_api_v2';
  static const String _apiBaseUrlKey = 'app_api_base_url_v1';
  static const String _accountKey = 'app_user_account_v1';
  static const String _authorityReportsKey = 'app_authority_reports_v1';

  Future<Map<String, InspectionResponse>> loadInspections() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_inspectionsKey);
      if (raw == null || raw.isEmpty) return {};
      final decoded = jsonDecode(raw);
      if (decoded is! Map<String, dynamic>) return {};
      final result = <String, InspectionResponse>{};
      for (final entry in decoded.entries) {
        if (entry.value is Map<String, dynamic>) {
          result[entry.key] =
              InspectionResponse.fromJson(entry.value as Map<String, dynamic>);
        }
      }
      return result;
    } catch (_) {
      return {};
    }
  }

  Future<void> saveInspections(
    Map<String, InspectionResponse> inspections,
  ) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final encoded = <String, dynamic>{};
      // Keep most recent 40 cached reports to stay compact
      final entries = inspections.entries.toList().reversed.take(40);
      for (final entry in entries) {
        encoded[entry.key] = entry.value.toJson();
      }
      await prefs.setString(_inspectionsKey, jsonEncode(encoded));
    } catch (_) {
      // Non-fatal cache write failure
    }
  }

  Future<HealthProfile?> loadHealthProfile() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_profileKey);
      if (raw == null || raw.isEmpty) return null;
      final decoded = jsonDecode(raw);
      if (decoded is! Map<String, dynamic>) return null;
      return HealthProfile.fromJson(decoded);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveHealthProfile(HealthProfile? profile) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (profile == null) {
        await prefs.remove(_profileKey);
      } else {
        await prefs.setString(_profileKey, jsonEncode(profile.toJson()));
      }
    } catch (_) {
      // Non-fatal
    }
  }

  Future<String?> loadThemeMode() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_themeModeKey);
  }

  Future<void> saveThemeMode(String mode) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_themeModeKey, mode);
  }

  Future<bool?> loadMockApi() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getBool(_mockApiKey);
  }

  Future<void> saveMockApi(bool enabled) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_mockApiKey, enabled);
  }

  Future<String?> loadApiBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_apiBaseUrlKey);
  }

  Future<void> saveApiBaseUrl(String url) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_apiBaseUrlKey, url);
  }

  Future<UserAccount?> loadAccount() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_accountKey);
      if (raw == null || raw.isEmpty) return null;
      final decoded = jsonDecode(raw);
      if (decoded is! Map<String, dynamic>) return null;
      return UserAccount.fromJson(decoded);
    } catch (_) {
      return null;
    }
  }

  Future<void> saveAccount(UserAccount? account) async {
    final prefs = await SharedPreferences.getInstance();
    if (account == null) {
      await prefs.remove(_accountKey);
    } else {
      await prefs.setString(_accountKey, jsonEncode(account.toJson()));
    }
  }

  Future<List<AuthorityReportRecord>> loadAuthorityReports() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_authorityReportsKey);
      if (raw == null || raw.isEmpty) return [];
      final decoded = jsonDecode(raw);
      if (decoded is! List) return [];
      return decoded
          .whereType<Map<String, dynamic>>()
          .map(AuthorityReportRecord.fromJson)
          .toList();
    } catch (_) {
      return [];
    }
  }

  Future<void> saveAuthorityReports(List<AuthorityReportRecord> items) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      _authorityReportsKey,
      jsonEncode(items.take(50).map((e) => e.toJson()).toList()),
    );
  }

  Future<File> cachedPdfFile(String inspectionId) async {
    final docsDir = await getApplicationDocumentsDirectory();
    final safeId = inspectionId.replaceAll(RegExp(r'[^a-zA-Z0-9_-]'), '_');
    return File(p.join(docsDir.path, 'reports', 'inspection_${safeId}_report.pdf'));
  }

  Future<void> clearAllReports() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_inspectionsKey);
    try {
      final docsDir = await getApplicationDocumentsDirectory();
      final reportsDir = Directory(p.join(docsDir.path, 'reports'));
      if (await reportsDir.exists()) {
        await reportsDir.delete(recursive: true);
      }
    } catch (_) {
      // Non-fatal
    }
  }
}
