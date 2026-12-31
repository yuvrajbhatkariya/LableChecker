import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';

class AppCard extends StatelessWidget {
  const AppCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(AppSpacing.md),
    this.backgroundColor,
    this.borderColor,
    this.borderWidth = 1,
    this.elevated = true,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? backgroundColor;
  final Color? borderColor;
  final double borderWidth;
  final bool elevated;

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: backgroundColor ?? colors.surface,
        borderRadius: BorderRadius.circular(AppRadius.card),
        border: Border.all(
          color: borderColor ?? colors.border,
          width: borderWidth,
        ),
        boxShadow: elevated
            ? [
                BoxShadow(
                  color: colors.isDark
                      ? Colors.black.withValues(alpha: 0.28)
                      : const Color(0xFF0F1C30).withValues(alpha: 0.06),
                  blurRadius: colors.isDark ? 10 : 8,
                  offset: const Offset(0, 2),
                ),
              ]
            : null,
      ),
      child: child,
    );
  }
}
