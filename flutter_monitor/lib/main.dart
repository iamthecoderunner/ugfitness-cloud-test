import 'dart:async';

import 'package:flutter/material.dart';

import 'monitor_api.dart';

void main() {
  const endpoint = String.fromEnvironment(
    'UG_API_URL',
    defaultValue: defaultApiUrl,
  );
  runApp(MonitorApp(api: MonitorApi(Uri.parse(endpoint))));
}

class MonitorApp extends StatelessWidget {
  const MonitorApp({
    super.key,
    required this.api,
    this.refreshInterval = const Duration(seconds: 15),
  });

  final MonitorApi api;
  final Duration refreshInterval;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'UG Fitness Monitor',
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff12443a)),
      scaffoldBackgroundColor: const Color(0xfff0f4ef),
      useMaterial3: true,
    ),
    home: MonitorPage(api: api, refreshInterval: refreshInterval),
  );
}

class MonitorPage extends StatefulWidget {
  const MonitorPage({
    super.key,
    required this.api,
    required this.refreshInterval,
  });

  final MonitorApi api;
  final Duration refreshInterval;

  @override
  State<MonitorPage> createState() => _MonitorPageState();
}

class _MonitorPageState extends State<MonitorPage> with WidgetsBindingObserver {
  FacilitySnapshot? _snapshot;
  StaffSession? _staff;
  Timer? _timer;
  Future<void>? _inFlight;
  String? _failure;
  String? _staffNotice;
  bool _foreground = true;
  bool _refreshing = false;
  int _generation = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _startUpdates();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final foreground = state == AppLifecycleState.resumed;
    if (_foreground == foreground) return;
    _foreground = foreground;
    _generation++;
    _timer?.cancel();
    if (foreground) _startUpdates();
  }

  void _startUpdates() {
    _timer = Timer.periodic(
      widget.refreshInterval,
      (_) => unawaited(_refresh()),
    );
    unawaited(_refreshAfterCurrent());
  }

  Future<void> _refreshAfterCurrent() async {
    await _inFlight;
    if (mounted && _foreground) await _refresh();
  }

  Future<void> _refresh() {
    if (!_foreground) return Future.value();
    return _inFlight ??= _fetch().whenComplete(() => _inFlight = null);
  }

  Future<void> _fetch() async {
    final generation = _generation;
    setState(() => _refreshing = true);
    try {
      final result = await widget.api.refresh(staff: _staff);
      if (!mounted || generation != _generation) return;
      setState(() {
        _snapshot = result;
        _failure = null;
      });
    } on MonitorFailure catch (failure) {
      if (!mounted || generation != _generation) return;
      if (failure.sessionEnded) {
        _setStaff(null, notice: failure.message);
      } else {
        setState(() => _failure = failure.message);
      }
    } finally {
      if (mounted && generation == _generation)
        setState(() => _refreshing = false);
    }
  }

  void _setStaff(StaffSession? staff, {String? notice}) {
    setState(() {
      _generation++;
      _staff = staff;
      _staffNotice = notice;
      _snapshot = null;
      _failure = null;
      _refreshing = true;
    });
    unawaited(_refreshAfterCurrent());
  }

  Future<void> _signIn() async {
    final session = await showDialog<StaffSession>(
      context: context,
      builder: (_) => _StaffSignIn(api: widget.api),
    );
    if (mounted && session != null) _setStaff(session);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    widget.api.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final snapshot = _snapshot;
    final now = DateTime.now();
    final disconnected = _failure != null;
    final oldData =
        snapshot != null &&
        now.difference(snapshot.receivedAt) >= const Duration(minutes: 1);
    final colors = Theme.of(context).colorScheme;
    final String connection;
    if (snapshot == null) {
      connection = disconnected
          ? 'Connection unavailable'
          : 'Connecting to the gym';
    } else if (disconnected || oldData) {
      connection =
          'Stale data · Last updated ${_ageLabel(now.difference(snapshot.receivedAt))}';
    } else {
      connection =
          'Connected · Updated ${_ageLabel(now.difference(snapshot.receivedAt))}';
    }
    return Scaffold(
      appBar: AppBar(
        title: const Text('UG Fitness Monitor'),
        actions: [
          IconButton(
            onPressed: _refreshing ? null : _refresh,
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh now',
          ),
          IconButton(
            onPressed: _staff == null ? _signIn : () => _setStaff(null),
            icon: Icon(
              _staff == null ? Icons.manage_accounts_outlined : Icons.logout,
            ),
            tooltip: _staff == null ? 'Staff sign in' : 'Staff sign out',
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (_refreshing)
              const LinearProgressIndicator(
                semanticsLabel: 'Refreshing facility data',
              ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _refresh,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
                  children: [
                    Text(
                      _staff == null ? 'Gym floor' : 'Staff monitoring',
                      style: Theme.of(context).textTheme.headlineMedium,
                    ),
                    if (_staff case final session?)
                      Text('Signed in as ${session.name}'),
                    const SizedBox(height: 12),
                    Semantics(
                      liveRegion: true,
                      child: _Notice(
                        text: connection,
                        icon: disconnected || oldData
                            ? Icons.cloud_off_outlined
                            : Icons.sync,
                        background: disconnected || oldData
                            ? colors.errorContainer
                            : colors.secondaryContainer,
                        foreground: disconnected || oldData
                            ? colors.onErrorContainer
                            : colors.onSecondaryContainer,
                      ),
                    ),
                    if (_failure case final message?)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(
                          message,
                          style: TextStyle(color: colors.error),
                        ),
                      ),
                    if (_staffNotice case final notice?)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: Text(
                          notice,
                          style: TextStyle(color: colors.error),
                        ),
                      ),
                    const SizedBox(height: 12),
                    _Metrics(snapshot: snapshot, now: now),
                    if (_staff != null && snapshot != null) ...[
                      const SizedBox(height: 16),
                      Text(
                        'IoT devices',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      if (snapshot.devices.isEmpty)
                        const Text('No devices reported.'),
                      for (final device in snapshot.devices)
                        _DeviceTile(device: device),
                    ],
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

String _ageLabel(Duration age) {
  if (age.inSeconds < 60) return 'less than a minute ago';
  if (age.inMinutes < 60) return '${age.inMinutes} min ago';
  if (age.inHours < 24) return '${age.inHours} h ago';
  return '${age.inDays} d ago';
}

class _Metrics extends StatelessWidget {
  const _Metrics({required this.snapshot, required this.now});

  final FacilitySnapshot? snapshot;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final sampleAge = snapshot?.ageAt(now);
    final sampleText = sampleAge == null
        ? (snapshot?.celsius == null && snapshot?.humidity == null
              ? 'No sensor reading yet'
              : 'Sample age unavailable')
        : '${snapshot!.hasStaleSample(now) ? 'Stale sample' : 'Sample'} · ${_ageLabel(sampleAge)}';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _Metric(
          title: 'Estimated occupancy',
          value: snapshot?.people.toString() ?? '—',
          detail: 'People currently checked in',
          primary: true,
        ),
        _Metric(
          title: 'Crowd advisory',
          value: snapshot?.crowd ?? '—',
          detail: 'Operational crowd level',
        ),
        LayoutBuilder(
          builder: (context, constraints) {
            final columns =
                constraints.maxWidth >= 320 &&
                MediaQuery.textScalerOf(context).scale(16) <= 23;
            final width = columns
                ? (constraints.maxWidth - 8) / 2
                : constraints.maxWidth;
            return Wrap(
              spacing: 8,
              children: [
                SizedBox(
                  width: width,
                  child: _Metric(
                    title: 'Temperature',
                    value: _reading(snapshot?.celsius, '°C'),
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _Metric(
                    title: 'Relative humidity',
                    value: _reading(snapshot?.humidity, '%'),
                  ),
                ),
              ],
            );
          },
        ),
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 4),
          child: Text(
            sampleText,
            style: Theme.of(context).textTheme.bodyMedium,
          ),
        ),
      ],
    );
  }

  String _reading(double? value, String unit) =>
      value == null ? '—' : '${value.toStringAsFixed(1)} $unit';
}

class _Metric extends StatelessWidget {
  const _Metric({
    required this.title,
    required this.value,
    this.detail,
    this.primary = false,
  });

  final String title;
  final String value;
  final String? detail;
  final bool primary;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = primary
        ? theme.colorScheme.primary
        : theme.colorScheme.surface;
    final text = primary
        ? theme.colorScheme.onPrimary
        : theme.colorScheme.onSurface;
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      color: color,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: theme.textTheme.titleSmall?.copyWith(color: text),
            ),
            const SizedBox(height: 4),
            Text(
              value,
              style: theme.textTheme.headlineMedium?.copyWith(
                color: text,
                fontWeight: FontWeight.w700,
              ),
            ),
            if (detail case final info?)
              Text(info, style: TextStyle(color: text)),
          ],
        ),
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({
    required this.text,
    required this.icon,
    required this.background,
    required this.foreground,
  });

  final String text;
  final IconData icon;
  final Color background;
  final Color foreground;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: background,
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      children: [
        Icon(icon, color: foreground),
        const SizedBox(width: 10),
        Expanded(
          child: Text(text, style: TextStyle(color: foreground)),
        ),
      ],
    ),
  );
}

class _DeviceTile extends StatelessWidget {
  const _DeviceTile({required this.device});

  final DeviceStatus device;

  @override
  Widget build(BuildContext context) {
    final seen = device.lastSeen?.toLocal();
    final localizations = MaterialLocalizations.of(context);
    final time = seen == null
        ? 'No heartbeat received'
        : 'Last seen ${localizations.formatShortDate(seen)} ${TimeOfDay.fromDateTime(seen).format(context)}';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${device.code} · ${device.status}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            if (device.location.isNotEmpty) Text(device.location),
            Text(time),
          ],
        ),
      ),
    );
  }
}

class _StaffSignIn extends StatefulWidget {
  const _StaffSignIn({required this.api});

  final MonitorApi api;

  @override
  State<_StaffSignIn> createState() => _StaffSignInState();
}

class _StaffSignInState extends State<_StaffSignIn> {
  final _username = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;

  Future<void> _submit() async {
    if (_busy) return;
    final username = _username.text.trim();
    final password = _password.text;
    if (username.isEmpty || password.isEmpty) {
      setState(() => _error = 'Enter your staff username and password.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final session = await widget.api.signIn(username, password);
      if (mounted) Navigator.of(context).pop(session);
    } on MonitorFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Staff sign in'),
    content: SingleChildScrollView(
      child: AutofillGroup(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: _username,
              autofillHints: const [AutofillHints.username],
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(labelText: 'Username'),
            ),
            TextField(
              controller: _password,
              obscureText: true,
              autofillHints: const [AutofillHints.password],
              onSubmitted: (_) => _submit(),
              decoration: const InputDecoration(labelText: 'Password'),
            ),
            if (_error case final message?)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Semantics(
                  liveRegion: true,
                  child: Text(
                    message,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.of(context).pop(),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: _busy ? null : _submit,
        child: Text(_busy ? 'Signing in…' : 'Sign in'),
      ),
    ],
  );

  @override
  void dispose() {
    _username.dispose();
    _password.dispose();
    super.dispose();
  }
}
