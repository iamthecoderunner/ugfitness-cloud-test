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

  String get kind => (nodeType ?? code.split('-').first).toUpperCase();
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
    this.readerReporting,
    this.sensorReporting,
    this.temperatureAdvisory,
    this.humidityAdvisory,
  });

  factory FacilitySnapshot.fromJson(
    Map<String, dynamic> json,
    DateTime receivedAt, {
    List<DeviceStatus>? devices,
    Map<String, dynamic>? staffComfort,
  }) {
    final people = json['people'];
    final crowd = json['crowd'];
    if (people is! int ||
        people < 0 ||
        crowd is! String ||
        !const {'low', 'moderate', 'high'}.contains(crowd.toLowerCase())) {
      throw const FormatException('Invalid facility reading');
    }
    final reporting = json['reporting'];
    final readers = devices?.where(
      (node) => node.kind == 'RFID' && node.status.toUpperCase() != 'DISABLED',
    );
    final comfort = staffComfort?.containsKey('temperature_c') == true
        ? staffComfort
        : null;
    final thresholds = comfort?['advisory_thresholds'];
    return FacilitySnapshot(
      people: people,
      crowd: crowd,
      celsius: _measurement(
        comfort == null ? json['celsius'] : comfort['temperature_c'],
        -20,
        80,
      ),
      humidity: _measurement(
        comfort == null ? json['humidity'] : comfort['humidity'],
        0,
        100,
      ),
      receivedAt: receivedAt,
      sampleAge: _sampleAge(comfort ?? json, receivedAt),
      devices: List.unmodifiable(devices ?? const []),
      readerReporting: readers == null
          ? _reportingFlag(reporting, 'reader')
          : readers.isNotEmpty &&
                readers.every((node) => node.status.toUpperCase() == 'ONLINE'),
      sensorReporting: devices == null
          ? _reportingFlag(reporting, 'sensor')
          : devices.any(
              (node) =>
                  node.code == 'COMFORT-01' &&
                  node.status.toUpperCase() == 'ONLINE',
            ),
      temperatureAdvisory: _advisory(thresholds, 'temperature_c'),
      humidityAdvisory: _advisory(thresholds, 'humidity_percent'),
    );
  }

  final int people;
  final String crowd;
  final double? celsius;
  final double? humidity;
  final DateTime receivedAt;
  final Duration? sampleAge;
  final List<DeviceStatus> devices;
  final bool? readerReporting;
  final bool? sensorReporting;
  final double? temperatureAdvisory;
  final double? humidityAdvisory;

  Duration? ageAt(DateTime now) {
    final age = sampleAge;
    if (age == null) return null;
    final elapsed = now.difference(receivedAt);
    return age + (elapsed.isNegative ? Duration.zero : elapsed);
  }

  bool hasStaleSample(DateTime now) =>
      (ageAt(now) ?? Duration.zero) >= const Duration(minutes: 1);

  static bool? _reportingFlag(Object? reporting, String key) {
    final value = reporting is Map<String, dynamic> ? reporting[key] : null;
    return value is bool ? value : null;
  }

  static double? _advisory(Object? thresholds, String key) {
    final value = thresholds is Map<String, dynamic> ? thresholds[key] : null;
    return value is num && value.isFinite ? value.toDouble() : null;
  }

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
    Future<Map<String, dynamic>?> staffRequest(
      String path, {
      bool optional = false,
    }) async {
      try {
        return await _request(path, staff: staff);
      } on MonitorFailure catch (failure) {
        if (failure.sessionEnded) expiredStaff = failure;
        if (optional && !failure.sessionEnded) return null;
        rethrow;
      }
    }

    try {
      final results = await Future.wait<Map<String, dynamic>?>([
        _request('/api/floor?view=remote&context=1'),
        if (staff != null) staffRequest('/api/nodes'),
        if (staff != null) staffRequest('/api/comfort/latest', optional: true),
      ]);
      final devices = staff == null
          ? null
          : (results[1]!['nodes'] as List<dynamic>)
                .map(
                  (node) => DeviceStatus.fromJson(node as Map<String, dynamic>),
                )
                .toList();
      return FacilitySnapshot.fromJson(
        results.first!,
        DateTime.now(),
        devices: devices,
        staffComfort: staff == null ? null : results[2],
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
      if (form != null && response.statusCode == 429) {
        throw const MonitorFailure(
          'Too many sign-in attempts. Wait a few minutes and try again.',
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
