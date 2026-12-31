import '../../core/utils/errors.dart';
import '../fixtures/mock_fixtures.dart';
import '../models/inspection_models.dart';
import 'api_client.dart';
import 'local_cache_service.dart';

class ProfileRepository {
  ProfileRepository({
    required ApiClient apiClient,
    required LocalCacheService cacheService,
  })  : _client = apiClient,
        _cache = cacheService;

  final ApiClient _client;
  final LocalCacheService _cache;

  Future<HealthProfileOptions> getOptions({required bool useMockApi}) async {
    if (useMockApi) return defaultProfileOptions;
    try {
      final res =
          await _client.dio.get<Map<String, dynamic>>('/api/v1/profile/options');
      if (res.data == null) return defaultProfileOptions;
      final parsed = HealthProfileOptions.fromJson(res.data!);
      if (parsed.dietaryPreferences.isEmpty && parsed.allergens.isEmpty) {
        return defaultProfileOptions;
      }
      return parsed;
    } catch (_) {
      return defaultProfileOptions;
    }
  }

  Future<HealthProfile> getProfile({required bool useMockApi}) async {
    final cached = await _cache.loadHealthProfile();
    if (useMockApi) {
      return cached ?? const HealthProfile();
    }
    try {
      final res = await _client.dio.get<Map<String, dynamic>>('/api/v1/profile');
      if (res.data == null) return cached ?? const HealthProfile();
      final profile = HealthProfile.fromJson(res.data!);
      await _cache.saveHealthProfile(profile);
      return profile;
    } catch (err) {
      if (cached != null) return cached;
      throw normalizeApiError(err);
    }
  }

  Future<HealthProfile> saveProfile(
    HealthProfile profile, {
    required bool useMockApi,
  }) async {
    await _cache.saveHealthProfile(profile);
    if (useMockApi) {
      return HealthProfile(
        dietaryPreference: profile.dietaryPreference,
        allergens: profile.allergens,
        healthConditions: profile.healthConditions,
        customAvoidList: profile.customAvoidList,
        otherAllergies: profile.otherAllergies,
        otherHealthNotes: profile.otherHealthNotes,
        profileCompleted: true,
        updatedAt: DateTime.now().toIso8601String(),
      );
    }
    try {
      final res = await _client.dio.put<Map<String, dynamic>>(
        '/api/v1/profile',
        data: profile.toJson(),
      );
      if (res.data == null) return profile;
      final saved = HealthProfile.fromJson(res.data!);
      await _cache.saveHealthProfile(saved);
      return saved;
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  Future<void> deleteProfile({required bool useMockApi}) async {
    await _cache.saveHealthProfile(null);
    if (useMockApi) return;
    try {
      await _client.dio.delete<void>('/api/v1/profile');
    } catch (err) {
      throw normalizeApiError(err);
    }
  }
}
