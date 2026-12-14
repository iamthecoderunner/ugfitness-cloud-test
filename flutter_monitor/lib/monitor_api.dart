import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

const defaultApiUrl =
    'https://ugfitness-capstone-api-bmghfufsejfbcvfc.japaneast-01.azurewebsites.net';

final class MonitorFailure implements Exception {
  const MonitorFailure(this.message, {this.sessionEnded = false});

  final String message;
  final bool sessionEnded;
}

final class StaffSession {
  const StaffSession(this.name, this._token);

  final String name;
  final String _token;
}

final class DeviceStatus {
  const DeviceStatus(
    this.code,
    this.location,
    this.status,
    this.lastSeen, {
    this.nodeType,
  });

  factory DeviceStatus.fromJson(Map<String, dynamic> json) => DeviceStatus(
    json['node_code'] as String,
    json['location'] as String? ?? '',
    json['node_status'] as String,
    DateTime.tryParse(json['last_seen_at'] as String? ?? ''),
    nodeType: json['node_type'] is String ? json['node_type'] as String : null,
  );

  final String code;
  final String location;
  final String status;
  final DateTime? lastSeen;
  final String? nodeType;
}

final class FacilitySnapshot {
  const FacilitySnapshot({
    required this.people,
    required this.crowd,
    required this.celsius,
    required this.humidity,
    required this.receivedAt,
    required this.sampleAge,
    required this.devices,
  });

  factory FacilitySnapshot.fromJson(
    Map<String, dynamic> json,
    DateTime receivedAt, {
    List<DeviceStatus> devices = const [],
  }) {
    final people = json['people'];
    final crowd = json['crowd'];
    if (people is! int ||
        people < 0 ||
        crowd is! String ||
        !const {'low', 'moderate', 'high'}.contains(crowd.toLowerCase())) {
      throw const FormatException('Invalid facility reading');
    }
    return FacilitySnapshot(
      people: people,
      crowd: crowd,
      celsius: _measurement(json['celsius'], -20, 80),
      humidity: _measurement(json['humidity'], 0, 100),
      receivedAt: receivedAt,
      sampleAge: _sampleAge(json, receivedAt),
      devices: List.unmodifiable(devices),
    );
  }

  final int people;
  final String crowd;
  final double? celsius;
  final double? humidity;
  final DateTime receivedAt;
  final Duration? sampleAge;
  final List<DeviceStatus> devices;

  Duration? ageAt(DateTime now) {
    final age = sampleAge;
    if (age == null) return null;
    final elapsed = now.difference(receivedAt);
    return age + (elapsed.isNegative ? Duration.zero : elapsed);
  }

  bool hasStaleSample(DateTime now) =>
      (ageAt(now) ?? Duration.zero) >= const Duration(minutes: 1);

  static double? _measurement(Object? value, num minimum, num maximum) {
    if (value == null) return null;
    if (value is! num ||
        !value.isFinite ||
        value < minimum ||
        value > maximum) {
      throw const FormatException('Measurement out of range');
    }
    return value.toDouble();
  }

  static Duration? _sampleAge(Map<String, dynamic> json, DateTime receivedAt) {
    final seconds = json['sample_age_seconds'];
    if (seconds is int && seconds >= 0) return Duration(seconds: seconds);
    final recorded = json['recorded_at'];
    final stamp = recorded is String ? DateTime.tryParse(recorded) : null;
    if (stamp != null) {
      final age = receivedAt.difference(stamp);
      return age.isNegative ? Duration.zero : age;
    }
    // Older deployments expose only an elapsed-time label.
    final label = json['sample_label'];
    if (label == 'Sample received within the last minute') return Duration.zero;
    if (label is String) {
      final minutes = RegExp(r'^Last sample (\d+) min ago$').firstMatch(label);
      final value = int.tryParse(minutes?.group(1) ?? '');
      if (value != null) return Duration(minutes: value);
    }
    return null;
  }
}

final class MonitorApi {
  MonitorApi(
    Uri base, {
    http.Client? client,
    this.timeout = const Duration(seconds: 8),
  }) : _base = base,
       _client = client ?? http.Client() {
    if (base.scheme != 'https' ||
        base.host.isEmpty ||
        base.userInfo.isNotEmpty) {
      throw ArgumentError('The monitoring endpoint requires an HTTPS URL.');
    }
  }

  final Uri _base;
  final http.Client _client;
  final Duration timeout;

  Future<FacilitySnapshot> refresh({StaffSession? staff}) async {
    MonitorFailure? expiredStaff;
    try {
      final results = await Future.wait([
        _request('/api/floor?view=remote'),
        if (staff != null)
          _request('/api/nodes', staff: staff).onError<MonitorFailure>((
            failure,
            stack,
          ) {
            if (failure.sessionEnded) expiredStaff = failure;
            Error.throwWithStackTrace(failure, stack);
          }),
      ]);
      final devices = staff == null
          ? <DeviceStatus>[]
          : (results[1]['nodes'] as List<dynamic>)
                .map(
                  (node) => DeviceStatus.fromJson(node as Map<String, dynamic>),
                )
                .toList();
      return FacilitySnapshot.fromJson(
        results.first,
        DateTime.now(),
        devices: devices,
      );
    } on MonitorFailure catch (failure) {
      throw expiredStaff ?? failure;
    } on FormatException {
      throw const MonitorFailure('The facility response was incomplete.');
    } on TypeError {
      throw const MonitorFailure('The facility response was incomplete.');
    }
  }

  Future<StaffSession> signIn(String username, String password) async {
    final json = await _request(
      '/api/auth/login',
      form: {'username': username, 'password': password},
    );
    final token = json['token'];
    final user = json['user'];
    final name = user is Map<String, dynamic> ? user['full_name'] : null;
    if (token is! String || token.isEmpty || name is! String || name.isEmpty) {
      throw const MonitorFailure('The sign-in response was incomplete.');
    }
    return StaffSession(name, token);
  }

  Future<Map<String, dynamic>> _request(
    String path, {
    StaffSession? staff,
    Map<String, String>? form,
  }) async {
    final abort = Completer<void>();
    final timer = Timer(timeout, abort.complete);
    final request = http.AbortableRequest(
      form == null ? 'GET' : 'POST',
      _base.resolve(path),
      abortTrigger: abort.future,
    )..followRedirects = false;
    request.headers['Accept'] = 'application/json';
    if (staff != null)
      request.headers['Authorization'] = 'Bearer ${staff._token}';
    if (form != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(form);
    }
    try {
      final response = await _client
          .send(request)
          .then(http.Response.fromStream)
          .timeout(timeout);
      if (response.statusCode == 401) {
        throw staff == null
            ? const MonitorFailure('Sign in was unsuccessful.')
            : const MonitorFailure(
                'Staff session ended. Sign in again.',
                sessionEnded: true,
              );
      }
      if (response.statusCode != 200) {
        throw const MonitorFailure(
          'Facility service is temporarily unavailable.',
        );
      }
      final json = jsonDecode(utf8.decode(response.bodyBytes));
      if (json is! Map<String, dynamic>)
        throw const FormatException('Expected a JSON object');
      return json;
    } on http.RequestAbortedException {
      throw const MonitorFailure('The request timed out.');
    } on TimeoutException {
      if (!abort.isCompleted) abort.complete();
      throw const MonitorFailure('The request timed out.');
    } on http.ClientException {
      throw const MonitorFailure('Could not connect to the facility.');
    } on FormatException {
      throw const MonitorFailure('The facility response could not be read.');
    } finally {
      timer.cancel();
    }
  }

  void dispose() => _client.close();
}
