import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:label_compliance_scanner/core/utils/errors.dart';
import 'package:label_compliance_scanner/core/utils/formatters.dart';
import 'package:label_compliance_scanner/data/models/inspection_models.dart';

void main() {
  group('error normalization, quality-gate parsing & formatters', () {
    test('extracts structured failed view quality items', () {
      final failed = extractFailedViews({
        'view_quality': [
          {'view': 'front', 'passed': true, 'issues': <String>[]},
          {'view': 'nutrition', 'passed': false, 'issues': ['Excessive glare']},
        ],
      });

      expect(failed.length, 1);
      expect(failed.first.view, 'nutrition');
      expect(failed.first.issues, ['Excessive glare']);
    });

    test('falls back to FastAPI string detail mentioning a failing view', () {
      final failed = extractFailedViews({
        'detail': "View 'back' failed quality check: image appears blurry.",
      });

      expect(failed.length, 1);
      expect(failed.first.view, 'back');
      expect(failed.first.passed, isFalse);
    });

    test('normalizes Dio timeouts into friendly retryable errors', () {
      final info = normalizeApiError(
        DioException(
          requestOptions: RequestOptions(path: '/api/v1/inspections'),
          type: DioExceptionType.receiveTimeout,
        ),
      );

      expect(info.kind, ApiErrorKind.timeout);
      expect(info.retryable, isTrue);
      expect(info.message, contains('saved'));
    });

    test('never exposes raw Python tracebacks on 422 errors', () {
      final info = normalizeApiError(
        DioException(
          requestOptions: RequestOptions(path: '/api/v1/inspections'),
          type: DioExceptionType.badResponse,
          response: Response(
            requestOptions: RequestOptions(path: '/api/v1/inspections'),
            statusCode: 422,
            data: {'detail': 'Traceback (most recent call last): ValueError'},
          ),
        ),
      );

      expect(info.kind, ApiErrorKind.validation);
      expect(info.message, isNot(contains('Traceback')));
    });

    test('truncates SHA-256 hashes cleanly', () {
      expect(
        Formatters.truncateSha256(
          '4a9f2d8c7b1e3058d24c91fa0e6b7c8d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b',
        ),
        '4a9f2d8c7b…5e6f7a8b',
      );
      expect(Formatters.truncateSha256(null), 'Not available');
    });
  });
}
