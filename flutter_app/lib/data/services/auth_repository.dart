import 'package:google_sign_in/google_sign_in.dart';

import '../../core/config/app_config.dart';
import '../../core/utils/errors.dart';
import '../models/app_models.dart';
import '../models/inspection_models.dart';
import 'api_client.dart';
import 'user_identity_service.dart';

class AuthRepository {
  AuthRepository({
    required ApiClient apiClient,
    required UserIdentityService identityService,
  })  : _client = apiClient,
        _identity = identityService;

  final ApiClient _client;
  final UserIdentityService _identity;
  bool _googleInitialized = false;

  Future<UserAccount> register({
    required String name,
    required String email,
    required String password,
    required String role,
    String? organization,
    required bool useMockApi,
  }) async {
    if (useMockApi) {
      await _identity.saveAuthToken('mock-token-${DateTime.now().millisecondsSinceEpoch}');
      return UserAccount(
        name: name.trim(),
        email: email.trim().toLowerCase(),
        role: role,
        isGuest: false,
        organization: organization?.trim().isEmpty == true
            ? null
            : organization?.trim(),
      );
    }

    try {
      final res = await _client.dio.post<Map<String, dynamic>>(
        '/api/v1/auth/register',
        data: {
          'name': name.trim(),
          'email': email.trim().toLowerCase(),
          'password': password,
          'role': role,
          'organization': organization?.trim().isEmpty == true
              ? null
              : organization?.trim(),
        },
      );
      final data = res.data ?? {};
      final token = data['access_token'] as String?;
      if (token != null && token.isNotEmpty) {
        await _identity.saveAuthToken(token);
      }
      final user = (data['user'] as Map<String, dynamic>?) ?? {};
      return UserAccount(
        name: (user['name'] as String?) ?? name.trim(),
        email: (user['email'] as String?) ?? email.trim().toLowerCase(),
        role: (user['role'] as String?) ?? role,
        isGuest: false,
        organization: user['organization'] as String?,
      );
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  Future<UserAccount> login({
    required String email,
    required String password,
    required bool useMockApi,
  }) async {
    if (useMockApi) {
      await _identity.saveAuthToken('mock-token-${DateTime.now().millisecondsSinceEpoch}');
      final guessedName = email.split('@').first;
      return UserAccount(
        name: guessedName.isNotEmpty
            ? guessedName[0].toUpperCase() + guessedName.substring(1)
            : 'Demo User',
        email: email.trim().toLowerCase(),
        role: 'consumer',
        isGuest: false,
      );
    }

    try {
      final res = await _client.dio.post<Map<String, dynamic>>(
        '/api/v1/auth/login',
        data: {
          'email': email.trim().toLowerCase(),
          'password': password,
        },
      );
      final data = res.data ?? {};
      final token = data['access_token'] as String?;
      if (token != null && token.isNotEmpty) {
        await _identity.saveAuthToken(token);
      }
      final user = (data['user'] as Map<String, dynamic>?) ?? {};
      return UserAccount(
        name: (user['name'] as String?) ?? email.split('@').first,
        email: (user['email'] as String?) ?? email.trim().toLowerCase(),
        role: (user['role'] as String?) ?? 'consumer',
        isGuest: false,
        organization: user['organization'] as String?,
      );
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  /// Signs in using Google OAuth2 (free Google Cloud Client ID — no billing
  /// required) and exchanges the Google ID token for a backend bearer token.
  /// Returns `null` if the user cancels the Google account picker.
  Future<UserAccount?> signInWithGoogle({
    required bool useMockApi,
    String role = 'consumer',
  }) async {
    if (useMockApi) {
      await _identity.saveAuthToken(
        'mock-google-token-${DateTime.now().millisecondsSinceEpoch}',
      );
      return const UserAccount(
        name: 'Demo Google User',
        email: 'demo.google@gmail.com',
        role: 'consumer',
        isGuest: false,
      );
    }

    var serverClientId = AppConfig.googleServerClientId.trim();
    if (serverClientId.isEmpty) {
      // Auto-fetch the public (non-secret) Web OAuth Client ID from FastAPI
      // so pressing Run in Android Studio works without extra --dart-define flags.
      try {
        final cfg = await _client.dio.get<Map<String, dynamic>>(
          '/api/v1/auth/config',
        );
        serverClientId =
            ((cfg.data?['google_client_id']) as String?)?.trim() ?? '';
      } catch (err) {
        throw normalizeApiError(err);
      }
    }
    if (serverClientId.isEmpty) {
      throw const ApiErrorInfo(
        kind: ApiErrorKind.validation,
        message:
            'Google Sign-In is not configured on the server yet. Add GOOGLE_OAUTH_CLIENT_ID to .env and restart FastAPI.',
        retryable: false,
      );
    }

    try {
      if (!_googleInitialized) {
        await GoogleSignIn.instance.initialize(
          serverClientId: serverClientId,
        );
        _googleInitialized = true;
      }

      if (!GoogleSignIn.instance.supportsAuthenticate()) {
        throw const ApiErrorInfo(
          kind: ApiErrorKind.validation,
          message:
              'Google Sign-In is not supported on this platform. Please use Email Sign In.',
          retryable: false,
        );
      }

      final googleAccount = await GoogleSignIn.instance.authenticate();
      final idToken = googleAccount.authentication.idToken;
      if (idToken == null || idToken.isEmpty) {
        throw const ApiErrorInfo(
          kind: ApiErrorKind.validation,
          message:
              'Google did not return an ID token. Verify GOOGLE_SERVER_CLIENT_ID is your Web OAuth Client ID.',
          retryable: false,
        );
      }

      final res = await _client.dio.post<Map<String, dynamic>>(
        '/api/v1/auth/google',
        data: {
          'id_token': idToken,
          'role': role,
        },
      );
      final data = res.data ?? {};
      final token = data['access_token'] as String?;
      if (token != null && token.isNotEmpty) {
        await _identity.saveAuthToken(token);
      }
      final user = (data['user'] as Map<String, dynamic>?) ?? {};
      return UserAccount(
        name: (user['name'] as String?) ??
            googleAccount.displayName ??
            googleAccount.email.split('@').first,
        email: (user['email'] as String?) ?? googleAccount.email.toLowerCase(),
        role: (user['role'] as String?) ?? role,
        isGuest: false,
        organization: user['organization'] as String?,
      );
    } on GoogleSignInException catch (err) {
      if (err.code == GoogleSignInExceptionCode.canceled ||
          err.code == GoogleSignInExceptionCode.interrupted) {
        return null;
      }
      throw const ApiErrorInfo(
        kind: ApiErrorKind.unknown,
        message:
            'Google Sign-In could not be completed. Check your OAuth Client ID and SHA-1 fingerprint.',
        retryable: true,
      );
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  Future<void> logout() async {
    await _identity.saveAuthToken(null);
    if (_googleInitialized) {
      try {
        await GoogleSignIn.instance.signOut();
      } catch (_) {}
    }
  }
}
