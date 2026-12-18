# Roadmap — after the core renderer works

Features removed from [20261217_blackHoleMerger_plan.md](../plans/20261217_blackHoleMerger_plan.md) on 2026-12-17. Start any of these only after the plan's last phase passes its audit. Each entry keeps the original plan wording, why it was deferred, and what has to be decided first.

## Physics

### Per-component disks (mini disks around each hole) — top priority
- Priority: first roadmap item to start once the plan's last phase passes its audit (user, 2026-12-18).
- Original: "Edit — disk.cu — Attach independently configurable disks to both moving components."
- Original test: "Use distinct disk colors at conjunction. Require rays from the rear disk deflected by the foreground mass."
- Deferred from the plan (user, 2026-12-18) but with its design worked out below, so the implement gate is short.
- Reference: NASA SVS "Supermassive Black Hole Binary Simulation Visualizations in 4k" (ID 13086, 2018-10-02, Scott Noble, Scott Wiessinger; simulation data d'Ascoli et al. 2018, ApJ, DOI 10.3847/1538-4357/aad8b4), https://science.nasa.gov/svs/supermassive-black-hole-binary-simulation-visualizations-in-4k/. The page describes "a large ring encircling the entire system, called the circumbinary disk, and two smaller ones around each black hole, called mini disks", all "connected by streams of hot gas". Its separation, 30 million km at 1 million solar masses, is about 20 M, this renderer's default. The face-on still (image-000-_000150.png, 3840 by 2160) shows each mini disk reaching a little under half way to the other hole, hotter and brighter than the circumbinary disk, inside a dark cavity.

Design, as worked out 2026-12-18 (confirm the proposed defaults at the gate):

- Layout: the existing circumbinary disk stays; each hole adds a mini disk in the same orbital plane, centered on and moving with its hole. The plane crossing already found in trace.cu tests the crossing point's distance to each hole as well as to the barycenter.
- Mini disk inner edge: each hole's own innermost stable orbit, 6 m_i (2.68 M and 3.32 M for the default 29 and 36 solar masses).
- Mini disk outer edge: the hole's Roche-lobe radius from the closed-form Eggleton (1983) formula, r_L / a = 0.49 q^(2/3) / (0.6 q^(2/3) + ln(1 + q^(1/3))) with q = m_i / m_other. Equal masses give 0.379 a; at the default 20 M the disks reach 7.96 M (36) and 7.21 M (29). This follows the mass ratio with no new setting and is close to the reference still.
- Shrinking and ending: the outer edge shrinks with the separation through the inspiral. A mini disk disappears when its outer edge reaches its inner edge: at 8.35 M and 7.43 M separation for the defaults, before the 6 M plunge. Proposed default for unequal pairs, where the lighter hole's disk would otherwise last into the plunge (10 to 1 gives 2.64 M): fade every mini disk out by the plunge start, since the inspiral outruns the gas flow there. Nothing to define at the plunge or after the merger.
- Look: reuse the Phase 15 thin-disk profile, opacity falloff, edge softness and turbulence, measured from each hole. Proposed new settings: Mini disks on or off (default on with two holes), Mini disk temperature (peak, default hotter than the circumbinary disk, as in the reference), Mini disk brightness. Whether each hole gets its own temperature (the original "independently configurable") is a gate question; proposed default is one shared setting.
- Gas motion for Doppler: Keplerian around the hole (angular velocity sqrt(m_i / d^3) at distance d from it) plus the hole's own orbital velocity omega z cross x_i, with omega from binary.py (one extra kernel scalar; the radial inspiral speed is small enough to ignore). The Doppler factor then uses the full gas velocity against the photon direction, not the barycentric angular-momentum shortcut the circumbinary disk uses. Gravitational redshift: from the summed field of both holes at the crossing.
- Lensing: no new work; every ray already bends in the two-hole field, so the rear mini disk is lensed by the front hole (the original test).
- Frame time: mini disk positions come from merger.holesAt like the holes, so frames stay order-independent.

- Tests to plan: inner and outer radii against 6 m_i and the Eggleton radius within 1 percent; disappearance separation for 36/29 within 1 percent of 8.35 M and 7.43 M; mini disk off reproduces the circumbinary-only render exactly; the approaching side of each mini disk brighter in a face-on-the-orbit-edge view; rear disk light deflected by the front hole; benchmark targets unchanged.
- Out of scope for this entry: the streams of gas between the disks, the lopsided cavity and the lump in the circumbinary disk (see "Look of the NASA SVS 4K binary simulation" below).
- Depends on: trace.cu disk code (Phase 15 profile), merger.py positions, binary.py angular frequency, renderer.diskArguments, settings.py.

### Eccentric orbits
- Original: "Edit — binary.py — Implement eccentric motion within the documented range."
- Deferred because the inspiral formulas in the plan are circular. Eccentricity needs a second evolution law, a parameter range and its own tests, and changes little on screen.
- Before starting: choose an eccentric evolution law, supported eccentricity range, and how eccentricity decays before handoff.
- Depends on: binary.py, merger.py.

### Spin on inspiralling components
- Original: "Edit — binary.cu — Implement the documented spin magnitude and orientation approximation." Also the open question "Define supported spin and eccentricity ranges and which effects each controls."
- Deferred because the plan has no rotating (Kerr) kernel, and spin inside a two-hole field approximation is a research problem.
- Since Phase 22 the kernel gives every hole row a spin about +Z in a superposed Kerr-Schild field, so aligned component spins need only merger.py values; tilted spins need an axis per hole and precession.
- Before starting: decide whether a Kerr tracer exists for a single hole first; define what the spin approximation changes visually.
- Depends on: trace.cu.

### Spinning (Kerr) remnant
- Done in plan Phase 22 (2026-12-18): the field is a superposed Kerr-Schild metric and the remnant spins, its spin growing with its mass weight during the plunge. Kept here for its history.
- Added 2026-12-17. The plan renders the remnant non-spinning with its spin as a label only.
- A Kerr remnant would show the correct shadow, flattened on one side (spin about 0.69 for equal masses).
- Before starting: a Kerr ray tracer for a single hole, then a way to blend from the summed two-hole field into a Kerr field during plunge.
- Depends on: trace.cu, merger.py.

### Volumetric (thick) disk
- Added 2026-12-18 after the Phase 14 look review. The plan's Phase 15 softens the flat disk's edges, opacity and turbulence; a volume goes further.
- A disk with height: rays march through a gas layer whose density thins above and below the midplane and with radius, accumulating emission and absorption along the path instead of at one plane crossing. Gives a puffy, glowing rim and soft silhouettes seen edge-on.
- Deferred because it replaces the single plane-crossing step with ray marching inside the integration loop, needs a density model and its own tests, and raises render cost well above the current benchmark headroom estimate.
- Before starting: choose the vertical density profile and scale height, how the circumbinary cavity and the plunge affect the volume, and a step size rule inside the gas.
- Depends on: trace.cu disk code, Phase 15 temperature and opacity profiles, tests/benchmark.py.

### Relativistic jets
- Added 2026-12-18 at the user's request.
- Narrow beams of glowing plasma along a spinning hole's axis, on both sides of the disk, lensed by the holes like everything else. The NASA SVS animation "Merging Black Holes" (see below) shows one jet per hole and describes the merger as releasing energy "in the form of jets."
- Deferred because a jet is emission from a volume, not a surface: rays must gather light along their path through the beam, the same ray-marching step the volumetric disk needs. Jets also need a spin axis, which only the remnant has (Phase 22).
- Before starting: which holes get jets (remnant only, or each component, which needs per-component disks and component spin); the beam profile (width, opening angle, length, brightness falling along it); color and whether Doppler boosting brightens the jet aimed toward the camera; and when the jets switch on or flare relative to the merger.
- Depends on: trace.cu volumetric emission (shared with the volumetric disk), Phase 22 spin axis, merger.py timeline; per-component disks if each hole gets a jet.

## Rendering

### Disk turbulence winds into rings over long shows
- Added 2026-12-18 from the Phase 16 review video. The turbulence pattern orbits with the gas at the Keplerian rate, so over the default inspiral (about 12,500 M of physical time) inner and outer gas drift apart by many turns and the streaks wind into thin concentric rings; by 20 s of a 40 s show the disk looks like a record.
- Cause: trace.cu turbulence uses the comoving angle atan2(y, x) - angular velocity times scene time, with scene time running through the whole merger.
- Fix options: limit the shear to a fixed winding time by letting each radius forget its pattern (re-seeding in time bands and cross-fading); or drive the turbulence with show time scaled to a few orbits instead of physical time; or keep physical time but add new detail that appears as old detail winds out.
- Before starting: decide whether the turbulence should look physically sheared or stay a steady streaky texture during playback.
- Depends on: Phase 15 turbulence settings, trace.cu turbulenceFactor.

### Motion blur
- Original: "Edit — renderer.py — Combine subpixel sampling and optional shutter-time samples for antialiasing and motion blur." Subpixel sampling stays in the plan; shutter-time samples are deferred.
- Deferred because it multiplies render cost by the shutter sample count and the plan has no measured frame-time budget yet.
- Before starting: benchmark results from the plan's Schwarzschild and binary phases.

### Procedural starfield
- Original: "Edit — environment.py — Generate repeatable procedural stars with density and brightness controls."
- Deferred because the plan uses one sky source: a texture, plus the generated labeled test sky for tests and presets.

### OpenEXR and linear float export
- Original: "Export PNG, TIFF and OpenEXR ... floating point where compatible." "Provide exposure, bloom and tone mapping with a linear export path."
- Original test: "Verify linear EXR retains a value above one." "Reopen ... 2048 by 1024 EXR."
- Original open question: "color management for linear ... files."
- Deferred because dome playback ingests PNG or TIFF sequences or video. Worth adding only if a compositor downstream needs linear data.
- Before starting: pick an EXR library that works on Windows; decide float TIFF vs EXR.

### Look of the NASA SVS "Merging Black Holes" animation
- Added 2026-12-18 at the user's request. Reference: https://science.nasa.gov/svs/merging-black-holes/ (NASA Scientific Visualization Studio ID 10140, July 2007, animator Dana Berry, Skyworks Digital), still BlackHole2_0325.jpg, 1280 by 720.
- That piece is an artist's animation, not a simulation; the page names no simulation or data. The still shows:
  - a separate disk around each hole, not one circumbinary disk;
  - a strong color ramp in each disk: blue-white at the center, then yellow, orange and deep red at the rim;
  - gas drawn as high-contrast filaments and swirls with dark lanes between them;
  - ragged, clumpy outer edges, with loose wisps and fragments drifting off;
  - a thin jet along each hole's axis, one whitish, one blue;
  - a plain black background with no lensing and no visible shadow.
- What this renderer would need, as separate pieces:
  - per-component disks (entry above);
  - jets (entry above);
  - a stylized color mode that stretches the temperature ramp past the blackbody colors, toward that blue-white to red range;
  - filament turbulence: higher-contrast, ridge-like noise with dark gaps, in place of the soft value noise;
  - a ragged outer edge: noise that varies the edge radius and leaves detached clumps.
- Keep lensing and the shadow; dropping them would discard the renderer's physics. A Stylized look switch would keep the physical look as the default.
- Deferred because most of it is artistic, not physical, and two of the pieces (per-component disks, jets) are roadmap items themselves.
- Before starting: whether the stylized look is a single switch or separate settings; whether to match the per-hole disks or only the circumbinary disk's color and texture; which parts the physically based default keeps.
- Depends on: Phase 15 disk appearance settings, trace.cu turbulence and blackbody lookup, per-component disks, relativistic jets.

### Look of the NASA SVS 4K binary simulation
- Added 2026-12-18 at the user's request, as the better reference for the whole binary. Same page and still as the per-component disks entry.
- The still also shows what the per-component disks entry leaves out:
  - spiral streams of gas peeling off the circumbinary disk's inner edge and winding into each mini disk;
  - an off-center, lopsided cavity with a denser lump on one side of the circumbinary disk;
  - a color map from dark blue (faint, outer gas) through purple to orange (bright inner mini disks); this encodes brightness of optically thin gas, not blackbody color. The page also offers opaque ultraviolet-only and X-ray-only versions.
- Approaches: streams as emission along two spiral bands from the cavity edge to each hole, rotating with the pair; the lump and lopsided edge as an angular density bump and an eccentric inner edge on the circumbinary disk; an optional brightness color map in place of blackbody color.
- Deferred because these are fluid features of a magnetohydrodynamic simulation; any version here is an illustration fitted to the picture.
- Before starting: per-component disks done first; decide whether streams are a flat illustration or need the volumetric disk work; decide whether the brightness color map is a mode or a separate setting.
- Depends on: per-component disks, Phase 15 disk settings, possibly the volumetric disk.

### Render watcher
- Added 2026-12-18 at the user's request, after starting a second render on the NucBox and having no simple way to see its progress.
- A small, separate, read-only window that shows what every render is doing on this computer and on connected render machines. Closing it leaves renders running; it never starts, pauses or cancels anything.
- Reference: astroimageToDistance's `server/monitor.py`, the "Astro Image Server" window. It is a PySide6 window that polls on a QTimer and lists jobs in a table with colored states (running, waiting, complete, failed). The selected row shows full details, and a footer shows free disk space.
- Proposed per render job: machine, project, output folder, frames done of total, seconds per frame, estimated time left, last log line, the newest frame as a thumbnail, and a stalled warning when no frame has arrived for several frame-times. Per machine: GPU name, use and memory, and free disk space.
- Proposed data source: renderCli.py and the GUI's Render range write a small status.json beside manifest.json after each frame, holding host, process id, frame range, frames done, seconds per frame, start time and last error. The watcher then only reads files, locally or over a share such as `\\<render machine>\BlackHoleMerger\renders`, with no remoting and no stored credentials. Machine GPU stats need either remoting or the renderer writing them into status.json as well.
- Launch: watch.bat (and a desktop icon from setup.bat), like launch.bat.
- Before starting: how machines are listed (a config file of share paths, or found automatically); whether GPU stats come from status.json or remoting; whether finished jobs stay listed and for how long; whether it should notify when a render finishes or stalls.
- Depends on: renderCli.py and main.py Render range writing status.json; sequence.py's manifest and frame naming.

## Timeline

### Keyframing beyond the camera
- Original: "Evaluate keyframed parameters ..." The plan keyframes the camera only; physics time comes from merger.py.
- User, 2026-12-18: keyframing should start with every camera attribute, then grow to as many attributes as possible. Two stages:
  - Stage 1, the rest of the camera: Phase 17 keyframes azimuth, elevation, roll, distance and target X, Y, Z. Add view pitch and field of view (perspective) on the same timeline and keys, so every camera control can move.
  - Stage 2, everything else that can change smoothly during a show. Candidates by settings group: sky (rotation, exposure); disk (temperature, brightness, opacity, opacity falloff, edge softness, Doppler strength, turbulence and its detail and stretch); waves (wave height, ripple falloff, sheet height, grid spacing, sheet radius, sheet and grid colors, sheet opacity); color (exposure, bloom strength and size).
  - Not keyframable, as they define the physics timeline or the output: black hole count and masses, separation, orbit phase, the stage durations, show time itself (the timeline drives it), projection type, output size and format, quality settings, the disk seed and on/off switches. On/off switches could later fade through their opacity instead.
- Before starting: interpolation types (linear, smooth, hold) and per-key easing; how a keyed setting shows in the GUI (key markers, a curve view, or a key list); how colors interpolate (linear light); and whether keys are stored per setting in the project file next to the camera keys from Phase 17.
- Depends on: Phase 17 timeline.py and its key storage, settings.py (one schema decides which entries are keyable, so adding a flag there is the single source).

### Free-fly camera
- Added 2026-12-17. The plan has an orbit camera only.
- Adds a free position-and-heading mode for paths that don't center on the holes.

### Cached playback
- Added 2026-12-17. The plan plays live and drops frames.
- Renders a range at preview size into memory, then plays it smoothly at full fps. Useful if live preview misses the 10 fps target.

### Custom sequence file names
- Added 2026-12-18 at the Phase 18 gate. Phase 18 names frames frame_000000 and up.
- Lets the user choose the name in front of the frame number. The number stays 6 digits at the end, counted from timeline frame 0.

## Teaching tools

### Overlays
- Original items:
  - "Draw a lensable coordinate grid." The labeled test sky in environment.py already acts as one.
  - "Draw optional orbital trails from the physical trajectory."
  - "Display scale and time indicators in declared units."
  - Gravitational-wave ripples: moved into the plan on 2026-12-17 as Phases 14 and 15 (wave sheet), at the user's request; Phase 15 became Phase 16 when the disk appearance phase was inserted on 2026-12-18.
  - "Allow independent overlay toggles."
- Original tests: "With all overlays off require unchanged reference pixels. At fixed physical time require identical trail endpoints at 24 and 60 fps." "Require readable uncropped labels and visible illustration disclosure whenever ripples are enabled."
- Original open question: "Confirm teaching overlay styling."
- Before starting: decide whether trails are lensed or flat 2D; define a label placement rule on the fisheye dome.

## Research

### Numerical-relativity feasibility assessment
- Original: "Documentation — numericalRelativity.md — Assess whether a cited dataset provides spacetime fields for ray tracing, including storage and interpolation requirements. State remaining gaps."
- Deferred because it is a research write-up, not part of the renderer.
