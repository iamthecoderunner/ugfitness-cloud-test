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
    final staff = _staff;
    final now = DateTime.now();
    final disconnected = _failure != null;
    final oldData =
        snapshot != null &&
        now.difference(snapshot.receivedAt) >= const Duration(minutes: 1);
    final retainedData = snapshot != null && (disconnected || oldData);
    final (status, icon, tone) = switch ((disconnected, oldData, snapshot)) {
      (true, _, _) => (
        'Connection interrupted',
        Icons.cloud_off,
        MonitorTokens.error,
      ),
      (_, true, _) => (
        'Showing last reported data',
        Icons.schedule,
        MonitorTokens.warning,
      ),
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
        '${retainedData ? 'Last update' : 'Updated'} ${_ageLabel(now.difference(current.receivedAt))}',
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
          if (staff != null)
            IconButton(
              onPressed: () => _setStaff(null),
              icon: const Icon(Icons.logout),
              tooltip: 'Staff sign out',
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
                        Wrap(
                          alignment: WrapAlignment.spaceBetween,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          spacing: MonitorTokens.gap,
                          runSpacing: 4,
                          children: [
                            Semantics(
                              header: true,
                              child: Text(
                                staff == null
                                    ? 'Gym Overview'
                                    : 'Staff Dashboard',
                                style: Theme.of(
                                  context,
                                ).textTheme.headlineMedium,
                              ),
                            ),
                            if (staff == null)
                              Tooltip(
                                message: 'Staff sign in',
                                excludeFromSemantics: true,
                                child: TextButton.icon(
                                  onPressed: _signIn,
                                  icon: const Icon(
                                    Icons.badge_outlined,
                                    size: 20,
                                  ),
                                  label: const Text('Staff sign in'),
                                ),
                              ),
                          ],
                        ),
                        if (staff != null)
                          Text(
                            'Signed in as ${staff.name}',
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
                          compact: staff != null,
                        ),
                        if (staff != null) ...[
                          const SizedBox(height: MonitorTokens.inset),
                          _DevicePanel(
                            snapshot: snapshot,
                            now: now,
                            retainedData: retainedData,
                            unavailable: disconnected,
                          ),
                        ],
                        const SizedBox(height: MonitorTokens.sectionGap),
                        _EnvironmentReadings(
                          snapshot: snapshot,
                          now: now,
                          retainedData: retainedData,
                          staff: staff != null,
                        ),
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
  if (age.inSeconds < 10) return 'just now';
  if (age.inSeconds < 60) return '${age.inSeconds} sec ago';
  if (age.inMinutes < 60) return '${age.inMinutes} min ago';
  if (age.inHours < 24) return '${age.inHours} hr ago';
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
  const _OccupancyPanel({
    required this.snapshot,
    required this.stale,
    required this.compact,
  });

  final FacilitySnapshot? snapshot;
  final bool stale;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final people = snapshot?.people;
    final crowd = snapshot?.crowd.toLowerCase();
    final readerUnconfirmed =
        people != null && snapshot?.readerReporting != true;
    final (level, tone) = switch (crowd) {
      'low' => ('Low', MonitorTokens.success),
      'moderate' => ('Moderate', MonitorTokens.warning),
      'high' => ('High', MonitorTokens.error),
      _ => ('Level unavailable', MonitorTokens.secondary),
    };
    final hint = switch ((stale, readerUnconfirmed, crowd, compact)) {
      (true, _, _, true) =>
        'Last reported count and level. Confirm recent visits before guiding arrivals.',
      (true, _, _, false) =>
        'Last reported count and level. Check again when live updates return.',
      (false, true, _, true) =>
        'Card reader reporting is unconfirmed. The count may be incomplete. Verify recent visits and the floor.',
      (false, true, _, false) =>
        'Card reader reporting is unconfirmed. The count may be incomplete. Ask the front desk for availability.',
      (false, false, 'high', true) =>
        'Check the gym floor and direct arrivals to available workout areas.',
      (false, false, 'high', false) =>
        'Ask the front desk about available workout areas.',
      _ => null,
    };
    final count = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Estimated occupancy', style: MonitorTokens.label),
        FittedBox(
          fit: BoxFit.scaleDown,
          alignment: AlignmentDirectional.centerStart,
          child: Text(
            people?.toString() ?? 'Count unavailable',
            style: people == null
                ? MonitorTokens.label
                : compact
                ? MonitorTokens.reading.copyWith(color: MonitorTokens.accent)
                : MonitorTokens.occupancy,
          ),
        ),
        if (!compact && people != null)
          Text(
            readerUnconfirmed ? 'Recorded check-ins' : 'People checked in',
            style: MonitorTokens.label,
          ),
      ],
    );
    final badge = DecoratedBox(
      decoration: BoxDecoration(
        color: MonitorTokens.elevated,
        borderRadius: MonitorTokens.radius,
        border: Border.all(color: tone),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        child: Text(
          level,
          style: MonitorTokens.label.copyWith(
            color: tone,
            fontSize: compact ? 14 : 16,
            fontWeight: FontWeight.w800,
          ),
        ),
      ),
    );
    final detail = hint == null
        ? null
        : Padding(
            padding: const EdgeInsets.only(top: MonitorTokens.gap),
            child: Text(
              hint,
              style: MonitorTokens.label.copyWith(
                color: stale || readerUnconfirmed
                    ? MonitorTokens.warning
                    : MonitorTokens.secondary,
              ),
            ),
          );

    if (compact) {
      return _Panel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: MonitorTokens.inset,
              runSpacing: MonitorTokens.gap,
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                count,
                Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Crowd Level', style: MonitorTokens.label),
                    const SizedBox(height: 4),
                    badge,
                  ],
                ),
              ],
            ),
            if (detail != null) detail,
          ],
        ),
      );
    }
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
            child: count,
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
                    const Text('Crowd Level', style: MonitorTokens.label),
                    badge,
                  ],
                ),
                if (detail != null) detail,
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
    required this.staff,
  });

  final FacilitySnapshot? snapshot;
  final DateTime now;
  final bool retainedData;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final reading = snapshot;
    final age = reading?.ageAt(now);
    final stale = reading?.hasStaleSample(now) ?? false;
    final hasReading = reading?.celsius != null || reading?.humidity != null;
    final current =
        !retainedData &&
        !stale &&
        age != null &&
        reading?.sensorReporting == true;
    final sampleLabel = current
        ? 'Sample'
        : stale && !retainedData
        ? 'Stale sample'
        : 'Last reported sample';
    final sample = age != null
        ? '$sampleLabel · ${_ageLabel(age)}'
        : hasReading
        ? 'Reading time unavailable'
        : null;
    final freshness = retainedData
        ? 'Last reported'
        : stale
        ? 'Stale'
        : hasReading && !current
        ? 'Unconfirmed'
        : null;
    final assessed = <String>[];
    var reached = false;
    if (staff && current && reading != null) {
      for (final (label, value, limit, unit) in [
        ('Temperature', reading.celsius, reading.temperatureAdvisory, ' °C'),
        ('Humidity', reading.humidity, reading.humidityAdvisory, '% RH'),
      ]) {
        if (value == null || limit == null) continue;
        final exceeds = value >= limit;
        reached = reached || exceeds;
        assessed.add(
          '$label ${exceeds ? 'at or above' : 'below'} the $limit$unit advisory.',
        );
      }
    }
    final guidance = !hasReading
        ? null
        : !current
        ? staff
              ? 'Current conditions unconfirmed. Check sensor reporting and verify a fresh sample.'
              : 'Current conditions unconfirmed. Ask staff for current indoor conditions.'
        : !staff
        ? null
        : assessed.isEmpty
        ? 'Advisory settings unavailable.'
        : '${assessed.join(' ')}${reached ? ' Check ventilation and verify the next reading.' : ''}';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const _SectionHeading('Indoor Conditions'),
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
                    tone: MonitorTokens.temperature,
                    freshness: freshness,
                  ),
                ),
                SizedBox(
                  width: width,
                  child: _ReadingTile(
                    label: 'Relative humidity',
                    value: snapshot?.humidity,
                    unit: '%',
                    tone: MonitorTokens.humidity,
                    freshness: freshness,
                  ),
                ),
              ],
            );
          },
        ),
        if (sample != null) ...[
          const SizedBox(height: MonitorTokens.gap),
          Text(
            sample,
            style: MonitorTokens.label.copyWith(
              color: !current ? MonitorTokens.warning : MonitorTokens.secondary,
            ),
          ),
        ],
        if (guidance != null)
          Text(
            guidance,
            style: MonitorTokens.label.copyWith(
              color: !current || reached
                  ? MonitorTokens.warning
                  : MonitorTokens.secondary,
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
    required this.tone,
    required this.freshness,
  });

  final String label;
  final double? value;
  final String unit;
  final Color tone;
  final String? freshness;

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
              value == null
                  ? 'No reading yet'
                  : '${value!.toStringAsFixed(1)} $unit',
              semanticsLabel: value == null ? '$label unavailable' : null,
              style: value == null
                  ? MonitorTokens.label
                  : MonitorTokens.reading.copyWith(color: tone),
            ),
            if (freshness != null && value != null)
              Text(
                freshness!,
                semanticsLabel: '$label · $freshness',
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

class _DevicePanel extends StatelessWidget {
  const _DevicePanel({
    required this.snapshot,
    required this.now,
    required this.retainedData,
    required this.unavailable,
  });

  final FacilitySnapshot? snapshot;
  final DateTime now;
  final bool retainedData;
  final bool unavailable;

  @override
  Widget build(BuildContext context) {
    final devices = snapshot?.devices ?? const <DeviceStatus>[];
    final activeCount = devices
        .where((device) => device.status.toUpperCase() != 'DISABLED')
        .length;
    final onlineCount = devices
        .where((device) => device.status.toUpperCase() == 'ONLINE')
        .length;
    final interrupted = devices.any(
      (device) => const {
        'STALE',
        'OFFLINE',
        'UNKNOWN',
      }.contains(device.status.toUpperCase()),
    );
    final summary = snapshot == null
        ? unavailable
              ? 'Device status unavailable'
              : 'Checking devices'
        : activeCount == 0
        ? devices.isEmpty
              ? 'No devices reported'
              : 'No active devices'
        : '$onlineCount of $activeCount online';
    final summaryTone = retainedData
        ? MonitorTokens.warning
        : activeCount == 0
        ? MonitorTokens.secondary
        : onlineCount == activeCount
        ? MonitorTokens.success
        : MonitorTokens.warning;

    return _Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: MonitorTokens.gap,
            runSpacing: 4,
            children: [
              Semantics(
                header: true,
                child: Text(
                  'Device Status',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              Text(
                summary,
                style: MonitorTokens.label.copyWith(color: summaryTone),
              ),
            ],
          ),
          if (retainedData && devices.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                'Last reported device status',
                style: MonitorTokens.label.copyWith(
                  color: MonitorTokens.warning,
                ),
              ),
            ),
          if (!retainedData && interrupted)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                'Check power and Wi-Fi at devices with delayed or missing updates.',
                style: MonitorTokens.label.copyWith(
                  color: MonitorTokens.warning,
                ),
              ),
            ),
          for (final device in devices) ...[
            const Divider(height: MonitorTokens.inset),
            _DeviceTile(device: device, now: now),
          ],
        ],
      ),
    );
  }
}

class _DeviceTile extends StatelessWidget {
  const _DeviceTile({required this.device, required this.now});

  final DeviceStatus device;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final label = switch (device.kind) {
      'RFID' => 'Membership Card Reader',
      'COMFORT' => 'Environment Sensor',
      _ => 'Gym device',
    };
    final (status, tone) = switch (device.status.toUpperCase()) {
      'ONLINE' => ('Online', MonitorTokens.success),
      'STALE' => ('Stale', MonitorTokens.warning),
      'OFFLINE' => ('Offline', MonitorTokens.error),
      'DISABLED' => ('Disabled', MonitorTokens.secondary),
      _ => ('Status unknown', MonitorTokens.secondary),
    };
    final seen = device.lastSeen;
    final update = seen == null
        ? 'No contact recorded'
        : 'Last seen ${_ageLabel(now.difference(seen))}';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: MonitorTokens.gap,
          runSpacing: 3,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(label, style: Theme.of(context).textTheme.titleMedium),
            Text(status, style: MonitorTokens.label.copyWith(color: tone)),
          ],
        ),
        Text(
          device.location.isEmpty
              ? device.code
              : '${device.code} · ${device.location}',
          style: MonitorTokens.label,
        ),
        Text(update, style: MonitorTokens.label),
      ],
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
