import 'dart:async';

import 'package:flutter/material.dart';

import 'monitor_api.dart';
import 'monitor_theme.dart';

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
    title: 'UG Monitor',
    debugShowCheckedModeBanner: false,
    theme: MonitorTokens.theme(),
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
    final retainedData = snapshot != null && (disconnected || oldData);
    final (status, icon, tone) = switch ((disconnected, oldData, snapshot)) {
      (true, _, _) => ('Disconnected', Icons.cloud_off, MonitorTokens.error),
      (_, true, _) => ('Stale data', Icons.schedule, MonitorTokens.warning),
      (_, _, null) => (
        'Connecting to the gym',
        Icons.sync,
        MonitorTokens.secondary,
      ),
      _ => ('Connected', Icons.check_circle_outline, MonitorTokens.success),
    };
    final updated = switch (snapshot) {
      null => null,
      final current =>
        '${disconnected ? 'Stale data · ' : ''}Updated ${_ageLabel(now.difference(current.receivedAt))}',
    };
    return Scaffold(
      appBar: AppBar(
        title: Text.rich(
          TextSpan(
            text: 'UG',
            style: const TextStyle(color: MonitorTokens.accent),
            children: const [
              TextSpan(
                text: ' Monitor',
                style: TextStyle(color: MonitorTokens.foreground),
              ),
            ],
          ),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800),
        ),
        actions: [
          IconButton(
            onPressed: _refreshing ? null : _refresh,
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh now',
          ),
          IconButton(
            onPressed: _staff == null ? _signIn : () => _setStaff(null),
            icon: Icon(_staff == null ? Icons.badge_outlined : Icons.logout),
            tooltip: _staff == null ? 'Staff sign in' : 'Staff sign out',
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            if (_refreshing)
              LinearProgressIndicator(
                minHeight: 2,
                value: MediaQuery.disableAnimationsOf(context) ? 1 : null,
                semanticsLabel: 'Refreshing facility data',
              ),
            Expanded(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(
                    maxWidth: MonitorTokens.maxContentWidth,
                  ),
                  child: RefreshIndicator(
                    onRefresh: _refresh,
                    child: ListView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.fromLTRB(16, 20, 16, 28),
                      children: [
                        Semantics(
                          header: true,
                          child: Text(
                            _staff == null ? 'Gym floor' : 'Staff monitoring',
                            style: Theme.of(context).textTheme.headlineMedium,
                          ),
                        ),
                        if (_staff case final session?)
                          Text(
                            'Signed in as ${session.name}',
                            style: MonitorTokens.label,
                          ),
                        const SizedBox(height: MonitorTokens.inset),
                        Semantics(
                          liveRegion: true,
                          child: _StatusLine(
                            status: status,
                            icon: icon,
                            tone: tone,
                            detail: _failure ?? updated,
                            timestamp: _failure == null ? null : updated,
                          ),
                        ),
                        if (_staffNotice case final notice?) ...[
                          const SizedBox(height: MonitorTokens.gap),
                          Semantics(
                            liveRegion: true,
                            child: _StatusLine(
                              status: notice,
                              icon: Icons.info_outline,
                              tone: MonitorTokens.warning,
                            ),
                          ),
                        ],
                        const SizedBox(height: MonitorTokens.sectionGap),
                        _OccupancyPanel(
                          snapshot: snapshot,
                          stale: retainedData,
                        ),
                        const SizedBox(height: MonitorTokens.sectionGap),
                        _EnvironmentReadings(
                          snapshot: snapshot,
                          now: now,
                          retainedData: retainedData,
                        ),
                        if (_staff != null && snapshot != null) ...[
                          const SizedBox(height: MonitorTokens.sectionGap),
                          const _SectionHeading('IoT devices'),
                          if (snapshot.devices.isEmpty)
                            const Text(
                              'No devices reported.',
                              style: MonitorTokens.label,
                            ),
                          for (final device in snapshot.devices) ...[
                            _DeviceTile(device: device),
                            const SizedBox(height: MonitorTokens.gap),
                          ],
                        ],
                      ],
                    ),
                  ),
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

class _SectionHeading extends StatelessWidget {
  const _SectionHeading(this.label);

  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: MonitorTokens.gap),
    child: Semantics(
      header: true,
      child: Text(label, style: Theme.of(context).textTheme.titleLarge),
    ),
  );
}

class _OccupancyPanel extends StatelessWidget {
  const _OccupancyPanel({required this.snapshot, required this.stale});

  final FacilitySnapshot? snapshot;
  final bool stale;

  @override
  Widget build(BuildContext context) {
    final crowd = snapshot?.crowd.toLowerCase();
    final (level, tone) = switch (crowd) {
      'low' => ('Low', MonitorTokens.success),
      'moderate' => ('Moderate', MonitorTokens.warning),
      'high' => ('High', MonitorTokens.error),
      _ => ('Unavailable', MonitorTokens.secondary),
    };
    final hint = stale
        ? 'Last reported advisory'
        : crowd == 'high'
        ? 'Consider visiting at a quieter time.'
        : null;
    return Container(
      decoration: BoxDecoration(
        color: MonitorTokens.elevated,
        borderRadius: MonitorTokens.radius,
        border: Border.all(color: MonitorTokens.border),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(color: MonitorTokens.accent, height: 3),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Estimated occupancy', style: MonitorTokens.label),
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: AlignmentDirectional.centerStart,
                  child: Text(
                    snapshot?.people.toString() ?? '—',
                    semanticsLabel: snapshot == null
                        ? 'No count available'
                        : null,
                    style: MonitorTokens.occupancy,
                  ),
                ),
                const Text(
                  'People currently checked in',
                  style: MonitorTokens.label,
                ),
              ],
            ),
          ),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 13),
            decoration: BoxDecoration(
              color: MonitorTokens.surface,
              border: Border(
                top: const BorderSide(color: MonitorTokens.border),
                left: BorderSide(color: tone, width: 3),
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Wrap(
                  spacing: MonitorTokens.inset,
                  runSpacing: MonitorTokens.gap,
                  alignment: WrapAlignment.spaceBetween,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    const Text('Crowd advisory', style: MonitorTokens.label),
                    DecoratedBox(
                      decoration: BoxDecoration(
                        color: MonitorTokens.elevated,
                        borderRadius: MonitorTokens.radius,
                        border: Border.all(color: tone),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 5,
                        ),
                        child: Text(
                          level,
                          style: MonitorTokens.label.copyWith(
                            color: tone,
                            fontSize: 16,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                if (hint != null) ...[
                  const SizedBox(height: MonitorTokens.gap),
                  Text(hint, style: MonitorTokens.label),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _EnvironmentReadings extends StatelessWidget {
  const _EnvironmentReadings({
    required this.snapshot,
    required this.now,
    required this.retainedData,
  });

  final FacilitySnapshot? snapshot;
  final DateTime now;
  final bool retainedData;

  @override
  Widget build(BuildContext context) {
    final age = snapshot?.ageAt(now);
    final stale = retainedData || (snapshot?.hasStaleSample(now) ?? false);
    final sample = age == null
        ? (snapshot == null
              ? 'Waiting for sensor readings'
              : snapshot?.celsius == null && snapshot?.humidity == null
              ? 'No sensor reading yet'
              : 'Sample age unavailable')
        : "${stale ? 'Stale sample' : 'Sample'} · ${_ageLabel(age)}";
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _SectionHeading('Environment'),
        LayoutBuilder(
          builder: (context, constraints) {
            final columns =
                constraints.maxWidth >= MonitorTokens.pairedMetricsMinWidth &&
                MediaQuery.textScalerOf(context).scale(16) <= 22;
            final width = columns
                ? (constraints.maxWidth - MonitorTokens.gap) / 2
                : constraints.maxWidth;
            return Wrap(
              spacing: MonitorTokens.gap,
              runSpacing: MonitorTokens.gap,
              children: [
                SizedBox(
                  width: width,
                  child: _ReadingTile(
                    label: 'Temperature',
                    value: snapshot?.celsius,
                    unit: '°C',
                    unavailableLabel: 'Temperature unavailable',
                    tone: MonitorTokens.temperature,
                    stale: stale,
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _ReadingTile(
                    label: 'Relative humidity',
                    value: snapshot?.humidity,
                    unit: '%',
                    unavailableLabel: 'Humidity unavailable',
                    tone: MonitorTokens.humidity,
                    stale: stale,
                  ),
                ),
              ],
            );
          },
        ),
        const SizedBox(height: MonitorTokens.gap),
        Text(
          sample,
          style: MonitorTokens.label.copyWith(
            color: stale ? MonitorTokens.warning : MonitorTokens.secondary,
          ),
        ),
      ],
    );
  }
}

class _ReadingTile extends StatelessWidget {
  const _ReadingTile({
    required this.label,
    required this.value,
    required this.unit,
    required this.unavailableLabel,
    required this.tone,
    required this.stale,
  });

  final String label;
  final double? value;
  final String unit;
  final String unavailableLabel;
  final Color tone;
  final bool stale;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: MonitorTokens.label),
        const SizedBox(height: MonitorTokens.gap),
        Wrap(
          spacing: MonitorTokens.gap,
          runSpacing: MonitorTokens.gap / 2,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(
              value == null ? '—' : '${value!.toStringAsFixed(1)} $unit',
              semanticsLabel: value == null ? unavailableLabel : null,
              style: MonitorTokens.reading.copyWith(color: tone),
            ),
            if (stale && value != null)
              Text(
                'Stale',
                semanticsLabel: '$label reading is stale',
                style: MonitorTokens.label.copyWith(
                  color: MonitorTokens.warning,
                ),
              ),
          ],
        ),
      ],
    ),
  );
}

class _Panel extends StatelessWidget {
  const _Panel({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: MonitorTokens.surface,
      borderRadius: MonitorTokens.radius,
      border: Border.all(color: MonitorTokens.border),
    ),
    child: Padding(
      padding: const EdgeInsets.all(MonitorTokens.inset),
      child: child,
    ),
  );
}

class _StatusLine extends StatelessWidget {
  const _StatusLine({
    required this.status,
    required this.icon,
    required this.tone,
    this.detail,
    this.timestamp,
  });

  final String status;
  final IconData icon;
  final Color tone;
  final String? detail;
  final String? timestamp;

  @override
  Widget build(BuildContext context) => _Panel(
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 19, color: tone),
        const SizedBox(width: MonitorTokens.gap),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(status, style: MonitorTokens.label.copyWith(color: tone)),
              if (detail case final message?)
                Text(message, style: MonitorTokens.label),
              if (timestamp case final time?)
                Text(time, style: MonitorTokens.label),
            ],
          ),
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
    final tone = switch (device.status.toUpperCase()) {
      'ONLINE' => MonitorTokens.success,
      'STALE' => MonitorTokens.warning,
      'OFFLINE' => MonitorTokens.error,
      _ => MonitorTokens.secondary,
    };
    return _Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: double.infinity,
            child: Wrap(
              spacing: MonitorTokens.inset,
              runSpacing: MonitorTokens.gap,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(
                  device.code,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                Text(
                  device.status,
                  style: MonitorTokens.label.copyWith(color: tone),
                ),
              ],
            ),
          ),
          if (device.location.isNotEmpty) Text(device.location),
          Text(time, style: MonitorTokens.label),
        ],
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
            const SizedBox(height: MonitorTokens.inset),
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
    actionsOverflowButtonSpacing: MonitorTokens.gap,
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
