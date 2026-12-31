class AppConfig {
  const AppConfig._();

  /// Production live Render HTTPS backend (default for all regular users).
  /// Admins can temporarily switch to localhost/custom servers inside the
  /// Admin Panel → Server tab.
  static const String defaultApiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://lablechecker.onrender.com',
  );

  static const String localEmulatorUrl = 'http://10.0.2.2:8000';
  static const String localUsbUrl = 'http://127.0.0.1:8000';

  /// Defaults to live FastAPI backend (`false`). Users can switch Demo Mock
  /// Mode ON anytime inside Settings if the backend is offline.
  static const bool defaultMockApi = bool.fromEnvironment(
    'MOCK_API',
    defaultValue: false,
  );

  /// Upload timeout in milliseconds (recommended 60,000 - 90,000 ms).
  static const int uploadTimeoutMs = int.fromEnvironment(
    'UPLOAD_TIMEOUT_MS',
    defaultValue: 75000,
  );

  /// Free Google Cloud OAuth 2.0 **Web** Client ID (passed as `serverClientId`
  /// to Google Sign-In so Android/iOS return a verifiable ID token for FastAPI).
  /// Supply via `--dart-define=GOOGLE_SERVER_CLIENT_ID=xxx.apps.googleusercontent.com`.
  static const String googleServerClientId = String.fromEnvironment(
    'GOOGLE_SERVER_CLIENT_ID',
    defaultValue: '',
  );

  static String? resolveAbsoluteUrl(String? pathOrUrl, {String? baseUrl}) {
    if (pathOrUrl == null) return null;
    final trimmed = pathOrUrl.trim();
    if (trimmed.isEmpty) return null;
    if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
      return trimmed;
    }
    final normalizedBase =
        (baseUrl ?? defaultApiBaseUrl).replaceAll(RegExp(r'/+$'), '');
    final normalizedPath = trimmed.startsWith('/') ? trimmed : '/$trimmed';
    return '$normalizedBase$normalizedPath';
  }
}
