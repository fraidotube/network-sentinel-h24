import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:network_sentinel/main.dart';

void main() {
  testWidgets('App opens the configuration screen without saved API access',
      (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues(<String, Object>{});

    const channel = MethodChannel('it.fraido.network_sentinel/wireguard');
    final messenger = TestDefaultBinaryMessengerBinding
        .instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (MethodCall call) async {
      if (call.method == 'status') return 'down';
      return null;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));

    await tester.pumpWidget(const NetworkSentinelApp());
    await tester.pump();

    expect(find.byType(MaterialApp), findsOneWidget);
    expect(find.text('Configurazione necessaria'), findsOneWidget);

    await tester.pumpWidget(const SizedBox.shrink());
  });
}
