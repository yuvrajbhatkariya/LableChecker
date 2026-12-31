class Formatters {
  const Formatters._();

  static String truncateSha256(String? hash, {int head = 10, int tail = 8}) {
    if (hash == null || hash.trim().isEmpty) return 'Not available';
    final clean = hash.trim();
    if (clean.length <= head + tail + 3) return clean;
    return '${clean.substring(0, head)}…${clean.substring(clean.length - tail)}';
  }

  static String humanizeRuleCode(String? ruleCode) {
    if (ruleCode == null || ruleCode.trim().isEmpty) return 'Regulatory Check';
    const acronyms = <String>{
      'fssai',
      'lm',
      'pdp',
      'mrp',
      'cm2',
      'mm',
      'veg',
      'nonveg',
      'rda',
      'ins',
      'id',
    };
    final parts = ruleCode.trim().split('_').where((p) => p.isNotEmpty).toList();
    return parts.asMap().entries.map((entry) {
      final word = entry.value;
      final lower = word.toLowerCase();
      if (acronyms.contains(lower)) return lower.toUpperCase();
      if (entry.key == 0) {
        return word[0].toUpperCase() + word.substring(1);
      }
      return word;
    }).join(' ');
  }

  static String formatObservedValue(Object? value) {
    if (value == null) return 'Not detected on label';
    if (value is bool) return value ? 'Yes' : 'No';
    final str = value.toString().trim();
    return str.isEmpty ? 'Not detected on label' : str;
  }

  static String formatShortDate(DateTime? dt) {
    if (dt == null) return '';
    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec',
    ];
    return '${dt.day} ${months[dt.month - 1]} ${dt.year}';
  }
}
