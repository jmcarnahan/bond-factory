import 'dart:math' as math;

import 'model.dart';
import 'scene.dart';
import 'hatch.dart';
import 'style.dart';

/// Adds one facet to [prims]: a facet typed `flat` (envelope 0.4) gets the neutral fill and a
/// hatch, any other facet the fill of its [FacetKind]; a borderline one is outlined in
/// [DiagramStyle.borderlineStroke]. A facet without the 0.4 keys is drawn as before.
void addFacetPrims(
  List<Prim> prims,
  RoofFacet f,
  List<Pt> pts,
  DiagramStyle style, {
  required int stroke,
  required double strokeWidth,
  required double k,
  int? flatStroke,
  double? flatStrokeWidth,
}) {
  // A flat roof facet may be outlined differently (the length diagram's thin dark seam line).
  final isFlat = f.isFlatRoofType;
  final baseStroke = isFlat ? (flatStroke ?? stroke) : stroke;
  final baseW = isFlat ? (flatStrokeWidth ?? strokeWidth) : strokeWidth;
  final outline = f.isBorderline ? style.borderlineStroke : baseStroke;
  final outlineW = f.isBorderline ? strokeWidth * 1.8 + 1 : baseW;
  if (!f.isFlatRoofType) {
    prims.add(PolyPrim(
      pts: pts,
      fill: f.kind == FacetKind.flat ? style.flatFill : style.slopedFill,
      stroke: outline,
      width: outlineW,
    ));
    return;
  }
  prims
    ..add(PolyPrim(pts: pts, fill: style.flatRoofFill))
    ..addAll(hatchLines(pts, spacing: 9 * k, width: 1.6 * k, color: style.hatchColor))
    ..add(PolyPrim(pts: pts, stroke: outline, width: outlineW));
}

/// The thick outline of every highlighted facet ([polys] in scene pixels), above the fills and below the labels.
void addHighlights(List<Prim> prims, List<List<Pt>> polys, DiagramStyle style, double k) {
  for (final pts in polys) {
    prims.add(PolyPrim(pts: pts, stroke: style.highlightStroke, width: highlightStrokePx * k));
  }
}

/// A plane tag: a filled circle at [c] with radius [r] and [text] on it in [size] px, white on the tag colour.
void addTag(List<Prim> prims, DiagramStyle style, Pt c, double r, double size, String text) {
  const n = 24;
  prims
    ..add(PolyPrim(pts: [for (var i = 0; i < n; i++) (x: c.x + r * math.cos(2 * math.pi * i / n), y: c.y + r * math.sin(2 * math.pi * i / n))], fill: style.tagFill))
    ..add(TextPrim(at: c, text: text, size: size, color: style.tagText, bold: true));
}
