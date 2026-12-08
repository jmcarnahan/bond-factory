part of 'task_stage.dart';

enum _Role { every, responsible, ownerOnly }

_Role? _roleOf(Task t, String userId) {
  if (userId.isEmpty) return null;
  final responsible = (t.assignedUserId ?? '').isNotEmpty ? t.assignedUserId! : t.ownerUserId;
  if (userId == responsible) return _Role.responsible;
  return userId == t.ownerUserId ? _Role.ownerOnly : null;
}

final RegExp _ymd = RegExp(r'^(\d{4})-(\d{2})-(\d{2})$');

/// The stage geometry of one task for one recipient: where each stage starts, computed on demand so that an
/// endless series is never built whole.
class _Geo {
  _Geo._(this.t, this.p, this.policy, this.role, this.y, this.m, this.d, this.dueAt, this.sod, this.daily);

  final Task t;
  final TaskPrefs p;
  final StagePolicy policy;
  final _Role role;
  final int y, m, d; // the due local date
  final DateTime? dueAt;
  final int sod; // start of day, minutes
  final int daily; // minutes of the daily notice

  bool get timed => t.dueTime != null;
  int? get maxPast => policy.maxPast;
  bool get hasDue => dueAt != null && role != _Role.ownerOnly;

  static _Geo? of(Task t, TaskPrefs p, _Role role) {
    final date = t.dueDate;
    if (!t.isOpen || date == null) return null;
    final policy = p.stagePolicy;
    if (policy.noneSilencesAll && t.remindMinutesBefore == kRemindNone) return null;
    final match = _ymd.firstMatch(date);
    if (match == null) return null;
    var y = int.parse(match[1]!), m = int.parse(match[2]!), d = int.parse(match[3]!);
    final sod = _minutes(p.startOfDay, 8 * 60);
    final eod = _minutes(p.endOfDay, 17 * 60);
    var dueAt = t.dueAt;
    if (t.dueTime != null && dueAt == null) return null; // no stages until the server's dueAt arrives
    if (dueAt != null) {
      // The due local date, as the server counts it. For a date-only task written in another zone this can
      // differ from the dueDate string.
      final l = dueAt.toLocal();
      y = l.year;
      m = l.month;
      d = l.day;
    } else if (role != _Role.ownerOnly) {
      dueAt = _atClock(y, m, d, eod); // date-only, dueAt unknown: the device's end of day
    }
    final daily = policy.dailyAt == DailyAt.endOfDay ? eod : sod;
    return _Geo._(t, p, policy, role, y, m, d, dueAt, sod, daily);
  }

  static DateTime _atClock(int y, int m, int d, int minutes) =>
      DateTime(y, m, d, minutes ~/ 60, minutes % 60).toUtc();

  DateTime? get closeAt {
    if (!hasDue) return null;
    final n = t.remindMinutesBefore;
    if (n == kRemindMorningOf) {
      final morning = _atClock(y, m, d, sod);
      return morning.isBefore(dueAt!) ? morning : null;
    }
    final int lead;
    if (n == kRemindUseDefault) {
      lead = p.leadMinutes;
    } else if (n >= 0) {
      lead = n;
    } else {
      return null; // kRemindNone and any other negative value: no close stage
    }
    final capped = lead < kMaxLeadMinutes ? lead : kMaxLeadMinutes;
    return capped <= 0 ? null : dueAt!.subtract(Duration(minutes: capped));
  }

  DateTime pastAt(int k) =>
      k == 0 ? dueAt!.add(Duration(minutes: policy.overdueAfterMinutes)) : _atClock(y, m, d + k, daily);

  /// Past seq 0 exists when it starts strictly before past 1.
  bool get hasPast0 => dueAt != null && pastAt(0).isBefore(pastAt(1));

  /// The largest k >= 1 whose start is not after [at], or 0 when past 1 has not started.
  int pastIndexAt(DateTime at) {
    final l = at.toLocal();
    final days = DateTime.utc(l.year, l.month, l.day).difference(DateTime.utc(y, m, d)).inDays;
    var k = days + 1 < 0 ? 0 : days + 1;
    while (k > 0 && pastAt(k).isAfter(at)) {
      k--;
    }
    while (!pastAt(k + 1).isAfter(at)) {
      k++;
    }
    return k;
  }

  /// The earliest stage start, or null when the task has none.
  DateTime? get firstAt {
    final c = closeAt;
    if (c != null) return c;
    if (hasDue) return dueAt;
    if (hasPast0) return pastAt(0);
    final mp = maxPast;
    return mp == null || mp >= 1 ? pastAt(1) : null;
  }

  /// The stage with its send time; [seq] is ignored for close and due.
  StageTime stage(String kind, int seq) {
    final mp = maxPast;
    final last = kind == 'past' && seq == mp;
    final at = switch (kind) {
      'close' => closeAt!,
      'due' => dueAt!,
      _ => pastAt(seq),
    };
    final exempt = kind == 'due' || (kind == 'close' && timed);
    if (exempt || policy.quietHours == QuietHours.none || !inQuietHours(p, at.toLocal())) {
      return StageTime(stage: kind, seq: seq, at: at, last: last, sendAt: at);
    }
    final stop = kind == 'close' ? dueAt! : pastAt(seq + 1);
    final next = _nextStart(at, sod);
    return StageTime(stage: kind, seq: seq, at: at, last: last, sendAt: next.isBefore(stop) ? next : null);
  }

  /// The stage current at [now]: close until due; due until the earlier of the next stage and the due window;
  /// then the past stage that has started, never past the end of a finite series. A stage that started before
  /// the task's snooze is not current.
  StageTime? current(DateTime now) {
    final due = dueAt;
    final StageTime? cur;
    if (due == null) {
      cur = _pastAt(now);
    } else if (now.isBefore(due)) {
      final c = closeAt;
      cur = c != null && !now.isBefore(c) ? stage('close', 0) : null;
    } else if (hasDue && now.isBefore(_dueEnd(due))) {
      cur = stage('due', 0);
    } else {
      cur = _pastAt(now);
    }
    final snooze = t.snoozedUntil;
    return cur != null && snooze != null && cur.at.isBefore(snooze) ? null : cur;
  }

  DateTime _dueEnd(DateTime due) {
    final window = due.add(Duration(minutes: policy.dueWindowMinutes));
    final next = hasPast0 ? pastAt(0) : pastAt(1);
    return window.isBefore(next) ? window : next;
  }

  StageTime? _pastAt(DateTime now) {
    final k = pastIndexAt(now);
    final mp = maxPast;
    if (k >= 1) return mp == null || k <= mp ? stage('past', k) : null;
    return hasPast0 && !now.isBefore(pastAt(0)) ? stage('past', 0) : null;
  }

  /// The stages that start in `[nowUtc - pastDays, upper]`, snoozed ones removed. The upper bound is [through];
  /// without it an endless series stops at now + 7 days and a finite one lists everything.
  List<StageTime> listing(DateTime nowUtc, int pastDays, DateTime? through) {
    final from = nowUtc.subtract(Duration(days: pastDays));
    final mp = maxPast;
    final upper = through ?? (mp == null ? nowUtc.add(const Duration(days: 7)) : null);
    final snooze = t.snoozedUntil;
    final out = <StageTime>[];
    void add(String kind, int seq) {
      final s = stage(kind, seq);
      if (s.at.isBefore(from) || (upper != null && s.at.isAfter(upper))) return;
      if (snooze != null && s.at.isBefore(snooze)) return;
      out.add(s);
    }

    if (closeAt != null) add('close', 0);
    if (hasDue) add('due', 0);
    if (hasPast0) add('past', 0);
    var lo = pastIndexAt(from);
    if (lo < 1) {
      lo = 1;
    } else if (pastAt(lo).isBefore(from)) {
      lo++;
    }
    var hi = mp ?? lo + 3660;
    if (upper != null) {
      final u = pastIndexAt(upper);
      if (u < hi) hi = u;
    }
    for (var k = lo; k <= hi; k++) {
      add('past', k);
    }
    return out;
  }
}

/// The first `startOfDay` instant strictly after [at].
DateTime _nextStart(DateTime at, int sod) {
  final l = at.toLocal();
  var c = DateTime(l.year, l.month, l.day, sod ~/ 60, sod % 60);
  if (!c.isAfter(l)) c = DateTime(l.year, l.month, l.day + 1, sod ~/ 60, sod % 60);
  return c.toUtc();
}
