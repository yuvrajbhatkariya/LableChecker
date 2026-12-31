import 'package:material_ui/material_ui.dart';

import '../core/theme/app_tokens.dart';

class ResultsSkeleton extends StatefulWidget {
  const ResultsSkeleton({super.key});

  @override
  State<ResultsSkeleton> createState() => _ResultsSkeletonState();
}

class _ResultsSkeletonState extends State<ResultsSkeleton>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  )..repeat(reverse: true);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Widget _box(double height, {double radius = AppRadius.card}) {
    final base = context.appColors.skeletonBase;
    return FadeTransition(
      opacity: Tween<double>(begin: 0.45, end: 0.95).animate(
        CurvedAnimation(parent: _controller, curve: Curves.easeInOut),
      ),
      child: Container(
        height: height,
        decoration: BoxDecoration(
          color: base,
          borderRadius: BorderRadius.circular(radius),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: 'Loading inspection report',
      child: ListView(
        padding: const EdgeInsets.all(AppSpacing.md),
        children: [
          _box(128),
          const SizedBox(height: AppSpacing.md),
          Row(
            children: [
              Expanded(child: _box(72, radius: AppRadius.md)),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: _box(72, radius: AppRadius.md)),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: _box(72, radius: AppRadius.md)),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: _box(72, radius: AppRadius.md)),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          _box(144),
          const SizedBox(height: AppSpacing.md),
          _box(96),
          const SizedBox(height: AppSpacing.sm),
          _box(96),
        ],
      ),
    );
  }
}
