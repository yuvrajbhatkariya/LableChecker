import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';

enum AppButtonVariant { primary, accent, secondary, outline, danger, inverted }

class AppButton extends StatelessWidget {
  const AppButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.variant = AppButtonVariant.primary,
    this.loading = false,
    this.fullWidth = false,
    this.compact = false,
    this.semanticsLabel,
  });

  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final AppButtonVariant variant;
  final bool loading;
  final bool fullWidth;
  final bool compact;
  final String? semanticsLabel;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final disabled = onPressed == null || loading;

    final (bg, fg, border) = switch (variant) {
      AppButtonVariant.primary => (
          colors.primary,
          colors.onPrimary,
          colors.primary
        ),
      AppButtonVariant.accent => (
          colors.accent,
          colors.onAccent,
          colors.accent
        ),
      AppButtonVariant.secondary => (
          colors.surfaceMuted,
          colors.text,
          colors.border
        ),
      AppButtonVariant.outline => (
          colors.surface,
          colors.text,
          colors.borderStrong
        ),
      AppButtonVariant.danger => (
          colors.status.dangerBg,
          colors.status.dangerText,
          colors.status.dangerBorder
        ),
      AppButtonVariant.inverted => (
          Colors.white,
          BrandColors.headerNavy,
          Colors.white
        ),
    };

    final child = loading
        ? SizedBox(
            height: 18,
            width: 18,
            child: CircularProgressIndicator(strokeWidth: 2.2, color: fg),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null) ...[
                Icon(icon, size: compact ? 16 : 19, color: fg),
                const SizedBox(width: AppSpacing.xs),
              ],
              Flexible(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: compact ? 13.5 : 15,
                    fontWeight: FontWeight.w600,
                    color: fg,
                    letterSpacing: 0.1,
                  ),
                ),
              ),
            ],
          );

    return Semantics(
      button: true,
      enabled: !disabled,
      label: semanticsLabel ?? label,
      child: SizedBox(
        width: fullWidth ? double.infinity : null,
        child: Material(
          color: disabled ? bg.withValues(alpha: 0.55) : bg,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppRadius.md),
            side: BorderSide(
              color: disabled ? border.withValues(alpha: 0.55) : border,
            ),
          ),
          child: InkWell(
            borderRadius: BorderRadius.circular(AppRadius.md),
            onTap: disabled
                ? null
                : () {
                    unawaited(HapticFeedback.lightImpact());
                    onPressed!();
                  },
            child: Container(
              constraints: const BoxConstraints(minHeight: 46),
              padding: EdgeInsets.symmetric(
                horizontal: compact ? AppSpacing.md : AppSpacing.lg,
                vertical: compact ? 10 : 13,
              ),
              alignment: Alignment.center,
              child: child,
            ),
          ),
        ),
      ),
    );
  }
}
