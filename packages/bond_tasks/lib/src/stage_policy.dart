part of 'task_stage.dart';

/// When the daily overdue notices (past seq 1 and up) go out.
enum DailyAt {
  startOfDay('start_of_day'),
  endOfDay('end_of_day');

  const DailyAt(this.wire);
  final String wire;

  static DailyAt? fromWire(String? s) {
    for (final v in values) {
      if (v.wire == s) return v;
    }
    return null;
  }
}

/// Whether the work day's quiet hours hold notices back.
enum QuietHours {
  all('all'),
  none('none');

  const QuietHours(this.wire);
  final String wire;

  static QuietHours? fromWire(String? s) {
    for (final v in values) {
      if (v.wire == s) return v;
    }
    return null;
  }
}

/// The shape of the notice stages of a task. The defaults are today's fixed model: past 0 fifteen minutes after
/// the due time, `due` current for fifteen minutes, the daily notice at the start of the work day, five daily
/// notices, quiet hours on, and "no reminder" tasks still get their due and past notices.
///
/// Same six fields and wire strings as `bond_tasks_py.StagePolicy` (fixture `fixtures/tasks/stage_policy.json`).
class StagePolicy {
  const StagePolicy({
    this.overdueAfterMinutes = 15,
    this.dueWindowMinutes = 15,
    this.dailyAt = DailyAt.startOfDay,
    this.maxPast = 5,
    this.quietHours = QuietHours.all,
    this.noneSilencesAll = false,
  })  : assert(dueWindowMinutes >= 1 && dueWindowMinutes <= overdueAfterMinutes && overdueAfterMinutes <= 10080,
            'need 1 <= dueWindowMinutes <= overdueAfterMinutes <= 10080'),
        assert(maxPast == null || (maxPast >= 0 && maxPast <= 3660), 'maxPast must be null or 0..3660');

  /// Hand-written reader of the six snake_case keys; a missing key keeps its default, an unknown wire string
  /// reads as the default. Release builds drop asserts, so server values are CLAMPED to the caps instead of
  /// building a broken policy: overdue to 1..10080, window to 1..overdue, `max_past` to 0..3660 (null stays endless).
  factory StagePolicy.fromJson(Map<String, dynamic> m) {
    final overdue = ((m['overdue_after_minutes'] as num?)?.toInt() ?? 15).clamp(1, 10080);
    final window = ((m['due_window_minutes'] as num?)?.toInt() ?? 15).clamp(1, overdue);
    final mp = m.containsKey('max_past') ? (m['max_past'] as num?)?.toInt() : 5;
    return StagePolicy(
      overdueAfterMinutes: overdue,
      dueWindowMinutes: window,
      dailyAt: DailyAt.fromWire(m['daily_at'] as String?) ?? DailyAt.startOfDay,
      maxPast: mp?.clamp(0, 3660),
      quietHours: QuietHours.fromWire(m['quiet_hours'] as String?) ?? QuietHours.all,
      noneSilencesAll: m['none_silences_all'] as bool? ?? false,
    );
  }

  /// Offset of past seq 0 from the due time.
  final int overdueAfterMinutes;

  /// How long `due` stays current; nothing is current between its end and past 0.
  final int dueWindowMinutes;
  final DailyAt dailyAt;

  /// Daily notices after past 0; null means no end (`last` is then never true).
  final int? maxPast;
  final QuietHours quietHours;

  /// True: a task whose remind setting is "none" ([kRemindNone]) has no stages at all.
  final bool noneSilencesAll;
}

/// The user's work day: "HH:MM" strings and minutes of lead, plus the stage shape. A malformed time reads as
/// the default (start 08:00, end 17:00) wherever it is used.
///
/// Pass [policy] for the new model, or the legacy [maxPast] (an int: the same as `StagePolicy(maxPast: n)`); not both.
class TaskPrefs {
  const TaskPrefs({this.startOfDay = '08:00', this.endOfDay = '17:00', this.leadMinutes = 60, int? maxPast, this.policy})
      : _maxPast = maxPast,
        assert(maxPast == null || policy == null, 'give maxPast or policy, not both');

  final String startOfDay;
  final String endOfDay;
  final int leadMinutes;
  final int? _maxPast;

  /// The stage policy; null means the defaults (with the legacy [maxPast] when one was given).
  final StagePolicy? policy;

  /// Legacy reader: the policy's `maxPast`, else the value given to the constructor, else 5. An endless
  /// policy (`maxPast: null`) reads as 5 here; stage code uses [stagePolicy].
  int get maxPast => policy?.maxPast ?? _maxPast ?? 5;

  /// What all stage code reads.
  StagePolicy get stagePolicy => policy ?? StagePolicy(maxPast: _maxPast ?? 5);
}

/// True when [local] (a device local time) is strictly after `endOfDay` and strictly before
/// `startOfDay`; the two times themselves are not quiet. With a work day across midnight
/// the quiet hours sit inside one day; equal times mean no quiet hours.
bool inQuietHours(TaskPrefs p, DateTime local) {
  final s = _minutes(p.startOfDay, 8 * 60);
  final e = _minutes(p.endOfDay, 17 * 60);
  final m = local.hour * 60 + local.minute;
  if (e < s) return m > e && m < s;
  if (e == s) return false;
  return m > e || m < s;
}

final RegExp _hhmm = RegExp(r'^(\d{1,2}):(\d{2})$');

/// Minutes after midnight of an "HH:MM" string. A malformed or out-of-range value (a server can send
/// anything) gives [fallback] instead of throwing inside a build method or the alert sync.
int _minutes(String hhmm, int fallback) {
  final m = _hhmm.firstMatch(hhmm.trim());
  if (m == null) return fallback;
  final h = int.parse(m[1]!), min = int.parse(m[2]!);
  return h > 23 || min > 59 ? fallback : h * 60 + min;
}
