import 'package:dio/dio.dart';

import '../../core/config/app_config.dart';
import 'user_identity_service.dart';

class ApiClient {
  ApiClient({
    required UserIdentityService identityService,
    String? baseUrl,
  }) : dio = Dio(
          BaseOptions(
            baseUrl: baseUrl ?? AppConfig.defaultApiBaseUrl,
            connectTimeout: const Duration(seconds: 20),
            receiveTimeout:
                const Duration(milliseconds: AppConfig.uploadTimeoutMs),
            sendTimeout:
                const Duration(milliseconds: AppConfig.uploadTimeoutMs),
            headers: {'Accept': 'application/json'},
          ),
        ) {
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final userId = await identityService.getOrCreateUserId();
          final token = await identityService.getAuthToken();
          options.headers['X-User-Id'] = userId;
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
      ),
    );
  }

  final Dio dio;

  void updateBaseUrl(String baseUrl) {
    final clean = baseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (clean.isNotEmpty) {
      dio.options.baseUrl = clean;
    }
  }

  Future<bool> checkHealth() async {
    final res = await dio.get<Map<String, dynamic>>(
      '/health',
      options: Options(
        receiveTimeout: const Duration(seconds: 6),
        sendTimeout: const Duration(seconds: 6),
      ),
    );
    return res.statusCode == 200;
  }
}
