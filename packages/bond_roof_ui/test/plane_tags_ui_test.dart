import 'dart:convert';
import 'dart:io';

import 'package:bond_roof/bond_roof.dart';
import 'package:bond_roof_ui/bond_roof_ui.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

RoofMeasurement _envelope() => RoofMeasurement.parseAny(
    jsonDecode(File('../../fixtures/roof_engine/roof_measurement_0.7_sample.json').readAsStringSync()) as Map<String, dynamic>);

Future<void> _pump(WidgetTester tester, Widget strip) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(1280, 4000);
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(home: Scaffold(body: SingleChildScrollView(child: SizedBox(width: 1280, child: strip)))));
  await tester.pump();
}

List<Scene> _scenes(WidgetTester tester) => [for (final v in tester.widgetList<RoofDiagramView>(find.byType(RoofDiagramView))) v.scene];

void main() {
  final m = _envelope();
  final tags = {for (final (i, f) in m.model.facets.indexed) f.id: '${i + 1}'};

  test('RoofReport.pages: defaults equal the old call; the options reach the area scene and the highlight reaches both diagrams', () {
    final plain = RoofReport.pages(m.model, layout: ReportLayout.compact);
    final same = RoofReport.pages(m.model, layout: ReportLayout.compact, planeTags: const {}, highlightFacets: const {}, areaSummary: true);
    for (var i = 0; i < 3; i++) {
      expect(sceneToSvg(same[i]), sceneToSvg(plain[i]));
    }
    final on = RoofReport.pages(m.model, layout: ReportLayout.compact, planeTags: tags, highlightFacets: {'f1'}, areaSummary: false);
    expect(on[1].tags, isNotEmpty);
    expect(on[1].height, lessThan(plain[1].height));
    for (final s in on.take(2)) {
      expect(s.prims.whereType<PolyPrim>().where((p) => p.stroke == DiagramStyle.report.highlightStroke), hasLength(1));
    }
  });

  testWidgets('RoofReportStrip hands the options to the painted scenes and rebuilds when they change', (tester) async {
    await _pump(tester, RoofReportStrip(measurement: m, showActions: false));
    expect(_scenes(tester)[1].tags, isEmpty);
    final h0 = _scenes(tester)[1].height;
    await _pump(tester, RoofReportStrip(measurement: m, showActions: false, planeTags: tags, highlightFacets: const {'f2'}, areaSummary: false));
    final s = _scenes(tester);
    expect(s[1].tags.map((t) => t.text), containsAll(['1', '2']));
    expect(s[1].height, lessThan(h0));
    expect(s[0].prims.whereType<PolyPrim>().where((p) => p.stroke == DiagramStyle.report.highlightStroke), hasLength(1));
    expect(tester.takeException(), isNull);
  });
}
