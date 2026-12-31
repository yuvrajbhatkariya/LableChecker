import 'package:material_ui/material_ui.dart';

// Regulatory Trust Design System (Enterprise-Grade Material 3):
// Primary:  Navy Blue #142D4E (trust & regulatory authority)
// Accent:   Teal      #0D9488 (scanning buttons & interactive elements)
// Dark Cam: Near-black #0A0A0A + Cyan #22D3EE (clear camera overlays)
// Surface:  Off-White #F5F7FA (clean background) + white cards + #E2E8F0 border
// Verdicts: Compliant #15803D, Non-Compliant #B91C1C, Needs Review #B45309, N/A #64748B
// Brand rule: Never use green or brown as brand color (avoids FSSAI veg/non-veg confusion).

class BrandColors {
  const BrandColors._();

  static const Color navy = Color(0xFF142D4E);
  static const Color navyDeep = Color(0xFF0B1F3A);
  static const Color teal = Color(0xFF0D9488);
  static const Color tealLight = Color(0xFF14B8A6);
  static const Color tealSoft = Color(0xFFCCFBF1);
  static const Color cameraBg = Color(0xFF0A0A0A);
  static const Color cameraCyan = Color(0xFF22D3EE);
  static const Color linkBlue = Color(0xFF0F766E);
  static const Color linkBlueDark = Color(0xFF2DD4BF);

  // Backward-compatible aliases used in existing widgets
  static const Color headerNavy = navy;
  static const Color headerNavyDeep = navyDeep;
}

class AppSpacing {
  const AppSpacing._();

  static const double xxs = 4;
  static const double xs = 8;
  static const double sm = 12;
  static const double md = 16;
  static const double lg = 24;
  static const double xl = 32;
  static const double xxl = 40;
}

class AppRadius {
  const AppRadius._();

  static const double sm = 8;
  static const double md = 12;
  static const double card = 16;
  static const double lg = 20;
  static const double pill = 999;
}

@immutable
class StatusPaletteColors {
  const StatusPaletteColors({
    required this.dangerText,
    required this.dangerBg,
    required this.dangerBorder,
    required this.warningText,
    required this.warningBg,
    required this.warningBorder,
    required this.successText,
    required this.successBg,
    required this.successBorder,
    required this.neutralText,
    required this.neutralBg,
    required this.neutralBorder,
  });

  final Color dangerText;
  final Color dangerBg;
  final Color dangerBorder;

  final Color warningText;
  final Color warningBg;
  final Color warningBorder;

  final Color successText;
  final Color successBg;
  final Color successBorder;

  final Color neutralText;
  final Color neutralBg;
  final Color neutralBorder;

  static const StatusPaletteColors light = StatusPaletteColors(
    dangerText: Color(0xFFB91C1C),
    dangerBg: Color(0xFFFEF2F2),
    dangerBorder: Color(0xFFFECACA),
    warningText: Color(0xFFB45309),
    warningBg: Color(0xFFFFFBEB),
    warningBorder: Color(0xFFFDE68A),
    successText: Color(0xFF15803D),
    successBg: Color(0xFFECFDF5),
    successBorder: Color(0xFFA7F3D0),
    neutralText: Color(0xFF475569),
    neutralBg: Color(0xFFF1F5F9),
    neutralBorder: Color(0xFFCBD5E1),
  );

  static const StatusPaletteColors dark = StatusPaletteColors(
    dangerText: Color(0xFFFCA5A5),
    dangerBg: Color(0xFF3A1616),
    dangerBorder: Color(0xFF7F1D1D),
    warningText: Color(0xFFFCD34D),
    warningBg: Color(0xFF362409),
    warningBorder: Color(0xFF78350F),
    successText: Color(0xFF86EFAC),
    successBg: Color(0xFF0E2F1D),
    successBorder: Color(0xFF166534),
    neutralText: Color(0xFFCBD5E1),
    neutralBg: Color(0xFF1E293B),
    neutralBorder: Color(0xFF334155),
  );
}

@immutable
class AppSemanticColors extends ThemeExtension<AppSemanticColors> {
  const AppSemanticColors({
    required this.isDark,
    required this.primary,
    required this.onPrimary,
    required this.accent,
    required this.onAccent,
    required this.accentSoft,
    required this.link,
    required this.background,
    required this.surface,
    required this.surfaceMuted,
    required this.border,
    required this.borderStrong,
    required this.text,
    required this.textSecondary,
    required this.textMuted,
    required this.skeletonBase,
    required this.status,
  });

  final bool isDark;
  final Color primary;
  final Color onPrimary;
  final Color accent;
  final Color onAccent;
  final Color accentSoft;
  final Color link;
  final Color background;
  final Color surface;
  final Color surfaceMuted;
  final Color border;
  final Color borderStrong;
  final Color text;
  final Color textSecondary;
  final Color textMuted;
  final Color skeletonBase;
  final StatusPaletteColors status;

  static const AppSemanticColors light = AppSemanticColors(
    isDark: false,
    primary: BrandColors.navy,
    onPrimary: Colors.white,
    accent: BrandColors.teal,
    onAccent: Colors.white,
    accentSoft: Color(0xFFE6FFFA),
    link: BrandColors.linkBlue,
    background: Color(0xFFF5F7FA),
    surface: Colors.white,
    surfaceMuted: Color(0xFFEEF2F6),
    border: Color(0xFFE2E8F0),
    borderStrong: Color(0xFFCBD5E1),
    text: Color(0xFF0F172A),
    textSecondary: Color(0xFF334155),
    textMuted: Color(0xFF64748B),
    skeletonBase: Color(0xFFE2E8F0),
    status: StatusPaletteColors.light,
  );

  static const AppSemanticColors dark = AppSemanticColors(
    isDark: true,
    primary: Color(0xFF1E3A5F),
    onPrimary: Color(0xFFF8FAFC),
    accent: BrandColors.tealLight,
    onAccent: Color(0xFF042F2E),
    accentSoft: Color(0xFF102A2E),
    link: BrandColors.linkBlueDark,
    background: Color(0xFF090F1A),
    surface: Color(0xFF111C2D),
    surfaceMuted: Color(0xFF18253A),
    border: Color(0xFF233248),
    borderStrong: Color(0xFF334866),
    text: Color(0xFFF1F5F9),
    textSecondary: Color(0xFFCBD5E1),
    textMuted: Color(0xFF94A3B8),
    skeletonBase: Color(0xFF1E2D45),
    status: StatusPaletteColors.dark,
  );

  @override
  AppSemanticColors copyWith({
    bool? isDark,
    Color? primary,
    Color? onPrimary,
    Color? accent,
    Color? onAccent,
    Color? accentSoft,
    Color? link,
    Color? background,
    Color? surface,
    Color? surfaceMuted,
    Color? border,
    Color? borderStrong,
    Color? text,
    Color? textSecondary,
    Color? textMuted,
    Color? skeletonBase,
    StatusPaletteColors? status,
  }) {
    return AppSemanticColors(
      isDark: isDark ?? this.isDark,
      primary: primary ?? this.primary,
      onPrimary: onPrimary ?? this.onPrimary,
      accent: accent ?? this.accent,
      onAccent: onAccent ?? this.onAccent,
      accentSoft: accentSoft ?? this.accentSoft,
      link: link ?? this.link,
      background: background ?? this.background,
      surface: surface ?? this.surface,
      surfaceMuted: surfaceMuted ?? this.surfaceMuted,
      border: border ?? this.border,
      borderStrong: borderStrong ?? this.borderStrong,
      text: text ?? this.text,
      textSecondary: textSecondary ?? this.textSecondary,
      textMuted: textMuted ?? this.textMuted,
      skeletonBase: skeletonBase ?? this.skeletonBase,
      status: status ?? this.status,
    );
  }

  @override
  AppSemanticColors lerp(ThemeExtension<AppSemanticColors>? other, double t) {
    if (other is! AppSemanticColors) return this;
    return t < 0.5 ? this : other;
  }
}

extension AppColorsContext on BuildContext {
  AppSemanticColors get appColors =>
      Theme.of(this).extension<AppSemanticColors>() ?? AppSemanticColors.light;
}
