import 'dart:convert';
import 'dart:io';

import 'package:bond_tasks/bond_tasks.dart';
import 'package:test/test.dart';

// Run with TZ=America/Los_Angeles: the shared cases are expressed in that zone.
final bool _la = DateTime.now().timeZoneName == 'PST' || DateTime.now().timeZoneName == 'PDT';
final Object _skip = _la ? false : 'run with TZ=America/Los_Angeles (device zone is ${DateTime.now().timeZoneName})';

List<Map<String, Object?>> _load(String name) =>
    (jsonDecode(File('../../fixtures/tasks/$name').readAsStringSync()) as List).cast<Map<String, Object?>>();

DateTime _t(Object? s) => DateTime.parse(s! as String);

Task _task(Map<String, Object?> c) => Task.fromJson((c['task']! as Map).cast<String, Object?>());

TaskPrefs _prefsOf(Map<String, Object?> c, {StagePolicy? policy, int? maxPast}) {
  final p = c['prefs']! as Map;
  return TaskPrefs(
    startOfDay: p['start_of_day']! as String,
    endOfDay: p['end_of_day']! as String,
    leadMinutes: p['lead_minutes']! as int,
    policy: policy,
    maxPast: maxPast,
  );
}

Task _open400() => Task(
      id: 'task-open',
      title: 'x',
      dueDate: '2025-10-30',
      dueTime: '14:00',
      dueAt: DateTime.utc(2025, 10, 30, 21),
      ownerUserId: 'user-1',
      remindMinutesBefore: kRemindUseDefault,
    );

void main() {
  final all = _load('stage_policy.json');
  final cases = [for (final c in all) if (c['effective_zone'] == 'America/Los_Angeles') c];

  test('the fixture has 16 cases, 15 of them in Los Angeles', () {
    expect(all.length, 16);
    expect(cases.length, 15);
  });

  group('stage_policy.json (America/Los_Angeles)', () {
    for (final c in cases) {
      final name = c['name']! as String;
      final t = _task(c);
      final p = _prefsOf(c, policy: StagePolicy.fromJson((c['policy']! as Map).cast<String, dynamic>()));
      final user = c['user_id']! as String;

      test('$name: stages', skip: _skip, () {
        final through = c['through'] == null ? null : _t(c['through']);
        final got = stageTimesFor(t, p, _t(c['now']), userId: user, through: through);
        final want = (c['stages']! as List).cast<Map<String, Object?>>();
        expect([for (final s in got) '${s.stage}/${s.seq}'], [for (final s in want) '${s['stage']}/${s['seq']}']);
        for (var i = 0; i < want.length; i++) {
          final w = want[i];
          expect(got[i].at, _t(w['at']), reason: '$name at ${w['stage']}/${w['seq']}');
          expect(got[i].last, w['last'], reason: '$name last ${w['stage']}/${w['seq']}');
          expect(got[i].sendAt, w['send_at'] == null ? isNull : _t(w['send_at']),
              reason: '$name sendAt ${w['stage']}/${w['seq']}');
        }
      });

      test('$name: probes', skip: _skip, () {
        for (final pr in (c['probes']! as List).cast<Map<String, Object?>>()) {
          final now = _t(pr['now']);
          final cur = currentStage(t, p, now, userId: user);
          final want = pr['current'] as Map?;
          if (want == null) {
            expect(cur, isNull, reason: '$name current at $now');
          } else {
            expect(cur, isNotNull, reason: '$name current at $now');
            expect('${cur!.stage}/${cur.seq}', '${want['stage']}/${want['seq']}', reason: '$name at $now');
          }
          expect(isSendableNow(t, p, now, userId: user), pr['sendable'], reason: '$name sendable at $now');
        }
      });
    }
  });

  group('policy path with the default shape gives the legacy fixture results (stage_times.json)', () {
    final legacy = [for (final c in _load('stage_times.json')) if (c['effective_zone'] == 'America/Los_Angeles') c];
    for (final c in legacy) {
      test('${c['name']}', skip: _skip, () {
        final t = _task(c);
        final p = _prefsOf(c, policy: StagePolicy(maxPast: c['max_past']! as int));
        final now = _t(c['now']);
        final user = c['user_id']! as String;
        final got = stageTimesFor(t, p, now, userId: user);
        final want = (c['stages']! as List).cast<Map<String, Object?>>();
        expect([for (final s in got) '${s.stage}/${s.seq}'], [for (final s in want) '${s['stage']}/${s['seq']}']);
        for (var i = 0; i < want.length; i++) {
          expect(got[i].at, _t(want[i]['at']));
          expect(got[i].last, want[i]['last']);
          expect(got[i].sendAt, want[i]['send_at'] == null ? isNull : _t(want[i]['send_at']));
        }
        final cur = currentStage(t, p, now, userId: user);
        final wc = c['current'] as Map<String, Object?>?;
        if (wc == null) {
          expect(cur, isNull);
        } else {
          expect(cur!.stage, wc['stage']);
          expect(cur.seq, wc['seq']);
          expect(cur.at, _t(wc['at']));
          expect(cur.last, wc['last']);
        }
        expect(isSendableNow(t, p, now, userId: user), c['sendable']);
      });
    }
  });

  group('TaskPrefs and StagePolicy', () {
    test('maxPast with a policy asserts', () {
      expect(() => TaskPrefs(maxPast: 3, policy: const StagePolicy()), throwsA(isA<AssertionError>()));
    });
    test('legacy reader', () {
      expect(const TaskPrefs(maxPast: 3).maxPast, 3);
      expect(const TaskPrefs().maxPast, 5);
      expect(const TaskPrefs(policy: StagePolicy(maxPast: null)).stagePolicy.maxPast, isNull);
      expect(const TaskPrefs(policy: StagePolicy(maxPast: 9)).maxPast, 9);
      expect(const TaskPrefs(maxPast: 3).stagePolicy.maxPast, 3);
    });
    test('caps assert', () {
      for (final f in <StagePolicy Function()>[
        () => StagePolicy(overdueAfterMinutes: 30, dueWindowMinutes: 31),
        () => StagePolicy(dueWindowMinutes: 0),
        () => StagePolicy(overdueAfterMinutes: 10081, dueWindowMinutes: 15),
        () => StagePolicy(maxPast: -1),
        () => StagePolicy(maxPast: 3661),
      ]) {
        expect(f, throwsA(isA<AssertionError>()));
      }
      expect(() => const StagePolicy(overdueAfterMinutes: 10080, dueWindowMinutes: 10080, maxPast: 3660), returnsNormally);
      expect(() => const StagePolicy(maxPast: 0), returnsNormally);
    });
    test('wire values', () {
      expect(DailyAt.fromWire('end_of_day'), DailyAt.endOfDay);
      expect(DailyAt.fromWire('x'), isNull);
      expect(QuietHours.fromWire('none'), QuietHours.none);
      expect(QuietHours.none.wire, 'none');
      expect(QuietHours.fromWire(null), isNull);
    });
    test('fromJson', () {
      final p = StagePolicy.fromJson({
        'overdue_after_minutes': 60,
        'due_window_minutes': 30,
        'daily_at': 'end_of_day',
        'max_past': null,
        'quiet_hours': 'none',
        'none_silences_all': true,
      });
      expect(p.overdueAfterMinutes, 60);
      expect(p.dueWindowMinutes, 30);
      expect(p.dailyAt, DailyAt.endOfDay);
      expect(p.maxPast, isNull);
      expect(p.quietHours, QuietHours.none);
      expect(p.noneSilencesAll, isTrue);
    });
  });

  group('StagePolicy.fromJson', () {
    test('unknown daily_at and quiet_hours read the defaults', () {
      final p = StagePolicy.fromJson({'daily_at': 'noon', 'quiet_hours': 'sometimes'});
      expect(p.dailyAt, DailyAt.startOfDay);
      expect(p.quietHours, QuietHours.all);
    });
    test('out-of-range server values are clamped to the caps', () {
      expect(StagePolicy.fromJson({'overdue_after_minutes': 0}).overdueAfterMinutes, 1);
      expect(StagePolicy.fromJson({'overdue_after_minutes': 0}).dueWindowMinutes, 1);
      expect(StagePolicy.fromJson({'overdue_after_minutes': 20000}).overdueAfterMinutes, 10080);
      final w = StagePolicy.fromJson({'overdue_after_minutes': 30, 'due_window_minutes': 90});
      expect(w.dueWindowMinutes, 30);
      expect(StagePolicy.fromJson({'due_window_minutes': -4}).dueWindowMinutes, 1);
      expect(StagePolicy.fromJson({'max_past': -1}).maxPast, 0);
      expect(StagePolicy.fromJson({'max_past': 5000}).maxPast, 3660);
      expect(StagePolicy.fromJson({'max_past': null}).maxPast, isNull);
    });
  });

  group('snoozedUntil', () {
    Map<String, Object?> json([Object? v = _absent]) => {
          'id': 't',
          'title': 'x',
          'owner_user_id': 'u',
          if (v != _absent) 'snoozed_until': v,
        };
    test('absent', () => expect(Task.fromJson(json()).snoozedUntil, isNull));
    test('Z string', () => expect(Task.fromJson(json('2026-12-05T08:00:00Z')).snoozedUntil, DateTime.utc(2026, 12, 5, 8)));
    test('offset string is converted to UTC', () {
      final v = Task.fromJson(json('2026-12-05T00:00:00-08:00')).snoozedUntil!;
      expect(v, DateTime.utc(2026, 12, 5, 8));
      expect(v.isUtc, isTrue);
    });
    test('no offset reads as UTC', () {
      final v = Task.fromJson(json('2026-12-05T08:00:00')).snoozedUntil!;
      expect(v, DateTime.utc(2026, 12, 5, 8));
      expect(v.isUtc, isTrue);
    });
    test('a DateTime in extras', () {
      final t = Task(id: 't', title: 'x', ownerUserId: 'u', extras: {'snoozed_until': DateTime(2026, 12, 5, 8)});
      expect(t.snoozedUntil!.isUtc, isTrue);
    });
    test('malformed is null', () {
      expect(Task.fromJson(json('soon')).snoozedUntil, isNull);
      expect(Task.fromJson(json(5)).snoozedUntil, isNull);
      expect(Task.fromJson(json(null)).snoozedUntil, isNull);
    });
    test('toJson keeps 24 keys and drops it', () {
      final out = Task.fromJson(json('2026-12-05T08:00:00Z')).toJson();
      expect(out.length, 24);
      expect(out.containsKey('snoozed_until'), isFalse);
    });
  });

  group('bounded generation and stageOf', () {
    const endless = StagePolicy(maxPast: null, dailyAt: DailyAt.endOfDay);
    final now = DateTime.utc(2026, 12, 4, 18);

    test('a task open 400 days', skip: _skip, () {
      const p = TaskPrefs(policy: endless);
      final t = _open400();
      final sw = Stopwatch()..start();
      final l = stageTimes(t, p, now);
      expect(l.length, lessThan(20));
      expect(l.where((s) => s.last), isEmpty);
      final cur = currentStage(t, p, now);
      expect(cur!.stage, 'past');
      expect(cur.seq, greaterThan(390));
      expect(sw.elapsedMilliseconds, lessThan(2000));
    });

    test('silenced none task', () {
      final t = Task(
        id: 't', title: 'x', ownerUserId: 'u', dueDate: '2026-12-04', dueTime: '14:00',
        dueAt: DateTime.utc(2026, 12, 4, 22), remindMinutesBefore: kRemindNone,
      );
      const p = TaskPrefs(policy: StagePolicy(noneSilencesAll: true));
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 22)), TaskStage.none);
      expect(stageTimes(t, p, now), isEmpty);
    });

    test('nothing in the due-window gap', skip: _skip, () {
      final t = Task(
        id: 't', title: 'x', ownerUserId: 'u', dueDate: '2026-12-04', dueTime: '10:00',
        dueAt: DateTime.utc(2026, 12, 4, 18), remindMinutesBefore: kRemindUseDefault,
      );
      const p = TaskPrefs(policy: StagePolicy(overdueAfterMinutes: 90, dueWindowMinutes: 30));
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 18, 10)), TaskStage.due);
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 18, 45)), TaskStage.none);
      expect(currentStage(t, p, DateTime.utc(2026, 12, 4, 18, 45)), isNull);
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 19, 30)), TaskStage.past);
    });

    test('stageOf of a snoozed task whose current stage is snoozed is none', skip: _skip, () {
      final t = Task(
        id: 't', title: 'x', ownerUserId: 'u', dueDate: '2026-12-04', dueTime: '14:00',
        dueAt: DateTime.utc(2026, 12, 4, 22), remindMinutesBefore: kRemindUseDefault,
        extras: {'snoozed_until': '2026-12-05T08:00:00Z'},
      );
      const p = TaskPrefs(policy: endless);
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 22, 10)), TaskStage.none);
      expect(stageOf(t, p, DateTime.utc(2026, 12, 4, 10)), TaskStage.upcoming);
    });

    test('an endless listing with a far through is capped', skip: _skip, () {
      final l = stageTimes(_open400(), const TaskPrefs(policy: endless), now, through: now.add(const Duration(days: 365 * 20)));
      expect(l.length, lessThanOrEqualTo(3660 + 3));
    });

    test('past for an endless task 100 days after due', skip: _skip, () {
      final t = _open400();
      const p = TaskPrefs(policy: endless);
      expect(stageOf(t, p, DateTime.utc(2026, 2, 7, 20)), TaskStage.past);
    });
  });
}

const Object _absent = Object();
