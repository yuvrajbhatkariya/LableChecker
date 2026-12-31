import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../../data/models/inspection_models.dart';

class ImageOptimizer {
  const ImageOptimizer._();

  static const int targetLongEdgePx = 1400;
  static const int jpegQuality = 85;

  static Future<CapturedPhoto> optimize({
    required String sourcePath,
    required CaptureViewSlot slot,
  }) async {
    final tempDir = await getTemporaryDirectory();
    final ts = DateTime.now().millisecondsSinceEpoch;
    final fileName = '${slot.wireName}_$ts.jpg';
    final outPath = p.join(tempDir.path, fileName);

    final compressed = await FlutterImageCompress.compressAndGetFile(
      sourcePath,
      outPath,
      minWidth: targetLongEdgePx,
      minHeight: targetLongEdgePx,
      quality: jpegQuality,
      format: CompressFormat.jpeg,
      keepExif: false,
    );

    final finalPath = compressed?.path ?? sourcePath;
    int width = 0;
    int height = 0;
    try {
      final bytes = await File(finalPath).readAsBytes();
      final codec = await ui.instantiateImageCodec(bytes);
      final frame = await codec.getNextFrame();
      width = frame.image.width;
      height = frame.image.height;
      frame.image.dispose();
    } catch (_) {
      // Optional metadata dimensions
    }

    return CapturedPhoto(
      slot: slot,
      path: finalPath,
      width: width,
      height: height,
      fileName: fileName,
      capturedAt: DateTime.now(),
    );
  }
}
