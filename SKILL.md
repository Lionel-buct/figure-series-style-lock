---
name: figure-series-style-lock
description: "Reuse supplied scientific SVG assets and enforce one audited style across an existing figure series. Use when a case provides figure SVGs plus a style reference, asset map, preferred terminology, or an output_contract, and asks for unified editable figures, PNG previews, reusable style/asset configuration, or a result.json."
---

# FigureLock: asset reuse and style lock for scientific figure series

## Mission

Turn the figure SVGs supplied in one case into a visually consistent series **without redrawing or inventing the science**. Reuse the supplied SVG objects, apply the supplied or operator-approved style, preserve scientific content, and return real editable figures plus reusable evidence.

This Skill is deterministic and offline. It does not call an image-generation API and does not synthesize new scientific content. An agent may use it directly on vector cases. If a case contains only flattened raster art or asks for a new scientific diagram not present in the inputs, report that boundary instead of pretending the result is an editable reconstruction.

## Non-negotiable rules

1. **Read the case before running anything.** `/input/task.md` and `/input/case.json` define the actual deliverables. The `output_contract` in this case overrides generic defaults. Never assume that every case uses the same field names or file names.
2. **The scientific layer is frozen.** Keep data geometry (`d`, points, coordinates), visible wording, numeric values, units, slopes, error bars, labels, ordering, aspect direction, and drawable node counts unchanged. Presentation attributes such as fill, stroke width, dash, font, canvas tokens, and allowed style metadata may change.
3. **Only two structural exceptions are authorised.** A node may be replaced only when an explicit asset mapping resolves it to a supplied asset; visible text may change only when an explicit directional term rule (`source -> preferred`) matches the complete visible label of a `<text>` element exactly. Longer sentences, units, partial phrases, substrings and `<tspan>`-composed sentences stay byte-for-byte unchanged. A glossary without direction is reference information, not permission to rewrite.
4. **Unknown means untouched; unavailable means partial.** Do not graft on a palette, rename a label, fabricate an asset use, or invent contract evidence. Missing assets, unmatched placeholders, failed rendering, or unresolved mandatory contract fields must remain visible in `qa_report.json`, `asset_mapping.json`, `verification.json`, and `result.json`.
5. **Deliver files, not advice.** The editable SVGs are authoritative. PNG previews must be rendered from the delivered SVGs. Do not return only a plan, prompt, description, or mock-up.
6. **Reuse the emitted canonical configuration.** Later panels receive the earlier `style_config.json` through `--style-config`; they do not start a new style.

## Runtime entry point

The platform mounts this Skill at `/skills/weekly-skill`, provides inputs under `/input`, and expects deliverables under `/app/output`. Run from any directory:

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py run \
  --input /input \
  --out /app/output \
  --work /app/work
```

If the interpreter is named `python` or the package is being tested from its own directory, substitute only the interpreter/script path. The pipeline itself uses only the Python standard library. PNG rendering auto-detects CairoSVG, `svglib + reportlab`, Chrome/Edge headless, Firefox, wkhtmltoimage, rsvg-convert, Inkscape, resvg, or ImageMagick, and validates `IHDR/IDAT/IEND` chunks plus CRC32. A last-resort stdlib rasterizer produces a valid but approximate PNG and marks that fact in the evidence.

Exit codes: `0` = complete (including a contract-required synonym such as `ok` or `success`), `3` = partial, `4` = failed. Read the JSON evidence regardless of exit code.

## Operating procedure

### 1. Inspect and extract the case contract

Read both input documents and inventory all files. Before execution, know:

- `case_id` and the task-specific `output_contract` required fields and enum values;
- explicitly required deliverable paths and whether SVG and PNG are both required;
- which files are source figures and which are reusable assets;
- style location or inline style object, including named palette tokens, semantic role colours, typography roles, stroke roles, dash patterns, canvas, and background;
- asset keys, allowed counts/figures/stages, placeholders, aliases, and supplied placement transforms;
- directional terminology rules, if any;
- restrictions on content, resolution, renderer, or fields stated in `task.md`.

`case.json` may be absent or sparse on a synthetic case. Do not stop solely because of that; the pipeline discovers conventional files and records a warning. If the task text says the figures must remain semantically identical, enforce that even when a style file would make a broader change tempting.

### 2. Run the baseline pipeline

Use the runtime command above. Do not edit scripts inside the mounted Skill at runtime. Put case-specific decisions in `/app/work`.

Expected canonical outputs include:

- `figures/*.svg` and `figures/*.png` (plus duplicate previews under `previews/`);
- normalised reusable asset copies under `assets/`;
- `style_config.json` and the compatibility alias `style.json`;
- `asset_mapping.json` (plus schema-facing aliases `asset_map.json` and `assets_map.json`);
- `terminology.json`, `qa_report.json`, `verification.json`, `changes.json`, `previews/preview_status.json`, `contract_check.json`, `report.md`, `manifest.json`;
- `result.json` with `case_id`, actual status, figure lists, reusable configuration references, warnings, limitations, and contract validation; object-valued contract fields embed the final evidence object rather than a stale draft.

The run is deterministic for the same inputs. Existing outputs for named figures are overwritten; a new case should use a clean output directory.

### 3. Read the evidence before the headline

Inspect in this order:

1. `/app/output/result.json`: final `status`, `output_contract`, `warnings`, `limitations`, `errors`.
2. `/app/output/verification.json`: final contract state, per-figure content/style/asset evidence, and every unresolved issue.
3. `/app/output/qa_report.json`: every failed check is an actionable diagnostic.
4. `/app/output/asset_mapping.json` and `changes.json`: `used_total`, occurrences, `unmatched`, SHA-256 provenance, delivered asset paths, and the actual edits made.
5. `/app/output/terminology.json`: only whole-label directional replacements; `actual_changes` is the audit trail.
6. `/app/output/previews/preview_status.json`: renderer actually used, validity, dimensions, and whether a fallback preview is approximate.
7. `/app/output/figures/*.svg` and PNG previews: inspect representative and edge figures visually. A passing structural check is not proof that a placement looks good.

If status is `complete` and the contract is valid, run the independent artifact check:

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py check \
  --output /app/output --json
```

Then still inspect the images and task-specific criteria. `check` verifies declared files and manifest hashes, not scientific peer review.

### 4. Resolve real ambiguities with explicit operator files

Only when evidence shows a concrete ambiguity, write the smallest override supported by the input. Never guess silently.

#### A. `/app/work/overrides.json` for slot binding, placement, and authorised terms

Example template: `/skills/weekly-skill/templates/overrides.example.json`.

- `asset_bindings`: `{ "<figure filename>": { "<asset key>": ["<selector>", "..."] } }`.
  Supported selector subset: `#id`, `.class`, `tag`, `tag#id`, `tag[attr=value]`, and `[attr=value]`. Prefer the most specific ID or data attribute present in the source.
- `placements`: `{ "<figure filename>": { "<asset key>": "translate(x y) scale(s)" } }`. This explicit SVG transform overrides automatic fit-to-slot placement. The wrapper still preserves an existing transform on the placeholder. Check the render for rotation anchors, clipping, and label collisions.
- `term_pairs`: `[{"from": "source wording", "to": "approved wording"}]`. Use only when `task.md` explicitly authorises the wording change. Automatic rules come from a directional CSV/TSV such as `source,preferred`.

Do not bind a placeholder merely because it looks similar. If an asset has no supplied slot, leave it unmatched unless the task explicitly instructs where to place it.

#### B. `/app/work/style_overrides.json` for an approved style refinement

This JSON object is deep-merged onto the parsed style before application. Use it only for explicit task rules or an operator decision that can be stated without changing scientific content. Prefer fixing the supplied/parsed style source if it was misunderstood; do not use overrides to hide errors.

#### C. `/app/work/bindings.json` only for custom contract fields

The pipeline already resolves common names such as `case_id`, `status`, `unified_figures`, `style_config`, `asset_mapping`, `report`, counts, and file lists. When a case defines a real custom evidence field, bind it to an observed value:

```json
{
  "delivery_manifest": {"$file": "manifest.json"},
  "qa_passed_checks": {"$json": "qa_report.json#passed"},
  "operator_note": {"$literal": "an actually observed fact"}
}
```

`$file` is accepted only when that output file exists. `$json` reads a real output or `work:` JSON document (with an optional dot-separated pointer). `$literal` is solely for evidence the operator actually observed. Never bind a check that was not run, a score that was not awarded, or a filename that was not delivered. Unknown mandatory fields intentionally keep status `partial` until genuine evidence resolves them.

### 5. Rerun, inspect, and decide honestly

Rerun the same command after changing work overrides. Final `complete` requires all of the following:

- at least one input SVG figure was parsed and all discovered figures were produced;
- every declared asset source resolved and every mapped asset was actually used;
- no unresolved mandatory output-contract field or required file remains;
- text, path geometry, orientation, palette closure, typography, and valid non-empty preview checks pass;
- `verification.json`, `changes.json`, and `previews/preview_status.json` agree with `result.json`, and `manifest.json` hashes the final files;
- no transformation, asset, or rendering error remains.

`partial` means some real artifacts exist but at least one requirement is unresolved. `failed` means no usable figure was produced. Keep those statuses. A `partial` result with an accurate reason is preferable to a false `complete`. If the user can supply a missing vector or rule, say exactly which asset, field, or decision is missing.

### 6. Report and hand off

Tell the user where the figures and reusable configuration are, which renderer was actually used, how many real asset substitutions and authorised term changes occurred, and any unresolved warning or limitation. Quote only checks actually present in QA. Local QA is not a platform score.

For a later panel in the same series, run with the earlier canonical file:

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py run \
  --input /input \
  --out /app/output \
  --work /app/work \
  --style-config /path/to/confirmed/style_config.json
```

The new run copies that style into a fresh canonical config with a `cli` provenance record. Put the newly confirmed `style_config.json` under version control beside the figure sources.

## How the implementation keeps the promises

| Module | Responsibility |
|---|---|
| `scripts/figurelock.py` | Runtime CLI: `run` and independent `check`. |
| `figurelock/pipeline.py` | Discovery, resolution, transformation orchestration, QA, reports, manifest, status. |
| `figurelock/common.py` | Flexible style vocabulary normalisation (named/ordered palettes, underscore token resolution, semantic-role and type-table aliases, `font_map`), Lab colour distance, canonical style export. |
| `figurelock/svg_ops.py` | Presentation-only XML/CSS rewriting, role inference, explicit selector rules with visual-only safety filter, canvas locking without synthetic nodes, preserved source viewBox with uniform page fit and matching root background. |
| `figurelock/fl_assets.py` | Mapping forms including row-oriented material tables, placeholder resolution, path/circle/rect fitting, `natural-size` and `preserve_aspect` placement, hash provenance. |
| `figurelock/text_terms.py` | Visible-text snapshots, exact whole-label terminology matching, rich CSV/JSON alias parsing, and audit. |
| `figurelock/fl_contract.py` | Multi-form output-contract parsing (including JSON Schema, external contract files, `expectedType`/`allowedValues` aliases), strict type/enum resolution, file materialisation, final evidence embedding in `result.json`. |
| `figurelock/render.py` | Honest renderer selection, PNG chunk/CRC integrity checks, and disclosed approximate fallback that honours the locked page, root background and uniform viewBox contain. |
| `scripts/selftest.py` | Eight local synthetic end-to-end scenarios (60 assertions). |
| `scripts/selftest_boundaries.py` | Five missing/reuse/contract boundary checks. |
| `scripts/selftest_compat.py` | Six compatibility assertions for rules, row materials, external contracts and PNG CRC. |
| `scripts/selftest_extended.py` | Three regression assertions for underscore/positional palette tokens, semantic aliases and type tables, preserved-viewBox canvas locking, and fallback preview pixels. |

## Style semantics in one page

- **Palette:** every named or literal colour is mapped into the declared palette. Exact/palette hits survive; other RGB colours choose the nearest perceptual palette colour. Pure white surfaces map to the declared background. Explicit `remap` wins. Token names containing underscores or hyphens resolve after normalisation, and an ordered `palette.colors` list also exposes positional roles (`primary`, `secondary`, `accent`, ...) and seeds the default series order. Semantic roles (for example `treated -> accent`) are applied after the general map and restart per figure; aliases such as `semantic_role_colors` and `object_type_colours` are accepted.
- **Canvas:** if canvas width/height are declared, all figures share that page size. The source `viewBox` remains the coordinate system and `preserveAspectRatio="xMidYMid meet"` is set, so the complete drawing is uniformly contained and centred: a differently shaped page adds bands instead of clipping or stretching. Only an existing full-canvas rectangle is recoloured/resized, and the root page receives the same background so bands blend with the figure. If no rectangle exists, only the root declaration is recorded; no rectangle is inserted, so drawable counts do not change.
- **Typography:** every editable text node receives the declared family and role size (title, subtitle, label, annotation, legend, tick, footnote, axis) and weight when specified, including role-specific `typography.weights` as well as top-level `font_sizes` / `font_weights` / `type_scale` / `type_weights` tables. `font_map` canonicalises legacy families, and a font stack may be supplied as a list. Declared stroke roles and dash patterns follow `id`/`class`/`data-*`/`role`/ancestor signals; camelCase aliases such as `dataStyleRole` are recognised. Explicit `rules` selectors (`tag`, `.class`, `#id`, `[attr=value]`, descendant/child combinations) apply only visual properties and win over generic role heuristics.
- **Assets:** supplied SVGs are normalised before copying. A mapped placeholder is replaced by a wrapper carrying provenance and the original transform; fit-bbox supports rect/image/use/g/ellipse and parsed `path.d` bounds, circles anchor by centre, `natural-size` keeps asset scale, and `preserve_aspect: false` stretches to the slot. Visible labels beside a slot group are preserved. The serialized reusable asset copy is placed under `assets/`.
- **Unspecified:** fields absent from style are not guessed. String canvases such as `"800x560"` are accepted. If no style exists, the output snapshot is identical to input and the limitation is recorded.

Detailed formats and failure playbooks are in `/skills/weekly-skill/docs/input-formats.md` and `/skills/weekly-skill/docs/limits-and-recovery.md`.

## Supported and unsupported scope

**Supported:** SVG figure series; vector scientific charts, schematics, and workflow panels; supplied SVG assets/icons; common style JSON vocabularies and this Skill's canonical schema; explicit asset maps (including flat row-oriented material tables) and placements; explicit directional glossaries; a wide range of output-contract synonyms, external contract files, and operator bindings; CairoSVG/svglib/headless browser/external CLI rasterization with PNG chunk/CRC validation.

**Explicitly not claimed:** turning a flattened PNG/PDF into editable scientific objects; creating new data, error bars, trend lines, p-values, or unsupported labels; validating scientific truth; pixel-identical font rendering when a font is absent; exact placement for arbitrary rotated/non-rectangular placeholders without an explicit transform; repairing malformed XML; interpreting a non-directional glossary as permission to rewrite; official benchmark scores. See `docs/limits-and-recovery.md` before promising an unsupported case.
