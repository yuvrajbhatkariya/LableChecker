import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/theme/app_tokens.dart';
import '../../data/models/app_models.dart';
import '../../data/models/inspection_models.dart';
import '../../state/providers.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

class ReportAuthorityScreen extends ConsumerStatefulWidget {
  const ReportAuthorityScreen({super.key, this.inspectionId});

  final String? inspectionId;

  @override
  ConsumerState<ReportAuthorityScreen> createState() =>
      _ReportAuthorityScreenState();
}

class _ReportAuthorityScreenState extends ConsumerState<ReportAuthorityScreen> {
  static const _authorities = [
    (
      name: 'FSSAI Food Safety Connect / FoSCoS',
      url: 'https://foscos.fssai.gov.in',
      desc: 'Labeling, food safety, allergen, claims & licensing complaints',
    ),
    (
      name: 'National Consumer Helpline (NCH 1915)',
      url: 'https://consumerhelpline.gov.in',
      desc: 'MRP overcharging, deceptive packaging & consumer disputes',
    ),
    (
      name: 'Legal Metrology (Dept. of Consumer Affairs)',
      url: 'https://consumeraffairs.nic.in',
      desc: 'Net quantity, numeral height, missing dates & packer address',
    ),
  ];

  int _selectedIdx = 0;
  final _productCtrl = TextEditingController();
  final _fssaiCtrl = TextEditingController();
  final _batchCtrl = TextEditingController();
  final _storeCtrl = TextEditingController();
  final _detailsCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    final id = widget.inspectionId;
    if (id != null && id.isNotEmpty) {
      final inspection =
          ref.read(appControllerProvider).state.inspectionsById[id];
      if (inspection != null) {
        _prefill(inspection);
      }
    }
  }

  void _prefill(InspectionResponse insp) {
    _productCtrl.text = insp.productName ?? 'Inspection #${insp.inspectionId}';
    final lic = insp.extractedFacts['fssai_license'];
    if (lic != null) _fssaiCtrl.text = lic.toString();

    final issues = insp.findings
        .where((f) =>
            f.status.toUpperCase() == 'NON_COMPLIANT' ||
            f.status.toUpperCase() == 'NEEDS_REVIEW')
        .map((f) {
      final cite = f.citation?.cite;
      return '- [${f.status}] ${f.ruleCode ?? "rule"}${cite != null ? " ($cite)" : ""}: ${f.observedValue ?? "See photo"}';
    }).join('\n');

    _detailsCtrl.text = issues.isEmpty
        ? 'Suspected packaged-food labeling or compliance issue observed on pack.'
        : 'Findings from LabelCompliance Report #${insp.inspectionId} (${insp.overallStatus}):\n$issues';
  }

  @override
  void dispose() {
    _productCtrl.dispose();
    _fssaiCtrl.dispose();
    _batchCtrl.dispose();
    _storeCtrl.dispose();
    _detailsCtrl.dispose();
    super.dispose();
  }

  String _composeDraft() {
    final auth = _authorities[_selectedIdx];
    final buf = StringBuffer()
      ..writeln('PACKAGED FOOD COMPLIANCE GRIEVANCE DRAFT')
      ..writeln('Authority: ${auth.name}')
      ..writeln('Product: ${_productCtrl.text.trim()}')
      ..writeln(
        'Date: ${DateTime.now().toIso8601String().split('T').first}',
      );
    if (widget.inspectionId != null) {
      buf.writeln('Scan Report ID: #${widget.inspectionId}');
    }
    if (_fssaiCtrl.text.trim().isNotEmpty) {
      buf.writeln('FSSAI License (on pack): ${_fssaiCtrl.text.trim()}');
    }
    if (_batchCtrl.text.trim().isNotEmpty) {
      buf.writeln('Batch / Mfg / Expiry: ${_batchCtrl.text.trim()}');
    }
    if (_storeCtrl.text.trim().isNotEmpty) {
      buf.writeln('Store / Location: ${_storeCtrl.text.trim()}');
    }
    buf
      ..writeln()
      ..writeln('Observed Issue(s):')
      ..writeln(_detailsCtrl.text.trim())
      ..writeln()
      ..writeln(
        'Note: Drafted using LabelCompliance as informational evidence; please attach clear pack photos and purchase invoice when submitting.',
      );
    return buf.toString();
  }

  void _saveRecord() {
    final product = _productCtrl.text.trim();
    if (product.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please enter the product name first.')),
      );
      return;
    }
    final record = AuthorityReportRecord(
      id: 'rpt_${DateTime.now().millisecondsSinceEpoch}',
      authority: _authorities[_selectedIdx].name,
      productName: product,
      summary: _detailsCtrl.text.trim().isEmpty
          ? 'Complaint draft saved'
          : _detailsCtrl.text.trim(),
      createdAtIso: DateTime.now().toIso8601String(),
      inspectionId: widget.inspectionId,
      fssaiLicense:
          _fssaiCtrl.text.trim().isEmpty ? null : _fssaiCtrl.text.trim(),
      batchOrDate:
          _batchCtrl.text.trim().isEmpty ? null : _batchCtrl.text.trim(),
      storeOrLocation:
          _storeCtrl.text.trim().isEmpty ? null : _storeCtrl.text.trim(),
    );
    ref.read(appControllerProvider).addAuthorityReport(record);
    unawaited(HapticFeedback.mediumImpact());
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Complaint draft saved under History → Complaints.'),
      ),
    );
  }

  Future<void> _launchPortal(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return;
    final ok = await launchUrl(uri, mode: LaunchMode.inAppBrowserView);
    if (!ok && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not open government portal.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final selectedAuth = _authorities[_selectedIdx];

    return Scaffold(
      appBar: AppBar(title: const Text('Report to Authority')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            AppCard(
              backgroundColor: colors.accentSoft,
              borderColor: colors.accent.withValues(alpha: 0.4),
              elevated: false,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.info_outline_rounded, color: colors.accent),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(
                      'This tool prepares a structured complaint draft and links directly to official Government of India portals. Submissions are completed by you on the official site.',
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color: colors.text,
                          ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),

            Text(
              '1. Choose Government Authority',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: AppSpacing.xs),
            ..._authorities.asMap().entries.map((entry) {
              final i = entry.key;
              final auth = entry.value;
              final selected = i == _selectedIdx;
              return Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: AppCard(
                  padding: EdgeInsets.zero,
                  borderColor: selected ? colors.accent : colors.border,
                  borderWidth: selected ? 1.8 : 1,
                  child: ListTile(
                    onTap: () => setState(() => _selectedIdx = i),
                    leading: Icon(
                      selected
                          ? Icons.radio_button_checked_rounded
                          : Icons.radio_button_unchecked_rounded,
                      color: selected ? colors.accent : colors.textMuted,
                    ),
                    title: Text(
                      auth.name,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    subtitle: Text(
                      auth.desc,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ),
                ),
              );
            }),

            const SizedBox(height: AppSpacing.md),
            Text(
              '2. Complaint Details',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: AppSpacing.xs),
            AppCard(
              child: Column(
                children: [
                  TextField(
                    controller: _productCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Product name *',
                      hintText: 'e.g. Brand Name Choco Bites 150g',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: _fssaiCtrl,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: '14-digit FSSAI license (optional)',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: _batchCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Batch / Mfg / Expiry date (optional)',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: _storeCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Store name / City (optional)',
                    ),
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  TextField(
                    controller: _detailsCtrl,
                    maxLines: 5,
                    decoration: const InputDecoration(
                      labelText: 'Observed violations / notes',
                      alignLabelWithHint: true,
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: 'Copy Draft & Save to History',
              icon: Icons.copy_rounded,
              variant: AppButtonVariant.accent,
              fullWidth: true,
              onPressed: () async {
                final text = _composeDraft();
                await Clipboard.setData(ClipboardData(text: text));
                _saveRecord();
              },
            ),
            const SizedBox(height: AppSpacing.xs),
            AppButton(
              label: 'Share Draft Text',
              icon: Icons.share_rounded,
              variant: AppButtonVariant.outline,
              fullWidth: true,
              onPressed: () async {
                _saveRecord();
                await Share.share(
                  _composeDraft(),
                  subject:
                      'Packaged Food Grievance — ${_productCtrl.text.trim()}',
                );
              },
            ),
            const SizedBox(height: AppSpacing.xs),
            AppButton(
              label: 'Open ${selectedAuth.name}',
              icon: Icons.open_in_new_rounded,
              variant: AppButtonVariant.primary,
              fullWidth: true,
              onPressed: () => _launchPortal(selectedAuth.url),
            ),
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}
