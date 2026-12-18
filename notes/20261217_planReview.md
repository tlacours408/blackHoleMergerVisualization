# Plan review — 20261217_blackHoleMerger_plan.md

Reviewed 2026-12-17. Scope: simplification opportunities, unclear items, and internal contradictions. No plan text was changed.

Status 2026-12-17: Section 1 applied to the plan with user changes. Phases were split into more, smaller phases (15) instead of merged. Files stay separate when each has one clear job; only per-integration-step code shares `trace.cu`. Deferred features moved to [roadmap.md](roadmap.md).

Status 2026-12-17, later: Sections 2–4 answered by the user and applied to the plan (see its Decisions section). Item 3.6 changed: tiling came back from the roadmap as its own phase. Items 3.4 (preview threading) and 3.5 (duplicate sky-sampling item) were fixed directly. Remaining gate questions are in the plan's Open questions.

## Verdict

The concept is sound. The execution plan front-loads infrastructure (GUI, three projections, three file formats, two sky sources, 18 modules, ~20 test files) and leaves the hardest part — the binary spacetime approximation — described in one sentence. The risk is building a polished shell around an undefined core. Recommended direction: prove the kernel first, cut optional features to a backlog, and pin down the binary/merger model before Phase 4 starts.

---

## 1. Smoothing — structural

### 1.1 Build the kernel before the GUI
Phase 1 builds the full PySide6 app, projections, environment, still writer and 256–8192 presets before a single lensed pixel exists. The GPU toolchain (see 2.1) is the biggest unknown and is not tested until Phase 2.

Suggested: Phase 1 = command-line script that renders one Schwarzschild hole against a sky texture into a dome PNG. GUI comes second, wrapped around a working renderer.

### 1.2 Generate GUI controls from the schema
The plan already mandates one schema in `settings.py`. Every phase still carries a hand-written "Edit — main.py — Expose X" item (Phases 1–7). If `main.py` builds widgets, ranges, units and tooltips directly from the schema entries, those seven items disappear, tooltips live in one place, and the JSON round-trip test covers the GUI for free. This matches the source-of-truth rule already in the plan.

### 1.3 Consolidate modules (18 → ~10)

| Plan files | Merge into | Reason |
|---|---|---|
| `projection.py`, `camera.py` | `camera.py` | Dome tilt/rotation and camera azimuth/elevation/roll are the same rotation applied to ray directions. Two modules invite duplicate orientation logic. |
| `schwarzschild.cu`, `disk.cu`, `binary.cu` | `trace.cu` (one kernel, metric mode switch) | Disk intersections must happen inside the geodesic step loop. Separate `.cu` files either get `#include`d into one kernel anyway or force multiple passes. |
| `still.py`, `sequence.py`, `video.py` | `output.py` | Sequence writing is "still writer in a loop + manifest"; video is one FFmpeg call. |
| `binary.py`, `merger.py` | `orbit.py` | Both produce the same thing: hole positions, masses and weights at time *t*. One function `stateAt(t)` is the whole interface. |
| `overlays.py` grid item | `environment.py` | A "lensable coordinate grid" is a sky texture. The labeled-axis test sky from `testProjection.py` already is one. |

### 1.4 Merge phases (7 → 5)
The user approved seven stages, so this needs explicit sign-off. Suggested grouping:

1. Kernel proof — CUDA toolchain, Schwarzschild tracer, dome rays, PNG out, critical-impact-parameter test.
2. App shell — schema, JSON project, schema-driven GUI, threaded preview, perspective + equirect, still export.
3. Disk and color.
4. Binary + merger (orbit model, field blending, remnant) — these share one `stateAt(t)` interface and one set of decisions; splitting them across two phases splits the gate decisions too.
5. Sequence, resume, video, presets.

Teaching overlays and NR assessment go to the backlog (see 1.5).

### 1.5 Move to a backlog (not v1)

- **Eccentric orbits.** Leading-order inspiral formulas in the plan are circular. Eccentricity adds a second evolution law and test range for little visual payoff.
- **Spin on inspiralling components.** No Kerr kernel is planned anywhere (see 3.1). Spinning components in a superposed field are a research problem.
- **Mini-disks on both components + circumbinary disk.** Three independently configurable disks, two of them moving and with undefined behavior at plunge. Start with one circumbinary disk, or none in binary mode.
- **Motion blur / shutter samples.** Multiplies render cost; Phase 2 has no frame-time target to budget against.
- **Procedural starfield.** Pick one sky source. Texture is simpler and the user likely has a preferred Milky Way map.
- **Full keyframe system for arbitrary parameters.** Keyframe the camera only; physics time is already driven by `merger.py`.
- **Gravitational-wave ripple illustration, orbital trails, scale/time indicators.** Undefined visually (see 2.9) and secondary to the render.
- **numericalRelativity.md.** A research write-up, not a deliverable for this app.
- **OpenEXR**, unless a downstream compositor needs it (see 2.6).
- **Tiling**, until a requested size actually exceeds memory. 4096² rays at a few dozen floats each fit in 16 GB.

### 1.6 Trim the verification load
Roughly 20 automated checks plus four manual reviews plus seven audit logs. Keep the ones that catch physics or geometry errors:

- Critical impact parameter (3√3 M) — keep, it is the single best kernel check.
- Einstein ring symmetry — keep.
- Dome zenith/rim/longitude coverage — keep.
- JSON round trip — keep, one test for the whole schema.
- Kepler period, Peters decay law — keep, cheap and analytic.
- Resume test — keep, but simplify (see 2.8).

Candidates to drop or collapse: tiled-vs-untiled comparison (tiling deferred), Doppler reversal test (fold into one emission test), barycenter at 1e-9 (trivially true by construction), separate `testFoundation`/`testStill`/`testPresets` (one smoke test that loads each preset and writes a file), 24-vs-60 fps trail endpoint test (overlays deferred).

### 1.7 Collapse the Findings section
F1, F3, F4, F6 and F7 all say "the folder did not exist." One line replaces them. F2 (RTX 5080 Laptop, 16 GB) is the only finding with information; F5 contains the one useful citation.

---

## 2. Unclear — needs a decision or explanation

### 2.1 CUDA toolchain (blocking, Phase 1/2)
"CUDA" and `.cu` files are named, but not how Python compiles and launches them. Options differ greatly in setup cost on Windows:

- **CuPy `RawKernel`** — compiles `.cu` source at runtime via NVRTC; no MSVC or `nvcc` build step. Simplest.
- **Numba CUDA** — kernels in Python syntax; `.cu` files would not exist.
- **PyCUDA / compiled extension** — requires `nvcc` + MSVC on the machine; most friction.

The RTX 5080 Laptop is Blackwell, which requires a recent CUDA 12.x toolkit and a library build that targets it. Confirm the chosen package version supports this GPU before writing anything else. Also state the Python version and that "project-local dependencies" means a `.venv` inside the project folder.

### 2.2 The binary field model (blocking, Phase 4)
"Trace rays through the approximate moving binary field" is the core of the project and has no definition. Needs a stated choice:

- **Metric**: superposed Schwarzschild (e.g. Kerr-Schild or isotropic superposition) integrated as geodesics, or a pseudo-Newtonian deflection of two point masses with per-hole capture spheres?
- **Time**: frozen per frame (holes static while each ray travels — standard for visualizations) or retarded positions? The plan says "moving" but does not say whether motion affects ray paths.
- **Capture**: radius around each component (horizon? photon sphere?), and what happens when a ray passes between the holes.

Without this, the Phase 4 tests ("component exchange symmetry", "isolated-limit recovery") have nothing concrete to test against.

### 2.3 Plunge, remnant and ringdown (blocking, Phase 5)
- "Field weights within 1e-5" implies a blending scheme between two holes and one remnant. The scheme is not described. State it: e.g. after handoff at separation *X*, positions follow a prescribed curve to the barycenter while mass weight shifts from components to remnant over duration *T*.
- "Defined handoff before breakdown" — give the number (e.g. separation 6 M total, or ISCO of the total mass).
- "Damp remnant perturbations" — what perturbs visually? Shadow ellipticity? Ring brightness? Without a visual definition the ringdown has no rendered effect.
- "Remnant with documented mass and spin" — see 3.1.

### 2.4 Preview vs production settings
"One parameter schema" and "preview quality independent of saved production settings" need an explicit mechanism. Suggested: schema entries flagged `preview` (resolution, samples, max steps) with separate preview overrides that are never written to the project file. State which entries are in that group.

### 2.5 Mass and units
In geometric units the image depends only on camera distance in units of M. "Expose mass" (Phase 2) and "two solar masses, separation in km" (Phase 4) only matter for real-time clocks and labels. State: compute internally with G = c = M_total = 1; solar masses and km are display/timescale conversions only. That removes a class of unit bugs and makes "mass" a non-visual control.

### 2.6 Output formats and libraries
- Which library writes EXR on Windows? `imageio` plugins, `OpenEXR` bindings and OpenCV (EXR disabled by default) all have caveats.
- Is EXR needed at all? Planetarium playback pipelines usually ingest PNG or TIFF sequences or video. If the only consumer is the dome, 16-bit PNG/TIFF covers it.
- TIFF depth/compression is listed as a Phase 1 open question — fine, but bundle it with the EXR decision.

### 2.7 Disk physics model (Phase 3)
Open questions list "appearance presets and color management" but not the physics:
- Temperature profile (simple r^-3/4, or Novikov–Thorne)?
- Velocity field (Keplerian; what inside ISCO)?
- Blackbody → RGB conversion method?
- Doppler and gravitational redshift are one combined *g*-factor in practice. The plan lists them as separate items; one item is enough.

### 2.8 Resume validation
"Skip only validated complete frames matching the render settings and inputs" — define "validated" and "matching". Simplest workable version: write each frame to a temp name and rename on completion; keep one `manifest.json` per output folder holding a hash of the settings; on resume, refuse or prompt if the hash differs, otherwise skip existing final-named files. No per-frame decoding needed.

### 2.9 Teaching overlays (if kept)
- Orbital trails: drawn as unlensed 2D overlay, or traced as lensed geometry?
- GW ripples: what do they look like (sky distortion, surface, rings)? "Illustration" with no visual spec.
- "Readable uncropped labels" at 512² dome — labels on a fisheye need a placement rule.

### 2.10 Timeline and playback
- Which parameters can be keyframed? Interpolation type? How does the user edit keyframes in the GUI? A keyframe editor is a sizable UI build that the plan treats as one line.
- "Playback at 24–60 fps" for a GPU ray tracer — real-time, or play cached preview frames? Depends on the missing benchmark target (see 3.3).

### 2.11 Camera terminology
- "Angular framing controls" (camera.py) — undefined.
- Dome "tilt" — camera pitch baked into the render, or compensation for a tilted theater? These are different and the plan uses one word.
- "Target and distance" and "azimuth, elevation" together describe an orbit camera; state whether free-fly is also intended.

### 2.12 Sky source
No starfield or Milky Way texture exists locally (`D:\Projects\blackHoles` holds only ESO video files). Name the texture source and its license, or ship a generated test sky.

---

## 3. Contradictions and gaps

### 3.1 Remnant spin with no Kerr kernel
Phase 5 requires a remnant "with documented mass and spin" and Phase 4 adds a "spin approximation", but Phase 2 only builds a nonrotating (Schwarzschild) integrator. A spinning remnant needs a Kerr tracer or the spin is cosmetic. Either add Kerr to the kernel phase or render the remnant as Schwarzschild with the fitted final mass (~0.95 M for equal non-spinning) and state the spin as a label only.

### 3.2 "Zero unresolved rays" vs a step-limit outcome
Phase 2 defines a distinct step-limit outcome, then the benchmark requires zero unresolved rays. Rays near the photon sphere orbit arbitrarily long and will hit any step limit. The requirement should be a threshold (e.g. under 0.01 % of pixels) or the fixture must avoid the critical curve, which defeats the point of a benchmark.

### 3.3 No performance target
The benchmark records time and memory but defines no pass condition. Give one, e.g. preview 512² at ≥ N fps, final 4096² at ≤ N s/frame. That number decides whether tiling, motion blur and supersampling are affordable.

### 3.4 Live preview before threading
Phase 1 delivers a "live preview" but non-freezing rendering is first required in Phase 6. GPU renders on the Qt main thread will freeze the window from day one. Put the worker thread in the GUI phase.

### 3.5 Phase 2 duplicate item
"Sample the sky along escaped directions to resolve multiple images and near-critical rings" is what the integrator already does. Multiple images fall out of the ray tracing; rings are resolved by samples per pixel, which is a separate item in the same phase.

### 3.6 Custom sizes "without a cap" vs "respect actual memory limits"
Both stated. Reconcile: no fixed cap in the UI, with a memory estimate shown before render and tiling enabled only above a threshold.

### 3.7 "Never silently crop, resize or stretch a perspective image"
Perspective with independent width, height and one field-of-view value — is FOV horizontal, vertical or diagonal? The answer determines whether a width change alters framing. Specify.

---

## 4. Decisions to collect before any code

Single list, in order of impact:

1. CUDA route (CuPy RawKernel recommended) and confirmed Blackwell support.
2. Binary field model: metric approximation, frozen-time vs moving, capture rule.
3. Merger blending scheme, handoff separation, ringdown visual.
4. Spin: Kerr kernel, or remnant as Schwarzschild with spin as label only.
5. Accept phase merge (7 → 5) and backlog list in 1.5.
6. Performance target for preview and final frames.
7. Output formats actually needed (EXR yes/no).
8. Sky texture source.
