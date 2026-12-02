# roof_measure changelog

## 0.7.1 (pipeline version; the flat cut moves from 2/12 to 1.5/12; contract unchanged, still contract-0.7.md)

`PIPELINE_VERSION` 0.7.0 to 0.7.1 (keys the result cache: every stored roof is recomputed). No key, kind or edge type is added or removed; the
numbers on a roof with a plane between 1.5/12 and 2/12 change. A patch bump, as 0.5.1 was (a behaviour change of the engine, no contract change).

- **The cut.** "Round the pitch to a whole number, then flat if under 2" is the same as `rise < 1.5` (rise per 12, strict; no `round()`, so
  1.5 is pitched and 1.49 is flat). `EngineParams.flat_cut_rise` 2.0 to 1.5. A plane at 1.5-2.0/12 is now PITCHED: eaves and rakes (not
  flat edges), ridge/hip/valley between planes, `roofing_pitched_sqft`, objects on it are chimneys and lanterns, not units.
- **Everything that reads the cut moves with it:** the plane absorb, junk and flat-merge passes (`absorb.py`, `junk.py`), regularisation
  (`regularise.py`: `reg_below_cut_rise` 1.99 to 1.49, so a plane below the cut is never pushed to the cut), the facet class and the
  own-points override (`facets.py`), the borderline band, edge typing and totals through `roof_type`.
- **Borderline ("asking") band** (`low_slope_confirm_sqft`, `facet.borderline`): unchanged in width, pitch fit within `borderline_sigma` = 2
  sigma of the cut and over 5% of the roof; it is now centred on 1.5/12 (it was centred on 2.0/12). A 2.0/12 roof is no longer asked.
- **Not changed:** the adapter's contract `kind` cut (`FLAT_KIND_RISE` = 0.5) and `ridge_strip_max_rise`.
- **Tests/tools:** `synth_shapes.FLAT_BELOW` follows `DEFAULT.flat_cut_rise`; the synthetic "flat pair" shapes are now 1.2/12
  (`gable_p12`, `hip_p12`, were `*_p15`: 1.5 is pitched now). The scorer's own flat rule in `tools/roof_eval/geom.py` (`FLAT_RISE` = 2.0, used on
  truth labels and results alike) is NOT moved.
- **Stored results:** the engine parameter hash changed (`engine_params`), the example fixture was regenerated.

## 0.7.0 (pipeline version; the contract says what a roof reports, and only ever adds; contract in ../../docs/contract-0.7.md)

`PIPELINE_VERSION` 0.6.0 to 0.7.0 (keys the result cache). The contract changes and so does the geometry of the engine (the
Engine and Tools entries below). A consumer must change: one totals key went and three came, and a new object kind exists.

- **Totals keys:** removed `area_sqft_roof_edge` (kept for one release only; it always equalled `area_sqft`). Added, always written:
  `lantern_sides_ft` (the sum already inside `exposed_edge_ft`, now written once and used in both), `lantern_hips_ft` (an estimate
  of the lanterns' own four hips, not inside `ridge_hip_ft`) and `unit_count`. 26 keys.
- **Object kinds:** `unit` is new: any object on a facet that is not pitched is a rooftop unit, whatever its height (before, a
  lantern-sized one was `unknown` and a small one a `chimney`). `chimney_count` and `chimney_perimeter_ft` now count pitched-roof
  chimneys only. A lantern object carries `hips_ft`.
- **Looked at, not added:** a `wall_ring_ft` key (headwall flashing closing a loop round a raised roof). Closed headwall rings round a raised roof occur on none of the tuning houses (one closed loop exists and it is a sunken deck), so the key is not in the contract; it can be added when a real roof needs it.
- **Stability of the contract:** from 0.7.0 on, keys, kinds and edge types are only added (`docs/contract-0.7.md`, a test pins the
  26 keys as a subset). The example fixtures are `roof_measurement_0.7_{engine,sample}.json` (the engine example now shows a unit).
- **Engine (a stable engine):** the geometry runs in the roof's own frame, so a pure translation of the input leaves every total
  unchanged (it changed totals on most roofs of the tuning set before); a voxel or cell that a whole-centimetre return sits on
  exactly is decided in integer micrometres, not by the last bit of a float. Plane support is a triangulated area, not a count
  of grid cells. Small-facet and flat merges are decided on a plane's own returns. Pieces of one plane join only along
  `same_plane_join_m` of shared edge. A step between two pitched planes that actually meet is typed as their ridge, hip or valley
  (`step_gap_zero_m`), so edge TYPES can differ from 0.6.0 on the same roof. Facet polygons carry no repeated vertices.
  Parameters removed: `support_cell_m`, `support_grid_m`, `support_cell_k`, `support_cell_max_m`, `ring_cell_m`,
  `chain_crease_tol_m`. Added: `support_tri_k`, `support_edge_spacings`, `ring_span_r_m`, `extra_cell_m`, `local_grid_m`,
  `local_slope`, `node_grid_m`, `chain_crease_tol_cells`, `same_plane_join_m`, `step_gap_zero_m`. Changed: `thin_radius_m` 0.55 to
  0.45 and `thin2_keep_radius_m` 0.35 to 0.2 under the new, unbiased radius. Measured on the tuning set: houses whose totals change
  under a pure translation 150 of 160 to 0; houses stable under a 0.1-0.2 m nudge of the outline 36% to 46%.
- **Known:** the synthetic L roof with trees is still a known failure (its false headwall is gone; its ridge reads 5% short, and 4 ft long when the outline is nudged in by 0.1 m); the roof edge still moves with the county outline (the edge finder), see `tools/roof_eval/README.md`.
- **Tools:** `python -m tools.roof_eval stability` (pure translations and outline nudges; a dead engine fails it) and `roof-check`
  (library tests, synthetic gate, tuning split twice, stability) are new; gates 2c and 2d are removed.
- The block-path engine, the older planes family, the agent paths and the verifier were removed in 0.6.0; the last commit that contains them is 2927c38.

## 0.6.0 (pipeline version; one roof, one set of totals, chimneys and lanterns; contract in ../../docs/contract-0.7.md, now 0.7)

`PIPELINE_VERSION` 0.5.1 to 0.6.0 (keys the result cache: every stored roof is recomputed). A consumer must change: totals keys,
`measure` arguments, the example fixture. Roofs measure differently from 0.5.1 (areas, outline, edge types: see the bullets); read
them before comparing numbers.

- **Legacy paths removed, no output change.** The plane engine is the only engine. Removed: the block-path engine
  (`blocks`, `classify`, `skeleton*`, `ringgeom`, `model_cleanup`, `model_slivers`), the older planes family (`planes*`),
  the agent paths (`agent*`), the verifier (`verify*`), Google Solar evidence and the Solar footprint link, the standalone
  job service (`api`, `auth`, `jobs`, `keys`, `normalize`, `results`, `runner`, `service`, `settings`, `cli`, Dockerfile,
  `railway.toml`, the `service` extra), the debug renderer and the block-shaped fixture generators; `compas_cgal` and
  `anthropic` left the dependencies (`anthropic` is now the `label` extra of `tools/roof_eval/label`). `blocks_path`,
  `solar_fixture` are gone; `STAGES` is `geocode, footprint, lidar, model`. Dead helpers went too (`text.ft_in`,
  `errors.error_body` and the service-only error codes). The offline entry is `points_path`.
- **`measure(...)` arguments removed:** `engine`, `method`, `hints`, `verify`, `anthropic_api_key`, `google_solar_api_key`
  (a caller that passes one gets a `TypeError`). The one hint, `steps`, is retired: a step line between two pitched facets whose
  fitted planes agree at the seam is always typed from the planes (it changed nothing on the 160 tuning houses). `engine/hints.py`,
  `EngineParams.pitched_steps` and `model.source.hints` are gone.
- **One roof, one set of totals.** `engine/totals.py` writes exactly the 24 keys of the contract table, from the drawn facets,
  edges and objects, for the engine, `model.totals` and `envelope.totals` alike. New: `eave_ft`, `rake_ft`, `flat_edge_ft`,
  `ridge_ft`, `hip_ft`, `valley_ft`, `step_flashing_ft`, `wall_flashing_ft`, `transition_ft`, `level_change_ft` (lengths by
  type), `exposed_edge_ft`, `eave_rake_ft`, `ridge_hip_ft`, `chimney_count`, `chimney_perimeter_ft`, `lantern_count`.
  **Removed:** `planes_surface_area_sqft`, `area_sqft_wall_line`, `squares_wall_line`, `outline_perimeter_ft`,
  `outline_perimeter_wall_ft`, `overhang_ft_median`, `roof_edge_perimeter_geom_ft`, `drip_edge_eave_ft`,
  `drip_edge_eave_rake_ft`, `ridge_cap_ridge_ft`, `ridge_cap_ridge_hip_ft`, `predominant_pitch`, `roofing_pitched_squares`,
  `roofing_flat_squares`, `area_sqft_measured_edge`, `squares_measured_edge`, `perimeter_measured_edge_ft`, the
  `pitched_area_sqft` / `flat_area_sqft` / `facet_count` / `facets` / `lengths_ft` / `complexity` / `high_edge_ft` twins in the
  totals. The priced roof edge and the wall-line clip are gone with the blend: the reported area is the drawn area (squares rise on
  most roofs). `area_sqft_roof_edge` stays one release (it equals `area_sqft`). `ridge_hip_ft` is the plain sum ridge + hip (it no
  longer leaves out a crease between two low-slope facets). `model.totals` keeps the model-only shape keys `lengths_ft`,
  `total_area_sqft`, `pitched_area_sqft`, `flat_area_sqft`, `predominant_pitch_rise`, `predominant_pitch_area_sqft`.
- **Label raster follows the points** (stable partition): the facet grid is anchored to the roof points, not to the outline's corner, so
  moving or re-registering the county outline by a few centimetres no longer changes the facets.
- **One roof and one totals function.** The 0.5 blend (a priced roof edge at half the measured overhang, clipped to the wall line) is
  removed: the reported area is the drawn area. Areas rise by a median 6.6% over the blend (before the outline item below).
- **The roof edge is found from the returns.** Where each roof plane's returns stop, the outline is registered to the points instead of
  scaled from the county wall line. The median outline area is 0.96 of the old drawn outline; the contractor-squares ratio moves from 1.06
  to 1.01 on the 31 houses that have one. One outline, no overhang scale: `model.quality.overhang_scale` is gone.
- **Edge typing from the planes.** A step between two roofs is named sidewall (`step_flashing`) or headwall (`wall_flashing`) from the
  planes and carries `upper` (the higher facet) beside `jump_ft`; `level_change` stays for a step between two low-slope sections. The
  measured jump ignores outliers (trees), short end pieces of an edge are kept, and a step between two pitched facets whose planes agree is
  typed from the planes (the retired hint).
- **`close_gaps` can no longer lay one facet over another** (an overlap guard).
- **Off-plane facets merge:** a facet whose returns do not follow its own plane is merged into its neighbour instead of drawn.
- **The fit is measured inside the drawn roof:** `fit_all`, `fit_covered` and the canopy shares count the returns within
  `fit_outline_margin_m` of the outline, not every return the wall-line crop caught (neighbours' roofs, walls, trees); `support_area`
  and `outline_shift` are taken in the registered frame. `outline_shift` is the distance between the centre of the roof returns and the
  centre of the GIVEN wall line, over the square root of the wall's area.
- **Three new quality reasons** (`model.quality.reasons`; the first reason is the verdict): `outline_no_evidence` (part of the outline has
  no roof returns and was drawn from the wall line), `roof_continues` (a roof plane carries on past the outline: an attached roof is left
  out), `roof_part_missed` (a planar blob over 3 m2 that no facet covers); and the warning code `objects_failed` (the object finder
  failed: the chimney and lantern counts are unknown, not zero).
- **Parameters.** Removed: the `overhang_*` family, `cut_up_*`, `pitched_steps`, the `extra_*`, `notch_*`, `support_*`, `spacing_*`,
  `edge_ray_*` and `bridge_m` settings of the old outline. Added: the `edge_*` family (roof-edge finder), `obj_*` (objects),
  `jump_*`, `step_*`, `end_*`, `no_evidence_share`, `roof_continues_share`, `part_missed_min_sqft`, `off_plane_facet_mad_m`,
  `fit_outline_margin_m`, `grid_quantum_m`, `label_clip_m`. The parameter hash changed.
- **Things standing on the roof: `model.objects`** (chimney, lantern, unknown; never facets; no trees) from the new
  `engine/objects.py`, with `chimney_count` / `chimney_perimeter_ft` / `lantern_count` and the lantern's sides in
  `exposed_edge_ft`. A box on a low-slope roof is not called a lantern: rooftop units look the same, so `lantern` is only given on a pitched facet and the same blob on a low-slope facet is `unknown` (a real lantern on a low-slope deck must be entered by hand). A planar blob over 3 m2 that no facet covers is not listed: `model.quality.roof_part_missed_sqft`.
  Skylights cannot be seen by LiDAR and are never listed. 22 `obj_*` engine parameters (the parameter hash changed).
- **Edges:** a step edge (`level_change`, `step_flashing`, `wall_flashing`) carries `upper`, the id of the higher facet, beside `jump_ft`.
- `model.source.method` and `method_used` are `planes` (`lidar_skeleton` and the agent names stay valid when reading old results).
- **Warning codes:** removed (no producer) `footprint_solar`, `method_fallback`, `verifier_unverified`, `verifier_adjusted`,
  `verifier_failed`, `verifier_timeout`, `solar_segments_only`, `agent_failed_fell_back`, `flat_roof_assumed`, `model_failed`,
  `model_from_planes`.
- **Fixtures:** the engine example is `fixtures/roof_engine/roof_measurement_0.6_engine.json` (was `..._0.4_engine.json`), now with a
  chimney and a lantern. `synth_engine_envelope.engine_envelope()` emits the 0.6.0 shape.
- **Harness (`tools/roof_eval`):** the priced-versus-drawn split is retired (`priced.py`, `priced_ratio`, `*_drawn` figures,
  `priced_inconsistent_houses`): every tier is compared with the drawn roof. Gate 7a (the contractor-squares interval contains
  1.00) is REPORTED, not a gate (`"report_only": true` in the gate file). The engine's totals keys are not read.
- `pyproject.toml` version 0.5.1 -> 0.6.0.

## 0.5.1 (pipeline version; flat roofs read right, nearby buildings; contract in ../../docs/contract-0.4.md)

`PIPELINE_VERSION` 0.5.0 to 0.5.1 (keys the result cache: cached results are recomputed). Additive: one new edge type, two new
keys, one changed county query. A pitched roof's measurement is unchanged; the examples in `fixtures/` differ in the version
string and the new keys only.

- **New edge type `flat_seam`.** A seam between two FLAT facets stays a `level_change` only when the two facets' fitted planes
  (tilt included) are at least 0.3 m apart at 70% of the stations along it (at least 12, at most 0.5 m apart; 3 under 1 m); its
  `jump_ft` is the median offset. Otherwise it is a `flat_seam`: drawn, no `jump_ft`, never priced, length in no total
  (`model.totals.lengths_ft` and `level_change_ft` leave it out). Sampled jumps were tried first and rejected: beside a tall wall
  they swing (a straight 3.5 m step read 0.6 to 2.7 m) and deleted most real steps. Tuning numbers: 289 distinct flat/flat
  candidates, 224 (2587 ft) stay level changes, 65 (529 ft) become flat seams; no seam with a median plane offset over 0.6 m is lost.
  A gently falling lower deck that the partition cut into flat pieces no longer produces 1-3 ft "steps". The thresholds are
  module constants in `edge_measure.py` (the 0.3 m is `EngineParams.level_change_m`); a retune must bump `PIPELINE_VERSION` (`keys.py:30` keys the cache). The drawn and the priced pass share one verdict per seam. `model.debug.edge_diagnostics.seam_points_only` counts flat seams. 48 of 160 tuning houses change, only in
  `level_change` / `flat_seam` lengths (and `jump_m` of level changes between flat facets). `model.UNPRICED_EDGE_TYPES` /
  `VALID_EDGE_TYPES` carry the type (an absorbed stub in `absorbed_level_changes` now has a `type`) (`EDGE_TYPES` stays the twelve length keys); `validate` and `_totals` skip it in the length sums.
- **New `model.quality.flat_share`** (0..1, UNROUNDED so a reader's `>= 0.90` line is exact): flat priced area over the total priced area. For readers that want a different
  "good" rule for flat roofs (their `fit_all` runs lower).
- **Adopter note:** a reader without `flat_seam` support (bond_roof before this release) shows an unknown edge type as `unspecified`, labelled and counted; adopt library 0.5.1 and the bond_roof that knows `flat_seam` together.
- **New `envelope.nearby_buildings`** (county footprints): `[{outline_id, area_sqft, distance_m, on_matched_parcel}]`, up to 8,
  nearest first, within 60 m of the lookup point, the measured building left out. No new network request in the normal case: the county outline
  query now asks for the parcel grown by 60 m (was: the parcel; the buffer grows from the parcel, not the point); at the layer's record cap it is repeated for the parcel alone and no neighbours are listed, and the parcel rule is applied to the rows as before.
  `Footprint.nearby`; absent for other sources.
- Synthetic flat roofs for the tests: `synth_points.flat_two_level` and `flat_step` (not in `SHAPES`: the synthetic gate is unchanged).
- Tests changed on purpose: the `0.5.0` version assertions (`test_fixtures_0_2`, `test_envelope_quality`, `test_pipeline_engine`)
  now say 0.5.1; `test_building_selection::test_a_pin_in_the_neighbour_parcel_measures_that_parcels_building` fed the outline query
  the parcel's rings and picked the answer by them; the query now covers the parcel plus 60 m, so the fake returns both outlines
  (the assertions about the chosen building are unchanged, one about `nearby` is added). The fixtures and the embedded example
  in `docs/contract-0.2.md` carry the new version string. `test_engine_edges::test_a_real_jump_is_a_level_change_whatever_the_planes_say_at_the_line`
  (renamed `..._when_the_planes_show_it_too`) and `test_two_flat_facets_with_no_verified_jump_are_one_membrane_whatever_their_tilt`
  had flat facets with equal planes over points 0.8 m apart; a flat/flat step now needs the fitted planes apart too, so the planes follow the points.

## 0.5.0 (pipeline version; the plane engine, contract in ../../docs/contract-0.4.md)

`PIPELINE_VERSION` 0.4.0 to 0.5.0 (changes since 0.4.0, released as 0.5.0; the 0.4.1 section below was only a working label for the preparation and was never released) (keys the result cache: cached results are recomputed; the service's cache key also takes
the engine). One new option, one new edge vocabulary, no behaviour change on the default path: with `engine="blocks"` the
block pipeline's envelopes are identical to the preparation's apart from the version string (the four 0.2 examples and the planes-only
example differ in that line only).

- **New** `measure(..., engine="blocks" | "planes")` (also `run_pipeline`, the child process, the job service request
  field `engine`, `lot.add_other_buildings`). `"planes"` runs `roof_measure/engine` (`pipeline_engine.py`): footprint chain
  and LiDAR as before, roof points by `engine.points`, `measure_roof`, `engine.adapter`, the usual envelope. No agent, no
  verifier (verdict `unverified`), no fallback to the block path: a refusal or failure raises the codes the block path would
  (`lidar_too_sparse` under 4 points/m2, `no_footprint`, `timeout`, `measurement_failed`; an engine `bad_points` refusal is
  `no_lidar_coverage`). `ValueError` for `planes` with `lidar_agent`, `solar_agent`, `blocks_path` or `solar_fixture`.
  The other buildings of a lot are measured with the same engine. Work dir: `<slug>_model.json`, `<slug>_engine.json`
  (the harness result); no blocks file and no PNG.
- **New edge types** `flat_edge` and `level_change` (with `jump_ft`) in `model.EDGE_TYPES`; `totals.lengths_ft` gains both keys
  on an engine model (and on any model that has such an edge; the block path's output keeps its ten keys); `validate` accepts
  the ten or the twelve keys, so results stored before 0.5.0 still validate.
- **One edge typer** (`engine/edges.py`): a pitched facet's level high side is a `rake` with `high_edge` (never a ridge);
  a jump is a `level_change` only when the points on both sides show 0.3 m or more; crease type from the slopes of both
  planes across the segment (a concave facet no longer turns a valley into a hip); coplanar facets and one flat membrane share
  no edge (`coplanar_seams` reports them); shared boundaries match at 1 mm (was 2 cm: it shortened every junction). Totals:
  `ridge_exterior_ft` is `high_edge_ft`; `area_sqft_roof_edge` is the DRAWN area (it repeated the priced one).
- **New envelope keys** (additive, see the contract): the four cost-sheet keys with priced roof-edge values, `roofing_*`,
  `low_slope_confirm_sqft`, `area_sqft_wall_line`, `area_sqft_roof_edge`, `outline_perimeter_wall_ft`, `overhang_ft_median`,
  `flat_edge_ft`, `level_change_ft`, `plane_count`, `complexity`; facet keys `roof_type`, `pitch_fit`, `pitch_sigma`,
  `borderline`, `supported_pct`, `points`, `rms_ft`, `plane_eq`; `model.quality` engine signals and verdict; `model.source.engine`,
  `engine_params`; warning codes `low_slope_confirm`, `outline_mismatch`, `poor_fit`, `low_density`.
- **New example** `fixtures/roof_engine/roof_measurement_0.4_engine.json` (a synthetic flat + gable + step roof through the real
  engine; `make fixtures` writes it, deterministic). Modules: `engine/adapter.py`, `pipeline_engine.py`,
  `synth_engine_envelope.py`, `quality.assess_engine`.
- **Fewer dashed lines**: two flat facets with no verified jump share no edge; `transition` only beside a flat facet of 8 m2 and
  5% of the roof (else the planes decide, or no edge); level-change stubs (under 1 m, or under 0.45 m high and under 2 m long)
  are absorbed and reported in `model.debug.edge_diagnostics`. `fit_clear` and `tree_cover_pct` are REPORTED signals only; `poor_fit` still tests `fit_all` (a canopy-free verdict hid wrong surfaces). `model.quality.engine_params` and the service cache key carry the parameter hash; reasons
  `priced_fallback` and `planes_not_found` documented.
- **One priced area in engine envelopes**: `totals.area_sqft` and `totals.squares` are the priced area (== `planes_surface_area_sqft`
  == `roofing_pitched_sqft` + `roofing_flat_sqft`); the drawn area is `area_sqft_roof_edge`; `model.totals` stay drawn and carry a `note`.
- **`model.origin.epsg`** (engine results): the projected CRS of the model's frame, so a WGS84 point can be moved into the model's feet.
- **No verifier on the engine path**: `verification.skipped` is `"engine"`, no `verifier_unverified` warning.
- Tests changed on purpose: the `0.4.1` pipeline-version assertions (`test_fixtures_0_2`, `test_envelope_quality`,
  `test_round3`) now say 0.5.0; `test_engine_synth` no longer expects `area_sqft_roof_edge` to equal the priced area.

## 0.4.1 (pipeline version; roof engine preparation, contract draft in ../../docs/contract-0.4.md)

`PIPELINE_VERSION` 0.4.0 to 0.4.1 (keys the result cache: cached 0.4.0 results are recomputed). Additive keys
`model.source.building` and `model.quality.parcel_match`; building selection by point; `building_outline_id`; one
deliberate behaviour change (LiDAR project ranking); the skeleton split changes no number. The four 0.2 example fixtures and
the planes-only example carry the new version string (only that line changed). The engine release will be 0.5.0.

- **Behaviour change: LiDAR project order.** `lidar.rank_projects`: surveys with an expected density of at least
  `DENSE_ENOUGH` (8.0 points/m2) come first, NEWEST first (roofs change, so a 2023 survey at 15 beats a 2016 one at 20);
  then the rest, densest first, newest the tie-break (an older 13 beats a newer 5; a 2021 at 6 beats a 2023 at 5).
  A listing with no point count is "unknown": tried after the dense-enough ones and before the known-thin ones, newest
  first. A survey that passes but gives under 8 points/m2 ON THE ROOF does not end the search: the next candidate is fetched
  and the cloud with the higher roof density wins (`meta.roof_density`, `meta.choice`; a project average of 9 can mean 5
  on one roof). At most `MAX_CANDIDATES` (3) are tried; the cap counts outages too, so when the first three surveys fail on
  a network outage a fourth one that used to be reached is not. Before: newest first, densest second, every project tried. The 4.0 points/m2 roof
  refusal and the fall back from a thin or failing first choice are unchanged. Test changed:
  `test_data_lidar_blocks.py::test_select_project_ranks_by_density_rule` (was `..._newest_then_densest`).
- **Right building.** `footprint_county.pick_parcel(..., point_given=True)` and `fetch_county(..., point_given=True)`: with the
  caller's rooftop point (`measure(lat=, lng=)`) the parcel that contains it wins, then the outline on that parcel that
  contains or is nearest to the point. The label stays text based: `exact` only when situs number and street match.
  A point on no parcel never reports `exact` (it reports `street`/`nearest` and the usual street-match warning).
  Without a point the old rule holds. The job service (`runner.py`) passes `pinned=False` for the geocoder's street point.
- **New** `measure(..., building_outline_id=None)` (also `run_pipeline`, `fetch_footprint`, `fetch_county`): exactly that
  county outline, `Footprint.match == "given"`, no street-match warning; an unknown id is `no_footprint`, an outage is
  `upstream_unavailable`, and the chain never falls through to another building. The parcel is the one under the named
  outline (an outline on no parcel is an error), and the other buildings of that parcel are still reported (`other_info`).
- **New envelope keys** (additive): `model.source.building` `{parcel_id, outline_id, outline_centroid, chosen_by}` and
  `model.quality.parcel_match` (`exact | street | nearest | given`, county footprints, when `model.quality` exists);
  `outline_centroid` is a point guaranteed inside the outline; an outline without an id gets a stable `geo-<hash>` id
  (never the text "None") and a warning.
  `lot.py` repeats the measurement's choice when it looks for the other buildings on the parcel.
- **Internal.** `ringgeom.py` holds the CGAL-free roof geometry (rings, `measure`, `split_footprint`, `rect_fit`, flat and
  shed blocks, `block_geometry`); `skeleton.py` keeps only `hip_roof_edges` and imports `compas_cgal` lazily, re-exporting
  the moved names. `model`, `planes_model` and `classify` import without CGAL. `engine/points.py` `roof_points` is the roof-point
  selection formerly inline in `blocks.segment_blocks` (identical numbers).
- Docs: `docs/contract-0.4.md` (draft: the keys of the engine release and which are already emitted).

## 0.4.0 (pipeline version; contract name unchanged, see ../../docs/contract-0.3.md)

<!-- Sections below are merged by the maintainer from the three builders of the roof-houses round. -->

### Every building on the lot (bf-lot)
- New optional `measure(..., include_other_buildings=False)`. With `True` the other county outlines of the parcel
  (at least 120 sq ft, at most six) are measured with `lidar_skeleton` (no agent, no verifier) in the same child and
  deadline, and the envelope gains the optional top-level `other_buildings` (index, footprint, `offset_ft`, status,
  `error_code`, model, totals per building, largest first) and the totals `lot_buildings`, `lot_area_sqft`,
  `lot_squares`, `lot_outline_perimeter_ft`. The default changes nothing. A failing building is recorded as `failed`;
  a crashed child is retried once without the extra buildings. New module `lot.py`; `run_pipeline` and the child take
  `include_other_buildings`. `Footprint.other_info` (id and area per other outline) is new and additive.
- `PIPELINE_VERSION` 0.3.1 to 0.4.0 (keys the result cache: cached 0.3.1 results are recomputed). The four 0.2 example
  fixtures carry the new version string (only that line changed); the planes-only example
  `fixtures/roof_planes_only/roof_measurement_0.3_planes_only.json` was regenerated and its four planes are redrawn
  by the straightening.

### Parcel street match (bf-lot)
- The county parcel's street now compares after normalisation (`street_names.normalize_street`): "Ave B" and
  "AVENUE B" (also ST/STREET, DR/DRIVE, directionals, "1st"/"first", unit designators) are the same street, so a
  lead that differs from the situs address only by abbreviation is an `exact` match with no `parcel_street_match`
  warning. Behaviour change for inputs that worked: such an address used to get the `street` match and the warning
  (and its planes were then not clipped to the footprint); it now gets the exact-match behaviour. A different house
  number, street name or street type is still not exact (the old check also accepted "Oak Ave" for "OAK DR"; that
  false exact match is gone).

### Planes partitioned by their plane equations (bf-envelope)
- New internal step `planes_envelope` after straightening: each roof section's planes are redrawn as the lower
  envelope of their plane equations (ridges, hips and valleys where the planes' heights agree; straight axis steps
  between sections; facings within 10 deg of the building axis squared; parallel planes of one face share an
  equation). Used only when its never-worse gate passes, else the straightened planes stay. Behaviour change for
  inputs that work today: `model.planes` polygons and areas change on roofs where the gate passes (the totals stay
  within the gate: plan area = outline within 1%, surface within 5%); planes carry the optional `straighten_method`
  ("envelope" | "arrangement") and `section`; `plane_eq` is the squared equation; snap borders use the kinds ridge,
  hip, valley, step, seam (seam = one face cut in two, not a roof line) instead of intersection/step.
- Developer tool `tools/envelope_png.py` (before/after picture of a blocks file).

### The agent method, never a downgrade (bf-agent)
- Never a new way to fail: every sloped block is checked after tiling with the model builder's own geometry call; a
  refusal goes back to the agent as a readable `finalize` error; on its last round a gable that cannot be extended
  becomes a hip (noted in the model); anything the model still rejects falls back to the rule result, then to the
  planes-only result. A plain `ValueError` out of the model build is handled like `ModelError`.
- Draws multi-section roofs: new tools `levels`, `split_between`, `clean_outline`, `check_draft`; the prompt works by
  height first and ridge second and iterates on its own score; gable ends are remapped after tiling; the blocks are made
  a partition (the higher block wins an overlap, outlines opened and closed, facets under 12 sq ft removed, slivers to
  the neighbour with the longest edge); gables on outlines the skeleton cannot extend are drawn from their ridge line
  (`RoofBlock.ridge_gable`, `skeleton.hip_roof_edges(..., ridge_fallback=True)`; off by default); prompt caching on the
  evidence cuts input tokens about 5x. `usage` may carry `cache_creation_input_tokens` / `cache_read_input_tokens`.
- `lidar_agent` returns the rule result when the agent's roof matches the measured planes worse or equally (lower plane
  mismatch wins, ties to the rules): `method_used` `lidar_skeleton`, warning `agent_failed_fell_back`.
- Developer tools `tools/eval_agent.py`, `tools/eval_png.py`.

### A model built from the measured planes (bf-agent)
- When the block (or agent) model is poor (`plane_mismatch_pct` >= 15, `model_uncovered_pct` >= 10, or planes-only) and
  the partition planes (`straighten_method` "envelope" or "arrangement") tile the outline (>= 95% covered, overlap <= 1%,
  3 to 12 vertices a facet, area within 3%, and for a replacement: no unspecified edge, transitions under 20% of the
  interior edges, a ridge or hip, own typing within 15% of the envelope's kinds), the model is built directly from the
  planes: one facet and one `shed` block per plane, every shared edge typed once from the envelope's border kind
  (ridge, hip, valley, step; a seam draws nothing), outer edges from the plane's slope (eave low side, rake along the
  slope, ridge on the high side of a single plane, parapet for a flat plane). `model.source.from_planes` true, warning
  `model_from_planes`, `model.quality.reasons` starting with `from_planes`, `model.quality.block_model_mismatch_pct` and
  `block_model_uncovered_pct` (what the replaced model scored; null when it was planes-only), verification
  `unverified`, `method_used` unchanged. A planes-only result is replaced by any planes that pass the first gate and
  keeps its `model_failed` warning. A tapering height step (an envelope `hip` whose median step is 1.5 ft or more) is
  drawn as a `transition` and adds to no cap or flashing total. Roofs that are good by the metrics keep their model
  byte for byte (their `model.planes`, plane totals and quality metrics still move with the partition above).
- New warning code `model_from_planes` (in `envelope.WARNING_CODES`).

### Complex roofs and the geometry review (bf-complex)
- Step lines between sections: a border the old fit drew diagonally is now a square wall: the level line (eave or top
  edge) of a square pitched plane it bounds, at the measured border, with a leg to the outline where the measured
  border meets it; a diagonal stays only where the clusters run side by side diagonally for 8 ft or more (a real
  angled wall); a step 0.5 ft or less beside a parallel outline wall it starts from is that wall; a one-plane section
  under 80 sq ft next to a diagonal border is boxed by its cluster. A border between multi-plane sections that one
  path misses by over 4 ft gets one step line per plane pair (a flat roof ringed by slopes). Axis-aligned steps are
  drawn exactly as before.
- A roof line ending in a T on another plane's straight edge now puts its end vertex on that edge too, so the border
  is found (before, a flat roof could have no border at all with a section whose lines ended on it). Output change
  for roofs that worked: one collinear vertex may be added to a plane's ring at such a junction (same polygon).
- Retry ladder inside the partition, all against the same never-worse gate: square steps; when that fails, a section
  of more than 8 planes partitioned part by part at its valleys (`planes_envelope_split`); then the round-2 steps.
  A roof that passed before is never re-drawn by a retry.
- Border kinds: `seam` only for planes facing within 10 degrees (was 45: a wing bent 20 degrees lost its hip and
  valley); two planes that both slope nearly along a line are typed by the small slope across it; a pitch break in
  one facing is `transition` (was `step`); a line is level (`ridge`, not `hip`) when its ends differ by at most 0.25 ft
  or 5% of its plan length (a level ridge turned a few degrees onto a diagonal stays a ridge).
- A plane that lies mostly outside the largest part of a multi-part region (street match: a detached carport) makes
  the partition refuse (the straightened planes stay) instead of vanishing.
- `filled_pct` of a partitioned plane is recomputed for its new polygon (the share LiDAR did not see); the planes-only
  example fixture was regenerated (only its four `filled_pct` values changed: 6.8/9.8/7.3/9.7 to 13.6/10.7/13.6/10.7).
- The planes model: a plane whose snapped ring pinches into two parts uses its largest part (an AttributeError used to
  fail the measurement); `replace_if_bad` never raises (any error keeps the block model); it no longer runs a second
  partition, so the facets always come from the planes published in `model.planes`; it keeps the replaced model's
  `source.lidar.fitted_area_sqft` and coverage notes, and its confidence is never above the replaced model's: at most
  "medium", "low" when the replaced result was planes-only (output change: such roofs said "medium").
- Other buildings: a building whose envelope has a non-finite number, or totals the lot sums cannot use, is recorded
  as `failed` (`measurement_failed`); the lot totals are written only when all are finite; attaching the lot never
  raises (on failure the main result has no `lot_*` keys and an `other` warning).
- Known limits: `eave_height_ft` of a planes-model block is the plane's mean height above its local ground; a plane's
  `pitch_rise` and `surface_area_sqft` come from its own fit while `plane_eq` may be the one-face mean; the partition
  calls a plane flat under 0.36/12 and the planes model under 0.5/12.

### Planes (bf-planes)
- `model.planes[]` entries carry the optional keys `straightened`, `raw_plan_area_sqft`, `plane_eq` (z = a*x + b*y + c,
  feet above the roof's one height datum), and, when the envelope partition was used, `straighten_method` and `section`.
  `SnapResult.borders` lists the borders between planes (`a`, `b`, `segment`, `length_ft`, `kind`, `step_ft`, `high`).

## 0.3.1 (pipeline version; contract name unchanged, see ../../docs/contract-0.3.md)

### Behaviour change for every caller of `lidar_skeleton`, `auto` and `lidar_agent` (additive for models that worked)
- **Inputs that used to raise `MeasureError` `measurement_failed` now succeed with a planes-only result** when LiDAR
  planes survive snapping: a block model that fails `model.validate` (most often "facet fN has a spike (x deg)"), or a
  classification with no roof block although planes exist. The envelope has `model.source.planes_only` true, empty
  `facets`/`edges`/`blocks`, `model.planes`, `model.quality` with `model_failed` as the first reason, every `totals`
  key (area, squares and pitch from the planes; the outline perimeter for `eave_ft` and the two drip-edge totals; all
  other edge totals 0.0 and NOT measured), the warning code `model_failed` and an unverified verification. `lidar_agent`
  gets the same net after its fall back to the rules. With no plane at all (no LiDAR, every plane outside the footprint,
  `solar_agent`) the error is raised as before. Callers that read "an envelope came back" as "a roof diagram exists"
  must check `model.source.planes_only` or the code.
- New warning code `model_failed` (in `envelope.WARNING_CODES`, contract-0.2 table, contract-0.3).
- Sliver repair (`model_slivers.py`, called by `model_cleanup.clean_facets`): a facet that fails validation with a spike
  and is under 25 sq ft and 2% of its block is merged into the same-block neighbour that removes the spike (longest
  shared border first). Measured on three real roofs that used to fail (one facet of 1 to 11 sq ft per spike, 0.1% to
  0.5% of the block); a model that passed before is never touched (pinned on every committed blocks fixture and checked
  on four real roofs: identical envelopes). A merged facet appears as a model warning ("facet fN: sliver merged into
  facet fM", code `other`).
- `PIPELINE_VERSION` 0.3.0 to 0.3.1 (appears in `/healthz`, `pipeline_version`, keys the result cache: cached 0.3.0
  results, including failures that are now planes-only results, are recomputed). The four 0.2 example fixtures were
  regenerated (only that line changed). New example `fixtures/roof_planes_only/roof_measurement_0.3_planes_only.json`.
- Known limit: the three real failures now build, but from jagged block outlines (up to 226 vertices) the skeleton
  yields 65 to 227 small facets; they score "rough" (see `model.quality`). The simple model is not better for them than
  the planes; the planes-only result is the honest answer when the model fails.

## 0.3.0 (pipeline version; contract name unchanged, see ../../docs/contract-0.3.md)

### Output changes for every caller (additive; every existing key and value is unchanged)
- New optional `model.planes`, `model.quality` and the totals `planes_surface_area_sqft`, `planes_pitch_weighted`,
  `outline_perimeter_ft`, `plane_count`. Present whenever LiDAR blocks were used (any method but `solar_agent`);
  absent otherwise. If the quality check itself fails, `model.quality` has the single reason `quality_failed` and no
  numbers (no planes, no plane totals). `model.quality` also carries `model_uncovered_pct` (share of the planes' plan area outside the model's facets), `level_spread_ft` (highest minus lowest plane height among planes with >= 5% of the area) and the reason `model_misses_roof_area` (uncovered >= 10). Reasons also include `bad_lidar_block` (a NaN/infinite block was left out). Absent never means "checked and good".
- New warning code `parcel_street_match`: the "no exact parcel match; used parcel ... (street match)" note had code
  `other`; the sentence is unchanged. Consumers keying on `other` for it must switch.
- New warning code `agent_failed_fell_back` (see below). Both codes are in `envelope.WARNING_CODES`.
- `PIPELINE_VERSION` 0.2.0 to 0.3.0: appears in `/healthz` and `pipeline_version`, and keys the result cache, so every
  cached 0.2.0 result is recomputed. The four 0.2 example fixtures were regenerated (only that line changed).
- A street-matched parcel's planes are not clipped to the footprint (the footprint may be the neighbour's).

### Behaviour changes for callers of `lidar_agent` and `solar_agent`
- An agent failure (API error, truncated or refused reply, no final answer, a geometry error, a timeout of the agent
  stage, blocks the model builder rejects) used to raise; it now returns the rule-based result with warning code
  `agent_failed_fell_back`. `method_used` is `lidar_skeleton` for `lidar_agent` (`solar_agent` keeps its name). Check
  `method_used` or the code if "an envelope came back" used to mean "the agent ran". `lidar_skeleton` and `auto` are
  untouched.
- A `lidar_agent` child process killed by a signal (a CGAL segfault) is retried once as `lidar_skeleton` when at least
  20 s of the deadline remain; the result carries the same code. A `solar_agent` crash still fails the job.
- A missing, invalid or revoked Anthropic key is NOT a fallback: it raises `measurement_failed` (not retryable).
- Agent requests now send `thinking={"type": "between_tools"}` and `max_tokens` 12000 (was 6000, no thinking field):
  more output tokens and cost per round. `stop_reason == "max_tokens"` and a refusal are now an agent error (so a
  fallback).
- NOT VERIFIED LIVE: the agent request shape was copied from the verifier (`verify_llm.py`) and has not been exercised
  against the live Anthropic API in this change (no key, no network in the tests). Run one real `lidar_agent` before
  relying on it.
- `skeleton.hip_roof_edges` (and so the agent's tools and any direct caller) now raises `ValueError` for rings CGAL
  cannot take (self-intersecting, repeated vertex, edges under 5e-6 ft, clockwise, not simple; see `skeleton_guard.py`; the thresholds are what 0.2.0 handled, 0 of 480 old-versus-new comparisons differ) instead
  of crashing or hanging the process. The rule path catches it and falls back to the block's rectangle with a note.
- A child killed by a signal is reported as `ChildCrashed` (a `MeasureError` subclass, code `measurement_failed`) with a
  message naming the signal and the end of the child's stderr, replacing the old generic text; anything matching the
  old message text must change.

### Tools
- `tools/eval_blocks.py` and `make eval BLOCKS=<file-or-dir>`: offline table / JSON / SVG for judging a roof. `make lint`
  now covers `tools/` too. New internal modules `planes*.py`, `quality.py` (not exported from the package).

### Known limitation (rule method)
- Connected planes of the same directions on different levels are fitted as ONE block at the area-weighted pitch (same
  root cause as the two-level L roof): a plain gable house with a lower attached gable scores mismatch about 14%
  (2 facets for 4 planes, the attached bay missing); `tests/test_residential_fixtures.py` pins it. Plain gable and hip
  houses score 0%. `model.quality.mismatch` sees pitch and direction only; `model_uncovered_pct` (18.8 on that house) and the reason `model_misses_roof_area` see the lost extent.
