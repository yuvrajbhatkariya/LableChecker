import 'dart:async';
import 'dart:io';

import 'package:camera/camera.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/utils/image_optimizer.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';

enum _HudLevel { good, warn, bad, idle }

class _LiveQualitySnapshot {
  const _LiveQualitySnapshot({
    this.sharp = _HudLevel.idle,
    this.glare = _HudLevel.idle,
    this.light = _HudLevel.idle,
    this.hint,
  });

  final _HudLevel sharp;
  final _HudLevel glare;
  final _HudLevel light;
  final String? hint;

  bool get allGood =>
      sharp == _HudLevel.good &&
      glare == _HudLevel.good &&
      light == _HudLevel.good;
}

/// Simple, super-fast dark camera + multi-select Gallery/Files screen:
/// - Minimum **3 photos** to submit, up to **6 photos** max.
/// - **Gallery** uses `pickMultiImage()` so users pick multiple photos in one tap.
/// - **Files** uses `FilePicker.pickFiles(allowMultiple: true)` for Downloads / Storage.
/// - Zero forced slot switching — thumbnails appear in one clean scrollable strip.
class CaptureScreen extends ConsumerStatefulWidget {
  const CaptureScreen({super.key});

  @override
  ConsumerState<CaptureScreen> createState() => _CaptureScreenState();
}

class _CaptureScreenState extends ConsumerState<CaptureScreen>
    with WidgetsBindingObserver, TickerProviderStateMixin {
  CameraController? _cameraController;
  bool _initializing = true;
  bool _cameraUnavailable = false;
  bool _isCapturing = false;
  bool _isImporting = false;
  bool _flashOn = false;
  bool _autoCaptureEnabled = false;
  bool _streaming = false;

  int _lastSampleMs = 0;
  _LiveQualitySnapshot _quality = const _LiveQualitySnapshot();
  DateTime? _steadySince;
  Timer? _autoTimer;
  double _holdProgress = 0;

  late final AnimationController _scanLineCtrl = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 2200),
  )..repeat(reverse: true);

  final ImagePicker _picker = ImagePicker();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    unawaited(_initCamera());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _autoTimer?.cancel();
    _scanLineCtrl.dispose();
    unawaited(_stopStreamAndDispose());
    super.dispose();
  }

  Future<void> _stopStreamAndDispose() async {
    final c = _cameraController;
    _cameraController = null;
    if (c == null) return;
    try {
      if (_streaming && c.value.isStreamingImages) {
        await c.stopImageStream();
      }
    } catch (_) {}
    _streaming = false;
    await c.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (_cameraController == null || !_cameraController!.value.isInitialized) {
      return;
    }
    if (state == AppLifecycleState.inactive) {
      unawaited(_stopStreamAndDispose());
    } else if (state == AppLifecycleState.resumed) {
      unawaited(_initCamera());
    }
  }

  Future<void> _initCamera() async {
    setState(() {
      _initializing = true;
      _cameraUnavailable = false;
    });
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        if (mounted) {
          setState(() {
            _initializing = false;
            _cameraUnavailable = true;
          });
        }
        return;
      }
      final backCam = cameras.firstWhere(
        (c) => c.lensDirection == CameraLensDirection.back,
        orElse: () => cameras.first,
      );
      final controller = CameraController(
        backCam,
        ResolutionPreset.high,
        enableAudio: false,
        imageFormatGroup: ImageFormatGroup.yuv420,
      );
      await controller.initialize();
      await controller.setFlashMode(FlashMode.off);
      if (!mounted) {
        await controller.dispose();
        return;
      }
      setState(() {
        _cameraController = controller;
        _initializing = false;
        _flashOn = false;
      });
      unawaited(_startQualityStream(controller));
    } catch (_) {
      if (mounted) {
        setState(() {
          _initializing = false;
          _cameraUnavailable = true;
        });
      }
    }
  }

  Future<void> _startQualityStream(CameraController controller) async {
    try {
      await controller.startImageStream((CameraImage image) {
        final now = DateTime.now().millisecondsSinceEpoch;
        if (now - _lastSampleMs < 700 || _isCapturing) return;
        _lastSampleMs = now;
        if (image.planes.isEmpty) return;

        final yPlane = image.planes.first;
        final bytes = yPlane.bytes;
        final rowStride = yPlane.bytesPerRow;
        final w = image.width;
        final h = image.height;
        if (w < 32 || h < 32 || bytes.isEmpty) return;

        const step = 12;
        final startX = (w * 0.15).toInt();
        final endX = (w * 0.85).toInt();
        final startY = (h * 0.15).toInt();
        final endY = (h * 0.85).toInt();

        var count = 0;
        var sum = 0.0;
        var glareCount = 0;
        var lapSum = 0.0;

        for (var y = startY + step; y < endY - step; y += step) {
          final rowOffset = y * rowStride;
          final upOffset = (y - step) * rowStride;
          final dnOffset = (y + step) * rowStride;
          for (var x = startX + step; x < endX - step; x += step) {
            final idx = rowOffset + x;
            if (idx + step >= bytes.length ||
                dnOffset + x >= bytes.length ||
                upOffset + x < 0) {
              continue;
            }
            final v = bytes[idx].toDouble();
            sum += v;
            if (v >= 244) glareCount++;
            final lap = (4 * v -
                    bytes[idx - step] -
                    bytes[idx + step] -
                    bytes[upOffset + x] -
                    bytes[dnOffset + x])
                .abs();
            lapSum += lap;
            count++;
          }
        }
        if (count == 0) return;

        final meanLight = sum / count;
        final glareFraction = glareCount / count;
        final avgEdge = lapSum / count;

        final light = meanLight < 55
            ? _HudLevel.bad
            : (meanLight < 85 || meanLight > 225)
                ? _HudLevel.warn
                : _HudLevel.good;
        final glare = glareFraction > 0.10
            ? _HudLevel.bad
            : glareFraction > 0.045
                ? _HudLevel.warn
                : _HudLevel.good;
        final sharp = avgEdge < 9
            ? _HudLevel.bad
            : avgEdge < 16
                ? _HudLevel.warn
                : _HudLevel.good;

        String hint;
        if (glare != _HudLevel.good) {
          hint = 'Tilt slightly to reduce glare';
        } else if (light == _HudLevel.bad) {
          hint = 'Low light — turn on flash or move near light';
        } else if (sharp != _HudLevel.good) {
          hint = 'Hold steady to sharpen text';
        } else {
          hint = _autoCaptureEnabled
              ? 'Great frame — holding steady to capture…'
              : 'Ready! Tap shutter or pick multiple from Gallery';
        }

        final next = _LiveQualitySnapshot(
          sharp: sharp,
          glare: glare,
          light: light,
          hint: hint,
        );

        if (!mounted) return;
        setState(() => _quality = next);
        _updateAutoCaptureHold(next);
      });
      _streaming = true;
    } catch (_) {}
  }

  void _updateAutoCaptureHold(_LiveQualitySnapshot snap) {
    final full = ref.read(appControllerProvider).state.photos.length >=
        kMaxInspectionPhotos;
    if (!_autoCaptureEnabled || full || !snap.allGood) {
      _steadySince = null;
      _autoTimer?.cancel();
      _autoTimer = null;
      if (_holdProgress != 0 && mounted) setState(() => _holdProgress = 0);
      return;
    }

    _steadySince ??= DateTime.now();
    _autoTimer ??= Timer.periodic(const Duration(milliseconds: 60), (t) {
      if (!mounted || _steadySince == null || _isCapturing) {
        t.cancel();
        _autoTimer = null;
        return;
      }
      final elapsed = DateTime.now().difference(_steadySince!).inMilliseconds;
      final p = (elapsed / 1000.0).clamp(0.0, 1.0);
      setState(() => _holdProgress = p);
      if (p >= 1.0) {
        t.cancel();
        _autoTimer = null;
        _steadySince = null;
        setState(() => _holdProgress = 0);
        unawaited(_capturePhoto());
      }
    });
  }

  Future<void> _capturePhoto() async {
    final controller = _cameraController;
    final notifier = ref.read(appControllerProvider);
    if (notifier.state.photos.length >= kMaxInspectionPhotos) {
      _showToast('Maximum $kMaxInspectionPhotos photos reached.');
      return;
    }
    if (controller == null || !controller.value.isInitialized || _isCapturing) {
      return;
    }
    setState(() => _isCapturing = true);
    try {
      if (_streaming && controller.value.isStreamingImages) {
        await controller.stopImageStream();
        _streaming = false;
      }
      unawaited(HapticFeedback.mediumImpact());
      final xFile = await controller.takePicture();
      final optimized = await ImageOptimizer.optimize(
        sourcePath: xFile.path,
        slot: CaptureViewSlot.front,
      );
      notifier.addPhoto(optimized);
      if (mounted && _cameraController != null) {
        unawaited(_startQualityStream(_cameraController!));
      }
    } catch (_) {
      _showToast('Could not capture photo. Try Gallery or Files.');
    } finally {
      if (mounted) setState(() => _isCapturing = false);
    }
  }

  /// Directly select **multiple photos** from Gallery in one go (up to 6 max).
  Future<void> _pickMultipleFromGallery() async {
    final notifier = ref.read(appControllerProvider);
    final remaining = kMaxInspectionPhotos - notifier.state.photos.length;
    if (remaining <= 0) {
      _showToast('Maximum $kMaxInspectionPhotos photos reached.');
      return;
    }
    setState(() => _isImporting = true);
    try {
      final picked = await _picker.pickMultiImage(imageQuality: 90);
      if (picked.isEmpty) return;

      final toAdd = picked.take(remaining).toList();
      for (final file in toAdd) {
        final optimized = await ImageOptimizer.optimize(
          sourcePath: file.path,
          slot: CaptureViewSlot.front,
        );
        notifier.addPhoto(optimized);
      }
      unawaited(HapticFeedback.selectionClick());
      if (picked.length > remaining) {
        _showToast(
          'Added $remaining photos (limit is $kMaxInspectionPhotos max).',
        );
      }
    } catch (_) {
      _showToast('Could not open Gallery. Check photo permissions.');
    } finally {
      if (mounted) setState(() => _isImporting = false);
    }
  }

  /// Directly select **multiple images** from Downloads / Internal Storage.
  Future<void> _pickMultipleFromFiles() async {
    final notifier = ref.read(appControllerProvider);
    final remaining = kMaxInspectionPhotos - notifier.state.photos.length;
    if (remaining <= 0) {
      _showToast('Maximum $kMaxInspectionPhotos photos reached.');
      return;
    }
    setState(() => _isImporting = true);
    try {
      final result = await FilePicker.pickFiles(
        type: FileType.image,
        allowMultiple: true,
      );
      if (result == null || result.files.isEmpty) return;

      final valid = result.files
          .where((f) => f.path != null && f.path!.isNotEmpty)
          .toList();
      final toAdd = valid.take(remaining).toList();
      for (final f in toAdd) {
        final optimized = await ImageOptimizer.optimize(
          sourcePath: f.path!,
          slot: CaptureViewSlot.front,
        );
        notifier.addPhoto(optimized);
      }
      unawaited(HapticFeedback.selectionClick());
      if (valid.length > remaining) {
        _showToast(
          'Added $remaining photos (limit is $kMaxInspectionPhotos max).',
        );
      }
    } catch (_) {
      _showToast('Could not open Files / Downloads.');
    } finally {
      if (mounted) setState(() => _isImporting = false);
    }
  }

  Future<void> _toggleFlash() async {
    final controller = _cameraController;
    if (controller == null || !controller.value.isInitialized) return;
    unawaited(HapticFeedback.selectionClick());
    final next = !_flashOn;
    try {
      await controller.setFlashMode(next ? FlashMode.torch : FlashMode.off);
      setState(() => _flashOn = next);
    } catch (_) {}
  }

  Future<void> _showPackSizeSheet() async {
    final notifier = ref.read(appControllerProvider);
    final wCtrl = TextEditingController(
      text: notifier.state.packWidthCm?.toStringAsFixed(1) ?? '',
    );
    final hCtrl = TextEditingController(
      text: notifier.state.packHeightCm?.toStringAsFixed(1) ?? '',
    );

    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: const Color(0xFF141B26),
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          AppSpacing.lg,
          AppSpacing.lg,
          AppSpacing.lg,
          MediaQuery.of(ctx).viewInsets.bottom + AppSpacing.lg,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Row(
              children: [
                Icon(Icons.straighten_rounded, color: BrandColors.cameraCyan),
                SizedBox(width: 8),
                Text(
                  'Pack Size Helper (optional)',
                  style: TextStyle(
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                    color: Colors.white,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            const Text(
              'Enter front panel width × height (cm) so the backend can check Legal Metrology PDP-area rules.',
              style: TextStyle(fontSize: 13, color: Color(0xFF94A3B8)),
            ),
            const SizedBox(height: AppSpacing.md),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: wCtrl,
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      labelText: 'Width (cm)',
                      labelStyle: TextStyle(color: Color(0xFF94A3B8)),
                      fillColor: Color(0xFF1E293B),
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: TextField(
                    controller: hCtrl,
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      labelText: 'Height (cm)',
                      labelStyle: TextStyle(color: Color(0xFF94A3B8)),
                      fillColor: Color(0xFF1E293B),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.md),
            Row(
              children: [
                Expanded(
                  child: AppButton(
                    label: 'Clear',
                    variant: AppButtonVariant.outline,
                    compact: true,
                    fullWidth: true,
                    onPressed: () {
                      notifier.setPackSize(widthCm: null, heightCm: null);
                      Navigator.of(ctx).pop();
                    },
                  ),
                ),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: AppButton(
                    label: 'Apply Size',
                    variant: AppButtonVariant.accent,
                    compact: true,
                    fullWidth: true,
                    onPressed: () {
                      final w = double.tryParse(wCtrl.text.trim());
                      final h = double.tryParse(hCtrl.text.trim());
                      if (w != null && h != null && w > 0 && h > 0) {
                        notifier.setPackSize(widthCm: w, heightCm: h);
                      }
                      Navigator.of(ctx).pop();
                    },
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  void _showToast(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  Widget build(BuildContext context) {
    final notifier = ref.watch(appControllerProvider);
    final state = notifier.state;
    final photos = state.photos;
    final count = photos.length;
    final canSubmit = count >= kMinInspectionPhotos && !state.isSubmitting;
    final frameColor = _quality.allGood
        ? const Color(0xFF16A34A)
        : BrandColors.cameraCyan;

    return Theme(
      data: ThemeData.dark(useMaterial3: true).copyWith(
        scaffoldBackgroundColor: BrandColors.cameraBg,
      ),
      child: Scaffold(
        backgroundColor: BrandColors.cameraBg,
        appBar: AppBar(
          backgroundColor: BrandColors.cameraBg,
          foregroundColor: Colors.white,
          elevation: 0,
          title: Text('Add Photos ($count/$kMaxInspectionPhotos)'),
          actions: [
            IconButton(
              tooltip: 'Pack size helper (cm)',
              onPressed: _showPackSizeSheet,
              icon: Icon(
                Icons.straighten_rounded,
                color: state.packAreaCm2 != null
                    ? BrandColors.cameraCyan
                    : Colors.white70,
              ),
            ),
            IconButton(
              tooltip: _autoCaptureEnabled
                  ? 'Disable auto-capture'
                  : 'Enable auto-capture',
              onPressed: () {
                unawaited(HapticFeedback.selectionClick());
                setState(() {
                  _autoCaptureEnabled = !_autoCaptureEnabled;
                  _steadySince = null;
                  _holdProgress = 0;
                });
              },
              icon: Icon(
                _autoCaptureEnabled
                    ? Icons.motion_photos_auto_rounded
                    : Icons.motion_photos_off_rounded,
                color: _autoCaptureEnabled
                    ? BrandColors.cameraCyan
                    : Colors.white60,
              ),
            ),
            IconButton(
              tooltip: _flashOn ? 'Flash off' : 'Flash on',
              onPressed: _toggleFlash,
              icon: Icon(
                _flashOn ? Icons.flash_on_rounded : Icons.flash_off_rounded,
                color: _flashOn ? const Color(0xFFFDE047) : Colors.white70,
              ),
            ),
          ],
        ),
        body: SafeArea(
          child: Column(
            children: [
              // Clean progress & live quality HUD row
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
                child: Row(
                  children: [
                    _QualityHudPill(label: 'Sharp', level: _quality.sharp),
                    const SizedBox(width: 6),
                    _QualityHudPill(label: 'Glare', level: _quality.glare),
                    const SizedBox(width: 6),
                    _QualityHudPill(label: 'Light', level: _quality.light),
                    const Spacer(),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 9,
                        vertical: 4,
                      ),
                      decoration: BoxDecoration(
                        color: count >= kMinInspectionPhotos
                            ? const Color(0xFF0E2F1D)
                            : const Color(0xFF161D2A),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(
                          color: count >= kMinInspectionPhotos
                              ? const Color(0xFF22C55E)
                              : const Color(0xFF334155),
                        ),
                      ),
                      child: Text(
                        count >= kMinInspectionPhotos
                            ? 'Ready ($count/$kMaxInspectionPhotos)'
                            : 'Min $kMinInspectionPhotos photos',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w600,
                          color: count >= kMinInspectionPhotos
                              ? const Color(0xFF86EFAC)
                              : const Color(0xFFCBD5E1),
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Dark interactive viewfinder
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  child: _buildViewport(frameColor),
                ),
              ),

              // Simple thumbnail strip + multi-select controls + Analyze CTA
              Container(
                padding: const EdgeInsets.fromLTRB(12, 10, 12, 14),
                decoration: const BoxDecoration(
                  color: Color(0xFF0E131B),
                  border: Border(top: BorderSide(color: Color(0xFF1E293B))),
                ),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // 1..6 scrollable photo strip
                    SizedBox(
                      height: 62,
                      child: photos.isEmpty
                          ? Container(
                              width: double.infinity,
                              decoration: BoxDecoration(
                                color: const Color(0xFF141B26),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(
                                  color: const Color(0xFF263348),
                                ),
                              ),
                              alignment: Alignment.center,
                              child: const Text(
                                'Take 3–6 photos (or pick multiple from Gallery / Files)',
                                style: TextStyle(
                                  fontSize: 12,
                                  color: Color(0xFF94A3B8),
                                ),
                              ),
                            )
                          : ListView.separated(
                              scrollDirection: Axis.horizontal,
                              itemCount: photos.length,
                              separatorBuilder: (_, _) =>
                                  const SizedBox(width: 8),
                              itemBuilder: (ctx, i) {
                                final p = photos[i];
                                return Stack(
                                  children: [
                                    ClipRRect(
                                      borderRadius: BorderRadius.circular(10),
                                      child: Image.file(
                                        File(p.path),
                                        width: 58,
                                        height: 62,
                                        fit: BoxFit.cover,
                                      ),
                                    ),
                                    Positioned(
                                      bottom: 0,
                                      left: 0,
                                      right: 0,
                                      child: Container(
                                        color: Colors.black
                                            .withValues(alpha: 0.65),
                                        padding: const EdgeInsets.symmetric(
                                          vertical: 2,
                                        ),
                                        alignment: Alignment.center,
                                        child: Text(
                                          displayViewLabelForIndex(i),
                                          maxLines: 1,
                                          style: const TextStyle(
                                            fontSize: 9.5,
                                            fontWeight: FontWeight.w600,
                                            color: Colors.white,
                                          ),
                                        ),
                                      ),
                                    ),
                                    Positioned(
                                      top: 2,
                                      right: 2,
                                      child: GestureDetector(
                                        onTap: () => notifier.removePhotoAt(i),
                                        child: Container(
                                          padding: const EdgeInsets.all(2),
                                          decoration: const BoxDecoration(
                                            color: Colors.black87,
                                            shape: BoxShape.circle,
                                          ),
                                          child: const Icon(
                                            Icons.close,
                                            size: 12,
                                            color: Colors.white,
                                          ),
                                        ),
                                      ),
                                    ),
                                  ],
                                );
                              },
                            ),
                    ),
                    const SizedBox(height: 12),

                    // Thumb-zone controls: Multi-Gallery | Shutter | Multi-Files
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                      children: [
                        _IconAction(
                          icon: Icons.photo_library_outlined,
                          label: 'Gallery +',
                          busy: _isImporting,
                          onTap: _pickMultipleFromGallery,
                        ),
                        GestureDetector(
                          onTap: _isCapturing ||
                                  _cameraUnavailable ||
                                  count >= kMaxInspectionPhotos
                              ? null
                              : _capturePhoto,
                          child: SizedBox(
                            width: 72,
                            height: 72,
                            child: Stack(
                              alignment: Alignment.center,
                              children: [
                                if (_holdProgress > 0)
                                  SizedBox(
                                    width: 72,
                                    height: 72,
                                    child: CircularProgressIndicator(
                                      value: _holdProgress,
                                      strokeWidth: 4,
                                      color: const Color(0xFF16A34A),
                                      backgroundColor: Colors.white24,
                                    ),
                                  )
                                else
                                  Container(
                                    width: 70,
                                    height: 70,
                                    decoration: BoxDecoration(
                                      shape: BoxShape.circle,
                                      border: Border.all(
                                        color: count >= kMaxInspectionPhotos
                                            ? Colors.white30
                                            : _quality.allGood
                                                ? const Color(0xFF16A34A)
                                                : Colors.white,
                                        width: 3.5,
                                      ),
                                    ),
                                  ),
                                AnimatedContainer(
                                  duration: const Duration(milliseconds: 160),
                                  width: _isCapturing ? 46 : 54,
                                  height: _isCapturing ? 46 : 54,
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    color: count >= kMaxInspectionPhotos
                                        ? Colors.white30
                                        : _isCapturing
                                            ? BrandColors.tealLight
                                            : Colors.white,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        _IconAction(
                          icon: Icons.folder_open_rounded,
                          label: 'Files +',
                          busy: _isImporting,
                          onTap: _pickMultipleFromFiles,
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),

                    // Simple submit rule: >= 3 photos enables Analyze Pack (up to 6 allowed)
                    AppButton(
                      label: count < kMinInspectionPhotos
                          ? 'Add ${kMinInspectionPhotos - count} more photo${kMinInspectionPhotos - count == 1 ? '' : 's'} ($count/$kMaxInspectionPhotos)'
                          : 'Analyze Pack ($count/$kMaxInspectionPhotos)',
                      icon: Icons.document_scanner_rounded,
                      variant: AppButtonVariant.accent,
                      fullWidth: true,
                      loading: state.isSubmitting,
                      onPressed: canSubmit
                          ? () {
                              unawaited(HapticFeedback.mediumImpact());
                              context.push('/analyzing');
                            }
                          : null,
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildViewport(Color frameColor) {
    if (_initializing) {
      return Container(
        decoration: BoxDecoration(
          color: const Color(0xFF11161F),
          borderRadius: BorderRadius.circular(18),
        ),
        alignment: Alignment.center,
        child: const CircularProgressIndicator(color: BrandColors.cameraCyan),
      );
    }

    if (_cameraUnavailable ||
        _cameraController == null ||
        !_cameraController!.value.isInitialized) {
      return Container(
        padding: const EdgeInsets.all(24),
        decoration: BoxDecoration(
          color: const Color(0xFF11161F),
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFF233248)),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(
              Icons.photo_library_outlined,
              size: 42,
              color: BrandColors.cameraCyan,
            ),
            const SizedBox(height: 12),
            const Text(
              'Select 3–6 product photos',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w600,
                color: Colors.white,
              ),
            ),
            const SizedBox(height: 6),
            const Text(
              'Camera preview is unavailable right now. Tap Gallery + or Files + below to pick multiple label photos at once.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: Color(0xFF94A3B8)),
            ),
            const SizedBox(height: 14),
            AppButton(
              label: 'Retry Camera',
              icon: Icons.refresh_rounded,
              variant: AppButtonVariant.accent,
              compact: true,
              onPressed: _initCamera,
            ),
          ],
        ),
      );
    }

    return ClipRRect(
      borderRadius: BorderRadius.circular(18),
      child: Stack(
        fit: StackFit.expand,
        children: [
          CameraPreview(_cameraController!),
          IgnorePointer(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final insetX = constraints.maxWidth * 0.08;
                final insetY = constraints.maxHeight * 0.11;
                final frameH = constraints.maxHeight - insetY * 2;
                return Stack(
                  children: [
                    Positioned(
                      left: insetX,
                      right: insetX,
                      top: insetY,
                      bottom: insetY,
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 240),
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(
                            color: frameColor.withValues(alpha: 0.45),
                            width: 1.4,
                          ),
                        ),
                        child: Stack(
                          children: [
                            AnimatedBuilder(
                              animation: _scanLineCtrl,
                              builder: (ctx, _) {
                                final y = _scanLineCtrl.value * (frameH - 6);
                                return Positioned(
                                  top: y.clamp(0, frameH),
                                  left: 10,
                                  right: 10,
                                  child: Container(
                                    height: 2.5,
                                    decoration: BoxDecoration(
                                      color: frameColor,
                                      borderRadius: BorderRadius.circular(999),
                                      boxShadow: [
                                        BoxShadow(
                                          color: frameColor.withValues(
                                            alpha: 0.75,
                                          ),
                                          blurRadius: 10,
                                          spreadRadius: 1,
                                        ),
                                      ],
                                    ),
                                  ),
                                );
                              },
                            ),
                            Positioned(
                              top: -1,
                              left: -1,
                              child: _corner(frameColor, top: true, left: true),
                            ),
                            Positioned(
                              top: -1,
                              right: -1,
                              child:
                                  _corner(frameColor, top: true, left: false),
                            ),
                            Positioned(
                              bottom: -1,
                              left: -1,
                              child:
                                  _corner(frameColor, top: false, left: true),
                            ),
                            Positioned(
                              bottom: -1,
                              right: -1,
                              child:
                                  _corner(frameColor, top: false, left: false),
                            ),
                          ],
                        ),
                      ),
                    ),
                    Align(
                      alignment: Alignment.bottomCenter,
                      child: Container(
                        margin: const EdgeInsets.only(bottom: 12),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 7,
                        ),
                        decoration: BoxDecoration(
                          color: Colors.black.withValues(alpha: 0.68),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          _quality.hint ??
                              'Capture front, back, nutrition & side (3–6 photos)',
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w500,
                            color: Colors.white,
                          ),
                        ),
                      ),
                    ),
                  ],
                );
              },
            ),
          ),
        ],
      ),
    );
  }

  Widget _corner(Color color, {required bool top, required bool left}) {
    return Container(
      width: 26,
      height: 26,
      decoration: BoxDecoration(
        border: Border(
          top: top ? BorderSide(color: color, width: 3.5) : BorderSide.none,
          bottom:
              !top ? BorderSide(color: color, width: 3.5) : BorderSide.none,
          left: left ? BorderSide(color: color, width: 3.5) : BorderSide.none,
          right:
              !left ? BorderSide(color: color, width: 3.5) : BorderSide.none,
        ),
      ),
    );
  }
}

class _QualityHudPill extends StatelessWidget {
  const _QualityHudPill({required this.label, required this.level});

  final String label;
  final _HudLevel level;

  @override
  Widget build(BuildContext context) {
    final (color, icon) = switch (level) {
      _HudLevel.good => (const Color(0xFF4ADE80), Icons.check_circle_rounded),
      _HudLevel.warn => (const Color(0xFFFBBF24), Icons.warning_amber_rounded),
      _HudLevel.bad => (const Color(0xFFF87171), Icons.cancel_rounded),
      _HudLevel.idle => (const Color(0xFF94A3B8), Icons.circle_outlined),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: Colors.black.withValues(alpha: 0.6),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.65)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 12, color: color),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}

class _IconAction extends StatelessWidget {
  const _IconAction({
    required this.icon,
    required this.label,
    required this.onTap,
    this.busy = false,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: busy ? null : onTap,
      borderRadius: BorderRadius.circular(14),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 46,
              height: 46,
              decoration: BoxDecoration(
                color: const Color(0xFF1A2230),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: const Color(0xFF2D3A4F)),
              ),
              child: busy
                  ? const Padding(
                      padding: EdgeInsets.all(13),
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: BrandColors.cameraCyan,
                      ),
                    )
                  : Icon(icon, color: Colors.white, size: 22),
            ),
            const SizedBox(height: 4),
            Text(
              label,
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w600,
                color: Color(0xFFE2E8F0),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
