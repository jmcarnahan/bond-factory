import 'dart:math' as math;

import 'layout.dart';
import 'metrics.dart';
import 'model.dart';
import 'polylabel.dart';
import 'style.dart';

/// Where one facet label goes: the text block centred at [at] (or, with a tag, the tag disc at ([tagX], [tagY]) and the text
/// block centred at ([textX], [at].y)).
typedef FacetLabelFit = ({Pt at, double size, List<String> lines, double? tagX, double? tagY, double? tagR, double? textX});

/// Radius of the tag disc for [tag] at label text size [size]: [tagRadiusFactor] times the size, wider for a long tag.
double tagRadiusFor(String tag, double size) => math.max(tagRadiusFactor * size, textWidth(tag, size, bold: true) / 2 + 0.25 * size);

/// Finds the largest text size (from [maxSize] down to [minSize] in half steps) at which the
/// label [lines] fit inside [poly] and clear of [holes], centred on the pole of inaccessibility
/// or, failing that, on the nearest grid point inside. Null when it never fits.
///
/// With a [tag], the block is the tag disc, a gap and then the text, and the disc sits on the first line's height; the
/// whole block is what has to fit.
FacetLabelFit? placeFacetLabel(
    List<Pt> poly, List<List<Pt>> holes, List<String> lines, double maxSize, double minSize, double k,
    {String? tag}) {
  final pole = polylabel([poly], precision: 0.5 * k);
  List<Pt>? grid;
  for (var s = maxSize; s >= minSize; s -= 0.5) {
    var w = 0.0;
    for (final (n, t) in lines.indexed) {
      w = math.max(w, textWidth(t, s, bold: n != 1));
    }
    var hw = (w + 4) / 2;
    var hh = s * (lines.length == 2 ? 2.35 : 1.24 * (lines.length - 1) + 1.11) / 2;
    final r = tag == null ? 0.0 : tagRadiusFor(tag, s);
    final gap = tagGapFactor * s;
    final dy0 = -(lines.length - 1) / 2 * 1.24 * s; // first line, relative to the block centre
    if (tag != null) {
      hw = (2 * r + gap + w + 4) / 2;
      hh = math.max(hh, math.max(-(dy0 - r), dy0 + r));
    }
    FacetLabelFit at(Pt c) {
      if (tag == null) return (at: c, size: s, lines: lines, tagX: null, tagY: null, tagR: null, textX: null);
      final left = c.x - hw + 2;
      return (at: c, size: s, lines: lines, tagX: left + r, tagY: c.y + dy0, tagR: r, textX: left + 2 * r + gap + w / 2);
    }

    if (labelFits(poly, holes, pole.point, hw, hh)) return at(pole.point);
    grid ??= _grid(poly, pole.point, 5 * k);
    for (final c in grid) {
      if (labelFits(poly, holes, c, hw, hh)) return at(c);
    }
  }
  return null;
}

/// The tag disc alone (the text did not fit): the largest size from [maxSize] down to [minSize] at which the disc fits
/// inside [poly] and clear of [holes], at the pole or the nearest grid point. Returns (centre, radius, size) or null.
({Pt at, double radius, double size})? placeTagOnly(
    List<Pt> poly, List<List<Pt>> holes, String tag, double maxSize, double minSize, double k) {
  final pole = polylabel([poly], precision: 0.5 * k);
  List<Pt>? grid;
  for (var s = maxSize; s >= minSize; s -= 0.5) {
    final r = tagRadiusFor(tag, s), h = r + 1;
    if (labelFits(poly, holes, pole.point, h, h)) return (at: pole.point, radius: r, size: s);
    grid ??= _grid(poly, pole.point, 5 * k);
    for (final c in grid) {
      if (labelFits(poly, holes, c, h, h)) return (at: c, radius: r, size: s);
    }
  }
  return null;
}

/// Grid points inside [poly] at least a few steps from its outline, nearest to [near] first.
List<Pt> _grid(List<Pt> poly, Pt near, double step) {
  var minX = double.infinity, minY = double.infinity, maxX = -double.infinity, maxY = -double.infinity;
  for (final p in poly) {
    minX = math.min(minX, p.x);
    minY = math.min(minY, p.y);
    maxX = math.max(maxX, p.x);
    maxY = math.max(maxY, p.y);
  }
  final pts = <Pt>[];
  for (var x = minX + step; x < maxX; x += step) {
    for (var y = minY + step; y < maxY; y += step) {
      if (signedDistanceToPolygon((x: x, y: y), poly) > step) pts.add((x: x, y: y));
    }
  }
  double d(Pt p) => math.pow(p.x - near.x, 2) + math.pow(p.y - near.y, 2).toDouble();
  pts.sort((a, b) => d(a).compareTo(d(b)));
  return pts;
}

/// True when the axis-aligned box centred at [c] lies inside [poly] and clear of every hole.
bool labelFits(List<Pt> poly, List<List<Pt>> holes, Pt c, double hw, double hh) {
  if (!_boxInside(poly, c, hw, hh)) return false;
  final box = Obb(c.x, c.y, hw, hh);
  for (final h in holes) {
    if (pointInPolygon(c, h)) return false;
    for (var i = 0, j = h.length - 1; i < h.length; j = i++) {
      if (box.crossesSegment(h[j], h[i], margin: 3)) return false;
    }
  }
  return true;
}

/// True when the axis-aligned box centred at [c] lies inside [poly] (perimeter sampled, and no
/// polygon vertex pokes into the box).
bool _boxInside(List<Pt> poly, Pt c, double hw, double hh) {
  const steps = 6;
  for (var i = 0; i <= steps; i++) {
    final fx = -hw + 2 * hw * i / steps, fy = -hh + 2 * hh * i / steps;
    for (final p in [
      (x: c.x + fx, y: c.y - hh),
      (x: c.x + fx, y: c.y + hh),
      (x: c.x - hw, y: c.y + fy),
      (x: c.x + hw, y: c.y + fy),
    ]) {
      if (!pointInPolygon(p, poly)) return false;
    }
  }
  for (final v in poly) {
    if ((v.x - c.x).abs() < hw && (v.y - c.y).abs() < hh) return false;
  }
  return true;
}
