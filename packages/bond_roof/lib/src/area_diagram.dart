import 'dart:math' as math;

import 'facet_draw.dart';
import 'facet_labels.dart';
import 'figures.dart';
import 'format.dart';
import 'labels.dart';
import 'layout.dart';
import 'model.dart';
import 'object_draw.dart';
import 'report_layout.dart';
import 'scene.dart';
import 'style.dart';

/// Plan view with facet outlines and a two-line label per facet (pitch, then area), dashed
/// holes, the chimneys and lanterns as marks, and the totals the roof has in a block at the top (four columns wide, two
/// compact). All
/// text comes from [labels]; [layout] picks the page geometry.
///
/// Options (all off by default, and the default output is unchanged): [planeTags] (facet id to a short tag) puts the tag in a
/// filled circle left of that facet's label, laid out as one block with the text (the tag alone when the text does not fit,
/// nothing when even that does not; `Scene.tags` lists the placed tags); [highlightFacets] outlines those facets thickly;
/// [areaSummary] false leaves out the totals block, the plan moves up and the scene is shorter by the height of the block.
class AreaDiagram {
  const AreaDiagram._();

  static Scene build(
    RoofModel m, {
    double? width,
    double? height,
    DiagramStyle style = DiagramStyle.report,
    RoofLabels labels = const RoofLabels(),
    ReportLayout layout = ReportLayout.wide,
    Map<String, String> planeTags = const {},
    Set<String> highlightFacets = const {},
    bool areaSummary = true,
  }) {
    width ??= layout.designWidth;
    height ??= layout.designHeight;
    final k = layoutScale(layout, width, height);
    final sp = LayoutSpec(layout, k);
    final prims = <Prim>[];
    final title = m.address.display.isEmpty ? labels.areaTitle : m.address.display;
    prims
      ..add(TextPrim(
        at: (x: sp.margin, y: sp.titleY),
        text: title,
        size: fitSize(title, width - 2 * sp.margin, sp.titleSize, sp.titleMin, bold: true),
        color: style.textColor,
        anchor: TextAnchor.start,
        bold: true,
      ))
      ..add(TextPrim(
        at: (x: sp.margin, y: sp.captionY),
        text: labels.areaCaption,
        size: sp.captionSize,
        color: 0xFF757575,
        anchor: TextAnchor.start,
      ));
    String sq(double v) => '${sqft(v)} ${labels.unitSqft}';
    final f = RoofFigures.of(m);
    final pitch = f.pitch;
    // Only what the roof has: no cell for a thing it does not carry.
    final cells = <(String, String)>[
      (labels.totalArea, sq(f.areaSqft)),
      if (f.hasBothKinds) (labels.totalsRoofingPitched, sq(f.pitchedSqft)),
      if (f.hasBothKinds) (labels.totalsRoofingFlat, sq(f.flatSqft)),
      if (pitch != null) (labels.pitch, pitchLabel(pitch, labels: labels)),
      if (f.chimneys > 0) (labels.totalsChimneys, '${f.chimneys}'),
      if (f.lanterns > 0) (labels.totalsLanterns, '${f.lanterns}'),
      if (f.units > 0) (labels.totalsUnits, '${f.units}'),
    ];
    final cols = layout.figureColumns;
    final colW = (width - 2 * sp.margin) / cols;
    final rows = ReportLayout.rowsFor(cells.length, cols);
    // Without the totals block the scene is shorter by its rows (the plan keeps its size and moves up).
    if (!areaSummary) height -= rows * sp.areaRowPitch;
    for (final (i, c) in (areaSummary ? cells : const <(String, String)>[]).indexed) {
      final x0 = sp.margin + (i % cols) * colW, y0 = sp.areaHeaderTop + (i ~/ cols) * sp.areaRowPitch;
      final capText = layout == ReportLayout.wide ? c.$1 : ellipsize(c.$1, colW - 6, sp.areaCaptionSize);
      prims
        ..add(TextPrim(at: (x: x0, y: y0), text: capText, size: sp.areaCaptionSize, color: 0xFF757575, anchor: TextAnchor.start))
        ..add(TextPrim(
          at: (x: x0, y: y0 + sp.areaValueDy),
          text: c.$2,
          size: sp.areaValueSize,
          color: style.textColor,
          anchor: TextAnchor.start,
          bold: true,
        ));
    }

    final footer = footerLines(labels.footerArea, width, sp);
    final bottomReserve = layout == ReportLayout.wide ? sp.planBottomMin : math.max(sp.planBottomMin, footerHeight(footer, sp));
    final area = (
      l: sp.planSide,
      t: sp.areaHeaderTop + sp.areaPlanPad + (areaSummary ? rows : 0) * sp.areaRowPitch,
      r: width - sp.planSide,
      b: height - bottomReserve,
    );
    final fit = PlanFit(m,
        left: area.l + sp.planInsetX, top: area.t + sp.planInsetTop, right: area.r - sp.planInsetX, bottom: area.b - sp.planInsetBottom);
    final polys = [for (final f in m.facets) fit.mapAll(f.polygon)];
    final marks = objectMarks(m, fit, objectMinSide(layout, k));
    // Facet labels keep clear of the openings and of the marks.
    final holes = [for (final h in m.holes) fit.mapAll(h.polygon), for (final mk in marks) mk.polygon];
    for (final (i, f) in m.facets.indexed) {
      addFacetPrims(prims, f, polys[i], style, stroke: 0xFF455A64, strokeWidth: 1.8 * k, k: k);
    }
    for (final h in m.holes) {
      prims.add(PolyPrim(
        pts: fit.mapAll(h.polygon),
        stroke: style.holeStroke,
        width: 1.8 * k,
        dashed: true,
      ));
    }

    addObjectMarks(prims, marks, style, labels, layout, k);
    addHighlights(prims, [for (final (i, f) in m.facets.indexed) if (highlightFacets.contains(f.id)) polys[i]], style, k);

    // Facet labels at the pole of inaccessibility; shrink the text until the label box fits
    // inside the facet, hide it if it never does.
    final maxSize = layout == ReportLayout.wide ? math.max(layout.minLabelSize, style.fontSize * 1.2 * k) : 16.0;
    final minSize = layout == ReportLayout.wide ? 8.5 * k : layout.minLabelSize;
    var hidden = 0, placed = 0;
    final labelPrims = <Prim>[], placedTags = <SceneTag>[];
    for (final (i, f) in m.facets.indexed) {
      final line1 = pitchLabel(f.kind == FacetKind.flat ? 0 : f.pitchRise, labels: labels);
      final line2 = sqft(f.areaSqft);
      // A borderline facet gets a third line, "Low slope"; when that does not fit, the two-line
      // label is used and the orange outline alone carries the flag.
      final withMarker = f.isBorderline;
      final tag = planeTags[f.id];
      final threeLines = [line1, line2, if (withMarker) labels.lowSlopeMarker];
      final fit2 = placeFacetLabel(polys[i], holes, threeLines, maxSize, minSize, k, tag: tag) ??
          (withMarker ? placeFacetLabel(polys[i], holes, [line1, line2], maxSize, minSize, k, tag: tag) : null);
      if (fit2 == null) {
        hidden++;
        // The text does not fit: the tag alone, or nothing.
        final alone = tag == null ? null : placeTagOnly(polys[i], holes, tag, maxSize, minSize, k);
        if (alone != null) {
          addTag(labelPrims, style, alone.at, alone.radius, alone.size, tag!);
          placedTags.add(SceneTag(facetId: f.id, text: tag, at: alone.at, radius: alone.radius, withLabel: false));
        }
        continue;
      }
      placed++;
      final (:at, :size, :lines, :tagX, :tagY, :tagR, :textX) = fit2;
      if (tag != null) {
        final c = (x: tagX!, y: tagY!);
        addTag(labelPrims, style, c, tagR!, size, tag);
        placedTags.add(SceneTag(facetId: f.id, text: tag, at: c, radius: tagR));
      }
      const pitch = 1.24;
      for (final (n, text) in lines.indexed) {
        final dy = (n - (lines.length - 1) / 2) * pitch * size;
        final marker = withMarker && lines.length == 3 && n == 2;
        labelPrims.add(TextPrim(
          at: (x: textX ?? at.x, y: at.y + dy),
          text: text,
          size: marker ? size * 0.9 : size,
          color: marker ? style.borderlineStroke : style.textColor,
          bold: n == 0 || marker,
        ));
      }
    }
    prims.addAll(labelPrims);

    addCompass(prims, (x: width - sp.compassInsetX, y: height - sp.compassInsetY), sp, style, north: labels.compassNorth);
    addFooter(prims, footer, height, style, sp);

    return Scene(
      width: width,
      height: height,
      background: style.background,
      prims: prims,
      hiddenLabels: hidden,
      placedLabels: placed,
      title: labels.areaCaption,
      regions: [for (final (i, f) in m.facets.indexed) SceneRegion(id: f.id, pts: polys[i])],
      tags: placedTags,
    );
  }
}
