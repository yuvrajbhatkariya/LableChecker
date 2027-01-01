import 'dart:async';

import 'package:dio/dio.dart';
import 'package:material_ui/material_ui.dart';

import '../core/config/app_config.dart';
import '../data/models/app_models.dart';
import '../data/models/inspection_models.dart';
import '../data/services/api_client.dart';
import '../data/services/local_cache_service.dart';

@immutable
class AppState {
  const AppState({
    this.photos = const [],
    this.activeSlot = CaptureViewSlot.front,
    this.productName = '',
    this.productCategory = 'packaged_food',
    this.useMockApi = AppConfig.defaultMockApi,
    this.apiBaseUrl = AppConfig.defaultApiBaseUrl,
    this.themeMode = ThemeMode.system,
    this.simulateQualityFailure = false,
    this.inspectionsById = const {},
    this.qualityFailuresBySlot = const {},
    this.healthProfile,
    this.userAccount,
    this.isAuthenticated = false,
    this.authorityReports = const [],
    this.packWidthCm,
    this.packHeightCm,
    this.userId,
    this.lastUploadError,
    this.analyzingStep = 0,
    this.isSubmitting = false,
    this.hydrated = false,
  });

  final List<CapturedPhoto> photos;
  final CaptureViewSlot activeSlot;
  final String productName;
  final String productCategory;
  final bool useMockApi;
  final String apiBaseUrl;
  final ThemeMode themeMode;
  final bool simulateQualityFailure;
  final Map<String, InspectionResponse> inspectionsById;
  final Map<CaptureViewSlot, List<String>> qualityFailuresBySlot;
  final HealthProfile? healthProfile;
  final UserAccount? userAccount;
  final bool isAuthenticated;
  final List<AuthorityReportRecord> authorityReports;
  final double? packWidthCm;
  final double? packHeightCm;
  final String? userId;
  final ApiErrorInfo? lastUploadError;
  final int analyzingStep;
  final bool isSubmitting;
  final bool hydrated;

  /// Raw geometric area passed directly to backend `pdp_area_cm2` input field.
  /// Does not compute any compliance pass/fail verdict.
  double? get packAreaCm2 {
    if (packWidthCm == null || packHeightCm == null) return null;
    if (packWidthCm! <= 0 || packHeightCm! <= 0) return null;
    return packWidthCm! * packHeightCm!;
  }

  List<CapturedPhoto> get orderedPhotos =>
      List<CapturedPhoto>.unmodifiable(photos);

  AppState copyWith({
    List<CapturedPhoto>? photos,
    CaptureViewSlot? activeSlot,
    String? productName,
    String? productCategory,
    bool? useMockApi,
    String? apiBaseUrl,
    ThemeMode? themeMode,
    bool? simulateQualityFailure,
    Map<String, InspectionResponse>? inspectionsById,
    Map<CaptureViewSlot, List<String>>? qualityFailuresBySlot,
    HealthProfile? healthProfile,
    bool clearProfile = false,
    UserAccount? userAccount,
    bool clearAccount = false,
    bool? isAuthenticated,
    List<AuthorityReportRecord>? authorityReports,
    double? packWidthCm,
    double? packHeightCm,
    bool clearPackSize = false,
    String? userId,
    ApiErrorInfo? lastUploadError,
    bool clearUploadError = false,
    int? analyzingStep,
    bool? isSubmitting,
    bool? hydrated,
  }) {
    return AppState(
      photos: photos ?? this.photos,
      activeSlot: activeSlot ?? this.activeSlot,
      productName: productName ?? this.productName,
      productCategory: productCategory ?? this.productCategory,
      useMockApi: useMockApi ?? this.useMockApi,
      apiBaseUrl: apiBaseUrl ?? this.apiBaseUrl,
      themeMode: themeMode ?? this.themeMode,
      simulateQualityFailure:
          simulateQualityFailure ?? this.simulateQualityFailure,
      inspectionsById: inspectionsById ?? this.inspectionsById,
      qualityFailuresBySlot:
          qualityFailuresBySlot ?? this.qualityFailuresBySlot,
      healthProfile:
          clearProfile ? null : (healthProfile ?? this.healthProfile),
      userAccount: clearAccount ? null : (userAccount ?? this.userAccount),
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      authorityReports: authorityReports ?? this.authorityReports,
      packWidthCm: clearPackSize ? null : (packWidthCm ?? this.packWidthCm),
      packHeightCm: clearPackSize ? null : (packHeightCm ?? this.packHeightCm),
      userId: userId ?? this.userId,
      lastUploadError:
          clearUploadError ? null : (lastUploadError ?? this.lastUploadError),
      analyzingStep: analyzingStep ?? this.analyzingStep,
      isSubmitting: isSubmitting ?? this.isSubmitting,
      hydrated: hydrated ?? this.hydrated,
    );
  }
}

class AppNotifier extends ChangeNotifier {
  AppNotifier({
    required this.cacheService,
    required this.apiClient,
  });

  final LocalCacheService cacheService;
  final ApiClient apiClient;

  LocalCacheService get _cache => cacheService;
  ApiClient get _apiClient => apiClient;

  AppState _state = const AppState();
  CancelToken? _activeCancelToken;

  AppState get state => _state;

  Future<void> hydrate(String userId) async {
    final cachedInspections = await _cache.loadInspections();
    final cachedProfile = await _cache.loadHealthProfile();
    final cachedAccount = await _cache.loadAccount();
    final cachedReports = await _cache.loadAuthorityReports();
    final savedTheme = await _cache.loadThemeMode();
    final savedMock = await _cache.loadMockApi();
    final savedBaseUrl = await _cache.loadApiBaseUrl();

    final isAdmin = cachedAccount?.role == 'admin';
    final effectiveBaseUrl =
        (isAdmin && savedBaseUrl != null && savedBaseUrl.trim().isNotEmpty)
            ? savedBaseUrl.trim().replaceAll(RegExp(r'/+$'), '')
            : AppConfig.defaultApiBaseUrl;
    final effectiveMock = isAdmin ? (savedMock ?? false) : false;

    _apiClient.updateBaseUrl(effectiveBaseUrl);

    _state = _state.copyWith(
      inspectionsById: cachedInspections,
      healthProfile: cachedProfile,
      userAccount: cachedAccount,
      isAuthenticated: cachedAccount != null && !cachedAccount.isGuest,
      authorityReports: cachedReports,
      themeMode: _parseThemeMode(savedTheme),
      useMockApi: effectiveMock,
      apiBaseUrl: effectiveBaseUrl,
      userId: userId,
      hydrated: true,
    );
    notifyListeners();
  }

  void setAccount(UserAccount? account, {bool authenticated = false}) {
    final isAdmin = account?.role == 'admin';
    if (!isAdmin) {
      // Non-admin / guest / signed-out sessions always use live Render URL.
      _apiClient.updateBaseUrl(AppConfig.defaultApiBaseUrl);
    }
    _state = _state.copyWith(
      userAccount: account,
      clearAccount: account == null,
      isAuthenticated: account == null ? false : authenticated,
      apiBaseUrl: isAdmin ? _state.apiBaseUrl : AppConfig.defaultApiBaseUrl,
      useMockApi: isAdmin ? _state.useMockApi : false,
    );
    unawaited(_cache.saveAccount(account));
    notifyListeners();
  }

  void addAuthorityReport(AuthorityReportRecord record) {
    final next = [record, ..._state.authorityReports];
    _state = _state.copyWith(authorityReports: next);
    unawaited(_cache.saveAuthorityReports(next));
    notifyListeners();
  }

  void deleteAuthorityReport(String id) {
    final next = _state.authorityReports.where((r) => r.id != id).toList();
    _state = _state.copyWith(authorityReports: next);
    unawaited(_cache.saveAuthorityReports(next));
    notifyListeners();
  }

  void deleteInspection(String inspectionId) {
    final next = Map<String, InspectionResponse>.from(_state.inspectionsById)
      ..remove(inspectionId);
    _state = _state.copyWith(inspectionsById: next);
    unawaited(_cache.saveInspections(next));
    notifyListeners();
  }

  void setPackSize({double? widthCm, double? heightCm}) {
    if (widthCm == null || heightCm == null) {
      _state = _state.copyWith(clearPackSize: true);
    } else {
      _state = _state.copyWith(packWidthCm: widthCm, packHeightCm: heightCm);
    }
    notifyListeners();
  }

  void setActiveSlot(CaptureViewSlot slot) {
    _state = _state.copyWith(activeSlot: slot);
    notifyListeners();
  }

  void addPhoto(CapturedPhoto photo) {
    if (_state.photos.length >= kMaxInspectionPhotos) return;
    final nextList = List<CapturedPhoto>.from(_state.photos)
      ..add(
        CapturedPhoto(
          slot: photo.slot,
          path: photo.path,
          width: photo.width,
          height: photo.height,
          fileName: photo.fileName,
          capturedAt: photo.capturedAt,
          viewName: photo.viewName ?? viewLabelForIndex(_state.photos.length),
        ),
      );
    _state = _state.copyWith(photos: nextList, clearUploadError: true);
    notifyListeners();
  }

  void setPhoto(CapturedPhoto photo) => addPhoto(photo);

  void removePhotoAt(int index) {
    if (index < 0 || index >= _state.photos.length) return;
    final next = List<CapturedPhoto>.from(_state.photos)..removeAt(index);
    final relabeled = [
      for (var i = 0; i < next.length; i++)
        CapturedPhoto(
          slot: next[i].slot,
          path: next[i].path,
          width: next[i].width,
          height: next[i].height,
          fileName: next[i].fileName,
          capturedAt: next[i].capturedAt,
          viewName: viewLabelForIndex(i),
        ),
    ];
    _state = _state.copyWith(photos: relabeled);
    notifyListeners();
  }

  void removePhoto(CaptureViewSlot slot) {
    final idx = _state.photos.indexWhere((p) => p.slot == slot);
    if (idx != -1) removePhotoAt(idx);
  }

  void clearPhotos() {
    _state = _state.copyWith(
      photos: const [],
      activeSlot: CaptureViewSlot.front,
      qualityFailuresBySlot: const {},
      clearUploadError: true,
      analyzingStep: 0,
    );
    notifyListeners();
  }

  void setUseMockApi(bool enabled) {
    _state = _state.copyWith(useMockApi: enabled);
    unawaited(_cache.saveMockApi(enabled));
    notifyListeners();
  }

  void setSimulateQualityFailure(bool enabled) {
    _state = _state.copyWith(simulateQualityFailure: enabled);
    notifyListeners();
  }

  void setApiBaseUrl(String url) {
    final clean = url.trim().replaceAll(RegExp(r'/+$'), '');
    if (clean.isEmpty) return;
    _apiClient.updateBaseUrl(clean);
    _state = _state.copyWith(apiBaseUrl: clean);
    unawaited(_cache.saveApiBaseUrl(clean));
    notifyListeners();
  }

  void setThemeMode(ThemeMode mode) {
    _state = _state.copyWith(themeMode: mode);
    unawaited(_cache.saveThemeMode(mode.name));
    notifyListeners();
  }

  void storeInspection(InspectionResponse inspection) {
    final next = Map<String, InspectionResponse>.from(_state.inspectionsById)
      ..remove(inspection.inspectionId)
      ..[inspection.inspectionId] = inspection;
    _state = _state.copyWith(inspectionsById: next);
    unawaited(_cache.saveInspections(next));
    notifyListeners();
  }

  Future<void> clearCachedReports() async {
    await _cache.clearAllReports();
    _state = _state.copyWith(inspectionsById: const {});
    notifyListeners();
  }

  void setHealthProfile(HealthProfile? profile) {
    _state = _state.copyWith(
      healthProfile: profile,
      clearProfile: profile == null,
    );
    notifyListeners();
  }

  void setQualityFailures(List<ViewQualityResult> failures) {
    final next = <CaptureViewSlot, List<String>>{};
    for (final f in failures) {
      final slot = CaptureViewSlotX.tryParse(f.view);
      if (slot != null && !f.passed) {
        next[slot] =
            f.issues.isNotEmpty ? f.issues : ['Photo needs a clearer retake.'];
      }
    }
    _state = _state.copyWith(qualityFailuresBySlot: next);
    notifyListeners();
  }

  void setAnalyzingStep(int step) {
    _state = _state.copyWith(analyzingStep: step);
    notifyListeners();
  }

  void setUploadError(ApiErrorInfo? error) {
    _state = _state.copyWith(
      lastUploadError: error,
      clearUploadError: error == null,
    );
    notifyListeners();
  }

  CancelToken beginSubmission() {
    _activeCancelToken?.cancel('Superseded by new submission');
    final token = CancelToken();
    _activeCancelToken = token;
    _state = _state.copyWith(
      isSubmitting: true,
      analyzingStep: 0,
      clearUploadError: true,
    );
    notifyListeners();
    return token;
  }

  void endSubmission() {
    _activeCancelToken = null;
    _state = _state.copyWith(isSubmitting: false);
    notifyListeners();
  }

  void cancelSubmission() {
    _activeCancelToken?.cancel('Cancelled by user');
    _activeCancelToken = null;
    _state = _state.copyWith(isSubmitting: false);
    notifyListeners();
  }

  ThemeMode _parseThemeMode(String? raw) => switch (raw) {
        'light' => ThemeMode.light,
        'dark' => ThemeMode.dark,
        _ => ThemeMode.system,
      };
}
