import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ugfitness_monitor/main.dart';
import 'package:ugfitness_monitor/monitor_api.dart';

http.Response floor({String crowd = 'Low', int sampleAge = 120}) =>
    http.Response(
      jsonEncode({
        'people': 1,
        'crowd': crowd,
        'celsius': 25,
        'humidity': 62,
        'sample_age_seconds': sampleAge,
        'feedback': 'Private entrance detail',
      }),
      200,
    );

void main() {
  testWidgets('compact large-text layout keeps monitoring and sign-in usable', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 620);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.6;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final api = MonitorApi(
      Uri.parse('https://fixture.example'),
      client: MockClient((_) async => floor()),
    );
    await tester.pumpWidget(MonitorApp(api: api));
    await tester.pumpAndSettle();
    expect(find.text('UG Monitor'), findsOneWidget);
    expect(find.text('Estimated occupancy'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Relative humidity'), 160);
    expect(find.text('62.0 %'), findsOneWidget);
    await tester.tap(find.byTooltip('Staff sign in'));
    await tester.pumpAndSettle();
    expect(find.byType(TextField), findsNWidgets(2));
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(
      find.text('Enter your staff username and password.'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });

  testWidgets('member actions have Android touch targets and no debug label', (
    tester,
  ) async {
    final api = MonitorApi(
      Uri.parse('https://fixture.example'),
      client: MockClient((_) async => floor()),
    );
    await tester.pumpWidget(MonitorApp(api: api));
    await tester.pumpAndSettle();
    expect(find.byType(Banner), findsNothing);
    for (final action in ['Refresh now', 'Staff sign in']) {
      final target = tester.getSize(find.byTooltip(action));
      expect(target.width, greaterThanOrEqualTo(48));
      expect(target.height, greaterThanOrEqualTo(48));
    }
    expect(find.text('IoT devices'), findsNothing);
  });

  testWidgets(
    'renders data, reports stale samples and recovers after a failed refresh',
    (tester) async {
      var offline = false;
      final api = MonitorApi(
        Uri.parse('https://fixture.example'),
        client: MockClient((_) async {
          if (offline) throw http.ClientException('Synthetic offline');
          return floor();
        }),
      );
      await tester.pumpWidget(MonitorApp(api: api));
      await tester.pumpAndSettle();
      expect(find.text('Estimated occupancy'), findsOneWidget);
      expect(find.text('25.0 °C'), findsOneWidget);
      expect(find.textContaining('Stale sample'), findsOneWidget);
      expect(find.text('Private entrance detail'), findsNothing);
      offline = true;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Stale data'), findsOneWidget);
      expect(find.text('25.0 °C'), findsOneWidget);
      offline = false;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Connected'), findsOneWidget);
    },
  );

  testWidgets('crowd advisory distinguishes current and retained readings', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 915);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var crowd = 'Moderate';
    var offline = false;
    final api = MonitorApi(
      Uri.parse('https://fixture.example'),
      client: MockClient((_) async {
        if (offline) throw http.ClientException('Synthetic offline');
        return floor(crowd: crowd, sampleAge: 10);
      }),
    );
    await tester.pumpWidget(MonitorApp(api: api));
    await tester.pumpAndSettle();
    expect(find.text('Moderate'), findsOneWidget);
    expect(find.text('Stale'), findsNothing);

    crowd = 'High';
    await tester.tap(find.byTooltip('Refresh now'));
    await tester.pumpAndSettle();
    expect(find.text('High'), findsOneWidget);
    expect(find.text('Consider visiting at a quieter time.'), findsOneWidget);

    offline = true;
    await tester.tap(find.byTooltip('Refresh now'));
    await tester.pumpAndSettle();
    expect(find.text('High'), findsOneWidget);
    expect(find.text('Last reported advisory'), findsOneWidget);
    expect(find.text('Consider visiting at a quieter time.'), findsNothing);
    expect(find.text('Stale'), findsNWidgets(2));
    expect(tester.takeException(), isNull);
  });

  testWidgets('does not overlap refreshes and pauses outside the foreground', (
    tester,
  ) async {
    var calls = 0;
    final first = Completer<http.Response>();
    final api = MonitorApi(
      Uri.parse('https://fixture.example'),
      client: MockClient((_) async {
        calls++;
        return calls == 1 ? first.future : floor();
      }),
    );
    await tester.pumpWidget(
      MonitorApp(api: api, refreshInterval: const Duration(seconds: 1)),
    );
    await tester.pump(const Duration(seconds: 3));
    expect(calls, 1);
    first.complete(floor());
    await tester.pumpAndSettle();
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump(const Duration(seconds: 3));
    expect(calls, 1);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pumpAndSettle();
    expect(calls, 2);
  });

  testWidgets('clears protected device data when a staff session expires', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(390, 1050);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var expired = false;
    final api = MonitorApi(
      Uri.parse('https://fixture.example'),
      client: MockClient((request) async {
        if (request.url.path == '/api/auth/login') {
          return http.Response(
            '{"token":"synthetic","user":{"full_name":"Fixture Staff"}}',
            200,
          );
        }
        if (request.url.path == '/api/nodes') {
          return expired
              ? http.Response('{}', 401)
              : http.Response(
                  '{"nodes":[{"node_code":"RFID-01","node_status":"ONLINE"}]}',
                  200,
                );
        }
        return floor();
      }),
    );
    await tester.pumpWidget(MonitorApp(api: api));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Staff sign in'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'staff');
    await tester.enterText(find.byType(TextField).at(1), 'synthetic password');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.text('RFID-01'), findsOneWidget);
    expect(find.text('ONLINE'), findsOneWidget);
    expired = true;
    await tester.tap(find.byTooltip('Refresh now'));
    await tester.pumpAndSettle();
    expect(find.text('Staff session ended. Sign in again.'), findsOneWidget);
    expect(find.text('RFID-01'), findsNothing);
    expect(find.text('Gym floor'), findsOneWidget);
  });
}
