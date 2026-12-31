import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';
import '../core/theme/status_style.dart';

/// Always pairs an icon with text (never color alone) + full Semantics label.
class StatusPill extends StatelessWidget {
  const StatusPill({
    super.key,
    required this.meta,
    this.labelOverride,
    this.compact = false,
  });

  final StatusStyleMeta meta;
  final String? labelOverride;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final text = labelOverride ?? meta.label;
    return Semantics(
      label: meta.semanticsLabel,
      child: Container(
        padding: EdgeInsets.symmetric(
          horizontal: compact ? AppSpacing.xs : AppSpacing.sm,
          vertical: compact ? 3 : 6,
        ),
        decoration: BoxDecoration(
          color: meta.backgroundColor,
          borderRadius: BorderRadius.circular(AppRadius.pill),
          border: Border.all(color: meta.borderColor),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              meta.icon,
              size: compact ? 13 : 15,
              color: meta.textColor,
            ),
            const SizedBox(width: 5),
            Flexible(
              child: Text(
                text,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: compact ? 11.5 : 12.5,
                  fontWeight: FontWeight.w600,
                  color: meta.textColor,
                  letterSpacing: 0.15,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
