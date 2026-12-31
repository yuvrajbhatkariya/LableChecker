import 'dart:io';

import 'package:dio/dio.dart';

import '../../core/config/app_config.dart';
import '../../core/utils/errors.dart';
import '../../core/utils/mock_pdf_generator.dart';
import '../fixtures/mock_fixtures.dart';
import '../models/inspection_models.dart';
import 'api_client.dart';
import 'local_cache_service.dart';

class InspectionsRepository {
  InspectionsRepository({
    required ApiClient apiClient,
    required LocalCacheService cacheService,
  })  : _client = apiClient,
        _cache = cacheService;

  final ApiClient _client;
  final LocalCacheService _cache;

  /// Matches `app/api/v1/inspections.py`: repeated `files` entries +
  /// comma-separated `views` in the exact same order.
  Future<FormData> buildFormData(
    List<CapturedPhoto> photos, {
    String? productName,
    String productCategory = 'packaged_food',
    double? pdpAreaCm2,
  }) async {
    final formData = FormData();
    final viewOrder = <String>[];

    for (var i = 0; i < photos.length; i++) {
      final photo = photos[i];
      viewOrder.add(photo.viewName ?? viewLabelForIndex(i));
      formData.files.add(
        MapEntry(
          'files',
          await MultipartFile.fromFile(
            photo.path,
            filename: photo.fileName,
          ),
        ),
      );
    }

    formData.fields.add(MapEntry('views', viewOrder.join(',')));
    if (productName != null && productName.trim().isNotEmpty) {
      formData.fields.add(MapEntry('product_name', productName.trim()));
    }
    if (pdpAreaCm2 != null && pdpAreaCm2 > 0) {
      formData.fields.add(MapEntry('pdp_area_cm2', pdpAreaCm2.toString()));
    }
    formData.fields.add(MapEntry('product_category', productCategory));
    formData.fields.add(const MapEntry('use_llm_advisory', 'true'));
    return formData;
  }

  Future<InspectionResponse> createInspection({
    required List<CapturedPhoto> photos,
    required bool useMockApi,
    bool simulateQualityFailure = false,
    String? productName,
    String productCategory = 'packaged_food',
    double? pdpAreaCm2,
    CancelToken? cancelToken,
    void Function(int stepIndex)? onStepChange,
  }) async {
    if (useMockApi) {
      onStepChange?.call(0);
      await _delayOrCancel(const Duration(milliseconds: 550), cancelToken);
      if (simulateQualityFailure) {
        throw const ApiErrorInfo(
          kind: ApiErrorKind.qualityGate,
          statusCode: 422,
          message:
              'Please retake the nutrition photo so the label text can be read clearly.',
          failedViews: mockNutritionQualityFailure,
          retryable: false,
        );
      }
      onStepChange?.call(1);
      await _delayOrCancel(const Duration(milliseconds: 600), cancelToken);
      onStepChange?.call(2);
      await _delayOrCancel(const Duration(milliseconds: 600), cancelToken);
      onStepChange?.call(3);
      await _delayOrCancel(const Duration(milliseconds: 450), cancelToken);
      return InspectionResponse.fromJson(mockInspectionNeedsReviewAvoidJson);
    }

    try {
      onStepChange?.call(0);
      final formData = await buildFormData(
        photos,
        productName: productName,
        productCategory: productCategory,
        pdpAreaCm2: pdpAreaCm2,
      );

      final response = await _client.dio.post<Map<String, dynamic>>(
        '/api/v1/inspections',
        data: formData,
        cancelToken: cancelToken,
        options: Options(
          contentType: 'multipart/form-data',
          sendTimeout: const Duration(milliseconds: AppConfig.uploadTimeoutMs),
          receiveTimeout:
              const Duration(milliseconds: AppConfig.uploadTimeoutMs),
        ),
        onSendProgress: (sent, total) {
          if (total > 0 && sent / total >= 0.95) {
            onStepChange?.call(1);
          }
        },
      );

      onStepChange?.call(3);
      final body = response.data;
      if (body == null) {
        throw const FormatException('Empty response body from server.');
      }
      return InspectionResponse.fromJson(body);
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  Future<InspectionResponse> getInspectionById(
    String id, {
    required bool useMockApi,
    bool recomputeAdvisory = false,
    CancelToken? cancelToken,
  }) async {
    final key = id.trim();
    if (useMockApi) {
      await _delayOrCancel(const Duration(milliseconds: 280), cancelToken);
      final sample = mockInspectionsById[key];
      if (sample == null) {
        throw ApiErrorInfo(
          kind: ApiErrorKind.notFound,
          statusCode: 404,
          message:
              'Inspection #$key was not found. In Demo Mock Mode, try ID 1042 or 1039.',
          retryable: false,
        );
      }
      return InspectionResponse.fromJson(sample);
    }

    try {
      final response = await _client.dio.get<Map<String, dynamic>>(
        '/api/v1/inspections/${Uri.encodeComponent(key)}',
        queryParameters: {
          'recompute_advisory': recomputeAdvisory,
          'use_llm_advisory': true,
        },
        cancelToken: cancelToken,
      );
      final body = response.data;
      if (body == null) {
        throw const FormatException('Empty response body from server.');
      }
      return InspectionResponse.fromJson(body);
    } catch (err) {
      throw normalizeApiError(err);
    }
  }

  /// Fetches the PDF report from the backend (or writes a real sample PDF in
  /// Demo Mock Mode), caching it locally for offline reopening and sharing.
  Future<File> downloadOrGetCachedPdf(
    InspectionResponse inspection, {
    required bool useMockApi,
    bool forceRefresh = false,
  }) async {
    final target = await _cache.cachedPdfFile(inspection.inspectionId);
    if (!forceRefresh && await target.exists() && (await target.length()) > 0) {
      return target;
    }

    if (useMockApi) {
      await MockPdfGenerator.writeSampleReport(target, inspection);
      return target;
    }

    try {
      await target.parent.create(recursive: true);
      final pdfPath = inspection.reportPdfUrl ??
          '/api/v1/inspections/${Uri.encodeComponent(inspection.inspectionId)}/report.pdf';
      await _client.dio.download(
        pdfPath,
        target.path,
        queryParameters: {'recompute_advisory': false, 'use_llm_advisory': false},
      );
      return target;
    } catch (err) {
      if (await target.exists() && (await target.length()) > 0) {
        return target;
      }
      throw normalizeApiError(err);
    }
  }

  Future<void> _delayOrCancel(Duration duration, CancelToken? token) async {
    if (token?.isCancelled ?? false) {
      throw const ApiErrorInfo(
        kind: ApiErrorKind.cancelled,
        message: 'Analysis was cancelled. Your captured photos are safely saved.',
        retryable: true,
      );
    }
    await Future<void>.delayed(duration);
    if (token?.isCancelled ?? false) {
      throw const ApiErrorInfo(
        kind: ApiErrorKind.cancelled,
        message: 'Analysis was cancelled. Your captured photos are safely saved.',
        retryable: true,
      );
    }
  }
}
