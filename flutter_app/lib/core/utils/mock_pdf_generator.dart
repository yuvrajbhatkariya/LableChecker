import 'dart:convert';
import 'dart:io';

import '../../data/models/inspection_models.dart';

/// Pure-Dart minimal valid PDF generator used ONLY in Demo Mock Mode so the
/// "Open / Share PDF" flow produces a real viewable PDF file offline when the
/// FastAPI backend isn't running.
class MockPdfGenerator {
  const MockPdfGenerator._();

  static Future<void> writeSampleReport(
    File targetFile,
    InspectionResponse inspection,
  ) async {
    final lines = <String>[
      'Label Compliance Scanner - Mock Report',
      'Inspection ID: #${inspection.inspectionId}',
      'Product: ${_safeAscii(inspection.productName ?? 'Unknown Product')}',
      'Category: ${_safeAscii(inspection.productCategory ?? 'packaged_food')}',
      'Statutory Verdict: ${_safeAscii(inspection.overallStatus)}',
      'Personal Advisory: ${_safeAscii(inspection.personalAdvisory?.overallFit ?? 'NO_PROFILE')}',
      '--------------------------------------------------',
      'Findings (${inspection.findings.length}):',
    ];

    for (final f in inspection.findings.take(16)) {
      lines.add(
        '- [${_safeAscii(f.status)}] ${_safeAscii(f.ruleCode ?? 'rule')}: '
        '${_safeAscii(f.observedValue?.toString() ?? 'N/A')}',
      );
    }

    if (inspection.personalAdvisory?.disclaimer != null) {
      lines.add('--------------------------------------------------');
      lines.add(_safeAscii(inspection.personalAdvisory!.disclaimer!));
    }

    final contentBuffer = StringBuffer()
      ..writeln('BT')
      ..writeln('/F1 11 Tf')
      ..writeln('48 770 Td')
      ..writeln('16 TL');

    for (var i = 0; i < lines.length; i++) {
      final escaped = _pdfEscape(lines[i]);
      if (i == 0) {
        contentBuffer.writeln('($escaped) Tj');
      } else {
        contentBuffer.writeln('T* ($escaped) Tj');
      }
    }
    contentBuffer.writeln('ET');

    final streamBytes = latin1.encode(contentBuffer.toString());
    final objects = <String>[
      '1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
      '2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
      '3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n',
      '4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
      '5 0 obj\n<< /Length ${streamBytes.length} >>\nstream\n${contentBuffer}endstream\nendobj\n',
    ];

    final pdf = StringBuffer()..write('%PDF-1.4\n');
    final offsets = <int>[0];
    for (final obj in objects) {
      offsets.add(pdf.length);
      pdf.write(obj);
    }

    final xrefPos = pdf.length;
    pdf
      ..writeln('xref')
      ..writeln('0 ${objects.length + 1}')
      ..writeln('0000000000 65535 f ');
    for (var i = 1; i < offsets.length; i++) {
      pdf.writeln('${offsets[i].toString().padLeft(10, '0')} 00000 n ');
    }
    pdf
      ..writeln('trailer')
      ..writeln('<< /Size ${objects.length + 1} /Root 1 0 R >>')
      ..writeln('startxref')
      ..writeln(xrefPos)
      ..write('%%EOF\n');

    await targetFile.parent.create(recursive: true);
    await targetFile.writeAsBytes(latin1.encode(pdf.toString()), flush: true);
  }

  static String _safeAscii(String input) {
    final cleaned = input.replaceAll(RegExp(r'[^\x20-\x7E]'), ' ');
    return cleaned.length > 82 ? '${cleaned.substring(0, 79)}...' : cleaned;
  }

  static String _pdfEscape(String input) {
    return input
        .replaceAll(r'\', r'\\')
        .replaceAll('(', r'\(')
        .replaceAll(')', r'\)');
  }
}
