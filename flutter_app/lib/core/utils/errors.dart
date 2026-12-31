import 'package:dio/dio.dart';

import '../../data/models/inspection_models.dart';

List<ViewQualityResult> extractFailedViews(Object? data) {
  if (data is! Map) return const [];
  final map = data.cast<Object?, Object?>();

  final candidates =
      map['view_quality'] ?? map['failed_views'] ?? map['quality_errors'];
  if (candidates is List) {
    final parsed = <ViewQualityResult>[];
    for (final item in candidates) {
      if (item is Map<String, dynamic>) {
        final result = ViewQualityResult.fromJson(item);
        if (!result.passed) parsed.add(result);
      }
    }
    if (parsed.isNotEmpty) return parsed;
  }

  final detail = map['detail'];
  if (detail is String) {
    final lower = detail.toLowerCase();
    const knownSlots = ['front', 'back', 'nutrition', 'side'];
    final matched = knownSlots.where(lower.contains).toList();
    if (matched.isNotEmpty &&
        (lower.contains('quality') ||
            lower.contains('blur') ||
            lower.contains('glare') ||
            lower.contains('resolution'))) {
      return matched
          .map(
            (slot) => ViewQualityResult(
              view: slot,
              passed: false,
              issues: [detail],
            ),
          )
          .toList();
    }
  }

  return const [];
}

ApiErrorInfo normalizeApiError(Object error) {
  if (error is ApiErrorInfo) return error;

  if (error is DioException) {
    if (error.type == DioExceptionType.cancel) {
      return const ApiErrorInfo(
        kind: ApiErrorKind.cancelled,
        message: 'Analysis was cancelled. Your captured photos are safely saved.',
        retryable: true,
      );
    }

    if (error.type == DioExceptionType.connectionTimeout ||
        error.type == DioExceptionType.sendTimeout ||
        error.type == DioExceptionType.receiveTimeout) {
      return const ApiErrorInfo(
        kind: ApiErrorKind.timeout,
        message:
            'The scan is taking longer than expected. Your photos are still saved—please retry in a moment.',
        retryable: true,
      );
    }

    final response = error.response;
    if (response == null) {
      return const ApiErrorInfo(
        kind: ApiErrorKind.network,
        message:
            'Could not reach the compliance server. Check your connection or turn on Demo Mock Mode.',
        retryable: true,
      );
    }

    final status = response.statusCode;
    final failedViews = extractFailedViews(response.data);
    if (failedViews.isNotEmpty) {
      return ApiErrorInfo(
        kind: ApiErrorKind.qualityGate,
        statusCode: status,
        message: failedViews.length == 1
            ? 'Please retake the ${failedViews.first.view} photo so the label text can be read clearly.'
            : 'Some photos need a clearer retake before we can complete compliance checks.',
        failedViews: failedViews,
        retryable: false,
      );
    }

    if (status == 404) {
      return const ApiErrorInfo(
        kind: ApiErrorKind.notFound,
        statusCode: 404,
        message:
            'We could not find that inspection report. Double-check the ID and try again.',
        retryable: false,
      );
    }

    if (status == 400 || status == 422) {
      String? friendly;
      final data = response.data;
      if (data is Map && data['detail'] is String) {
        final detail = data['detail'] as String;
        if (detail.length < 220 && !detail.contains('Traceback')) {
          friendly = detail;
        }
      }
      return ApiErrorInfo(
        kind: ApiErrorKind.validation,
        statusCode: status,
        message: friendly ??
            'Some uploaded photos or form fields could not be processed. Please review and try again.',
        retryable: false,
      );
    }

    if (status != null && status >= 500) {
      return ApiErrorInfo(
        kind: ApiErrorKind.server,
        statusCode: status,
        message:
            'The server encountered a temporary issue while checking this label. Your photos are saved—please retry.',
        retryable: true,
      );
    }

    return ApiErrorInfo(
      kind: ApiErrorKind.unknown,
      statusCode: status,
      message:
          'Something went wrong while communicating with the server. Please try again.',
      retryable: true,
    );
  }

  if (error is FormatException) {
    return const ApiErrorInfo(
      kind: ApiErrorKind.validation,
      message:
          'The server returned an unexpected response format. Please retry or update the app.',
      retryable: true,
    );
  }

  return const ApiErrorInfo(
    kind: ApiErrorKind.unknown,
    message: 'An unexpected error occurred. Your photos are still saved—please try again.',
    retryable: true,
  );
}
