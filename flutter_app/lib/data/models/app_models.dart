class UserAccount {
  const UserAccount({
    required this.name,
    required this.email,
    required this.role,
    required this.isGuest,
    this.organization,
  });

  final String name;
  final String email;
  /// 'consumer' or 'inspector'
  final String role;
  final bool isGuest;
  final String? organization;

  String get initials {
    final parts =
        name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return 'LC';
    if (parts.length == 1) return parts.first.substring(0, 1).toUpperCase();
    return (parts.first[0] + parts.last[0]).toUpperCase();
  }

  factory UserAccount.fromJson(Map<String, dynamic> json) => UserAccount(
        name: (json['name'] as String?)?.trim().isNotEmpty == true
            ? (json['name'] as String).trim()
            : 'Guest User',
        email: (json['email'] as String?)?.trim() ?? '',
        role: (json['role'] as String?)?.trim() ?? 'consumer',
        isGuest: json['is_guest'] == true,
        organization: (json['organization'] as String?)?.trim(),
      );

  Map<String, dynamic> toJson() => {
        'name': name,
        'email': email,
        'role': role,
        'is_guest': isGuest,
        'organization': organization,
      };
}

class AuthorityReportRecord {
  const AuthorityReportRecord({
    required this.id,
    required this.authority,
    required this.productName,
    required this.summary,
    required this.createdAtIso,
    this.inspectionId,
    this.fssaiLicense,
    this.batchOrDate,
    this.storeOrLocation,
  });

  final String id;
  final String authority;
  final String productName;
  final String summary;
  final String createdAtIso;
  final String? inspectionId;
  final String? fssaiLicense;
  final String? batchOrDate;
  final String? storeOrLocation;

  factory AuthorityReportRecord.fromJson(Map<String, dynamic> json) =>
      AuthorityReportRecord(
        id: (json['id'] as String?) ?? '',
        authority: (json['authority'] as String?) ?? 'FSSAI Grievance Portal',
        productName: (json['product_name'] as String?) ?? 'Packaged Product',
        summary: (json['summary'] as String?) ?? '',
        createdAtIso: (json['created_at_iso'] as String?) ??
            DateTime.now().toIso8601String(),
        inspectionId: json['inspection_id'] as String?,
        fssaiLicense: json['fssai_license'] as String?,
        batchOrDate: json['batch_or_date'] as String?,
        storeOrLocation: json['store_or_location'] as String?,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'authority': authority,
        'product_name': productName,
        'summary': summary,
        'created_at_iso': createdAtIso,
        'inspection_id': inspectionId,
        'fssai_license': fssaiLicense,
        'batch_or_date': batchOrDate,
        'store_or_location': storeOrLocation,
      };
}
