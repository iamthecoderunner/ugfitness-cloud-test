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
        'reporting': {'reader': true, 'sensor': true},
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
    expect(find.text('Gym Overview'), findsOneWidget);
    expect(find.text('Staff sign in'), findsOneWidget);
    expect(find.text('Estimated occupancy'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Relative humidity'), 160);
    expect(find.text('62.0 %'), findsOneWidget);
    final scroll = tester
        .state<ScrollableState>(find.byType(Scrollable).first)
        .position;
    scroll.jumpTo(scroll.minScrollExtent);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Staff sign in').hitTestable());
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
    expect(find.text('Device Status'), findsNothing);
    expect(find.text('Staff Dashboard'), findsNothing);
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
      expect(find.text('Connection interrupted'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.textContaining('Last reported sample'),
        120,
      );
      expect(find.textContaining('Last reported sample'), findsOneWidget);
      expect(find.text('25.0 °C'), findsOneWidget);
      offline = false;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.text('Connected'), -120);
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
    expect(
      find.text('Ask the front desk about available workout areas.'),
      findsOneWidget,
    );

    offline = true;
    await tester.tap(find.byTooltip('Refresh now'));
    await tester.pumpAndSettle();
    expect(find.text('High'), findsOneWidget);
    expect(
      find.textContaining('Last reported count and level'),
      findsOneWidget,
    );
    expect(
      find.text('Ask the front desk about available workout areas.'),
      findsNothing,
    );
    expect(find.text('Last reported'), findsNWidgets(2));
    expect(
      find.textContaining('Ask staff for current indoor conditions.'),
      findsOneWidget,
    );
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

  testWidgets(
    'connected staff readings are advisory only while sensor reporting and freshness agree',
    (tester) async {
      tester.view.physicalSize = const Size(390, 1050);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var reader = 'ONLINE';
      var sensor = 'ONLINE';
      var age = 8;
      final api = MonitorApi(
        Uri.parse('https://fixture.example'),
        client: MockClient((request) async {
          if (request.url.path == '/api/floor')
            return floor(crowd: 'High', sampleAge: age);
          final payload = switch (request.url.path) {
            '/api/auth/login' => {
              'token': 'synthetic',
              'user': {'full_name': 'Fixture Staff'},
            },
            '/api/nodes' => {
              'nodes': [
                {'node_code': 'RFID-01', 'node_status': reader},
                {'node_code': 'COMFORT-01', 'node_status': sensor},
              ],
            },
            '/api/comfort/latest' => {
              'temperature_c': 31.6,
              'humidity': 70,
              'sample_age_seconds': age,
              'advisory_thresholds': {
                'temperature_c': 30.25,
                'humidity_percent': 75,
              },
            },
            _ => throw StateError('Unexpected route'),
          };
          return http.Response(jsonEncode(payload), 200);
        }),
      );
      await tester.pumpWidget(MonitorApp(api: api));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Staff sign in'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextField).at(0), 'staff');
      await tester.enterText(
        find.byType(TextField).at(1),
        'synthetic password',
      );
      await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
      await tester.pumpAndSettle();
      final interpretation = find.textContaining(
        'Temperature at or above the 30.25 °C advisory',
      );
      expect(interpretation, findsOneWidget);
      expect(
        find.textContaining('Check ventilation and verify the next reading'),
        findsOneWidget,
      );
      expect(find.text('31.6 °C'), findsOneWidget);

      reader = 'OFFLINE';
      sensor = 'STALE';
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.text('Connected'), findsOneWidget);
      expect(
        find.textContaining('The count may be incomplete'),
        findsOneWidget,
      );
      expect(
        find.textContaining('Current conditions unconfirmed'),
        findsOneWidget,
      );
      expect(find.text('31.6 °C'), findsOneWidget);
      expect(interpretation, findsNothing);

      sensor = 'ONLINE';
      age = 120;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Stale sample'), findsOneWidget);
      expect(interpretation, findsNothing);

      age = 8;
      reader = 'ONLINE';
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(interpretation, findsOneWidget);
      expect(find.textContaining('The count may be incomplete'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'staff layout shows real device status and clears it on session expiry',
    (tester) async {
      tester.view.physicalSize = const Size(390, 1050);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      var expired = false;
      var offline = false;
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
            if (offline) throw http.ClientException('Synthetic offline');
            return expired
                ? http.Response('{}', 401)
                : http.Response(
                    jsonEncode({
                      'nodes': [
                        {
                          'node_code': 'RFID-01',
                          'node_type': 'RFID',
                          'node_status': 'ONLINE',
                          'last_seen_at': DateTime.now()
                              .subtract(const Duration(seconds: 20))
                              .toUtc()
                              .toIso8601String(),
                        },
                        {
                          'node_code': 'COMFORT-01',
                          'node_type': 'COMFORT',
                          'node_status': 'STALE',
                        },
                        {
                          'node_code': 'RFID-02',
                          'node_type': 'RFID',
                          'node_status': 'DISABLED',
                        },
                      ],
                    }),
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
      await tester.enterText(
        find.byType(TextField).at(1),
        'synthetic password',
      );
      await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
      await tester.pumpAndSettle();
      expect(find.text('Staff Dashboard'), findsOneWidget);
      expect(find.text('1 of 2 online'), findsOneWidget);
      expect(find.text('RFID-01'), findsOneWidget);
      expect(find.text('Online'), findsOneWidget);
      expect(find.text('Environment Sensor'), findsOneWidget);
      expect(find.textContaining('Check power and Wi-Fi'), findsOneWidget);
      expect(find.text('Membership Card Reader'), findsNWidgets(2));
      expect(
        find.textContaining(RegExp(r'Last seen \d+ sec ago')),
        findsOneWidget,
      );
      expect(
        tester.getTopLeft(find.text('Device Status')).dy,
        lessThan(tester.getTopLeft(find.text('Indoor Conditions')).dy),
      );

      offline = true;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.text('Last reported device status'), findsOneWidget);
      expect(find.text('1 of 2 online'), findsOneWidget);
      expect(find.textContaining('Check power and Wi-Fi'), findsNothing);

      offline = false;
      expired = true;
      await tester.tap(find.byTooltip('Refresh now'));
      await tester.pumpAndSettle();
      expect(find.text('Staff session ended. Sign in again.'), findsOneWidget);
      expect(find.text('RFID-01'), findsNothing);
      expect(find.text('Gym Overview'), findsOneWidget);
      expect(find.text('Device Status'), findsNothing);
    },
  );
}
