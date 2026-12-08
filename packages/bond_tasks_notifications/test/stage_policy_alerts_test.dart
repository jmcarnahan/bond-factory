import 'package:bond_tasks/bond_tasks.dart';
import 'package:bond_tasks_notifications/bond_tasks_notifications.dart';
import 'package:bond_tasks_notifications/testing.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fakes.dart';

// The real stageTimesFor, no stub: these cases need the Pacific zone (the module Makefile sets it).
final bool _pacific = DateTime.utc(2026, 12, 12, 12).toLocal().hour == 4;

final _now = DateTime.utc(2026, 12, 4, 18); // Fri 10:00 PST

const _policy = StagePolicy(
  overdueAfterMinutes: 60,
  dueWindowMinutes: 60,
  dailyAt: DailyAt.endOfDay,
  maxPast: null,
  quietHours: QuietHours.none,
  noneSilencesAll: true,
);

String _two(int n) => n.toString().padLeft(2, '0');

Task _overdue(int i) {
  // Due 1..30 days ago at differing hours, so every task has a time of its own.
  final due = DateTime.utc(2026, 12, 4, 12 + i % 9).subtract(Duration(days: i + 1));
  final local = due.toLocal();
  return Task(
    id: 'task-$i',
    title: 'Task $i',
    ownerUserId: 'me',
    dueDate: '${local.year}-${_two(local.month)}-${_two(local.day)}',
    dueTime: '${_two(local.hour)}:${_two(local.minute)}',
    dueAt: due,
    remindMinutesBefore: kRemindUseDefault,
  );
}

void main() {
  late FakeRepo repo;
  late FakeAlertPlugin plugin;
  setUp(() {
    repo = FakeRepo();
    plugin = FakeAlertPlugin();
  });

  LocalTaskAlerts make({TaskPrefs prefs = const TaskPrefs(policy: _policy), Duration? horizon, int perTask = 3, int budget = 60}) =>
      LocalTaskAlerts(repo, plugin,
          userId: 'me', prefs: prefs, perTask: perTask, budget: budget, horizon: horizon, clock: TaskClock(() => _now));

  Future<void> run(LocalTaskAlerts a, List<Task> tasks) async {
    await a.start();
    repo.push(tasks);
    await settle();
  }

  Map<String, int> perTask() {
    final m = <String, int>{};
    for (final r in plugin.scheduled) {
      m[r.taskId] = (m[r.taskId] ?? 0) + 1;
    }
    return m;
  }

  test('30 overdue tasks, horizon 3 days: bounded, inside the horizon, every task has its nearest alert',
      skip: !_pacific, () async {
    final tasks = [for (var i = 0; i < 30; i++) _overdue(i)];
    final a = make(horizon: const Duration(days: 3));
    await run(a, tasks);
    expect(plugin.scheduled.length, lessThanOrEqualTo(60));
    expect(perTask().values.every((n) => n <= 3), isTrue);
    final limit = _now.add(const Duration(days: 3));
    for (final r in plugin.scheduled) {
      expect(r.atUtc.isAfter(_now), isTrue);
      expect(r.atUtc.isAfter(limit), isFalse);
    }
    final times = [for (final r in plugin.scheduled) r.atUtc];
    expect(times, [...times]..sort());
    expect(perTask().length, 30, reason: 'every task has an alert inside the horizon');
    for (final t in tasks) {
      final next = stageTimesFor(t, a.prefs, _now, userId: 'me', through: limit)
          .where((s) => s.sendAt != null && s.sendAt!.isAfter(_now.add(const Duration(seconds: 2))))
          .map((s) => s.sendAt!)
          .reduce((x, y) => x.isBefore(y) ? x : y);
      expect(plugin.scheduled.any((r) => r.taskId == t.id && r.atUtc == next), isTrue, reason: t.id);
    }
    await a.dispose();
  });

  test('a 20 hour horizon is what limits: one alert per task; more without it', skip: !_pacific, () async {
    final tasks = [for (var i = 0; i < 30; i++) _overdue(i)];
    final a = make(horizon: const Duration(hours: 20), perTask: 10, budget: 1000);
    await run(a, tasks);
    expect(plugin.scheduled.length, 30);
    expect(perTask().values.every((n) => n == 1), isTrue);
    final five = DateTime.utc(2026, 12, 5, 1); // 17:00 PST, the next end of day
    expect(plugin.scheduled.every((r) => r.atUtc == five), isTrue);
    await a.dispose();

    plugin = FakeAlertPlugin();
    repo = FakeRepo();
    final b = make(perTask: 10, budget: 1000);
    await run(b, tasks);
    expect(plugin.scheduled.length, greaterThan(30));
    await b.dispose();
  });

  test('TaskAlertsCoordinator(horizon:) is forwarded', skip: !_pacific, () async {
    final c = TaskAlertsCoordinator(
      repository: repo,
      feed: FakeFeed(),
      plugin: plugin,
      prefs: const TaskPrefs(policy: _policy),
      userId: 'me',
      perTask: 10,
      budget: 1000,
      horizon: const Duration(hours: 20),
      clock: TaskClock(() => _now),
    );
    await c.start();
    repo.push([for (var i = 0; i < 30; i++) _overdue(i)]);
    await settle();
    expect(plugin.scheduled.length, 30);
    expect(plugin.scheduled.every((r) => r.atUtc == DateTime.utc(2026, 12, 5, 1)), isTrue);
    c.dispose();
  });

  test('the same 30 tasks with no horizon stay within 60 and 3 per task', skip: !_pacific, () async {
    final a = make();
    await run(a, [for (var i = 0; i < 30; i++) _overdue(i)]);
    expect(plugin.scheduled.length, lessThanOrEqualTo(60));
    expect(perTask().values.every((n) => n <= 3), isTrue);
    await a.dispose();
  });

  test('default prefs: a task due in 5 days still gets close, due and past 0', skip: !_pacific, () async {
    final due = DateTime.utc(2026, 12, 9, 22); // Wed 14:00 PST
    final t = Task(
      id: 'task-5',
      title: 'x',
      ownerUserId: 'me',
      dueDate: '2026-12-09',
      dueTime: '14:00',
      dueAt: due,
      remindMinutesBefore: kRemindUseDefault,
    );
    final a = make(prefs: const TaskPrefs());
    await run(a, [t]);
    final got = {for (final r in plugin.scheduled) r.atUtc};
    expect(got, {due.subtract(const Duration(hours: 1)), due, due.add(const Duration(minutes: 15))});
    await a.dispose();
  });

  test('a snoozed task has no alert before snoozed_until', skip: !_pacific, () async {
    final until = DateTime.utc(2026, 12, 5, 8); // Sat 00:00 PST
    final t = Task(
      id: 'task-s',
      title: 'x',
      ownerUserId: 'me',
      dueDate: '2026-12-04',
      dueTime: '14:00',
      dueAt: DateTime.utc(2026, 12, 4, 22),
      remindMinutesBefore: kRemindUseDefault,
      extras: {'snoozed_until': until.toIso8601String()},
    );
    final a = make(horizon: const Duration(days: 5));
    await run(a, [t]);
    expect(plugin.scheduled, isNotEmpty);
    expect(plugin.scheduled.every((r) => !r.atUtc.isBefore(until)), isTrue);
    await a.dispose();
  });
}
