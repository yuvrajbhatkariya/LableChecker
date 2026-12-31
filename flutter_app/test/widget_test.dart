import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:label_compliance_scanner/main.dart';

void main() {
  testWidgets('Home dashboard renders modern grid, highlights, and bottom nav',
      (WidgetTester tester) async {
    await tester.pumpWidget(
      const ProviderScope(
        child: LabelComplianceApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('LabelCompliance'), findsOneWidget);
    expect(find.text('Scan (3–6 Photos)'), findsOneWidget);
    expect(find.text('Allergy Profile'), findsOneWidget);
    expect(find.text('Home'), findsOneWidget);
    expect(find.text('History'), findsOneWidget);
    expect(find.text('Guide'), findsOneWidget);
    expect(find.text('Profile'), findsOneWidget);
  });
}
