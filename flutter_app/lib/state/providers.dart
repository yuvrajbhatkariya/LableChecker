import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/services/api_client.dart';
import '../data/services/auth_repository.dart';
import '../data/services/inspections_repository.dart';
import '../data/services/local_cache_service.dart';
import '../data/services/profile_repository.dart';
import '../data/services/user_identity_service.dart';
import 'app_controller.dart';

final userIdentityServiceProvider = Provider<UserIdentityService>((ref) {
  return UserIdentityService();
});

final localCacheServiceProvider = Provider<LocalCacheService>((ref) {
  return LocalCacheService();
});

final apiClientProvider = Provider<ApiClient>((ref) {
  final identity = ref.watch(userIdentityServiceProvider);
  return ApiClient(identityService: identity);
});

final inspectionsRepositoryProvider = Provider<InspectionsRepository>((ref) {
  final client = ref.watch(apiClientProvider);
  final cache = ref.watch(localCacheServiceProvider);
  return InspectionsRepository(apiClient: client, cacheService: cache);
});

final profileRepositoryProvider = Provider<ProfileRepository>((ref) {
  final client = ref.watch(apiClientProvider);
  final cache = ref.watch(localCacheServiceProvider);
  return ProfileRepository(apiClient: client, cacheService: cache);
});

final authRepositoryProvider = Provider<AuthRepository>((ref) {
  final client = ref.watch(apiClientProvider);
  final identity = ref.watch(userIdentityServiceProvider);
  return AuthRepository(apiClient: client, identityService: identity);
});

final appControllerProvider = ChangeNotifierProvider<AppNotifier>((ref) {
  final cache = ref.watch(localCacheServiceProvider);
  final client = ref.watch(apiClientProvider);
  return AppNotifier(cacheService: cache, apiClient: client);
});

final isOfflineProvider = StreamProvider<bool>((ref) {
  final connectivity = Connectivity();
  return connectivity.onConnectivityChanged.map(
    (results) =>
        results.isEmpty ||
        results.every((r) => r == ConnectivityResult.none),
  );
});
