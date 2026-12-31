import 'package:google_fonts/google_fonts.dart';
import 'package:material_ui/material_ui.dart';

import 'app_tokens.dart';

class AppTheme {
  const AppTheme._();

  static ThemeData light() => _build(Brightness.light, AppSemanticColors.light);

  static ThemeData dark() => _build(Brightness.dark, AppSemanticColors.dark);

  static ThemeData _build(Brightness brightness, AppSemanticColors tokens) {
    final interFamily = GoogleFonts.inter().fontFamily;
    final baseTextTheme = brightness == Brightness.dark
        ? ThemeData.dark().textTheme
        : ThemeData.light().textTheme;

    final colorScheme = ColorScheme(
      brightness: brightness,
      primary: tokens.primary,
      onPrimary: tokens.onPrimary,
      secondary: tokens.accent,
      onSecondary: tokens.onAccent,
      error: tokens.status.dangerText,
      onError: Colors.white,
      surface: tokens.surface,
      onSurface: tokens.text,
    );

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      fontFamily: interFamily,
      colorScheme: colorScheme,
      scaffoldBackgroundColor: tokens.background,
      extensions: [tokens],
      textTheme: baseTextTheme.apply(fontFamily: interFamily).copyWith(
            headlineMedium: TextStyle(
              fontFamily: interFamily,
              fontSize: 25,
              height: 1.2,
              fontWeight: FontWeight.w700,
              letterSpacing: -0.4,
              color: tokens.text,
            ),
            headlineSmall: TextStyle(
              fontFamily: interFamily,
              fontSize: 20,
              height: 1.25,
              fontWeight: FontWeight.w700,
              letterSpacing: -0.3,
              color: tokens.text,
            ),
            titleLarge: TextStyle(
              fontFamily: interFamily,
              fontSize: 17.5,
              height: 1.3,
              fontWeight: FontWeight.w600,
              letterSpacing: -0.2,
              color: tokens.text,
            ),
            titleMedium: TextStyle(
              fontFamily: interFamily,
              fontSize: 15,
              height: 1.35,
              fontWeight: FontWeight.w600,
              color: tokens.text,
            ),
            bodyMedium: TextStyle(
              fontFamily: interFamily,
              fontSize: 14,
              height: 1.45,
              fontWeight: FontWeight.w400,
              color: tokens.textSecondary,
            ),
            labelLarge: TextStyle(
              fontFamily: interFamily,
              fontSize: 14,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.1,
            ),
            labelMedium: TextStyle(
              fontFamily: interFamily,
              fontSize: 12,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.2,
            ),
            bodySmall: TextStyle(
              fontFamily: interFamily,
              fontSize: 12,
              height: 1.4,
              color: tokens.textMuted,
            ),
          ),
      appBarTheme: AppBarTheme(
        backgroundColor: BrandColors.navy,
        foregroundColor: Colors.white,
        elevation: 0,
        centerTitle: false,
        titleTextStyle: TextStyle(
          fontFamily: interFamily,
          fontSize: 17,
          fontWeight: FontWeight.w600,
          color: Colors.white,
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: tokens.surface,
        indicatorColor: tokens.accentSoft,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontFamily: interFamily,
            fontSize: 11.5,
            fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
            color: selected ? tokens.accent : tokens.textMuted,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            color: selected ? tokens.accent : tokens.textMuted,
            size: 22,
          );
        }),
      ),
      dividerColor: tokens.border,
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: tokens.surfaceMuted,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: BorderSide(color: tokens.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: BorderSide(color: tokens.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.md),
          borderSide: BorderSide(color: tokens.accent, width: 1.6),
        ),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.md,
          vertical: AppSpacing.sm,
        ),
      ),
      chipTheme: ChipThemeData(
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.pill),
        ),
        side: BorderSide(color: tokens.borderStrong),
        selectedColor: tokens.primary,
        backgroundColor: tokens.surface,
        labelStyle: TextStyle(
          fontFamily: interFamily,
          fontSize: 13,
          fontWeight: FontWeight.w500,
          color: tokens.text,
        ),
        secondaryLabelStyle: TextStyle(
          fontFamily: interFamily,
          fontSize: 13,
          fontWeight: FontWeight.w600,
          color: tokens.onPrimary,
        ),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return Colors.white;
          return tokens.textMuted;
        }),
        trackColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return tokens.accent;
          return tokens.borderStrong;
        }),
      ),
    );
  }
}
