import 'model.dart';

const _defaultEdgeColors = <EdgeType, int>{
  EdgeType.eave: 0xFF2E7D32,
  EdgeType.ridge: 0xFF8BC34A,
  EdgeType.hip: 0xFF5E35B1,
  EdgeType.valley: 0xFFE53935,
  EdgeType.rake: 0xFFFBC02D,
  EdgeType.stepFlashing: 0xFF8D6E63,
  EdgeType.wallFlashing: 0xFF1E88E5,
  EdgeType.transition: 0xFFD81B60,
  EdgeType.unspecified: 0xFF26A69A,
  EdgeType.flatEdge: 0xFF00838F,
  EdgeType.levelChange: 0xFF37474F,
  EdgeType.flatSeam: 0xFF5A5A5A,
};

/// Stroke width factor per edge type (1.0 when absent): a level change is drawn heavier so it
/// reads as a step, not as another edge.
const _defaultEdgeWidth = <EdgeType, double>{EdgeType.levelChange: 1.8};

/// Flat-roof seams are thin lines: 1.2 px at the 1600 px scene width (the base stroke is 3).
const double flatSeamStrokePx = 1.2;

/// A level change's label names the step only when the jump is at least this many feet.
const double levelChangeStepMinFt = 3.0;

/// Outline and letter colour of a chimney, a lantern and a unit: dark, so they read as objects and not as one more edge type.
const _defaultObjectColors = <ObjectKind, int>{
  ObjectKind.chimney: 0xFF4E342E,
  ObjectKind.lantern: 0xFF01579B,
  ObjectKind.unit: 0xFF827717,
};

/// Plane tag (area diagram): the number sits in a filled circle left of the label's first line. The circle's radius is
/// [tagRadiusFactor] times the label text size (wider for a long tag), the gap to the text [tagGapFactor] times it.
const double tagRadiusFactor = 0.65, tagGapFactor = 0.3;

/// Outline of a highlighted facet, in pixels at the 1600 px scene width (scaled with the scene).
const double highlightStrokePx = 4.5;

const _defaultDashed = <EdgeType>{EdgeType.stepFlashing, EdgeType.wallFlashing};

/// Colours (ARGB) and sizes for the diagrams. Sizes are for a 1600 px wide scene and scale
/// with the scene.
class DiagramStyle {
  const DiagramStyle({
    Map<EdgeType, int>? edgeColors,
    Set<EdgeType>? dashedTypes,
    Map<EdgeType, double>? edgeWidthScale,
    Map<ObjectKind, int>? objectColors,
    this.flatFill = 0xFFE3F2FD,
    this.slopedFill = 0xFFFFF8E1,
    this.holeStroke = 0xFF1E88E5,
    this.fontSize = 15,
    this.minLabelPx = 6,
    this.strokeWidth = 3,
    this.textColor = 0xFF212121,
    this.background = 0xFFFFFFFF,
    this.flatRoofFill = 0xFFECEFF1,
    this.hatchColor = 0xFF78909C,
    this.borderlineStroke = 0xFFEF6C00,
    this.objectFill = 0xFFFFFFFF,
    this.tagFill = 0xFF37474F,
    this.tagText = 0xFFFFFFFF,
    this.highlightStroke = 0xFF1565C0,
  })  : objectColors = objectColors ?? _defaultObjectColors,
        edgeColors = edgeColors ?? _defaultEdgeColors,
        edgeWidthScale = edgeWidthScale ?? _defaultEdgeWidth,
        dashedTypes = dashedTypes ?? _defaultDashed;

  /// The contract palette.
  static const DiagramStyle report = DiagramStyle();

  final Map<EdgeType, int> edgeColors;
  final Set<EdgeType> dashedTypes;
  final Map<EdgeType, double> edgeWidthScale;

  /// Outline and letter colour per kind of object on the roof ([objectFill] inside).
  final Map<ObjectKind, int> objectColors;
  final int flatFill, slopedFill, holeStroke;

  /// Envelope 0.4: a facet typed `flat` gets this neutral fill and a [hatchColor] hatch; a
  /// borderline ("low slope, confirm") facet is outlined in [borderlineStroke].
  final int flatRoofFill, hatchColor, borderlineStroke, objectFill;

  /// Plane tag circle and its number, and the outline of a highlighted facet.
  final int tagFill, tagText, highlightStroke;
  final double fontSize;

  /// Edges shorter than this many pixels (at 1600 px wide) never get a length label. Longer
  /// ones still need to be at least half as long as the label text.
  final double minLabelPx;
  final double strokeWidth;
  final int textColor, background;

  int colorOf(EdgeType t) => edgeColors[t] ?? 0xFF607D8B;

  int objectColorOf(ObjectKind k) => objectColors[k] ?? 0xFF424242;

  double widthScaleOf(EdgeType t) => edgeWidthScale[t] ?? 1.0;
}
