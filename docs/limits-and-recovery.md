# Limits, recovery playbook, and verification

## What is guaranteed locally

For an SVG case that fits the supported scope, FigureLock provides deterministic evidence for:

- each discovered figure parsed and was written as well-formed SVG;
- visible text multiset retained, except explicit directional term rules that match an entire visible `<text>` label exactly (each change recorded); longer sentences, units, substrings and non-matching nested `tspan` sentences are left unchanged;
- source `path.d` geometry retained, except path descendants inside an explicitly replaced asset placeholder;
- source coordinate system and landscape/portrait direction retained after canvas locking;
- declared font family applied to editable text and CSS declarations;
- literal colours closed inside the declared palette/remap set;
- requested canvas width/height applied to every figure while the source `viewBox` is kept and fitted uniformly with `preserveAspectRatio="xMidYMid meet"`; existing full-canvas background rects are reused, never synthesised, and the root page receives the same background so fit bands match;
- supplied asset copies carry SHA-256 provenance and only actual substitutions count as uses;
- declared PNG preview has a valid signature, non-zero size, complete `IHDR`/`IDAT`/`IEND` chunks with verified CRC32, and was rasterized from the delivered SVG;
- final `status` downgrades on errors, failed checks, missing assets, or unresolved contract fields; a contract-only success synonym such as `ok` is accepted while partial/failed never map to success;
- `verification.json` reflects the final contract state, `changes.json` accounts for every figure, `previews/preview_status.json` records actual renderer/approximation, and `manifest.json` hashes those final files;
- an object-valued contract field for verification/changes/preview status embeds the final evidence object, not an earlier draft.

These are local deterministic checks, **not** a scientific correctness certificate or an official score. Visual inspection is still required for placement, overlap, clipping, legibility, line endings, and the case's subjective consistency goals.

## Failure and recovery playbook

| Evidence | Meaning | Correct response |
|---|---|---|
| `no input figure SVG was discovered` | Only raster/PDF/other files, wrong directory, or every SVG was claimed as an asset. | Check the actual mount and map. Do not rename an asset to force it into figures. Raster-only input is outside scope. |
| `figure ... could not be parsed as SVG` | Malformed XML or non-SVG root. | Repair a working copy only if the task permits; never fabricate missing vectors. Otherwise report the source defect. |
| `asset mapping '...' could not be resolved` / `asset_source_missing` | The map names a key without a reachable SVG. | Locate the supplied file in the input, correct the map in `work` or pass `--assets-map`. If not supplied, leave `partial`. |
| `no_matching_placeholder` | Asset exists but no element/alias matches it. | Inspect source attributes. If an actual target slot exists, add a supported selector to `asset_bindings`. If not, do not invent extra objects. |
| `unmatched` after a run | Declared asset was not placed anywhere. | Fix binding/placement only when the task provides the target. Keep the unmatched reason visible otherwise. |
| `all_declared_asset_occurrences_placed` fails | One or more declared mappings remain unused. | Use the occurrence list to find the key and figure; follow previous two rows. |
| Placement overlaps a label or leaves the slot | Automatic fit used raw rectangular bounds or the asset has unusual whitespace/aspect. | Inspect the SVG, then set an explicit `overrides.placements[figure][key]` transform. The template uses the common SVG list `translate(...) scale(...)`; always check the rendered result because transform order and rotation anchor are geometric. |
| Rotated slot looks wrong | Bounds do not account for rotation anchor or non-rectangular geometry. | Keep the wrapper's original transform and tune only the inner explicit placement. Never rotate the scientific figure or edit unrelated geometry. |
| `text_preserved` fails unexpectedly | Source `<text>` was changed outside explicit term rules, or a supplied asset itself adds visible text. | Restore source wording. Current accounting does not credit newly introduced text from an asset, so prefer text-free vector icon assets; if an asset contains lettering, report this limitation or use a task-approved text-free asset. |
| A term was not rewritten inside a longer label | Whole-label policy is intentional: the table is terminology normalisation, not phrase substitution. | Do not force substring replacement or rewrite scientific sentences. Only a directional rule in `work/overrides.json -> term_pairs` for an actually approved exact label may change it. |
| `path_geometry_preserved` fails unexpectedly | A path outside an authorised placeholder changed. | Treat as a defect; keep the original path and edit only presentation. |
| `font_uniform` fails | A font appears in an unsupported form, for example inside a stylesheet construct the rewriter cannot interpret or an embedded/text-path pattern. | Convert only presentation to explicit editable text/attributes if scientifically equivalent, or disclose the unsupported construct. Do not outline or rewrite data. |
| `palette_clean` fails | Paint remains outside palette, often CSS variables, unusual colour functions, inherited paint in defs, or an embedded raster. | Inspect the outlier. Supply an explicit remap for a real known source colour or leave `partial`; do not claim closure. |
| `png_valid_nonempty` fails | No usable renderer and fallback also failed, or a PNG is truncated/corrupt and fails chunk CRC validation. | Provide a working `CHROME_BIN`/renderer or inspect the SVG error. A solution without a valid preview cannot claim a complete image deliverable. |
| PNG was produced by `stdlib-basic-rasterizer` | Last-resort preview is valid but approximate; complex curves, fonts, filters, and effects are simplified. It still uses the locked page width/height, paints the declared background and centres the source viewBox with uniform contain. | Treat SVG as authoritative and disclose approximation. For a task judged on actual rendered appearance, rerun with a full renderer and inspect the new previews. |
| Contract missing `some_field` | No semantic resolver exists for that required custom field. | Find real evidence first. Bind a genuinely existing file with `$file`, a real JSON value with `$json`, or an observed literal with `$literal`. Never invent a score or attestation. |
| `verification.json` and embedded `result.json.verification` differ | Result assembly happened before final evidence materialisation, or outputs were hand-edited after a run. | Rerun the pipeline; it writes final `verification.json` first, rebuilds `result.json`, then hashes all files into `manifest.json`. Run `figurelock.py check`. |
| Required output path missing | Its name was not recognised as a known semantic alias. | Produce the actual requested deliverable in the required location, then rerun/review. A filename placeholder is not a deliverable. |
| Final status `partial` | At least one figure exists but one or more requirements failed or remain unresolved. | Report that status and the precise failed checks. Do not hand-edit `result.json` to say `complete`. |
| Final status `failed` | No usable figure was produced. | Report errors and missing prerequisites. |

## Rendering details

Full-fidelity order: CairoSVG module if importable; `svglib + reportlab`; Chrome/Edge headless; Firefox headless; wkhtmltoimage; `rsvg-convert`; Inkscape; resvg; ImageMagick. `CHROME_BIN`, `CHROMIUM_BIN`, `GOOGLE_CHROME_BIN`, `EDGE_BIN`, or `BROWSER_BIN` may point to a compatible executable; detection also checks PATH, common Linux/macOS/Windows install paths, and Playwright browser caches. Every produced PNG is parsed chunk-by-chunk: the signature, `IHDR` dimensions, at least one `IDAT`, `IEND`, and per-chunk CRC32 must all be valid before it can be reported as a preview. Otherwise the stdlib fallback draws core rectangles, circles, lines, polygons, simplified paths, and text bars on the locked page size: it scales the source `viewBox` uniformly into that page, centres it, and fills background and letterbox bands from the declared root background. It flags `approximate: true` in `previews/preview_status.json`, emits a warning, and adds a limitation. A browser may use a substitute font when the requested family is not installed; the SVG still names the requested family and QA records the style property, not glyph pixels.

On sandboxed Windows or Linux, headless browser creation of a temporary profile may require an environment that permits child processes and temporary directories. If not, rely on an available renderer or report failure honestly.

## Scientific and visual review checklist

Before final delivery when the platform gives time, compare each output against its source:

1. Read every title, axis label, unit, number, legend, and annotation. Only listed term changes should differ.
2. Verify axes/data geometry, bar heights, point positions, error bars, and ordering visually, not just via hash-like path checks.
3. Confirm each mapped object is present in the intended figure, uses the supplied form, is inside or sensibly anchored to its slot, and has no clipping or label overlap.
4. Confirm every figure carries the same palette roles, typography hierarchy, stroke rhythm, and canvas. Semantic role colours (for example treated vs control) should stay meaningful and consistent rather than being chosen arbitrarily.
5. Inspect the PNG, not only the SVG text. If the approximate renderer was used, state that limitation prominently.
6. Read `result.json -> warnings/limitations/errors`, not only `status`.

## Scope limits and design reasons

- **No image synthesis.** Scientific content is evidence the Skill must preserve. A generative model cannot be the authority for quantitative geometry or labels, so this portfolio uses loss-minimising vector operations. It also needs no network or API key.
- **No OCR/reconstruction from raster.** Recognising shapes from a PNG is not a faithful editable reconstruction and can hallucinate data. Such a case should be flagged.
- **No new nodes for styling.** A background colour cannot justify changing drawable counts. With no full-canvas rectangle, only a root CSS/data declaration is added; the fallback and modern browsers paint it, while some other rasterizers may not, so the audit records `root_declaration_only`. When a full-canvas rectangle exists it is reused and the same root background is recorded as well, so the uniform-fit bands blend with the figure.
- **No inverse style inference.** The Skill applies declared tokens and rules; it does not invent a cluster palette from five unrelated charts and claim it was requested. If only a vague reference image is supplied, an operator or upstream agent must translate it into an explicit style JSON before the deterministic pass.
- **No semantic term inference.** `color` must not be globally or in-sentence rewritten because a table suggests preferred wording. Only an explicit directional rule whose source is the complete visible `<text>` label is applied; asset-associated rich tables enrich placeholder aliases and do not authorise prose edits.
- **No font installation.** Output names the requested font stack. The preview faithfully shows installed fallback if the font is missing from the runtime.
- **SVG presentation subset.** Standard fills/strokes, CSS declarations, role signals, and inline/stylesheet colours are handled. External CSS, scripts, foreignObject, live animation, filters with semantic effects, and embedded bitmap recolouring are not guaranteed. Preserve them untouched when possible and disclose QA outliers.
- **Explicit rule safety.** Style `rules` are presentation-only: selectors may target tag/id/class/attributes with descendant or child combinators, but structural or scientific attributes (`d`, coordinates, transforms, `display`) are ignored. Unsupported pseudo-classes and sibling combinators do not match, so an unrecognised selector fails safely instead of mutating geometry.
- **Asset lettering.** Supplied SVG objects are expected to be reusable vector icons, usually with text-free artwork. Text embedded inside an asset is preserved/processed as part of the insertion, but current text-multiset QA treats added visible wording as a difference; treat such an asset as a limitation rather than suppressing the check.
- **Asset raster fills.** An embedded bitmap inside an SVG is assigned a new image node but its pixels are not recoloured. Palette closure for that bitmap cannot be claimed.
- **Security.** The Skill reads JSON/CSV/SVG/TSV text and invokes only local renderer binaries. It never asks for credentials, network tokens, or API keys and does not run external CSS/scripts from input SVGs.

## Reuse contract

The version-controlled reuse artifact is `style_config.json` plus, when objects recur, `asset_mapping.json` and the normalised `assets/` copies. For a new panel:

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py run \
  --input /new-case/input --out /new-case/output --work /new-case/work \
  --style-config /confirmed/style_config.json
```

The new run records `--style-config` as `source.kind = cli` and writes a fresh canonical file. If a new asset is approved later, update the asset map rather than redrawing from memory. If a semantic role changes, update the explicit style config and rerun the whole series so every panel remains consistent.
