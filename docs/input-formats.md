# Input formats and output conventions

This reference describes what FigureLock recognises without forcing one rigid upstream vocabulary. The runtime always trusts the actual case contract and task text first.

## 1. Input discovery

`--input` may be a directory or a specific `case.json`. By default the pipeline looks for:

- `case.json` anywhere under the input root;
- figures: every `.svg` under the input root except files resolved as mapped assets, or the explicit `figures` / `figure_files` list in `case.json`;
- style: explicit `--style-config`, then inline `case.json` keys `style_config`, `style_file`, `style_spec`, or a style object under `style`, then files named `style.json`, `style_config.json`, `figure-style.json`, or `figure_style.json`;
- asset map: explicit `--assets-map`, then inline `assets_map` / `asset_map` / `materials` (object or list), then files named `assets_map.json`, `asset_map.json`, `asset-mapping.json`, `assets.json`, or `materials.json`; a style document may also embed an asset table;
- terminology: explicit `--terms`, then `case.json` keys `terms` / `terminology` / `glossary` (string, inline list, or inline object), then `terms.csv`, `terms.tsv`, `glossary.csv`, or `terminology.csv`;
- output contract: inline `case.json` keys `output_contract` / `outputContract` / `outputs_contract` / `result_schema` / `output_fields`, including a path string to a JSON file, top-level `required_outputs` / `required_fields`, or a conventional `output_contract.json`, `contract.json`, or `result_contract.json` found under the input root;
- operator files under `--work`: `overrides.json`, `style_overrides.json`, and `bindings.json`.

SVG input files must be well-formed XML with an `<svg>` root. Filenames are retained in `figures/`. A duplicate basename is disambiguated with its relative directory.

## 2. Style forms

The most portable upstream style is a JSON object with the concepts below. Synonyms and nested forms are accepted; see `common.py` for the full alias table.

```json
{
  "name": "journal-blue",
  "palette": {
    "primary": "#1B4965",
    "secondary": "#2A9D8F",
    "accent": "#E76F51",
    "neutral": "#52606D",
    "text": "#1F2933",
    "grid": "#D9E2EC",
    "background": "#F8FAFC"
  },
  "semantic_roles": {"treated": "accent", "control": "primary"},
  "font": {"family": "Arial", "sizes": {"title": 20, "label": 12, "tick": 10}},
  "stroke": {"width": 1.8, "grid_width": 1.0},
  "dash_patterns": {"reference": "5 3"},
  "canvas": {"width": 800, "height": 560, "background": "#F8FAFC"}
}
```

Accepted variations include `palette.colors` as a named map or an ordered list (ordered entries also expose positional `primary`/`secondary`/`accent`/`neutral`/`text`/`muted`/`grid`/`surface` tokens and seed `palette.series`), deeper named palette mappings and token names containing underscores or hyphens (for example `data_main`, resolved after normalisation), plain or named-object palette lists, `palette.series` as a list or `{values: [...]}`, `semantic_role_colors` / `object_type_colours` role aliases, `fonts.family`, `typography.sizes`, `typography.weights` / `font_weights` role weights, top-level `font_sizes` / `font_weights` / `type_scale` / `type_weights` tables, top-level `font_family` as a string or stack list, `font_map` / `fontMap` for legacy family canonicalisation, `palette.reference` and `palette.annotation`, a numeric `stroke_width`, role-keyed `strokes` such as `axis/data/grid/reference/fit/bounds/icon`, `linecap`, `linejoin`, `remap` from old to new colour, `canvas` as `800x560` or top-level `width`/`height`, `placement` with `mode: natural-size` or `preserve_aspect: false`, and `assign_series` with `series_target`.

Explicit style rules may also be supplied under `rules` / `style_rules` / `element_rules` / `object_rules` / `assignments` as a list of `{selector, attributes|properties|styles|set|declarations}` objects (or a selector-to-attributes map). Supported selectors include `*`, tag, `#id`, `.class`, `[attr]`, `[attr=value]` (plus `~=`, `^=`, `$=`, `*=`) and same-element compounds such as `rect.node` or `text[data-style-role=title]`, with descendant and child combinators. Rules are applied last so they take precedence over generic role heuristics. Only presentation/visual properties are accepted (`fill`, `stroke`, paint colours, stroke width/dash/caps/joins, font family/size/weight/style, opacity, `class`, marker and text-anchor properties); structural properties such as `d`, coordinates, `transform`, `display` and unknown attributes are ignored. Palette token names resolve inside rule values.

Key semantics:

| Input idea | Applied behaviour |
|---|---|
| Named palette tokens | Closed set for literal colours; unknown RGB maps to nearest perceptual token. Token names are matched after removing case and punctuation, so `data_main` and `data-main` resolve to the declared token; ordered palette lists also supply positional roles and a default series order. |
| Background token | White paper-like surfaces map to it; a full-canvas rectangle is recoloured when present and the root page receives the same background so uniform-fit bands match. Without such a rectangle only the root declaration is recorded. |
| Canvas lock | Declared width/height become the page size of every figure. The source `viewBox` is preserved as the coordinate system and `preserveAspectRatio="xMidYMid meet"` is set, so the whole figure is centred unchanged in scale ratio; a differently shaped page adds background-coloured bands instead of clipping or stretching the science. |
| `semantic_roles` | Role token or hex colour applied after general mapping; assignment restarts for each figure. Aliases `semantic_role_colors`, `semantic_color_roles`, `object_type_colors` and `object_type_colours` are accepted. |
| Font family, stack and `font_map` | Target stack is written to every editable text/tspan/textPath; legacy families are mapped when no universal stack is given; CSS declarations are rewritten too. Top-level `font_sizes` / `type_scale` and `font_weights` / `type_weights` feed the same role tables as `typography.sizes` and `typography.weights`. |
| Stroke roles | Match element/ancestor signals (`id`, `class`, `data-*`, `role`, SVG title/desc). |
| Role font weights | `typography.weights` applies by semantic role (`title`, `subtitle`, `annotation`, `legend`, `tick`, `footnote`, `axis`, `label`, `small`, `default`); camelCase and kebab-case `data-*` attributes both work. |
| Explicit `rules` | Selector-matched visual overrides win over generic role assignment; structural/scientific attributes are never edited by a rule. |
| Dash patterns | Reference/fit/bounds/annotation/grid roles only when a role is signalled. |
| `assign_series` | Optional ordered data-mark assignment; use only when the case authorises it. |
| `remap` | Explicit old -> new colour replacement, taking priority over nearest matching. |
| `placement` | `fit-bbox` preserves aspect by default; `natural-size` keeps asset scale at the slot origin; `preserve_aspect: false` fills both slot dimensions. |

A run emits canonical `style_config.json` with `schema_version: figurelock-style/1`. Passing that file back to `--style-config` reproduces the same tokens, roles, typography (including role weights), explicit rules, stroke roles, dash rules, canvas, placement settings, and remaps. The canonical file is the source of truth for later panels.

If no style is available, literal colours, geometry, typography, stroke widths, dash patterns, and canvas remain untouched. The output records `style_applied` according to actual canonical config presence and states the limitation in `report.md`. An operator may supply a style via `--style-config` or by placing `style_overrides.json` under `--work`.

## 3. Asset maps

Recommended form:

```json
{
  "schema_version": "1",
  "mappings": {
    "sample_tube": "assets/sample_tube.svg",
    "incubator": {"file": "assets/incubator.svg", "aliases": ["incubator", "culture cabinet"]}
  },
  "placements": {
    "series_a.svg": {
      "sample_tube": "translate(76 123) scale(0.95)"
    }
  }
}
```

Also recognised: `assets`, `assets_map`, `asset_map`, `assetMap`, `objects`, `materials`, `registry`, `entries`, a simple mapping from key to `.svg`, a top-level key-to-asset-spec map, inline case arrays/objects, a style-embedded asset table, and stage-to-asset tables. A flat material-table row such as `{figure_id, node_id, object_type, label, asset_file, icon_id}` uses `asset_key`/`key`/`asset_id`/`object_id` when present, otherwise `object_type`, `stage`, `label`, `icon_id`, `name` or `symbol`, falling back to the file stem; `asset_file`/`svg_file`/`icon_file`/`file`/`path` locate the SVG and `label`/`icon_id`/`node_id`/`stage`/`object_type` all enrich placeholder aliases. Generic words such as `slot`, `icon`, `asset`, `stage` do not trigger reverse substring matches, so one placeholder cannot capture an unrelated asset. A relative file is searched beside the map and under the input root; if only an ID is supplied, its `.svg` stem is tried. Each delivered asset is normalised, copied into `assets/`, and identified by SHA-256 in `asset_mapping.json`.

### Placeholder selection

1. An explicit selector from `overrides.json -> asset_bindings` wins.
2. Otherwise, non-text/non-definition elements whose `id`, `class`, `role`, `name`, `aria-label`, `label`, `href`, or `data-*` signals match an asset key/alias are candidates. Common alias punctuation, spaces, underscores, and hyphens are normalised when comparing.
3. If a matched group contains direct visible text (a label next to an icon slot), the visible text stays in place and only the most substantive graphical slot shape is replaced.
4. Descendants of an already-selected group are not substituted twice.

Rectangles, circles, ellipses, images, and uses have direct geometric bounds. SVG `path.d` is parsed into a sampled curve/arc bounding envelope, and groups inherit the first substantive shape bounds. Polygons remain less precise. If there is any doubt, bind an explicit selector and review a rendered preview.

### Placement

A replacement is wrapped as:

```xml
<g data-asset-key="sample_tube" data-asset-source="assets/sample_tube.svg" data-asset-occurrence="1" transform="ORIGINAL_PLACEHOLDER_TRANSFORM">
  <g transform="EXPLICIT_OR_FIT_TRANSFORM">...asset children...</g>
</g>
```

- With explicit placement, the wrapper preserves the placeholder's original transform and the inner group uses the supplied transform.
- Without explicit placement, `fit-bbox` fits the asset `viewBox` proportionally and centres it inside rect/image/use/g/ellipse or parsed path bounds. `preserve_aspect: false` fills both dimensions; `natural-size` keeps scale and translates the viewBox origin. Circles anchor the asset viewBox centre at `(cx, cy)`.
- The manifest records the placeholder tag/id/class, original transform, actual placement transform, and removed subtree counts/paths.

## 4. Terminology tables

Directional preferred-term CSV/TSV:

```csv
source,preferred
test tube,sample tube
color,colour
analyte concentration,analyte level
```

Recognised source headers include `source/from/old/avoid/variant/nonpreferred/term/label`; target headers include `preferred/canonical/standard/use/target/replacement/to`. A directional rule is applied only when its source matches the **entire visible text of one `<text>` element** after whitespace normalisation. Rules are never substring or in-sentence substitutions: `test tube` does not alter `4. test tube wash for 5 min`, `microtube`, or a `<tspan>`-composed sentence such as `color of analyte concentration at 37 C`. When an exact whole label is matched, numbers and units are not parsed or rounded, and every changed full label is recorded in `terminology.json`.

Rich tables such as `term,canonical,alias,asset_key` are accepted as CSV/TSV or inline JSON. When `asset_key` is present, their terms and aliases enrich placeholder matching and do not trigger automatic visible-label rewriting. Simple directional `source -> preferred` tables remain whole-label normalisation rules; use `--normalize-labels on|off` or `work/overrides.json -> term_pairs` to make an operator decision explicit.

## 5. Output contract and `result.json`

`output_contract` can be a JSON-Schema-style object with `properties` and `required` (also under a `schema` wrapper), a `fields` list/map, `required_fields` / `mandatory`, a list of required names, a string field list, a field map, or an object with `required_outputs`. It may also be a path string to an external JSON contract (`contracts/result_contract.json` and similar); if no inline contract exists, `output_contract.json`, `contract.json`, or `result_contract.json` is discovered under the input root. Top-level `required_outputs` / `required_fields` in `case.json` are also treated as a contract. Field specs accept aliases `expectedType` / `expected_type` / `valueType` for `type`, `allowedValues` / `allowed_values` / `expected_values` / `choices` for `enum`, and `expectedValue` for `const`. Required fields are checked for presence and strict JSON type (`string/array/object/number/integer/boolean` or path/file aliases), non-empty required arrays, declared enum values (case-insensitive, returning the contract's spelling), and existing path/file values. Required deliverable paths are created only when their semantic source is unambiguous:

- a figure stem or filename maps to that figure's SVG/PNG;
- `style_config.json`/`style.json` map to the canonical style;
- `asset_mapping.json`/`asset_map.json` map to the asset manifest;
- `terminology.json`, `report.md`, `qa_report.json`, `verification.json`, `changes.json`, `previews/preview_status.json`, `contract_check.json`, and `manifest.json` map to their corresponding generated evidence.

`result.json` always carries the native portfolio: `schema_version`, `case_id`, actual `status`, `summary`, `figures`, `unified_figures`, `figure_files`, `svg_files`, `png_files`, `previews`, `style_config`, `asset_mapping`, `terminology`, `verification`, `changes`, `preview_status`, `report`, counts, warnings, limitations, errors, output file list, and `output_contract`. Contract aliases such as `sources` / `input_files` (real input provenance), `reproducibility`, `self_checks`, `asset_to_stage_mapping`, `previews` / `preview_files`, `preserve` / `preserved` resolve from actual evidence. When a contract declares `verification`, `changes`, `preview_status`, `content_preservation`, `style_consistency`, or `assets` as typed objects/arrays, the final evidence is materialised first, then `result.json` is rebuilt to embed that final object; it cannot retain a preliminary `contract_satisfied: false` snapshot.

The semantic resolver understands common custom field names for figures, figure files, previews, style, assets, terminology, report, verification, manifest, counts, substitutions, warnings, and so on. Unknown **optional** fields stay absent. An unknown **required** field stays missing and forces `partial` until an operator puts genuine evidence in `work/bindings.json`.

Evidence aliases include `preserve` / `preserved` / `content_preservation` for text/path/orientation preservation, `sources` / `input_files` for input provenance, `reproducibility` for entry/style/manifest information, `self_checks` / `qa_checks` for verification evidence, `asset_to_stage_mapping` for asset-to-stage rows, and `previews` / `preview_files` for rendered preview paths. Unknown fields are never fabricated: an alias only resolves to evidence that actually exists in this run.

Bindings:

```json
{
  "delivery_manifest": {"$file": "manifest.json"},
  "qa_passed_checks": {"$json": "qa_report.json#passed"},
  "run_summary": {"$json": "work:run_summary.json"},
  "operator_observed_note": {"$literal": "a fact the operator actually verified"}
}
```

For `$json`, an optional `#a.b.0.c` pointer indexes objects/lists. `work:` reads the work directory; otherwise the path is relative to output. `$file` never creates a file. Unresolvable references leave the field missing and append a warning.

Status policy:

- `complete`: figures delivered, deterministic QA has no failure, no errors, contract fields/files all resolved;
- `partial`: at least one figure was delivered, but errors, failed checks, unmatched assets, render failures, or contract gaps remain;
- `failed`: no usable figure was delivered.

The native `status` field uses `complete/partial/failed`. If a contract enum uses a synonym such as `success`, `ok`, `passed`, or `done` for an actually complete run, the result maps to it and `check` treats it as success. An honestly partial run is never mapped to a success synonym; an incompatible enum remains unresolved.

## 6. Operator override reference

`work/overrides.json`:

```json
{
  "asset_bindings": {
    "series_a.svg": {
      "sample_tube": ["#slot-sample-tube"]
    }
  },
  "placements": {
    "series_a.svg": {
      "sample_tube": "translate(76 123) scale(0.95)"
    }
  },
  "term_pairs": [
    {"from": "assay temperature", "to": "incubation temperature"}
  ]
}
```

`work/style_overrides.json` is deep-merged onto the parsed raw style. Use it only for approved style facts. `work/bindings.json` supplies real contract evidence as described above. All three may be left absent.

## 7. Artifact map

| Artifact | Meaning |
|---|---|
| `figures/*.svg` | Authoritative editable output; source basenames retained. |
| `figures/*.png` | Preview actually rasterized from the delivered SVG. |
| `previews/*.png` | Identical preview copy for consumers that expect that directory. |
| `assets/*.svg` | Normalised reusable copies of supplied asset files. |
| `style_config.json` | Canonical tokens, roles, metrics, rules, provenance, reuse command. |
| `asset_mapping.json` | Declared assets, hashes, alias/stage data, actual occurrences, unmatched reasons. |
| `terminology.json` | Directional rules and actual changed labels. |
| `qa_report.json` | Deterministic local checks; never a hidden-platform grade. |
| `verification.json` | Final contract state plus per-figure content preservation, style consistency, asset usage, preview status, and issues. |
| `changes.json` | Per-figure before/after statistics, text updates, asset substitutions, canvas changes, and renderer record. |
| `previews/preview_status.json` | Requested/actual renderer, per-preview validity, dimensions/bytes, attempts, and approximation disclosure. |
| `contract_check.json` | Contract fields/files status and final run status. |
| `report.md` | Human-readable run evidence for this case. |
| `manifest.json` | SHA-256 and byte count of all final delivered files, including result/evidence/config figures, excluding itself. |
| `result.json` | Case result and runtime metadata required by the harness. |
