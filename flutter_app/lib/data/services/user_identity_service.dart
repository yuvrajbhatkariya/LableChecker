import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:uuid/uuid.dart';

class UserIdentityService {
  UserIdentityService({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  static const String _storageKey = 'label_compliance_user_id_v1';
  static const String _tokenKey = 'label_compliance_auth_token_v1';
  static const Uuid _uuid = Uuid();

  final FlutterSecureStorage _storage;
  String? _cachedId;
  String? _cachedToken;

  Future<String> getOrCreateUserId() async {
    if (_cachedId != null) return _cachedId!;
    try {
      final existing = await _storage.read(key: _storageKey);
      if (existing != null && existing.length >= 8) {
        _cachedId = existing;
        return existing;
      }
      final created = _uuid.v4();
      await _storage.write(key: _storageKey, value: created);
      _cachedId = created;
      return created;
    } catch (_) {
      final fallback = _uuid.v4();
      _cachedId = fallback;
      return fallback;
    }
  }

  Future<String?> getAuthToken() async {
    if (_cachedToken != null) return _cachedToken;
    try {
      _cachedToken = await _storage.read(key: _tokenKey);
      return _cachedToken;
    } catch (_) {
      return null;
    }
  }

  Future<void> saveAuthToken(String? token) async {
    _cachedToken = token;
    try {
      if (token == null || token.isEmpty) {
        await _storage.delete(key: _tokenKey);
      } else {
        await _storage.write(key: _tokenKey, value: token);
      }
    } catch (_) {}
  }
}
