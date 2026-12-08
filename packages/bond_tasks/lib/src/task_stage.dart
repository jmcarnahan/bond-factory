/// Notice stages on the device and the one notice id shared by every delivery path.
library;

import 'dart:convert';

import 'package:crypto/crypto.dart';

import 'task.dart';
import 'task_enums.dart';

part 'stage_plan.dart';
part 'stage_policy.dart';

/// Where a task stands relative to its notice stages (see [stageOf]).
///
/// A banner belongs only to [close], [due] and [past]. [upcoming] is any dated task before its first stage,
/// possibly weeks ahead, and [none] is undated, closed or finished: show nothing for those two.
enum TaskStage { none, upcoming, close, due, past }

enum NoticeAction {
  done('done'),
  snooze('snooze'),
  cancel('cancel');

  const NoticeAction(this.wire);
  final String wire;

  static NoticeAction? fromWire(String? s) {
    for (final a in values) {
      if (a.wire == s) return a;
    }
    return null;
  }
}

/// The local notification category id registered on iOS (it carries the Done, Snooze and Cancel buttons).
/// An Apple push has no category by default: its buttons show only if the app's server sends this category.
const kNoticeCategory = 'bond.task';

/// One scheduled stage: [stage] is `close`, `due` or `past`; [last] marks the final past notice.
class StageTime {
  const StageTime({required this.stage, required this.seq, required this.at, this.last = false, this.sendAt});

  final String stage;
  final int seq;

  /// When the stage starts.
  final DateTime at;
  final bool last;

  /// When the notice is actually sent: [at], or deferred to the start of the work day when [at] falls
  /// in quiet hours; null when a later notice supersedes it. The `due` stage is always sent in its
  /// window (15 minutes by default; timed and date-only); quiet hours defer only past stages and the `close` stage
  /// of a date-only task.
  final DateTime? sendAt;
}

/// The schedule of [t] for a recipient of every stage (close, due and past), in the device zone.
///
/// `close` starts at `dueAt` minus the lead; `due` at `dueAt`; `past` seq 0 at `dueAt` plus the policy's
/// `overdueAfterMinutes` (15 by default) and seq k >= 1 at the policy's daily time (start of day by default) on
/// the due local date + k days (calendar days, never 24-hour blocks). Past 0 is left out when it would not start
/// before past 1. Local wall times are built with `DateTime(y, m, d, h, min)`. Each [StageTime.sendAt] follows
/// the quiet hours rule: `due` and the `close` of a timed task are always sent at their time; past stages and
/// the `close` of a date-only task move to the next start of the work day if still current then, else null.
/// With `QuietHours.none` every stage is sent at its time.
///
/// Stages starting more than [pastDays] before [nowUtc] are left out, as are stages that start before the
/// task's [Task.snoozedUntil]. The upper bound is [through] when given; else an endless series (policy
/// `maxPast` null) stops at [nowUtc] + 7 days and a finite one lists every stage.
///
/// An undated or closed task, a timed task whose `dueAt` is unknown, or a "none" task under
/// `noneSilencesAll` gives `[]`. A date-only task with no `dueAt` is scheduled from the device's `endOfDay` of its date.
List<StageTime> stageTimes(Task t, TaskPrefs p, DateTime nowUtc, {int pastDays = 7, DateTime? through}) =>
    _Geo.of(t, p, _Role.every)?.listing(nowUtc, pastDays, through) ?? const [];

/// The schedule of [t] for [userId], who is on this device. Close and due go to the responsible user
/// (assignee, else owner); past goes to them and to the owner. Anyone else gets `[]`.
///
/// Documented limit: for a date-only task of another user whose `dueAt` is unknown the device does not
/// know that user's end of day, so only the daily stages (seq 1 and up) are listed.
List<StageTime> stageTimesFor(Task t, TaskPrefs p, DateTime nowUtc,
    {required String userId, int pastDays = 7, DateTime? through}) {
  final role = _roleOf(t, userId);
  return role == null ? const [] : _Geo.of(t, p, role)?.listing(nowUtc, pastDays, through) ?? const [];
}

_Geo? _geoFor(Task t, TaskPrefs p, String? userId) {
  if (userId == null) return _Geo.of(t, p, _Role.every);
  final role = _roleOf(t, userId);
  return role == null ? null : _Geo.of(t, p, role);
}

/// The stage that is current at [nowUtc], or null: close from its start to `dueAt`, due until the earlier of
/// the next stage and `dueWindowMinutes` (15 by default) after `dueAt`, then past until the next one; the last
/// past stage of a finite series ends where the next one would start. Between the due window and past 0 nothing
/// is current, and neither is a stage that started before [Task.snoozedUntil]. With [userId] the schedule is
/// that user's ([stageTimesFor]).
StageTime? currentStage(Task t, TaskPrefs p, DateTime nowUtc, {String? userId}) =>
    _geoFor(t, p, userId)?.current(nowUtc);

/// What a banner shows: `upcoming` for a dated task before its first stage, else the current stage's
/// kind, else `none` (undated, closed, unknown `dueAt`, silenced, in the due-window gap, or after the last stage).
/// A snoozed task past its first stage reads `none`, not `upcoming`.
TaskStage stageOf(Task t, TaskPrefs p, DateTime nowUtc, {String? userId}) {
  final geo = _geoFor(t, p, userId);
  final first = geo?.firstAt;
  if (geo == null || first == null) return TaskStage.none;
  if (nowUtc.isBefore(first)) return TaskStage.upcoming;
  return switch (geo.current(nowUtc)?.stage) {
    'close' => TaskStage.close,
    'due' => TaskStage.due,
    'past' => TaskStage.past,
    _ => TaskStage.none,
  };
}

/// True when the current stage may be claimed at [nowUtc]: its [StageTime.sendAt] has come, and either it
/// is exempt from quiet hours (`due`, or `close` of a timed task, or any stage under `QuietHours.none`) or
/// [nowUtc] is not in quiet hours.
bool isSendableNow(Task t, TaskPrefs p, DateTime nowUtc, {String? userId}) {
  final c = currentStage(t, p, nowUtc, userId: userId);
  final at = c?.sendAt;
  if (c == null || at == null || at.isAfter(nowUtc)) return false;
  if (p.stagePolicy.quietHours == QuietHours.none) return true;
  if (c.stage == 'due' || (c.stage == 'close' && t.dueTime != null)) return true;
  return !inQuietHours(p, nowUtc.toLocal());
}

/// A stored lead above this is accepted on input and counts as this when used.
const int kMaxLeadMinutes = 10080;

/// The part of a notice id that changes when the deadline moves: `dueAt` in epoch minutes for a
/// timed task, the ISO `dueDate` for a date-only task, and an empty string for an undated task.
/// A timed task whose `dueAt` is not known yet also gives an empty string (it has no stages until the
/// server's `dueAt` arrives; falling back to the date would change the id later and notify twice).
String deadlineToken(Task t) {
  if (t.dueDate == null) return '';
  if (t.dueTime != null) {
    final at = t.dueAt;
    return at == null ? '' : (at.millisecondsSinceEpoch ~/ 60000).toString();
  }
  return t.dueDate!;
}

/// The notice id: `sha256("task|user|stage|seq|token")` as hex, first 32 characters.
String noticeId(String taskId, String userId, String stage, int seq, String token) =>
    sha256.convert(utf8.encode('$taskId|$userId|$stage|$seq|$token')).toString().substring(0, 32);

/// FNV-1a 32-bit over the UTF-8 bytes, masked to 31 bits (the local notification id).
int fnv1a31(String s) {
  // The product is split into 16-bit halves: on the web an int is a double, and h * prime would pass 2^53.
  var h = 0x811c9dc5;
  for (final b in utf8.encode(s)) {
    h ^= b;
    final lo = (h & 0xFFFF) * 0x01000193;
    final hi = (((h >> 16) & 0xFFFF) * 0x0193) & 0xFFFF; // only the low 16 bits of hi * prime survive << 16
    h = (lo + hi * 0x10000) & 0xFFFFFFFF;
  }
  return h & 0x7FFFFFFF;
}
