import 'model.dart';
import 'polylabel.dart' show pointInPolygon;

/// Device-independent drawing primitives. Scenes are in logical pixels, y DOWN, colours ARGB.
sealed class Prim {
  const Prim();
}

class LinePrim extends Prim {
  const LinePrim({required this.a, required this.b, required this.color, this.width = 1, this.dashed = false});
  final Pt a, b;
  final int color;
  final double width;
  final bool dashed;
}

class PolyPrim extends Prim {
  const PolyPrim({required this.pts, this.fill, this.stroke, this.width = 1, this.dashed = false});
  final List<Pt> pts;
  final int? fill, stroke;
  final double width;
  final bool dashed;
}

enum TextAnchor { start, middle, end }

/// Text anchored at [at]: horizontally per [anchor], vertically centred on the line, rotated
/// [angleDeg] clockwise (screen convention) about [at].
class TextPrim extends Prim {
  const TextPrim({
    required this.at,
    required this.text,
    this.angleDeg = 0,
    required this.size,
    required this.color,
    this.anchor = TextAnchor.middle,
    this.bold = false,
  });
  final Pt at;
  final String text;
  final double angleDeg, size;
  final int color;
  final TextAnchor anchor;
  final bool bold;
}

/// A facet's outline in scene pixels, so a host can find the facet under a tap (see [Scene.facetAt]).
/// It is not drawn.
class SceneRegion {
  const SceneRegion({required this.id, required this.pts});
  final String id;
  final List<Pt> pts;
}

/// The tag of one facet in the area diagram (see `planeTags`): the circle at [at] with radius [radius], in scene pixels, and
/// its number [text] drawn on it. [withLabel] is true when the facet's own label (pitch and area) sits to the right of it
/// on the same line, false when only the tag fits. Both are real primitives of the scene.
class SceneTag {
  const SceneTag({required this.facetId, required this.text, required this.at, required this.radius, this.withLabel = true});
  final String facetId, text;
  final Pt at;
  final double radius;
  final bool withLabel;
}

class Scene {
  const Scene({
    required this.width,
    required this.height,
    required this.background,
    required this.prims,
    this.hiddenLabels = 0,
    this.placedLabels = 0,
    this.title = '',
    this.regions = const [],
    this.tags = const [],
  });
  final double width, height;
  final int background;
  final List<Prim> prims;

  /// Labels that were left off to avoid crowding (edge lengths, or facet labels).
  final int hiddenLabels;

  /// Labels that were drawn.
  final int placedLabels;
  final String title;

  /// One outline per facet, in scene pixels (empty for the summary page).
  final List<SceneRegion> regions;

  /// The plane tags that were placed (area diagram built with `planeTags`; empty otherwise).
  final List<SceneTag> tags;

  /// The id of the facet whose outline contains [p] (scene pixels), or null. The topmost (last
  /// listed) facet wins where outlines touch.
  String? facetAt(Pt p) {
    for (final r in regions.reversed) {
      if (pointInPolygon(p, r.pts)) return r.id;
    }
    return null;
  }
}
