import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';

/// Displays the custom LabelCompliance logo image generated for Android & iOS
/// launcher icons. Always keeps Navy + Teal branding (no green/brown).
class BrandLogo extends StatelessWidget {
  const BrandLogo({super.key, this.size = 40, this.borderRadius = 10});

  final double size;
  final double borderRadius;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(borderRadius),
      child: Image.asset(
        'assets/images/app_logo.png',
        width: size,
        height: size,
        fit: BoxFit.cover,
        errorBuilder: (_, _, _) => Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            color: BrandColors.navy,
            borderRadius: BorderRadius.circular(borderRadius),
          ),
          alignment: Alignment.center,
          child: Icon(
            Icons.qr_code_scanner_rounded,
            color: BrandColors.cameraCyan,
            size: size * 0.56,
          ),
        ),
      ),
    );
  }
}
