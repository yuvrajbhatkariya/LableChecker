import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/theme/app_tokens.dart';
import '../../widgets/app_button.dart';
import '../../widgets/app_card.dart';

class GuideScreen extends StatelessWidget {
  const GuideScreen({super.key});

  Future<void> _open(BuildContext context, String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null) return;
    final ok = await launchUrl(uri, mode: LaunchMode.inAppBrowserView);
    if (!ok && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not open portal link.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;

    final regulations = [
      (
        'FSSAI Labelling & Display, 2020',
        'Covers product name, ingredient list, nutrition table per 100g/ml & %RDA, allergen declaration, veg/non-veg symbol, date markings, and 14-digit FSSAI license display.',
        'https://www.fssai.gov.in',
        Icons.menu_book_outlined,
      ),
      (
        'FSSAI Packaging Regulations, 2018',
        'Specifies food-grade packaging material safety, ink/dye restrictions, and general hygiene requirements for primary food-contact materials.',
        'https://www.fssai.gov.in',
        Icons.inventory_2_outlined,
      ),
      (
        'FSSAI Advertising & Claims, 2018',
        'Governs nutrition claims ("low sugar", "high protein"), health claims, "organic" / Jaivik Bharat disclosures, and prohibition of misleading terms.',
        'https://www.fssai.gov.in',
        Icons.campaign_outlined,
      ),
      (
        'Legal Metrology (PC) Rules, 2011',
        'Mandates net quantity in SI units, MRP (incl. of all taxes), unit sale price, manufacturer/packer address, consumer care contact, and minimum numeral height by PDP area.',
        'https://consumeraffairs.nic.in',
        Icons.straighten_rounded,
      ),
    ];

    final checklist = [
      ('Product / generic name', 'Clearly printed on principal display panel'),
      ('Veg / Non-Veg symbol', 'Green dot (veg) or brown triangle (non-veg)'),
      ('14-digit FSSAI License', 'Accompanied by FSSAI logo near address'),
      ('Ingredients & Allergens', 'Descending order by weight + allergen callout'),
      ('Nutrition Facts & %RDA', 'Energy, sugars, fats, sodium per 100g/ml'),
      ('MRP, Net Qty & Dates', 'Batch/lot no., mfg/pkg & expiry/best before'),
    ];

    return Scaffold(
      appBar: AppBar(title: const Text('FSSAI & Law Guide')),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(AppSpacing.md),
          children: [
            // Header banner
            Container(
              padding: const EdgeInsets.all(AppSpacing.md),
              decoration: BoxDecoration(
                color: BrandColors.navy,
                borderRadius: BorderRadius.circular(AppRadius.card),
              ),
              child: const Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Indian Food Label Regulations',
                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                      color: Colors.white,
                    ),
                  ),
                  SizedBox(height: 4),
                  Text(
                    'Quick reference for consumers and inspectors. Official Gazette notifications always prevail over summaries.',
                    style: TextStyle(fontSize: 13, color: Color(0xFFCBD5E1)),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.md),

            Text(
              'Core Regulations Checked',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: AppSpacing.xs),
            ...regulations.map(
              (r) => Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                child: AppCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(
                              color: colors.accentSoft,
                              borderRadius: BorderRadius.circular(10),
                            ),
                            child: Icon(r.$4, size: 20, color: colors.accent),
                          ),
                          const SizedBox(width: AppSpacing.sm),
                          Expanded(
                            child: Text(
                              r.$1,
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.xs),
                      Text(
                        r.$2,
                        style: Theme.of(context).textTheme.bodyMedium,
                      ),
                      const SizedBox(height: 6),
                      TextButton.icon(
                        onPressed: () => _open(context, r.$3),
                        icon: const Icon(Icons.open_in_new_rounded, size: 15),
                        label: const Text('Visit official portal'),
                        style: TextButton.styleFrom(
                          foregroundColor: colors.link,
                          padding: EdgeInsets.zero,
                          visualDensity: VisualDensity.compact,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),

            const SizedBox(height: AppSpacing.md),
            Text(
              'Mandatory On-Pack Checklist',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: AppSpacing.xs),
            AppCard(
              padding: EdgeInsets.zero,
              child: Column(
                children: checklist.asMap().entries.map((entry) {
                  final item = entry.value;
                  return Container(
                    padding: const EdgeInsets.all(AppSpacing.sm),
                    decoration: BoxDecoration(
                      border: entry.key == 0
                          ? null
                          : Border(top: BorderSide(color: colors.border)),
                    ),
                    child: Row(
                      children: [
                        Icon(
                          Icons.check_circle_outline_rounded,
                          size: 18,
                          color: colors.accent,
                        ),
                        const SizedBox(width: AppSpacing.sm),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                item.$1,
                                style: Theme.of(context)
                                    .textTheme
                                    .bodyMedium
                                    ?.copyWith(
                                      fontWeight: FontWeight.w600,
                                      color: colors.text,
                                    ),
                              ),
                              Text(
                                item.$2,
                                style: Theme.of(context).textTheme.bodySmall,
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  );
                }).toList(),
              ),
            ),

            const SizedBox(height: AppSpacing.md),
            Text(
              'Report a Label Violation',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: AppSpacing.xs),
            AppCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Found a misleading claim, missing allergen, or invalid MRP?',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Generate a ready-to-submit complaint draft and open FSSAI FoSCoS, NCH 1915, or Legal Metrology portals.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  AppButton(
                    label: 'Report to Government Authority',
                    icon: Icons.gavel_rounded,
                    variant: AppButtonVariant.accent,
                    fullWidth: true,
                    onPressed: () => context.push('/report-authority'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.xl),
          ],
        ),
      ),
    );
  }
}
