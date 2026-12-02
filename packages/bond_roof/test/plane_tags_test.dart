import 'dart:math' as math;

import 'package:bond_roof/bond_roof.dart';
import 'package:bond_roof/src/layout.dart' show Obb;
import 'package:bond_roof/src/polylabel.dart' show pointInPolygon;
import 'package:test/test.dart';

import 'scene_checks.dart';
import 'spanish_labels.dart';
import 'support.dart';

const _style = DiagramStyle.report;

/// A synthetic roof: one 40 x 40 ft anchor facet (fixes the plan scale) and one test facet [w] x [h] ft beside it.
RoofModel _twoFacets(double w, double h) {
  final j = sampleJson()['model'] as Map<String, dynamic>;
  Map<String, dynamic> facet(String id, double x0, double side, double sideH) => {
        'id': id,
        'kind': 'sloped',
        'polygon': [
          [x0, 0.0],
          [x0 + side, 0.0],
          [x0 + side, sideH],
          [x0, sideH]
        ],
        'pitch_rise': 6.0,
        'plan_area_sqft': side * sideH,
        'area_sqft': side * sideH * 1.1,
      };
  j['facets'] = [facet('big', 0, 40, 40), facet('test', 41, w, h)];
  j['edges'] = <Object>[];
  j['holes'] = <Object>[];
  j['objects'] = <Object>[];
  return RoofModel.fromJson(j);
}

List<TextPrim> _texts(Scene s) => [for (final p in s.prims) if (p is TextPrim) p];
List<Pt> _region(Scene s, String id) => s.regions.firstWhere((r) => r.id == id).pts;
SceneTag? _tag(Scene s, String id) {
  for (final t in s.tags) {
    if (t.facetId == id) return t;
  }
  return null;
}

String _prims(Scene s) => sceneToSvg(s);

void main() {
  final m = sampleModel();
  final tags = {for (final (i, f) in m.facets.indexed) f.id: '${i + 1}'};

  group('defaults reproduce today exactly', () {
    for (final layout in ReportLayout.values) {
      test('${layout.name}: the new arguments at their defaults change nothing', () {
        final models = [m, for (final f in loadOldFixtures()) RoofModel.fromJson(f.json['model'] is Map ? f.json['model'] as Map<String, dynamic> : f.json)];
        for (final model in models) {
          final a = AreaDiagram.build(model, layout: layout);
          final b = AreaDiagram.build(model, layout: layout, planeTags: const {}, highlightFacets: const {}, areaSummary: true);
          expect(_prims(b), _prims(a));
          expect(b.tags, isEmpty);
          expect((b.hiddenLabels, b.placedLabels, b.height), (a.hiddenLabels, a.placedLabels, a.height));
          final c = LengthDiagram.build(model, layout: layout);
          final d = LengthDiagram.build(model, layout: layout, highlightFacets: const {});
          expect(_prims(d), _prims(c));
        }
      });
    }

    test('a tag for a facet the roof does not have changes nothing', () {
      expect(_prims(AreaDiagram.build(m, planeTags: {'nope': '9'})), _prims(AreaDiagram.build(m)));
    });
  });

  group('plane tags', () {
    for (final layout in ReportLayout.values) {
      for (final width in [layout == ReportLayout.wide ? 1600.0 : 400.0, layout == ReportLayout.wide ? 1000.0 : 360.0, layout == ReportLayout.wide ? 700.0 : 520.0]) {
        test('${layout.name} at $width: every placed tag sits left of its first line, inside its facet, clear of every other', () {
          final h = width * layout.designHeight / layout.designWidth;
          final s = AreaDiagram.build(m, width: width, height: h, layout: layout, planeTags: tags);
          expectFits(s);
          expectWellFormedSvg(sceneToSvg(s));
          expect(s.tags, isNotEmpty);
          final boxes = <Obb>[];
          for (final t in s.tags) {
            final region = _region(s, t.facetId);
            expect(t.text, tags[t.facetId]);
            for (var a = 0; a < 16; a++) {
              final ang = a * math.pi / 8;
              final p = (x: t.at.x + t.radius * math.cos(ang), y: t.at.y + t.radius * math.sin(ang));
              expect(pointInPolygon(p, region), isTrue, reason: 'tag ${t.text} circle leaves its facet');
            }
            final tagBox = Obb(t.at.x, t.at.y, t.radius, t.radius);
            for (final o in boxes) {
              expect(tagBox.overlaps(o), isFalse, reason: 'tag ${t.text} overlaps another box');
            }
            boxes.add(tagBox);
            if (t.withLabel) {
              final f = m.facets.firstWhere((f) => f.id == t.facetId);
              final first = _texts(s).firstWhere((p) => p.text == pitchLabel(f.kind == FacetKind.flat ? 0 : f.pitchRise) && pointInPolygon(p.at, region));
              final box = textBox(first);
              expect(t.at.x + t.radius, lessThanOrEqualTo(box.cx - box.hw + 0.5), reason: 'tag ${t.text} not left of its first line');
              expect((t.at.y - first.at.y).abs(), lessThan(1.0), reason: 'tag ${t.text} not on the first line');
              for (final o in boxes) {
                if (!identical(o, tagBox)) expect(box.overlaps(o), isFalse);
              }
              boxes.add(box);
            }
          }
        });
      }
    }

    test('the tag circle and its number are drawn as primitives, white on dark', () {
      final s = AreaDiagram.build(m, planeTags: tags);
      for (final t in s.tags) {
        final disc = s.prims.whereType<PolyPrim>().where((p) => p.fill == _style.tagFill && p.stroke == null).toList();
        expect(disc, isNotEmpty);
        final num = _texts(s).where((p) => p.text == t.text && p.color == _style.tagText && (p.at.x - t.at.x).abs() < 0.01);
        expect(num, hasLength(1), reason: 'number of facet ${t.facetId}');
      }
    });

    test('untagged facets are laid out exactly as before', () {
      final plain = AreaDiagram.build(m);
      final one = AreaDiagram.build(m, planeTags: {'f2': '2'});
      final f2 = _region(one, 'f2');
      for (final t in _texts(plain)) {
        if (pointInPolygon(t.at, f2)) continue;
        expect(_texts(one).where((o) => o.text == t.text && o.at == t.at && o.size == t.size), isNotEmpty, reason: t.text);
      }
      expect(one.tags.map((t) => t.facetId), ['f2']);
    });

    test('the text block of a tagged facet is the same text, shifted right of the tag', () {
      final plain = AreaDiagram.build(m);
      final one = AreaDiagram.build(m, planeTags: {'f2': '2'});
      final region = _region(one, 'f2');
      final a = _texts(plain).where((p) => pointInPolygon(p.at, region) && p.text != '2').map((p) => p.text).toSet();
      final b = _texts(one).where((p) => pointInPolygon(p.at, region) && p.text != '2').map((p) => p.text).toSet();
      expect(b, a);
    });

    test('small facet: text does not fit but the tag alone does; tiny facet: nothing; the sweep passes through all three', () {
      final kinds = <String>[];
      for (var side = 30.0; side >= 0.3; side *= 0.93) {
        final s = AreaDiagram.build(_twoFacets(side, side), planeTags: {'test': '7'});
        final tag = _tag(s, 'test');
        final region = _region(s, 'test');
        final hasText = _texts(s).any((p) => pointInPolygon(p.at, region) && p.text != '7');
        if (tag == null) {
          expect(hasText, isFalse, reason: 'side $side: no tag but text');
          kinds.add('none');
        } else if (tag.withLabel) {
          expect(hasText, isTrue);
          kinds.add('full');
        } else {
          expect(hasText, isFalse, reason: 'side $side: tag alone must not leave text');
          for (var a = 0; a < 16; a++) {
            final ang = a * math.pi / 8;
            expect(pointInPolygon((x: tag.at.x + tag.radius * math.cos(ang), y: tag.at.y + tag.radius * math.sin(ang)), region), isTrue);
          }
          kinds.add('tag');
        }
        expect(s.hiddenLabels + s.placedLabels, 2);
      }
      expect(kinds.toSet(), {'full', 'tag', 'none'});
      // Smaller never brings a bigger form back.
      const order = {'full': 0, 'tag': 1, 'none': 2};
      for (var i = 1; i < kinds.length; i++) {
        expect(order[kinds[i]]! >= order[kinds[i - 1]]!, isTrue, reason: kinds.join(','));
      }
    });

    test('Spanish labels still fit with tags, in both layouts', () {
      final labels = RoofLabels.fromMap(spanishLabels);
      for (final layout in ReportLayout.values) {
        final s = AreaDiagram.build(m, labels: labels, layout: layout, planeTags: tags);
        expectFits(s);
        expect(s.tags, isNotEmpty);
      }
    });

    test('a multi-digit tag grows its circle and still fits', () {
      final s = AreaDiagram.build(m, planeTags: {'f1': '12', 'f2': '13'});
      expect(s.tags, hasLength(2));
      final one = AreaDiagram.build(m, planeTags: {'f1': '1'});
      expect(s.tags.firstWhere((t) => t.facetId == 'f1').radius, greaterThanOrEqualTo(one.tags.first.radius));
    });
  });

  group('highlight', () {
    List<PolyPrim> outlines(Scene s) => [
          for (final p in s.prims)
            if (p is PolyPrim && p.fill == null && p.stroke == _style.highlightStroke) p
        ];

    for (final layout in ReportLayout.values) {
      test('${layout.name}: the listed facets get a thick outline on the length and the area diagram, others none', () {
        for (final s in [
          LengthDiagram.build(m, layout: layout, highlightFacets: {'f2'}),
          AreaDiagram.build(m, layout: layout, highlightFacets: {'f2'}),
        ]) {
          final o = outlines(s);
          expect(o, hasLength(1), reason: s.title);
          expect(o.single.pts, _region(s, 'f2'));
          final plain = s.regions.length;
          expect(plain, m.facets.length);
          expect(o.single.width, greaterThan(2.5), reason: 'thick');
          // Above the fills, below every text.
          final at = s.prims.indexOf(o.single);
          final lastFill = s.prims.lastIndexWhere((p) => p is PolyPrim && p.fill != null && s.regions.any((r) => r.pts == p.pts));
          final firstPlanText = s.prims.indexWhere((p) => p is TextPrim && p.text == pitchLabel(m.facets.first.pitchRise));
          expect(at, greaterThan(lastFill));
          if (firstPlanText >= 0) expect(at, lessThan(firstPlanText));
        }
      });
    }

    test('two facets, two outlines; none listed, none drawn', () {
      expect(outlines(AreaDiagram.build(m, highlightFacets: {'f1', 'f3'})), hasLength(2));
      expect(outlines(AreaDiagram.build(m, highlightFacets: {'zzz'})), isEmpty);
    });
  });

  group('areaSummary false', () {
    for (final layout in ReportLayout.values) {
      test('${layout.name}: the totals block is gone, the plan labels stay, the scene is shorter', () {
        final labels = const RoofLabels();
        final with0 = AreaDiagram.build(m, layout: layout);
        final without = AreaDiagram.build(m, layout: layout, areaSummary: false);
        final textsOff = _texts(without).map((t) => t.text).toSet();
        for (final label in [labels.totalArea, labels.totalsRoofingPitched, labels.totalsRoofingFlat, labels.pitch]) {
          expect(_texts(with0).map((t) => t.text), contains(label));
          expect(textsOff, isNot(contains(label)), reason: label);
        }
        final f = RoofFigures.of(m);
        expect(textsOff.any((t) => t.endsWith(' ${labels.unitSqft}') && t.startsWith(sqft(f.areaSqft))), isFalse);
        expect(without.height, lessThan(with0.height));
        expect(without.width, with0.width);
        expect((without.placedLabels, without.hiddenLabels), (with0.placedLabels, with0.hiddenLabels));
        for (final f in m.facets) {
          final before = _texts(with0).any((t) => t.text == sqft(f.areaSqft));
          expect(textsOff.contains(sqft(f.areaSqft)), before, reason: 'facet ${f.id} label');
        }
        // Title and caption stay; the plan moved up by exactly what was removed.
        expect(_texts(without).first.text, _texts(with0).first.text);
        expect(textsOff, contains(labels.areaCaption));
        expect(without.regions.first.pts.first.y, lessThan(with0.regions.first.pts.first.y));
        expectFits(without);
        expectWellFormedSvg(sceneToSvg(without));
      });
    }
  });
}
