import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ugfitness_monitor/monitor_api.dart';

final base = Uri.parse('https://fixture.example');
const floorJson = {
  'people': 2,
  'crowd': 'Low',
  'celsius': 24.5,
  'humidity': 58,
  'sample_age_seconds': 75,
  'feedback': 'Entrance information is ignored',
  'member_name': 'Synthetic private value',
};

http.Response jsonResponse(Object body, [int status = 200]) =>
    http.Response(jsonEncode(body), status);

void main() {
  test('staff sign-in treats HTTP 429 as a temporary sign-in limit', () async {
    final api = MonitorApi(
      base,
      client: MockClient((request) async {
        expect(request.url.path, '/api/auth/login');
        return http.Response('', 429, headers: {'Retry-After': '300'});
      }),
    );
    addTearDown(api.dispose);
    await expectLater(
      api.signIn('staff', 'synthetic password'),
      throwsA(
        isA<MonitorFailure>()
            .having((error) => error.sessionEnded, 'session ended', false)
            .having(
              (error) => error.message,
              'sign-in feedback',
              contains('Wait a few minutes'),
            ),
      ),
    );
  });

  test(
    'public refresh only requests the privacy-limited remote view',
    () async {
      final api = MonitorApi(
        base,
        client: MockClient((request) async {
          expect(request.url.path, '/api/floor');
          expect(request.url.queryParameters['view'], 'remote');
          expect(request.url.queryParameters['context'], '1');
          expect(request.headers['Authorization'], isNull);
          return jsonResponse(floorJson);
        }),
      );
      addTearDown(api.dispose);
      final view = await api.refresh();
      expect(view.people, 2);
      expect(view.celsius, 24.5);
      expect(view.humidity, 58);
      expect(view.devices, isEmpty);
      expect(view.readerReporting, isNull);
      expect(view.temperatureAdvisory, isNull);
      expect(view.hasStaleSample(view.receivedAt), isTrue);
    },
  );

  test(
    'supports older floor sample labels and rejects invalid measurements',
    () {
      final now = DateTime.utc(2026, 12, 11, 6);
      final legacy = FacilitySnapshot.fromJson({
        'people': 0,
        'crowd': 'Low',
        'sample_label': 'Last sample 7 min ago',
      }, now);
      expect(
        legacy.ageAt(now.add(const Duration(seconds: 7))),
        const Duration(minutes: 7, seconds: 7),
      );
      expect(legacy.celsius, isNull);
      expect(
        () => FacilitySnapshot.fromJson({...floorJson, 'humidity': 101}, now),
        throwsFormatException,
      );
    },
  );

  test(
    'scopes the staff token to private requests and uses the advisory sample',
    () async {
      var deny = false;
      var legacy = false;
      final api = MonitorApi(
        base,
        client: MockClient((request) async {
          if (request.url.path == '/api/auth/login') {
            expect(request.headers['Authorization'], isNull);
            return jsonResponse({
              'token': 'fixture-token',
              'user': {'full_name': 'Synthetic Staff'},
            });
          }
          if (request.url.path == '/api/floor') {
            expect(request.headers['Authorization'], isNull);
            return jsonResponse(floorJson);
          }
          expect(request.headers['Authorization'], 'Bearer fixture-token');
          if (request.url.path == '/api/comfort/latest') {
            if (deny) return jsonResponse({}, 401);
            if (legacy) return jsonResponse({}, 404);
            return jsonResponse({
              'temperature_c': 31.6,
              'humidity': 70,
              'sample_age_seconds': 8,
              'advisory_thresholds': {
                'temperature_c': 30.25,
                'humidity_percent': 75,
              },
            });
          }
          expect(request.url.path, '/api/nodes');
          return jsonResponse({
            'nodes': [
              {'node_code': 'RFID-01', 'node_status': 'ONLINE'},
              {'node_code': 'COMFORT-01', 'node_status': 'ONLINE'},
            ],
          });
        }),
      );
      addTearDown(api.dispose);
      final staff = await api.signIn('staff', 'synthetic password');
      final view = await api.refresh(staff: staff);
      expect(view.devices.first.code, 'RFID-01');
      expect(view.readerReporting, isTrue);
      expect(view.sensorReporting, isTrue);
      expect(view.celsius, 31.6);
      expect(view.temperatureAdvisory, 30.25);
      expect(view.humidityAdvisory, 75);
      expect(view.hasStaleSample(view.receivedAt), isFalse);
      legacy = true;
      final fallback = await api.refresh(staff: staff);
      expect(fallback.celsius, 24.5);
      expect(fallback.temperatureAdvisory, isNull);
      deny = true;
      await expectLater(
        api.refresh(staff: staff),
        throwsA(
          isA<MonitorFailure>().having(
            (e) => e.sessionEnded,
            'session ended',
            true,
          ),
        ),
      );
    },
  );

  test(
    'a failed public request cannot hide an expired staff session',
    () async {
      final nodes = Completer<http.Response>();
      final api = MonitorApi(
        base,
        client: MockClient(
          (request) async => switch (request.url.path) {
            '/api/auth/login' => jsonResponse({
              'token': 'fixture-token',
              'user': {'full_name': 'Synthetic Staff'},
            }),
            '/api/nodes' => await nodes.future,
            _ => jsonResponse({}, 503),
          },
        ),
      );
      addTearDown(api.dispose);
      final staff = await api.signIn('staff', 'synthetic password');
      final expected = expectLater(
        api.refresh(staff: staff),
        throwsA(
          isA<MonitorFailure>().having(
            (e) => e.sessionEnded,
            'session ended',
            true,
          ),
        ),
      );
      await Future<void>.delayed(Duration.zero);
      nodes.complete(jsonResponse({}, 401));
      await expected;
    },
  );

  test('requires HTTPS and refuses redirects', () async {
    expect(
      () => MonitorApi(Uri.parse('http://fixture.example')),
      throwsArgumentError,
    );
    final api = MonitorApi(
      base,
      client: MockClient((request) async {
        expect(request.followRedirects, isFalse);
        return http.Response(
          '',
          302,
          headers: {'location': 'http://elsewhere.example'},
        );
      }),
    );
    addTearDown(api.dispose);
    await expectLater(api.refresh(), throwsA(isA<MonitorFailure>()));
  });

  test(
    'reports timed out and failed requests without returning stale values',
    () async {
      final gate = Completer<http.Response>();
      final api = MonitorApi(
        base,
        timeout: const Duration(milliseconds: 30),
        client: MockClient((_) => gate.future),
      );
      addTearDown(api.dispose);
      await expectLater(
        api.refresh(),
        throwsA(
          isA<MonitorFailure>().having(
            (e) => e.message,
            'message',
            contains('timed out'),
          ),
        ),
      );
      gate.complete(jsonResponse(floorJson));
      final offline = MonitorApi(
        base,
        client: MockClient((_) async {
          throw http.ClientException('Synthetic network outage');
        }),
      );
      addTearDown(offline.dispose);
      await expectLater(
        offline.refresh(),
        throwsA(
          isA<MonitorFailure>().having(
            (e) => e.message,
            'message',
            contains('Could not connect'),
          ),
        ),
      );
    },
  );
}
