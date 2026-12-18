# Physics-informed black hole merger renderer

## Goal

Create a standalone Python GUI for previewing and rendering a black hole binary from inspiral through ringdown. Produce native fulldome masters and rectangular perspective or equirectangular stills, sequences and videos.

## Findings

Evidence collected 2026-12-17.

1. F1 — No application exists. From D:\Projects, `Test-Path .\blackHoleMerger` returned False; the folder now holds only `plans`, `notes` and `.codex`. Root cause: new project. Every build item traces to this finding.
2. F2 — GPU capability is unmeasured. `nvidia-smi --query-gpu=name,memory.total --format=csv` reported NVIDIA GeForce RTX 5080 Laptop GPU, 16303 MiB. Root cause: hardware inventory gives no toolchain compatibility or frame time; this Blackwell GPU needs a CUDA toolkit and Python binding built for it.
3. F3 — No trajectory connects inspiral to a remnant. Root cause: a circular weak-field decay law cannot describe coalescence, so the model needs a defined handoff. See [Bohn et al.](https://arxiv.org/abs/1410.7775) for the distinction from numerical spacetime rendering.
4. F4 — No gravitational-wave visualization exists. Root cause: the original overlay item was cut to notes/roadmap.md during simplification; the user restored it as a required feature on 2026-12-17. Evidence: reference image at https://d2pn8kiwq2w21t.cloudfront.net/original_images/imagesligo20160211ligo-16.jpg (first image on https://www.jpl.nasa.gov/news/gravitational-waves-detected-100-years-after-einsteins-prediction/, credit R. Hurt/Caltech-JPL; its caption says binary neutron stars). It shows a teal grid sheet in the orbital plane, displaced by a two-armed outgoing spiral of ripples, viewed obliquely in perspective.
5. F5 — The camera measures ray angles in flat space. Root cause: rays start with the camera's flat-space direction, but a static observer at radius r measures angles in curved space, where impact parameter b = r sin(psi) / sqrt(1 - 2M/r). Evidence: Phase 3 audit, 2026-12-17: the 512 shadow measured 28.0 px with camera at 30 M, matching the flat-space 28.4 px; a static observer sees about 3.4 percent less (27.4 px).
6. F6 — Renders must also run on separate Windows render machines, set up and operated through a GUI. Root cause: the app has only been built and tested on the RTX 5080 laptop; sequence rendering is planned only inside the GUI on one machine, and setup needs typed commands. Evidence: user, 2026-12-17: NucBox with an eGPU dock and RTX 4070 Ti Super 16 GB (Ada, compute capability 8.9) and Dell 7910 with RTX 2080 8 GB (Turing, 7.5), both Windows, 32 to 64 GB RAM. A Quadro M5000 (Maxwell, 5.2) was considered and dropped: the pinned cupy-cuda13x targets CUDA 13, which removed Maxwell support (CUDA 13.0 release notes; not tested on that card).
7. F7 — The merged hole renders without spin. Root cause: the Phase 13 kernel bends light only with Schwarzschild terms; the fitted spin (0.687 for equal masses) is a label. Evidence: merger.remnantSpin feeds only settings.remnantSpinText; trace.cu has no spin term (2026-12-18).
8. F8 — The accretion disk looks cartoonish: fully opaque, with edges that just end. Root cause: the disk is one flat, uniform slab. Crossings outside the inner or outer radius are dropped with no transition (trace.cu:392); temperature follows r^-3/4 up to the inner edge, so the hottest ring is also the hard inner edge (trace.cu:406); one opacity applies to the whole disk (trace.cu:416 to 420, default 1 from the Phase 8 gate); turbulence is 8 radial cells per e-fold by 12 angular cells over 3 octaves (trace.cu:39 to 41). At the defaults (40 to 100 M) the outer edge is still at half the inner-edge temperature. Evidence: user review of renders/phase14_perspective1920.png and phase14_dome512.png, 2026-12-18. Line numbers dated 2026-12-18.

Review notes: [20261217_planReview.md](../notes/20261217_planReview.md).

## Decisions

- User, 2026-12-17, approved the physics-informed feature set including approximate merger, Python GUI, GPU rendering and JSON projects. The original seven-stage count is superseded by the phase-size decision below.
- User, 2026-12-17, added TIFF and independent non-dome dimensions. Support 512 square previews, 4096 square masters and custom sizes without a 4096 cap.
- User, 2026-12-17, chose D:\Projects\blackHoleMerger with plans under plans. Keep ESO files separate.
- Approved proposal, 2026-12-17, uses PySide6, NumPy/SciPy, CUDA and FFmpeg. Use C:\ffmpeg\bin\ffmpeg.exe per workspace instructions.
- User, 2026-12-17, accepted the simplification review with these rules:
  - Prefer more phases when each phase is smaller and easier to test.
  - Prefer more files when each file has one clear job and is easier to debug.
  - Code that runs inside the ray-tracing loop lives in one kernel file, `trace.cu`.
  - Prove the GPU kernel from the command line before building the GUI.
  - Generate GUI controls from `settings.py` instead of hand-adding widgets per phase.
  - Deferred features move to [roadmap.md](../notes/roadmap.md) and are out of scope for this plan.
- User, 2026-12-17, answered the review's open decisions:
  - GPU: CuPy `RawKernel` compiles trace.cu at runtime.
  - Binary field: sum each hole's exact Schwarzschild ray-bending term. Exact for one hole, approximate where both pull strongly.
  - Frame time: hole positions are frozen while each frame's rays are traced. Disk Doppler still uses orbital motion.
  - Spin: the remnant renders non-spinning with the fitted final mass. Its spin is a read-only label.
  - Handoff: inspiral formula hands off to plunge at separation 6 M (ISCO of the total mass).
  - Plunge: after handoff the holes keep spiraling to the barycenter while mass weight shifts smoothly from both components to one remnant.
  - Ringdown: the remnant shadow starts stretched and relaxes to round as a damped sinusoid timed from the remnant mass.
  - Performance: 512 square preview at 10 fps or better; 4096 square production frame in 60 seconds or less.
  - Sky: NASA SVS Deep Star Maps is the default texture; the generated labeled test sky is the fallback.
  - Units: geometric internally (G = c = total mass = 1). Solar masses and km set only the real-time clock and labels.
  - Preview: quality entries (resolution, samples per pixel, maximum steps) take preview overrides that are never saved.
  - Unresolved rays: step-limit rays render black; fewer than 0.01 percent of pixels passes.
  - Disk: temperature proportional to r^-3/4, Keplerian velocity, no emission inside the inner edge, blackbody color lookup.
  - Dome tilt is camera elevation, not theater compensation. No separate tilt setting.
  - Perspective field of view locks the horizontal axis.
  - Sizes beyond free GPU memory render in tiles; tiling returns from the roadmap.
  - Resume: frames are written under a temp name and renamed when complete. One manifest.json stores a settings hash; a mismatch stops and asks to overwrite or pick a new folder.
  - Playback: advances in real time and shows the newest finished preview frame, dropping frames it cannot keep up with.
  - Camera: orbit camera around a target only.
  - "Angular framing controls" is removed.
- User, 2026-12-17, clarified:
  - Frame rate is a user setting, default 30 fps, with no upper cap. High rates are the user's render-time cost.
  - Each black hole's mass is set independently; unequal masses are supported.
- User, 2026-12-17, Phase 2 gate:
  - World axes are Z-up and right-handed; the default orbital plane is XY.
  - The camera gets a view-pitch setting, default 0 degrees, that aims the dome zenith above the target so the target moves toward the dome front.
  - The front of the theater is the bottom edge of the fulldome image.
  - Default sky: NASA SVS `starmap_2020_4k.exr` (4096 by 2048, half-float EXR, celestial coordinates), read with the OpenEXR Python package.
  - The dome exterior defaults to black.
  - Camera defaults: distance 30 M, elevation 15 degrees, azimuth 0, roll 0, view pitch 0, output 512 square dome.
- User, 2026-12-17, after the Phase 3 audit:
  - Correct ray start directions to a static observer's locally measured angles.
  - Raise the production samples-per-pixel default above 4; benchmark headroom allows it.
  - Gravitational waves are part of this plan, accepting the extra time and GPU cost. Target look: the R. Hurt/Caltech-JPL reference image (grid sheet with a two-armed outgoing spiral). The sheet is an optional, labeled illustration of the wave pattern, not emitted light.

- User, 2026-12-17, render machines:
  - Both render machines run Windows: the NucBox with RTX 4070 Ti Super and the Dell 7910 with RTX 2080. The Quadro M5000 is dropped.
  - Servers need the GUI for setup and operation; command-line rendering is optional, not required.
  - Add headless frame-range rendering, splitting one sequence across machines, and a project-portability test.
- User, 2026-12-17, Phase 6 gate:
  - Without a working GPU the window still opens, states why the GPU is unavailable, previews the unlensed sky on the CPU and disables lensed export.
  - Preview defaults to 4 samples per pixel.
  - Layout: preview on the right; a scrollable left panel with one collapsible section per settings group.
  - Project files use the `.bhmerger.json` extension.
- User, 2026-12-17, after the Phase 6 manual test:
  - Number boxes change by press-and-drag left or right (Shift fine, Ctrl coarse); a click without moving starts typing.
  - Each numeric settings entry has a fixed step in settings.py.
  - Spin arrows are enlarged.
- User, 2026-12-17, Phase 7 gate:
  - TIFF files use lossless LZW compression at 8 and 16 bits.
  - New projects default to 16-bit PNG; PNG and TIFF at 8 or 16 bits are selectable per project.
  - Equirectangular images follow the camera: the image center is the view axis and the image top follows camera up.
  - Perspective horizontal field of view defaults to 60 degrees.
- User, 2026-12-17, Phase 8 gate:
  - No disk presets; one default disk (inner edge 6 M, outer edge 20 M). Whole-project presets stay in Phase 20.
  - Inner-edge temperature defaults to 4500 K (gold-orange). Two simple user settings shape the look: inner-edge temperature and disk brightness.
  - Doppler strength setting from 0 (gravitational redshift only) to 1 (physical), default 1.
  - Disk opacity is a user setting from 0 (see-through glow) to 1 (opaque), default 1.
- User, 2026-12-17, Phase 9 gate:
  - Files and the preview use the sRGB transfer curve.
  - Tone mapping is selectable per project (filmic, Reinhard, clip); filmic is the default.
  - Bloom is on by default at a subtle strength; strength and size are adjustable, and 0 turns it off.
- User, 2026-12-17, Phase 10 gate:
  - The heavier mass may be at most 10 times the lighter; larger ratios are a validation error.
  - New projects default to 36 and 29 solar masses (GW150914).
  - Separation is one setting in units of total mass M; a read-only label shows the same separation in km for the current masses.
  - New projects start at 20 M separation.
- User, 2026-12-17, Phase 11 gate:
  - A Black holes choice (two or one, default two) stays in the Black hole section; one renders the single hole at the origin as before.
  - With two holes the disk inner edge must be at least twice the separation; smaller values are a validation error.
  - New projects default to disk inner edge 40 M, outer edge 100 M and camera distance 120 M.
  - A new Orbit phase setting in degrees, default 90, sets the starting angle so the default camera sees the holes side by side.
- User, 2026-12-17, Phase 11 audit: project files saved before the Black holes setting existed open with one hole, so they render as when saved.
- User, 2026-12-17, Phase 12 gate:
  - Presentation time maps linearly to physical time during the inspiral: one constant factor, so the real chirp shows.
  - The user sets the inspiral duration in presentation seconds; the physical duration and the factor are shown read-only.
  - New projects default to a 30-second inspiral.
- User, 2026-12-17, Phase 13 gate:
  - Remnant mass uses the Barausse, Morozova and Rezzolla 2012 radiated-energy fit for non-spinning holes; remnant spin uses the Rezzolla et al. 2008 non-spinning fit. The ringdown is timed by the non-spinning l = 2 quasinormal mode of the remnant mass.
  - The plunge and ringdown have their own show durations, defaults 4 s and 6 s, each with its own constant time scale.
  - The plunge lasts 100 M of physical time (about one more orbit). The remnant shadow starts 30 percent elongated along the merger axis.
  - A Show time setting in seconds (default 0) in Merger timing picks the moment that the preview, export and stage indicator use; the Phase 17 timeline will drive it later.
- User, 2026-12-17, during Phase 13 implementation: the remnant's stretch is a rotating bar. It lies along the line between the holes until they merge, then turns in the orbital plane at half the ringdown mode's frequency while its 30 percent amplitude decays. Seen along any fixed direction this is the planned damped sinusoid. A fixed merger axis was rejected because with the defaults it pointed 23 degrees from the camera's line of sight and the stretch was nearly invisible.
- User, 2026-12-18: the merged hole renders spinning, using the fitted remnant spin. This supersedes the non-spinning remnant rendering decision.
- User, 2026-12-18, Phase 14 gate:
  - Sheet defaults: dark teal fill with cyan grid lines at 60 percent opacity, like the JPL reference.
  - A Sheet height setting in M, default -15, hangs the sheet below the holes and disk.
  - No gravity-well dip; the sheet shows only the outgoing ripples.
  - No burned-in label; tooltips and README state that the sheet is an exaggerated illustration, not light.
  - Grid spacing defaults to 10 M and the sheet's outer radius to 600 M.
  - Wave height (the amplitude exaggeration) is the displacement in M at the orbit, default 3, range 0 to 50, falling as 1/r outside the orbit.
- User, 2026-12-18, after the Phase 14 review: improve the disk's look in a new Phase 15, before the wave-timeline work, with a soft inner edge from the thin-disk temperature profile, a fading outer edge, opacity that thins with temperature and finer turbulence. Later phases are renumbered 16 to 22. A volumetric (thick) disk goes to the roadmap.
- User, 2026-12-18, Phase 15 gate:
  - Disk temperature is the peak temperature of the thin-disk profile (at 49/36 of the inner radius); the tooltip says so.
  - Edge softness defaults to 0.3 of the disk width; projects saved before Phase 15 open with that default.
  - Local opacity is Disk opacity times (T / T_peak)^k, with k an Opacity falloff setting, default 4 (0 gives uniform opacity).
  - Turbulence detail (octaves) and Streak stretch (along-orbit to across-orbit cell size) are settings, defaulting to 5 octaves and 4 to 1.
- User, 2026-12-18: mini disks around each hole (per-component disks) stay in the roadmap as its top priority, with the design worked out there (Roche-lobe outer edge, inner edge at each hole's innermost stable orbit, gone before the plunge) so the gate is short. The NASA SVS 4K binary simulation visualization (d'Ascoli et al. 2018 data) is the main look reference for that work.
- User, 2026-12-18, Phase 16 gate:
  - Wave height is the ripple height at the merger peak. Before it, height follows the strain growth 1/separation (6 M / separation during the inspiral, 0.3 at the default 20 M start).
  - Ripple height holds steady through the plunge, then decays with the l = m = 2 mode in the ringdown.
  - Wave height keeps its 0 to 50 M range; the peak never exceeds it.
- User, 2026-12-18, Phase 16 audit (after the review video showed faint ripples):
  - A Ripple falloff setting p in the waves group: outside the orbit the ripple falls as (orbit radius / r)^p, 1 physical, 0 flat, default 0.5. This supersedes the Phase 14 fixed 1/r fall.
  - Wave height default raised from 3 M to 10 M, chosen from a side-by-side render (renders/phase16_rippleOptions.png).
  - The disk turbulence winding into rings during playback goes to the roadmap.
  - Roadmap: keyframing every camera attribute first, then as many settings as possible.
- User, 2026-12-18, after reviewing renders/phase16_wavesDefault960.mp4: Ripple falloff defaults to 0 (full-height ripples to the sheet edge, the lower-left panel of renders/phase16_rippleOptions.png). Supersedes the 0.5 default above.
- User, 2026-12-18, Phase 17 gate:
  - Camera keys interpolate on a monotone cubic through every key: speed changes smoothly at keys and no value passes beyond its neighbouring keys.
  - Azimuth keys are raw values (0 then 720 is two orbits); the azimuth range widens to plus or minus 36000 degrees.
  - Keys are made with an explicit Set key button that stores every keyed camera value at the current show time, replacing a key at that time. A key list jumps to or deletes keys. Camera edits without Set key change only the preview and are replaced by the keyed values on the next scrub.
  - The playback range defaults to the whole show, start to the end of the ringdown, and playback stops on the last frame of the range.
- User, 2026-12-18, Phase 17 audit: the manual 10-second playback check moves to a final Phase 23 (deferred manual checks) because the user could not run it at the time; Phase 17 completes on the automated checks.
- User, 2026-12-18, Phase 18 gate:
  - Sequence frames are named frame_ plus the 6-digit timeline frame number, so frame_000000 is the show start and file numbers match the frame and Range boxes. Roadmap: a user-chosen name in front of the number.
  - An output folder that holds frame files but no manifest.json is refused with a message; nothing in it is overwritten.
  - When the settings no longer match a folder's manifest, the GUI offers Overwrite or New folder and the CLI refuses. Overwrite replaces the manifest and re-renders every frame in the job's range; frames outside the range stay on disk untouched and the message says how many no longer match.
  - Pause and cancel take effect after the frame being rendered (about 1.8 s for a 4096 production frame on the RTX 5080 Laptop, Phase 3 benchmark).
- User, 2026-12-18, Phase 18 audit: the manual 4096 pause, resume and seam check moves to Phase 23 for the same reason as Phase 17; Phase 18 completes on the automated checks.
- User, 2026-12-18, Phase 19 gate:
  - Export video offers one format: H.264 in MP4 (libx264), for review copies. H.265 and ProRes are not offered.
  - Quality is fixed: CRF 18, 8-bit 4:2:0. No quality setting.
  - Export video asks for a finished sequence folder; frame rate, size and file type come from its manifest.json, so split-rendered folders export the same way.
  - A folder with missing frame numbers between its first and last frame is refused with the first missing numbers listed.
- User, 2026-12-18, Phase 20 gate:
  - Presets open from a File > Presets submenu and load as an Untitled project, so Save never overwrites a preset. They are ordinary project files in presets/.
  - Loading a preset replaces the scene only: projection, output and quality settings stay as the user has them.
  - The isolated lensing preset is one bare hole on the star field: no disk, no wave sheet, camera 30 M away.
  - The binary, merger and wave-sheet presets use gentle camera keys: a slow quarter orbit for the binary, a slow orbit with a push-in across the plunge and ringdown for the merger, and a raised drifting camera for the wave sheet.
- User, 2026-12-18, Phase 20 audit:
  - Loading a preset keeps the user's View pitch, since it tilts the picture for the theater rather than setting the scene.
  - The manual merger-preset playback check moves to Phase 23, as in Phases 17 and 18.
- User, 2026-12-18, Phase 21 gate:
  - The Phase 3 preview and production speed targets are recorded for the render machines, not required.
  - When Python 3.14 is missing, setup.bat installs it with winget and continues.
  - On a machine that already has .venv, setup.bat reuses it: installs what requirements.txt adds or changes and reruns the GPU check.
  - The NucBox is reached from the laptop by PowerShell remoting (<render machine name>, <render machine IP>, account <render machine account>, a stored credential); the user asked for a share on its D drive for the app and shared renders.
- User, 2026-12-18, Phase 21 audit: the NucBox on-screen check, the Dell 7910 setup and benchmark, and the cross-machine GUI split move to Phase 23; Phase 21 completes on the remote NucBox evidence. Test files no longer needed are deleted.
- User, 2026-12-18, Phase 22 gate:
  - Spin fades in with the remnant's mass weight during the plunge. To carry it, every frame's light bending moves to one superposed Kerr-Schild field (each hole's Kerr-Schild term added to flat space), replacing the summed Schwarzschild terms. It is exact for one hole and approximate while two holes pull strongly, as the summed terms were. Binary lensing may change slightly and the reference images get new baselines. The user accepted the extra agent work and GPU time for accuracy: renders may take as long as they need.
  - The ringdown bar stretch applies to the Kerr field, so the wobble stays; the field becomes exact Kerr as the stretch decays.
  - The disk keeps orbiting the total mass: the gas cannot react to the merger within the roughly 49 M ringdown.
  - One-hole mode stays non-spinning.

## Constraints and out of scope

Keep one parameter schema in settings.py for GUI, project persistence and rendering. Each settings entry holds its type, unit, range, default and tooltip text. main.py builds every control from those entries; no phase hand-adds a parameter widget. One JSON round-trip test covers the whole schema. Give every action a plain-language tooltip. Use project-local dependencies. Preserve source media and existing renders. Keep preview quality independent of saved production settings.

Responsibilities that stay in one place: projection.py maps pixels to camera-local ray directions; camera.py applies all orientation; trace.cu holds everything evaluated per integration step.

Compute in geometric units with G = c = total mass = 1. Convert solar masses and km only for clocks, labels and settings display. Trace each frame with hole positions frozen at that frame's physical time.

Compute rays directly in the selected projection. Fulldome uses an equidistant 180-degree hemisphere. Keep full-sphere coverage for equirectangular images even at nonstandard pixel aspect ratios. Document sampling distortion. Respect actual memory and format limits. Never silently crop, resize or stretch a perspective image.

No claim of exact binary spacetime, gas dynamics or observed gravitational-wave light. No Blender or Digistar runtime dependency.

Out of scope, listed in [roadmap.md](../notes/roadmap.md): eccentric orbits, spin on inspiralling components, per-component disks, a volumetric (thick) disk, relativistic jets, the stylized look of the NASA SVS "Merging Black Holes" animation, the streams and lopsided cavity of the NASA SVS 4K binary simulation, a fix for disk turbulence winding into rings over long shows, motion blur, procedural starfield, keyframing beyond the camera, free-fly camera, cached playback, teaching overlays, numerical-relativity assessment, OpenEXR and linear float export, and GPUs older than Turing (compute capability below 7.5), including the Quadro M5000.

Audit each phase with its named checks. Record inputs, measurements and failures. Repeat previously passed checks only for changed dependencies or regressions. Distinguish automated geometry and file checks from live GPU, GUI and physical dome review. Record manual evidence separately. The last step of every audit fills in that phase's row of the Time tracking table: actual agent time from tools/sessionTime.py, user time, and how reality compared with the estimate.

## Time tracking

Purpose: compare estimated against actual working time per phase. Idle gaps between commands (for example between implement and audit) are excluded.

How actual time is measured:
- Agent time: `python tools/sessionTime.py <session.jsonl> <startIso> <endIso>` over the window from the implement command to the end of the audit. It sums each turn from prompt to last log entry and subtracts time question dialogs were open. Session logs are in `%USERPROFILE%\.claude\projects\<project>\`.
- User time: question-dialog time from the same script, plus manual testing and setup time the user reports at audit. Reading results between commands is not counted.
- Every audit ends by filling in its phase's actual columns and the comparison.

Estimates are midpoints of a range and include long-running test and benchmark commands in agent time. Phases 2 to 20 except 5, 14, 15 and 16 were estimated 2026-12-17 after Phase 1; Phase 1 had no estimate. Phases 5, 14 and 16 were added and estimated after Phase 3, using the faster pace measured so far. Phases 15 and 22 were added on 2026-12-18 and the later phases renumbered.

| Phase | Est. agent | Est. user | Est. total | Actual agent | Actual user | Actual total | Actual vs estimate |
|---|---|---|---|---|---|---|---|
| Planning | — | — | — | 14.3 min (review and decisions 8.7, time-tracking setup 1.4, kernel refinements and wave phases added 2.6, render machines added 1.6) | 8.5 min (decisions) | 23 min | Not estimated |
| 1 GPU toolchain | — | — | — | 4.3 min (implement 3.2, audit 1.2) | 0 min | 4 min | Not estimated |
| 2 Dome rays, sky | 30 min | 15 min (gate questions, star map download) | 45 min | about 7 min (implement 5.7, audit about 1.5) | 12.8 min (two rounds of gate questions) | about 20 min | 44 percent of estimate. Agent about 4 times faster than estimated; user time near estimate. The star map download was done by the agent, not the user. |
| 3 Schwarzschild kernel | 50 min (benchmark tuning is the risk) | 5 min (look at renders) | 55 min | 5.8 min (implement 4.5, audit 1.3) | 0 min | about 6 min | 11 percent of estimate. Benchmark targets were met on the first run with about 200 times headroom, so no tuning was needed. A bending-coefficient bug was caught and fixed within the implement pass. |
| 4 Tiling | 20 min | 0 min | 20 min | about 12.5 min (implement 1.9, audit about 10.5) | 0 min | about 12.5 min | 62 percent of estimate. The audit took longer than the implementation: it found that this Windows driver spills into system RAM instead of failing, and timed single-pass 12288 renders to prove it. |
| 5 Kernel refinements | 8 min | 0 min | 8 min | about 2.5 min (implement 1.6, audit about 1) | 0 min | about 2.5 min | 31 percent of estimate, even though this estimate was already reduced after phases 1 to 3. |
| 6 App shell | 50 min | 15 min (gate question, manual GUI test) | 65 min | about 10.5 min (implement 5.4, audit about 2, drag and step follow-up about 3) | about 8 min (gate questions 2.6, manual test 5, follow-up questions 0.3) | about 18.5 min | 28 percent of estimate. Agent time was about a fifth of the estimate; user time about half. The manual test found a usability problem (tiny fractional steps) that the offscreen checks could not show. |
| 7 Projections, sizes | 30 min | 12 min (gate question, manual test) | 42 min | about 10.3 min (implement 6.3, audit about 2, drag fix about 2) | about 10.6 min (gate questions 0.6, manual test 10) | about 21 min | 50 percent of estimate. Agent time was about a third of the estimate; user time was near the estimate. The manual test found a drag bug that the offscreen checks missed, because their synthetic presses skip click-to-focus. |
| 8 Disk | 50 min | 10 min (presets question, look at renders) | 60 min | about 10.3 min (implement 7.8, audit about 2.5) | 1.6 min (gate questions) | about 12 min | 20 percent of estimate. Physics checks passed on the first run, except for two test-geometry slips (a ray started exactly on the inner edge and an opacity probe below the disk). The audit found the in-plane camera defect, which the planned tests did not cover. |
| 9 Color | 18 min | 3 min | 21 min | about 6.8 min (implement 4.3, audit about 2.5) | 0.4 min (gate questions) | about 7.2 min | 34 percent of estimate. Tests and mutations passed on the first run apart from one float-rounding assertion. The audit found the color step holding 6.3 frames of extra RAM, which the planned tests did not measure. |
| 10 Binary orbit | 18 min | 3 min | 21 min | about 5 min (implement 3.2, audit about 1.8) | 1.7 min (gate questions) | about 6.7 min | 32 percent of estimate. All tests and mutations passed on the first run. The audit found the float rounding that rejected exact 10 to 1 pairs; the first probe pair (3 and 0.3) happened not to round, so a search was needed to find a pair that does. |
| 11 Binary lensing | 50 min (second benchmark) | 5 min | 55 min | about 10.4 min (implement 8.6, audit about 1.8) | 2.2 min (gate and older-file questions) | about 12.6 min | 23 percent of estimate. The benchmark passed with large headroom, so no tuning was needed. Time went to the new defaults breaking earlier single-hole tests, an isolated-limit fixture scaled the wrong way and a mutation script that crashed with a mutated kernel in place (restored). The audit found that older projects with the disk on no longer opened. |
| 12 Inspiral | 22 min | 5 min | 27 min | about 6.4 min (implement 2.4, audit about 4) | 0.6 min (gate questions) | about 7 min | 26 percent of estimate. The closed-form inspiral passed every check on the first run. Most of the audit went to stale Python bytecode left by the mutation harness, which made a correct test fail and required rerunning the Phase 11 and 12 mutations. |
| 13 Plunge, ringdown | 55 min | 15 min (gate question, review) | 70 min | about 12.4 min (implement 10.7, audit about 1.7) | 1.0 min (gate and ringdown questions) | about 13.4 min | 19 percent of estimate. The first contact sheet showed the fixed stretch axis pointing near the camera, which led to the rotating-bar question. Three mutations were missed until tests were added. The audit found the camera check using the unstretched horizon. |
| 14 Wave sheet | 30 min | 15 min (gate questions, manual look review) | 45 min | about 13 min (implement 9.0, audit about 4) | about 5.7 min (gate questions 0.7, manual look review 5) | about 18.7 min | 42 percent of estimate. Estimated after phases 1 to 3; new kernel geometry, highest-risk added phase. The audit found rays escaping before a deep or wide sheet; the look review raised the disk appearance (F8, Phase 15). |
| 15 Disk appearance | 40 min (kernel profile changes, reference renders to update) | 10 min (gate questions, look review) | 50 min | about 12.5 min (implement 9.7, audit about 2.8) | about 11.3 min (gate questions 1.3, look review 10) | about 24 min | 48 percent of estimate. Added and estimated 2026-12-18 on the original estimate scale. Most of the implement time went to the turbulence test: the autocorrelation estimate was too noisy with 12 cells around the disk and was replaced by a slope ratio. |
| 16 Waves through merger | 15 min | 10 min (gate question, manual playback) | 25 min | about 17.5 min (implement 10.2, audit 7.3) | about 10.2 min (gate questions 1.1, audit questions 4.1, video review 5) | about 28 min | 112 percent of estimate. Estimated after phases 1 to 3. The first phase over its estimate: the audit grew with the visibility feedback from the user (a falloff setting, two default changes, a comparison render and two more review videos). |
| 17 Keyframes, playback | 32 min | 5 min (manual playback test) | 37 min | about 8.6 min (implement 6.2, audit about 2.4) | about 1.6 min (gate questions 1.6; the manual test moved to Phase 23) | about 10.2 min | 28 percent of estimate. The 5 min manual playback estimate moved with the check to Phase 23. |
| 23 Deferred manual checks | 10 min | 70 min (Phase 17 playback test, Phase 18 4096 pause and seam check, Phase 20 merger preset playback, Phase 21 NucBox screen check, Dell setup and benchmark, cross-machine split) | 80 min | | | | Added 2026-12-18 at the Phase 17 audit |
| 18 Sequence, resume | 50 min | 20 min (gate question, 4096 pause/resume test) | 70 min | about 9.6 min (implement 5.1, audit about 4.5) | about 2.1 min (gate questions; the manual test moved to Phase 23) | about 11.7 min | 17 percent of estimate. Raised for frame-range CLI and split rendering. The manual 4096 check moved to Phase 23 with its user time. |
| 19 Video | 18 min | 3 min | 21 min | about 11.0 min (implement 6.6, audit about 4.4) | about 7.9 min (gate questions, dialog open 7.9) | about 18.9 min | 90 percent of estimate. Agent time 61 percent of its estimate; the question dialog stayed open longer than the 3 min user estimate. |
| 20 Presets | 28 min | 25 min (preset content, manual review) | 53 min | about 5.6 min (implement 2.7, audit about 2.9) | about 3.4 min (gate questions 1.4, audit questions 2.0; the manual review moved to Phase 23) | about 9.0 min | 17 percent of estimate. The manual playback review moved to Phase 23 with most of the user estimate. |
| 21 Render machines | 15 min | 60 min (setup and benchmarks on two machines, split render) | 75 min | about 14.9 min (implement 13.5, audit about 1.4) | about 5.6 min (gate questions 3.3, audit questions 2.3; the GUI and Dell checks moved to Phase 23) | about 20.5 min | 27 percent of estimate. The agent ran the NucBox setup, benchmarks and split render over remoting, and the hands-on checks moved to Phase 23. |
| 22 Spinning merged hole | 55 min (new Kerr integrator, second benchmark) | 10 min (gate questions) | 65 min | about 17.2 min (implement 13.7, audit about 3.5) | about 3.3 min (two rounds of gate questions) | about 20.5 min | 32 percent of estimate, although the gate widened the scope to replace the integrator in every frame. |
| Total 2–21 except 15 | 589 min (9.8 h) | 226 min (3.8 h) | 815 min (13.6 h) | | | | Phases 2 and 3 ran at 44 and 11 percent of estimate |

## Phase 1 — Project setup and GPU toolchain

- [x] New file — requirements.txt — Pin versions of PySide6, NumPy, SciPy, CuPy and image libraries that install into a project-local `.venv` and support the RTX 5080 Laptop GPU. (F1, F2)
- [x] New file — gpuCheck.py — Compile a minimal CuPy `RawKernel`, run it on the GPU and print device name, compute capability, total memory and SUCCESS, or FAILURE with the error text. (F2)
- [x] Documentation — README.md — Give the steps to create `.venv`, install requirements.txt and run gpuCheck.py. (F1)
- [x] Verification — gpuCheck.py — On the RTX 5080 Laptop GPU, print SUCCESS and a kernel result for a one-million-element addition that matches NumPy exactly.

#### Audit log

2026-12-17 audit.

- Environment: Windows 11, Python 3.14.6, RTX 5080 Laptop GPU, compute capability 12.0, driver 621.01. No CUDA Toolkit or nvcc installed; NVRTC and runtime come from the `cupy-cuda13x[ctk]` pip extra.
- requirements.txt pins cupy-cuda13x 14.3.0, numpy 2.5.5, scipy 1.18.1, PySide6-Essentials 6.12.1, opencv-python-headless 5.1.0.95. `pip freeze` in `.venv` matches all five; `pip check`: No broken requirements found.
- Fresh install: throwaway venv in the session scratchpad, README commands run verbatim, then `gpuCheck.py`: SUCCESS, exit 0. Throwaway venv deleted.
- `gpuCheck.py` in `.venv`: device NVIDIA GeForce RTX 5080 Laptop GPU, compute capability 12.0, 16275 MiB, 1000000 additions, 0 mismatches against NumPy, SUCCESS, exit 0.
- Failure path, `CUDA_VISIBLE_DEVICES=-1`: `FAILURE: GPU check could not run: CUDARuntimeError: cudaErrorNoDevice: no CUDA-capable device is detected`, exit 1.
- Comparison sensitivity: kernel source patched in memory to subtract instead of add: 1000000 mismatches, FAILURE, exit 1.
- Deviations: the plan names PySide6; requirements.txt uses PySide6-Essentials, the same Qt widgets without the WebEngine download. Image library chosen as opencv-python-headless for 16-bit PNG and TIFF with alpha.
- Observation, no change: transitive CUDA packages (cuda-toolkit 13.5.1, nvidia-cuda-nvrtc 13.5.79) are not pinned. CUDA reports 16275 MiB against nvidia-smi's 16303 MiB; Phase 4 memory estimates should use the CUDA value.
- Defects found: none.

## Phase 2 — Dome rays and unlensed sky

- [x] New file — settings.py — Define typed entries with unit, range, default and tooltip for camera, projection, sky and output size. (F1)
- [x] New file — projection.py — Generate camera-local equidistant 180-degree dome rays for a square image and flag pixels outside the dome circle. (F1)
- [x] New file — camera.py — Orient rays as an orbit camera around a target using azimuth, elevation, roll and distance. (F1)
- [x] New file — environment.py — Sample a rotatable equirectangular sky texture with exposure control. (F1)
- [x] Edit — environment.py — Generate a labeled axis test sky, used when no texture is set. (F1)
- [x] Documentation — README.md — Give the NASA SVS Deep Star Maps download source, the file and resolution to use, where to put it and the required credit line. (F1)
- [x] New file — still.py — Write 8-bit PNG with a black or transparent dome exterior. (F1)
- [x] New file — renderCli.py — Load settings from a JSON file or defaults, trace straight rays against the sky and write a still through still.py. (F1)
- [x] Verification — tests/testProjection.py — Render the labeled test sky at 512 square dome. Require the zenith label at the center pixel, the 90-degree label on the rim within one pixel and alpha zero outside the circle in transparent mode.
- [x] Verification — tests/testCamera.py — Rotate azimuth by 90 degrees and require the center ray to land on the test sky's 90-degree longitude label.

#### Audit log

2026-12-17 audit.

- Tests: `python -m unittest discover -s tests -p "test*.py"`: 14 passed (testProjection 6, testCamera 4, testSettings 4).
- Fixtures: labeled test sky (2048 by 1024; red encodes longitude, green latitude, blue grid and labels); NASA SVS `sky/starmap_2020_4k.exr` downloaded from the direct link in README.md.
- testProjection, 512 square dome, camera elevation -90 so the zenith is world +Z: zenith within one pixel of center; all four rim midpoints at 90 degrees from zenith within one pixel (0.35 degrees); alpha 0 outside and 255 inside the circle in transparent mode; black exterior pure black; view pitch 45 puts the target 45 degrees from zenith toward the image bottom.
- testCamera, 513 square dome: azimuth 180 views +X (longitude 0); azimuth 270 lands the center ray on longitude 90 within one sky pixel; a 90-degree azimuth step moves the center ray 90 degrees.
- Test sensitivity, by temporary in-memory mutation: fisheye scale 0.97 failed testRimAtNinetyDegrees; flipped azimuth sign failed both azimuth tests; pitch toward the back failed the view-pitch test; unmodified code passed all.
- Star map orientation: 30-pixel patches at the Large Magellanic Cloud (RA 80.9, Dec -69.8) and galactic center (RA 266.4, Dec -29.0) measured 0.088 and 0.073 against a sky mean of 0.016; their RA-mirrored positions measured 0.014 and 0.012.
- renderCli.py: default 512 dome with star map, 0.24 s, SUCCESS. 4096 dome with +2 stops exposure, 4.6 s on CPU, SUCCESS. 512 by 300 dome, elevation 95, unknown key and an invalid exterior choice each printed FAILURE with the specific message and exit 1.
- Defects found and fixed:
  - settings.py accepted NaN because NaN passes every range comparison. Fix: reject non-finite floats. Covered by tests/testSettings.py testNonFiniteRejected.
  - The default relative `skyPath` resolved against the working directory; run from another folder it silently fell back to the test sky. Fix: renderCli.py resolves relative sky paths against the project folder. Covered by testRelativeSkyPathUsesAppFolder; README.md states the rule.
- Deviations: tests/testSettings.py is an added test file not named in the plan. The camera also takes the view-pitch setting from the Phase 2 gate decision. requirements.txt gained OpenEXR 3.5.5 because the pip OpenCV build has no EXR codec.
- Time: implement 5.7 min agent and 12.8 min user (gate questions); audit about 1.5 min agent; no manual testing. See Time tracking.

## Phase 3 — Schwarzschild lensing kernel

- [x] New file — trace.cu — Integrate rays with the Schwarzschild bending term in geometric units and return captured, escaped or step-limit outcome plus escape direction. (F1, F2)
- [x] New file — renderer.py — Compile trace.cu with CuPy, upload camera rays, launch the kernel and return per-pixel outcome and escape direction. (F2)
- [x] Edit — renderer.py — Sample environment.py along escape directions and render captured and step-limit rays black. (F1)
- [x] Edit — renderer.py — Average the configured samples per pixel. (F1)
- [x] Edit — settings.py — Add integration tolerance, maximum steps and samples per pixel. (F1)
- [x] Edit — renderCli.py — Render through renderer.py when a black hole is enabled. (F1)
- [x] Verification — tests/testSchwarzschild.py — For distant incidence bracket the critical impact parameter within 1 percent of 3√3 M. Verify rays on opposite sides escape and fall in respectively for larger and smaller impact parameters.
- [x] Verification — tests/testSchwarzschild.py — Render an aligned background point and require a centered Einstein ring within two pixels of radial symmetry at 512 square.
- [x] Verification — tests/benchmark.py — Render 512 square at preview settings and 4096 square at production settings on the live GPU. Record settings, elapsed time, peak memory and step-limit ray count. Require finite images, step-limit rays under 0.01 percent of pixels, preview at 10 fps or better and production at 60 seconds or less.

#### Audit log

2026-12-17 audit.

- Tests: `python -m unittest discover -s tests -p "test*.py"`: 18 passed, including testSchwarzschild 4 (critical impact, escape above and fall below at plus and minus 1, 50 and 200 percent, step limit, Einstein ring).
- tests/benchmark.py on the RTX 5080 Laptop GPU, NASA 4k star map: SUCCESS. Sky load 0.13 s; warm-up including kernel compile 0.44 s. Preview 512 square, 1 spp, tolerance 0.01, max steps 5000: 2.9 ms median of 20 (target 100 ms), peak pool 141 MiB, 0 of 205892 step-limit rays, finite. Production 4096 square, 4 spp: 0.29 s (target 60 s), peak pool 3360 MiB, 0 of 52707178 step-limit rays, finite.
- Physics checks: critical impact parameter 5.1961 against 3 sqrt(3) = 5.1962 at tolerances 0.001, 0.01, 0.05 and 0.1; deflection at b = 500 of 0.4611 degrees matches the weak-field series; shadow radius 28.0 px against 28.4 px expected; Einstein ring at 24.4 degrees with camera at 30 M; most steps used by any 512 ray 630.
- Outcomes: a ray at 1.000001 times critical with max steps 300 returns step-limit after exactly 300 steps; a camera at 100000 M escapes in 92 steps with finite output. `renderCli.py` with blackHoleEnabled false renders unlensed, SUCCESS.
- Kernel mutation checks (modified source compiled in memory): half-strength bending failed testCriticalImpactParameter and testEscapeAboveFallBelow. Capture at r below 3 and an escape test without the outward-motion condition passed all tests; both are behavior-neutral here, since every ray below r = 3 is captured and every tested ray starts inside the escape radius.
- Defects found: none in this audit. During implementation the bending coefficient was 1.5 instead of 3 (the r_s = 1 unit form), halving all deflection; caught by the shadow-radius measurement and fixed before tests were written.
- Gap fixed: no test covered the step-limit outcome; added testNearCriticalRayHitsStepLimit.
- Deviations: renderer.py, projection.py, camera.py and environment.py accept CuPy arrays so rays and sky lookup stay on the GPU. A blackHoleEnabled setting was added for the renderCli switch. Preview settings for the benchmark are fixed in tests/benchmark.py until preview overrides arrive in Phase 6 (numbered Phase 5 at the time).
- Observation, not a defect: the camera measures angles in flat space, so the shadow is about 3.4 percent smaller at 30 M than a static observer would see (about 1 percent at 100 M).
- Time: implement 4.5 min agent, audit about 1.5 min agent, no user time. See Time tracking.

## Phase 4 — Tiled rendering

- [x] Edit — renderer.py — Estimate GPU memory for the requested size and split the frame into tiles when the estimate exceeds free memory. (F2)
- [x] Edit — renderer.py — Render each tile with full-image pixel coordinates and assemble the result. (F2)
- [x] Verification — tests/testTiling.py — Compare a forced four-tile and an untiled 512 render with fixed sampling. Require matching capture masks and channel error below 0.001.
- [x] Verification — tests/benchmark.py — Render a size whose estimate exceeds free GPU memory. Require completion without an out-of-memory error and record tile count and elapsed time.

#### Audit log

2026-12-17 audit.

- Tests: `python -m unittest discover -s tests -p "test*.py"`: 22 passed. testTiling: forced 4 tiles and uneven 3 tiles (170, 171, 171 rows) at 512 square, 4 spp, labeled test sky, each identical to the untiled render in capture mask, dome mask and ray count, with channel error below 0.001; capture mask non-empty; with free memory faked to a quarter frame, tileCountFor(1000) returns 4.
- Memory measurement: peak pool 180 bytes per pixel at 1024, 2048 and 4096 square with 1, 4 and 16 spp; the estimate uses 200 bytes per pixel and an 80 percent free-memory budget.
- tests/benchmark.py: SUCCESS. Preview 3.8 ms; production 4096 square 0.35 s, peak pool 2976 MiB (down from 3360 MiB because per-sample temporaries are now released); oversized 9216 square, estimate 15.82 GiB against 14.55 GiB free, 2 tiles, 1.78 s, peak pool 7.21 GiB of 15.89 GiB device memory, finite.
- 12288 square, 4 spp: forced single pass completed with a 25.41 GiB pool on the 16 GB GPU in 18.87 s and 14.77 s; automatic tiling used 3 tiles, 8.53 GiB, 3.34 s, finite, 0 step-limit rays.
- Defect found and fixed: on this machine the Windows driver spills GPU allocations past device memory into system RAM instead of raising an out-of-memory error, so the benchmark's no-out-of-memory check could not fail. tests/benchmark.py now also requires the oversized render's peak pool to fit within device memory; the 25.41 GiB single pass above would fail it.
- Deviations: tiles are horizontal bands of full rows. projection.domeRays gained rowStart and rowEnd. renderCli.py prints the tile count.
- Observation, not a defect: the finished image is assembled in system RAM at about 12 bytes per pixel (1.8 GB at 12288 square).
- Time: implement 1.9 min agent, audit about 10.5 min agent, no user time. See Time tracking.

## Phase 5 — Kernel refinements

- [x] Edit — renderer.py — Convert each camera ray's locally measured angle from the hole direction into the flat-space start direction using b = r sin(psi) / sqrt(1 - 2M/r) for a static observer. (F5)
- [x] Edit — settings.py — Reject camera distances at or inside the horizon (2 M), where no static observer exists. (F5)
- [x] Edit — settings.py — Raise the production samples-per-pixel default from 4 to 16. (F2)
- [x] Verification — tests/testSchwarzschild.py — With the camera at 10 M, require the 512 dome shadow radius within one pixel of asin(3 sqrt(3) / 10 * sqrt(1 - 2 / 10)) = 27.7 degrees, and the ray toward the hole and the ray directly away from it unchanged by the correction.
- [x] Verification — tests/benchmark.py — Repeat the benchmark with the new defaults. Require the same preview and production targets.

#### Audit log

2026-12-17 audit.

- Tests: `python -m unittest discover -s tests -p "test*.py"`: 25 passed. TestStaticObserver: camera at 10 M, 512 square dome, shadow edges on all four half-axes within one pixel of the expected 78.78 px (27.70 degrees; measured 79); rays toward and away from the hole unchanged within 1e-7; a camera 1.5 M from the hole, and one 1 M from it via a moved target, are rejected; 1.5 M with the black hole off is accepted.
- Without the correction the 10 M shadow edge measures 86 px; mutation runs replacing the correction with an inverted factor or with no correction each failed testShadowRadiusAtTenM; unmodified code passed.
- tests/benchmark.py: SUCCESS. Preview 4.0 ms; production 4096 square at the new default 16 spp 1.11 s, 0 of 210828664 step-limit rays; oversized 9216 square 2 tiles, 5.62 s, peak pool 7.37 GiB of 15.89 GiB.
- renderCli.py defaults: 512 square, 16 spp, 0.83 s, SUCCESS. Camera distance 1.9: FAILURE with the horizon message, exit 1.
- Defects found: none.
- Deviations: renderer.staticObserverDirections applies the plan's b = r sin(psi) / sqrt(1 - 2M/r) as the equivalent direction rule tan(alpha) = tan(psi) / sqrt(1 - 2M/r), because only the start direction sets the orbit. The horizon check uses the camera's actual distance from the hole (target plus offset), not only the distance setting. horizonRadius has one Python definition in settings.py; trace.cu keeps its GPU copy.
- Correction to F5's evidence: the old launch was not a pure flat-space angle; at 10 M it put the shadow edge at 86 px against 89 px for the flat-space formula and 78.8 px for a static observer.
- Time: implement 1.6 min agent, audit about 1 min agent, no user time. See Time tracking.

## Phase 6 — Application shell

- [x] New file — project.py — Save and reopen versioned JSON with relative asset paths. (F1)
- [x] New file — main.py — Launch a PySide6 window that builds every control, range, unit label and tooltip from settings.py entries. (F1)
- [x] Edit — settings.py — Flag resolution, samples per pixel and maximum steps as quality entries with separate preview values. (F1)
- [x] Edit — project.py — Save production values for quality entries and never write preview values. (F1)
- [x] Edit — main.py — Show a live 512 square dome preview using preview values, re-rendered on a worker thread after any control change. (F1)
- [x] Edit — main.py — Show GPU status from gpuCheck.py: device name, or a message stating why the GPU is unavailable. (F2)
- [x] Edit — main.py — Expose still export at production settings with an output size separate from preview size. (F1)
- [x] New file — launch.bat — Start main.py from the project's .venv on double-click, with no typed commands. (F6)
- [x] Verification — tests/testProject.py — Round-trip a project with every settings entry changed from default and a rotated sky. Require identical settings, an identical center ray and production values for every quality entry.
- [x] Verification — tests/testProject.py — Copy a saved project file and its sky texture into a different folder, reopen it there and render 512 square. Require a render identical to the original location.
- [x] Verification — Manual testing in main.py — Change one control and confirm the preview updates while the window stays responsive. Hover a control and confirm its tooltip appears. Save, close, reopen and confirm the same preview.

#### Audit log

2026-12-17 audit:
- tests (unittest discover): 30 passed, including 5 in tests/testProject.py. testProject.py also passed with TMP on D:, which exercises the same-drive relative sky path. The default temp folder on C: exercises the cross-drive fallback to an absolute path.
- Fixtures: labeled test sky written as a 16-bit PNG in a temp folder. Round trip uses 17 changed values. Portability renders 512 square at 1 spp with a 40 degree sky rotation, original folder against a copytree copy.
- Mutations against testProject.py:
  - Saving absolute paths: 3 failures.
  - Resolving loaded paths against the app folder: 3 failures.
  - Saving preview values: 2 failures.
- tests/benchmark.py: SUCCESS. Preview now uses settings.defaultPreviewValues() (512 square, 4 spp, max steps 2000): 9.2 ms. Production 4096 square at 16 spp: 1.12 s, 0 step-limit rays. Oversized 9216 square: 2 tiles, 5.58 s.
- Offscreen GUI script (QT_QPA_PLATFORM=offscreen, real MainWindow), with GPU:
  - Status "GPU: NVIDIA GeForce RTX 5080 Laptop GPU, 16275 MiB".
  - Lensed preview 15 ms. 20 rapid control changes settled in 0.04 s.
  - Save, New, Open reproduced the same preview image. Export wrote a PNG.
  - 19 schema controls plus 4 preview controls; tooltips come from the schema.
- Same script with CUDA_VISIBLE_DEVICES=-1:
  - Red status naming cudaErrorNoDevice.
  - Unlensed CPU preview 91 ms.
  - Export disabled, with a tooltip explaining why.
- Edge probes:
  - A non-square preview shows "Preview not updated: Dome images must be square".
  - A camera inside the horizon shows the horizon message and the preview is not updated.
  - A forced render exception shows "Preview failed" and the next preview succeeds.
- launch.bat: a copy in a folder without .venv printed FAILURE and exited 1. Not yet double-clicked on a desktop; that is part of the manual test.
- renderCli.py default still: SUCCESS.
- Defect fixed: a missing sky file was reported only by print, which pythonw discards, so the GUI just said "labeled test sky". renderCli.loadSkyForSettings now returns "labeled test sky (not found: path)", which the preview status shows.
- Defect fixed during implementation: the unlensed preview reported a samples-per-pixel count it does not use.
- Deviations:
  - The round trip changes every entry except projection, which has one choice until Phase 7.
  - main.py adds a "Preview quality (not saved)" section so the never-saved preview values can be changed in the session.
  - README gained a "Run the app" section.
- Known limitation, not fixed: float spinboxes show 4 decimals, so a hand-edited project with more decimals is rounded when it is opened and saved again (0.012345 became 0.0123). Values entered in the GUI round-trip exactly.
- Left unchecked: manual GUI test on a real display. It needs the user.
- Time: implement 5.4 min agent and 2.6 min user (gate questions), audit about 2 min agent. Manual test time pending. See Time tracking.

2026-12-17 manual test and follow-up:
- User manual test on the laptop display: pass, about 5 min. The user reported that changing values was hard: the arrows were tiny and stepped by tiny fractions, and click-drag was missing.
- Cause: the AdaptiveDecimalStepType step is 10 to the power of -decimals at value 0, so azimuth, roll, view pitch, targets and sky rotation stepped by 0.0001.
- Fix, per the user's answers:
  - settings.py gives all 15 numeric entries a step: angles 1, distance 1, targets 0.1, exposure 0.1, tolerance 0.001, max steps 100, samples 1, output 64.
  - main.py DragStepper: press and drag on the box changes the value by 4 px per step, Shift fine (step / 10), Ctrl coarse (step x 10). Pressing without moving 3 px places the text cursor for typing; Enter ends typing.
  - Spin box stylesheet: 32 px tall, 28 px arrow buttons.
- Checks:
  - Offscreen events: +40 px gives azimuth 10; Shift +40 px gives roll 1.0; Ctrl +40 px gives 100; -12 px gives samples 13; +400 px gives distance 130; a huge drag clamps at 0.5.
  - A 2 px press focuses for typing, and typing 22 then Enter sets 22 and releases focus.
  - stepUp from 0 gives targetX 0.1 and sky rotation 1.0; tolerance goes 0.01 to 0.011.
  - A hidden render under the windows11 style confirmed the larger arrow buttons.
  - Defect found and fixed: the event filter used a stored line-edit reference, which raised "already deleted" during shutdown; it now uses the watched object.
- Tests: 30 passed. GUI smoke script: pass.
- The manual item is checked on the user's pass. The new drag behavior has offscreen checks only; its feel on a real mouse is for the user to confirm.
- Time: follow-up about 3 min agent, 0.3 min user (questions).

## Phase 7 — Perspective, equirectangular and output sizes

- [x] Edit — projection.py — Generate perspective rays from independent width, height and a horizontal field of view. (F1)
- [x] Edit — projection.py — Map independent equirectangular dimensions to 360 by 180 degrees. (F1)
- [x] Edit — still.py — Write 16-bit PNG and 8-bit or 16-bit TIFF with alpha where the format supports it. (F1)
- [x] Edit — settings.py — Add 256 through 8192 power-of-two size presets and custom dimensions. (F1)
- [x] Edit — main.py — Lock width and height together only in dome mode. (F1)
- [x] Documentation — README.md — Give startup steps and projection conventions, including the horizontal field-of-view rule. (F1)
- [x] Verification — tests/testProjection.py — Use the labeled test sky to verify perspective circles, an unchanged horizontal extent when only height changes, and full longitude coverage at 1500 by 900 equirectangular.
- [x] Verification — tests/testStill.py — Reopen 512 square PNG, 4096 square TIFF and 1920 by 1080 TIFF. Assert exact dimensions, requested depth and supported alpha.
- [x] Verification — Manual testing in main.py — Switch projections, edit width alone outside dome mode and export. Height must remain unchanged and dome mode must enforce equal dimensions.

#### Audit log

2026-12-17 audit:
- tests (unittest discover): 39 passed. Phase 7 added 3 tests to tests/testProjection.py and 6 in the new tests/testStill.py; tests/testProject.py now changes every schema entry, including projection, fieldOfView and outputFormat.
- Fixtures and inputs:
  - Labeled test sky.
  - Perspective 640 by 360 at 90 degrees, camera looking straight up: a 20-degree cone measured along 8 directions, expected radius 116.5 px within 1.5 px.
  - Perspective rays at 800 by 400 and 800 by 600 at 60 degrees: center rows identical within 1e-6, and the edge angle equals half the field of view less half a pixel.
  - Equirectangular 1500 by 900 with a level camera: every 10-degree longitude bin covered, median step 0.24 degrees, top row above 89 and bottom row below -89 degrees latitude.
  - Gradient images written as png16 (512 dome, transparent), png8 (512 dome), tiff16 (4096 dome, transparent) and tiff8 (1920 by 1080 perspective), each reopened with cv2 and compared exactly against still.quantize.
- Mutations, each caught:
  - Field of view across the height instead of the width: 2 failures.
  - Equirectangular covering half the longitude: 1 failure.
  - No TIFF alpha tag: 1 error.
  - Alpha written outside dome mode: 1 failure.
- Defect found during implementation and fixed: OpenCV writes 4-channel TIFFs without the ExtraSamples tag (338), so the fourth channel is undeclared and libtiff warns on read. still.markTiffAlpha appends a directory that includes the tag. The warning count on read-back dropped from 1 to 0.
- ffprobe and ffmpeg (C:\ffmpeg\bin): tiff16 reads as rgba64le, tiff8 as rgba and png16 as rgba64be. ffmpeg decodes corner alpha 0 and center alpha 65535. ffprobe also reports rgba for a file without the tag, so ffmpeg does not show the difference; the tag follows TIFF 6.0 and is aimed at stricter readers.
- Gap found and fixed in this audit: the BigTIFF branch of markTiffAlpha had never run, because OpenCV writes BigTIFF only past 4 GB. testStill.testMarkAlphaInBigTiff now passes on a hand-built BigTIFF.
- Lensed CLI renders, with 0 step-limit rays:
  - renders/phase7_perspective1920.png: 1920 by 1080, 16-bit, 1.47 s. Shadow radius about 283 px against 282 px from the static-observer formula at 30 M and 60 degrees.
  - renders/phase7_equirect2048.tif: 2048 by 1024, 16-bit LZW, 1.11 s, shadow centered.
  - A tiff16 format with a .png output path returns FAILURE naming .tif.
- A forced 5-tile perspective render at 700 by 333 is identical to 1 tile.
- tests/benchmark.py: SUCCESS. Preview 9 ms, 4096 production 1.15 s, 9216 oversized in 2 tiles 5.74 s.
- Offscreen GUI script:
  - Dome: width 1000 gives 1000 by 1000, height 768 gives 768 by 768, preset 2048 gives 2048 by 2048.
  - Perspective: width 1920 leaves height at 2048; then height 1080 gives a 512 by 288 preview. Field of view enabled, dome exterior disabled.
  - Equirectangular: field of view disabled.
  - Back to dome: 1920 by 1920 and a 512 by 512 preview.
  - tiff8 export written. The Phase 6 smoke script still passes.
- Compatibility: a Phase 6 project file without fieldOfView and outputFormat loads with defaults png16 and 60.
- Deviations:
  - outputHeight no longer has a preview value; the preview width sets the size and the preview height keeps the output aspect ratio, so perspective and equirectangular previews are not distorted.
  - The size preset sets the width only outside dome mode, matching the rule that editing width alone leaves height unchanged.
  - Field of view and dome exterior are greyed out when the projection ignores them.
  - main.py export, the CLI and tests use still.writeImage; still.writePng8 remains for the Phase 2 tests.
- Left unchecked: manual GUI test of switching projections, editing width outside dome mode and exporting. It needs the user.
- Time: implement 6.3 min agent and 0.6 min user (gate questions), audit about 2 min agent; the side question about the second black hole took 0.2 min and is not counted. Manual test time pending. See Time tracking.

2026-12-17 manual test feedback, drag fix:
- User report: click-drag changed only the field-of-view box; other boxes showed the left-right cursor but did not respond.
- Cause: Qt gives a widget focus on a real (spontaneous) mouse press before event filters run. DragStepper treated focus as typing, so it passed every press to the text field. The Phase 6 offscreen checks used non-spontaneous sendEvent presses, which skip click-to-focus, so they passed. Why the field-of-view box behaved differently was not established.
- Second defect: the spin box hands focus events to its line edit directly, so the filter never saw FocusIn and the text cursor never appeared while typing.
- Fix in main.py DragStepper:
  - Typing is now its own flag, set by a press released without moving and cleared by editingFinished (Enter or focus loss).
  - A finished drag clears the focus Qt gave at the press.
  - The cursor switches between left-right and text with that flag.
- Check with an active offscreen window and QTest presses, which are spontaneous like real mouse input. With the old code every drag left the value unchanged, reproducing the report. With the fix, +40 px changes azimuth, distance, exposure and samples by 10 steps.
  - A click enters typing with the text cursor. Typing 22 then Enter sets 22, releases focus and restores the drag cursor. The next drag works.
  - Dragging another box ends typing in the first.
  - Dome width drag 512 to 1152 keeps the height locked at 1152.
- Tests: 39 passed. Phase 6 and Phase 7 GUI scripts: pass.
- User manual test after the fix: pass, about 10 min total across both runs. Covered switching projections, editing width outside dome mode with height unchanged, dome mode keeping width and height equal, export, and dragging several number boxes.
- Time: drag fix about 2 min agent.

## Phase 8 — Accretion disk

- [x] Edit — trace.cu — Accumulate near and far disk intersections inside the integration loop using configurable inner and outer radii, inner radius defaulting to 6 M. (F1)
- [x] Edit — trace.cu — Emit with temperature proportional to r^-3/4 and color from a blackbody lookup table. (F1)
- [x] Edit — trace.cu — Generate time-continuous seeded turbulence. (F1)
- [x] Edit — trace.cu — Apply Doppler shift and beaming from Keplerian disk velocity. (F1)
- [x] Edit — trace.cu — Apply gravitational redshift from emission radius. (F1)
- [x] Edit — settings.py — Add disk enable, radii, temperature scale, turbulence and rotation direction. (F1)
- [x] Verification — tests/testDisk.py — Check that disabling the disk reproduces the bare sky render and an inclined disk shows far-side intersections above the shadow.
- [x] Verification — tests/testEmission.py — With fixed temperature and no turbulence require brighter approaching material, reversed asymmetry under reversed rotation and stronger redshift at smaller radius.

#### Audit log

2026-12-17 audit:
- tests (unittest discover): 49 passed. New in Phase 8: tests/testDisk.py (6) and tests/testEmission.py (4). tests/testProject.py now changes all 10 disk entries; tests/testSchwarzschild.py takes the first three traceRays outputs.
- Fixtures and inputs:
  - Inclined view: perspective 512 square, 60 degrees, camera 30 M at 10 degrees elevation, 1 spp, turbulence 0.
  - A black 128 by 64 sky, a white 128 by 64 sky and the labeled test sky.
  - Rays dropped straight down at 6.05, 8 and 15 M.
  - renders/phase5_default512.png and the NASA star map.
- Results:
  - With the disk off, the 512 dome is byte-identical to the Phase 5 render, and zero opacity equals disk off exactly.
  - Far side: no disk light 1 to 5 degrees above center, where it would sit without bending; the bent far side shows above the 9.6 degree shadow edge.
  - Doppler: the approaching (image left) half is more than 1.5 times the receding half; clockwise reverses it; Doppler strength 0 is symmetric within 1 percent.
  - Measured g matches sqrt(1-3/r) at strength 1 and sqrt(1-2/r) at strength 0 within 0.005, and falls toward smaller r.
  - Opacity against a white sky: 1 gives 0, 0 gives 1, and 0.5 gives 0.5 to the power of a whole number of crossings (2 for the probed ray).
  - Turbulence: same seed identical; a 0.01 M time step changes the image under a twentieth of a 50 M step; a new seed differs; a smooth disk is time-independent.
- Kernel mutations, each run from a patched copy of trace.cu:
  - Caught: flipped photon angular momentum (2 failures), no gravitational shift (1), turbulence frozen in time (1), brightness linear in temperature (3), ignored opacity (1, caught after the white-sky opacity test was added during implementation), and the old loose crossing rule (1).
- Defect found and fixed in this audit: a camera exactly in the disk plane (elevation 0) inside the disk radius counted every upward ray's start as a crossing, which filled the upper dome with false disk light (mean 0.043 against 0). trace.cu now requires a strict sign change of z. Regression test: testCameraInDiskPlaneSeesNoFalseCrossing.
- Defect found and fixed during implementation: GPU memory per pixel rose from about 180 to about 202 bytes with the disk outputs (4096 square, 16 spp, peak pool 3232 MiB), above the 200 used for tiling. renderer.bytesPerPixel is now 220.
- Large-disk probe: outer radius 1000 M seen from 3000 M at 30 degrees elevation gave finite pixels, 0 step-limit rays and 1.9 percent of the dome lit, against about 1.6 percent for the geometric ellipse. Long far-field steps showed no missed crossings.
- tests/benchmark.py: SUCCESS with the disk on. Preview 8.7 ms, 4096 production 1.15 s, 9216 oversized 2 tiles 5.73 s.
- GUI scripts (smoke, Phase 7, drag): pass. 8 sections and 31 controls, preview 16 ms.
- Visual check: renders/phase8_perspective1280.png shows the far-side arc, a bright approaching side and a thin secondary image.
- Deviations:
  - "Temperature scale" is the inner-edge temperature in kelvin. Disk brightness (stops), opacity, Doppler strength and the turbulence seed were added per the Phase 8 gate answers.
  - The blackbody table is built in the new blackbody.py and looked up in trace.cu.
  - Turbulence time comes through renderImage(sceneTime); renders use 0 until a scene clock arrives.
- Known limitations, not fixed:
  - The disk needs the black hole and a GPU; the CPU unlensed preview shows no disk, and the tooltip says so.
  - Projects saved before Phase 8 open with the default disk switched on.
  - About 1 percent of pixels clip on the bright side until Phase 9 tone mapping.
- Time: implement 7.8 min agent and 1.6 min user (gate questions), audit about 2.5 min agent. See Time tracking.

## Phase 9 — Color and tone mapping

- [x] New file — color.py — Apply exposure, bloom and tone mapping to the rendered frame. (F1)
- [x] Edit — settings.py — Add exposure, bloom and tone-mapping entries. (F1)
- [x] Verification — tests/testColor.py — Feed values above one and require display output within the file format's range.

#### Audit log

2026-12-17 audit:
- tests (unittest discover): 57 passed, including 8 in tests/testColor.py. tests/testStill.py now expects display-encoded pixels; tests/testProject.py changes the 4 color entries.
- Plan verification (values above one): a 0 to 50 linear ramp, 400 by 20 perspective with bloom strength 1, through every tone curve and all four output formats. Display values stay in 0 to 1; the files reopen at the format's bit depth with the top value between 90 and 100 percent of its maximum.
- Other checks:
  - Filmic and Reinhard increase strictly and stay below white at input 1; clip gives white from 1 up.
  - sRGB encoding matches IEC 61966-2-1 reference values within 1e-6.
  - +1 stop of exposure equals doubling the input.
  - Bloom leaves a dim image unchanged and spreads a bright spot with falling intensity; its relative spread at 256 and 1024 wide agrees within 3 percent.
  - The tone-curve keys match the settings choices.
- Mutations, each caught by one test: no sRGB curve, bloom size fixed in pixels, every pixel blooming, no tone curve, exposure ignored.
- Edge probes: 16 by 16 at bloom size 0.1 percent, 65536 by 16 and 16 by 4096 at bloom size 10 percent with strength 2 all give finite output in 0 to 1.
- Defect found and fixed in this audit: displayImage held about 6.3 frames of extra RAM at once (1200 MiB at 4096 square, measured with tracemalloc). At the allowed 16k to 65k sizes that would exceed the 63 GiB laptop and the planned 32 to 64 GB render machines.
  - color.py now exposes in place, adds one bloom halo at a time and tone-maps and encodes 256-row blocks in place.
  - Peak extra is 3.0 frames (578 MiB at 4096), 1.53 s instead of 1.86 s.
  - Output matches the old version within 2.4e-7 for all three curves on a 900 by 700 random HDR fixture, and the input array is left unchanged.
  - New test testMemoryStaysNearThreeFrames requires under 3.5 frames at 1024.
- Defect found during implementation and fixed: extended Reinhard with white point 4 flattened everything above 4 to white, contradicting the "never fully white" option the user was shown. It was replaced with Reinhard L / (1 + L) on luminance.
- Renders:
  - renders/phase9_perspective1280.png has no fully clipped pixels, against 1.1 percent in Phase 8.
  - renders/phase9_default512.png shows the dome with the Milky Way visible after sRGB encoding.
- GUI smoke with GPU: preview 42 ms. Without GPU: unlensed 255 ms. The Phase 7 and drag scripts pass. The window has 9 sections and 35 controls.
- Deviations:
  - Exposure, tone mapping, bloom strength and bloom size live in a new Color settings section.
  - Bloom size is a percent of image width so previews match exports.
  - still.writeImage and the new still.previewPixels8 apply color.py; raw still.pixels8 and writePixels remain for the comparison against the Phase 5 render.
  - README states that files are display-ready sRGB.
- Known limitations, not fixed:
  - The color step runs on the CPU after rendering (about 1.5 s at 4096, 8 s at 8192), and tests/benchmark.py measures only the GPU render.
  - Renders are brighter than those before Phase 9 because of the sRGB curve.
- Time: implement 4.3 min agent and 0.4 min user (gate questions), audit about 2.5 min agent. See Time tracking.

## Phase 10 — Binary orbit

- [x] New file — binary.py — Compute barycentric positions and velocities in geometric units from mass ratio, separation, orbital plane and initial phase. (F1)
- [x] Edit — settings.py — Add an independent mass in solar masses for each component, separation in km or gravitational radii, and a read-only mass ratio calculated from the two masses. (F1)
- [x] Documentation — README.md — Document binary assumptions, unit conversions and valid parameter ranges. (F1)
- [x] Verification — tests/testBinary.py — For equal and 3 to 1 masses require circular period within 0.1 percent of Kepler's law.

#### Audit log

2026-12-17 audit:
- Tests (unittest discover): 66 passed, 9 of them in tests/testBinary.py. tests/testProject.py now changes the three new settings.
- Plan verification: for 30 and 30 and for 45 and 15 solar masses at 6, 20 and 300 M, the period in seconds matches Kepler's law within 0.1 percent.
- Independent checks:
  - A SciPy solve_ivp integration of Newtonian two-body gravity from the computed start state reproduces the computed orbit at 9 points over one period, within 0.1 percent of the separation.
  - Earth at 1 AU around 1 solar mass gives 365.256 days within 0.1 percent; this was added in the audit to check the unit conversion against a value outside the code.
- Other checks:
  - The barycenter and total momentum stay at zero, the separation is exact and positions stay in a tilted plane (normal 1, 2, 3).
  - The heavier hole sits closer to the center and the orbit runs counterclockwise about +Z.
  - 1 solar mass converts to 1476.6 m and 4.9255 microseconds.
  - The default readouts show 1.24 to 1 and 1,920 km.
- Mutations, each caught: Kepler exponent 1.4, swapped barycentric radii, velocity 1 percent high, km conversion 1 percent high, reversed plane basis, ratio check without the rounding slack.
- Edge probes:
  - Masses of 1e11 and 1e10 at 1000 M, 0.1 and 1 at 6 M, and 0.1 and 0.1 at 1000 M all validate with finite readouts.
  - orbitState at time 1e9 stays finite with the exact separation.
  - test.bhmerger.json, saved before Phase 10, loads with the default masses and separation because mergeSettings fills missing keys.
- GUI checks (offscreen script gui10.py):
  - The readouts update when masses and separation change.
  - A 12 to 1 pair shows the ratio error.
  - Readouts are absent from saved values.
  - The guiSmoke.py and gui7.py scripts pass, with 38 controls.
- Defect found and fixed: an exact 10 to 1 pair such as 0.235 and 2.35 has a float ratio of 10.000000000000002 and was rejected. A search over two-decimal masses found 9452 such pairs. binary.massRatioAllowed now allows a relative slack of 1e-9 (massRatioRounding), and testMassRatioLimit covers that pair.
- Fixed in this audit: the mass tooltips repeated the literal 10. They now share settings.massTooltip, which is built from binary.maxMassRatio.
- Deviations:
  - binary.orbitState takes the two masses instead of a mass ratio; the ratio follows from them, and this matches the independent-mass decision.
  - The orbital plane and initial phase are function arguments with defaults XY and 0 degrees. They are not GUI settings, because the plan's settings item does not list them.
  - The read-only values use a new settings.readouts list that main.py shows as labels. They are not schema entries, so project files never store them.
- Known limitation: the masses and separation do not change renders yet. Lensing by both holes is Phase 11, and the README says so.
- Time: implement 3.2 min agent and 1.7 min user (gate questions), audit about 1.8 min agent. See Time tracking.

## Phase 11 — Binary lensing

- [x] Edit — trace.cu — Sum each component's Schwarzschild bending term at the frame's frozen positions. (F1)
- [x] Edit — trace.cu — Capture a ray entering either component's horizon radius. (F1)
- [x] Edit — renderer.py — Pass component positions and masses from binary.py to trace.cu for each frame. (F1)
- [x] Edit — trace.cu — Support a shared circumbinary disk. (F1)
- [x] Verification — tests/testBinaryGpu.py — Verify component exchange symmetry for equal masses and recovery of the single-hole capture mask in the isolated limit within one boundary pixel.
- [x] Verification — tests/testBinaryGpu.py — With an inclined circumbinary disk require far-side intersections above both shadows, and no disk contribution with the disk disabled.
- [x] Verification — tests/benchmark.py — Repeat the Phase 3 benchmark with the binary and circumbinary disk enabled. Require the same preview and production targets.

#### Audit log

2026-12-17 audit:
- Tests (unittest discover): 76 passed.
  - tests/testBinaryGpu.py has 6: mirror symmetry, exchange, isolated limit, circumbinary disk, disabled disk, camera horizon.
  - tests/testBinary.py has 11.
  - tests/testProject.py has 2 new tests for older files.
- Plan verification, symmetry and isolated limit:
  - Equal masses of 30 and 30 seen side by side from +X give a left-right mirror shadow within one boundary pixel.
  - Masses of 40 and 20 against 20 and 40 at phase 270 give the same mask within one pixel.
  - Two half-mass holes 1000 M apart, with the camera 15 M from one, match the one-hole mask from 30 M within one pixel. The masks were 256 square perspective renders at 30 degrees field of view against the labeled test sky.
- Plan verification, circumbinary disk:
  - Camera elevation 10 degrees, disk 40 to 100 M.
  - Each of the two shadows has disk light above 0.05 in its center column above the shadow, and none inside it.
  - With the disk off against a black sky the image is exactly zero.
- Plan verification, benchmark: tests/benchmark.py with the binary and disk pinned (two holes, disk on).
  - Preview 512 square: 11 ms against the 100 ms target.
  - Production 4096 square at 16 spp: 1.47 s against 60 s.
  - Step-limit rays: 0.
  - Oversized 9216 square: 2 tiles, 8.32 GiB peak, all finite.
  - Peak production memory is 214 bytes per pixel, under the 220 budget in renderer.py.
- Extra probes:
  - Cameras at 30 M and at 25 M in the orbital plane, separation 6 M with the camera at 12 M, and masses 100 and 10: previews 12 to 23 ms, production 1.9 to 2.6 s, 0 step-limit rays, all finite.
  - One-hole shadows from 1000, 10000 and 90000 M measure 305, 30 and 3 px radius against 304.6, 30.5 and 3.4 px from the exact formula. Removing the per-ray double-precision h did not cost far-camera accuracy.
- Mutations, each caught:
  - Only the first hole bends light.
  - Horizon without mass scaling.
  - Bending without mass scaling.
  - Camera correction ignoring the holes.
  - Renderer not passing the holes.
  - Disk cavity rule removed.
  - Disk photon angular momentum zeroed.
  - Older-file default removed (caught in this audit).
- Defect found and fixed in this audit: a project saved in Phases 8 to 10 with the disk on (the default then, inner edge 6 M) failed to open. It took the new two-hole default and broke the disk cavity rule. The user chose to open such files with one hole: project.py adds olderFileValues for missing entries, covered by testOlderFileOpensAsOneHole and testSavedTwoHolesStayTwo.
- Defect found during implementation and fixed: the static-observer correction assumed one hole of mass 1 at the origin. renderer.staticObserverDirections now corrects for each hole in turn; the isolated-limit test failed without it.
- Implementation also changed earlier tests:
  - The Phase 3 to 9 single-hole tests now use the tests/singleHole.py fixture (one hole, camera 30 M, disk 6 to 20 M), because the defaults changed.
  - The Phase 5 reference comparison allows a difference of 1 in 255 on under 0.1 percent of pixels; measured 56 of 262144 pixels, each off by 1.
- GUI checks:
  - guiSmoke.py passes with 40 controls.
  - gui11.py: separation and orbit phase are greyed out with one hole.
  - gui7.py and dragActive.py pass.
- Renders: renders/phase11_default512.png and renders/phase11_perspective1280.png show two shadows of different size, each lensing the circumbinary disk into its own ring.
- Deviations:
  - The plan's settings decision adds a Black holes choice and Orbit phase, which were not in the item list.
  - main.py greys out the two-hole-only settings in one-hole mode.
  - The disk photon angular momentum is now taken at the disk crossing instead of at the camera. It is identical for one hole and includes the pair's torque for two.
  - tests/testBinaryGpu.py runs through unittest discover, as documented in the README, because it imports the tests/singleHole.py fixture.
- Known limitations, not fixed:
  - The camera horizon check runs at time 0 only; at later frame times renderer raises a ValueError instead. Phase 12 adds moving frames.
  - The camera correction for two holes applies each hole in turn and is approximate close to both.
- Time: implement 8.6 min agent and 0.8 min user (gate questions), audit about 1.8 min agent and 1.4 min user (older-file question). See Time tracking.

## Phase 12 — Inspiral

- [x] New file — merger.py — Compute circular inspiral from leading-order gravitational radiation loss down to the 6 M handoff separation. (F3)
- [x] Edit — merger.py — Map presentation duration and time compression to a monotonic physical clock. (F3)
- [x] Edit — settings.py — Add merger timing entries. (F3)
- [x] Verification — tests/testMerger.py — Compare circular separation against the analytic fourth-power decay law before handoff within 0.1 percent. Require increasing orbital frequency and handoff at 6 M.

#### Audit log

2026-12-17 audit:
- Tests (unittest discover): 83 passed, 7 of them in tests/testMerger.py. tests/testProject.py now changes inspiralDuration.
- Plan verification:
  - For 30 and 30, 45 and 15, and 36 and 29 solar masses from 20 M, the separation matches a^4 = a0^4 - (256/5) nu t within 0.1 percent at 50 times up to the handoff.
  - Orbital frequency rises at all 400 sample times.
  - The separation is 6 M at the handoff time and stays 6 M at twice that time.
- Independent checks:
  - SciPy solve_ivp of Peters' da/dt and Kepler's angle rate matches separation and angle within 0.1 percent at 25 times.
  - The gravitational-wave frequency at 6 M for 65 solar masses matches the standard 4397 Hz per solar mass value within 0.1 percent.
- Clock checks:
  - The clock gives 0 at 0 s, a quarter of the handoff time at a quarter of the duration, and the full handoff time at the duration.
  - It never decreases over -5 to 60 s and holds at the handoff afterwards.
- Readouts for the defaults: 4.02 s real inspiral, 0.134 real s per show s, 34.2 orbits.
- Edge probes (all end at exactly 6 M with finite positions):
  - Separation 6 M: 0 ms, 0 orbits.
  - 100 and 10 solar masses from 1000 M: 4.06 years and 1.9 million orbits; the separation never increases over 200001 samples.
  - 0.1 and 0.1 solar masses from 6.5 M: 0.0376 ms.
  - 1e11 and 1e10 solar masses: 4.06e9 years.
  - Inspiral duration 0.1 s: 40.2 real s per show s.
- Mutations, each caught: decay coefficient 64/5, angle coefficient 16, no handoff clamp, quadratic clock, unclamped clock, exponent 1.5 in the angle, reversed turn direction.
- Defect found in the test harness during this audit: the mutation scripts rewrote a .py file and restored it within the same second. The reversed-direction mutant has the same byte size as the original, so Python loaded the mutant's cached bytecode after the restore and testPositionsShrinkAndTurn failed against correct source.
  - Fix: touching merger.py cleared it.
  - All Phase 12 mutations, and the Python mutations from the Phase 11 implementation and audit (renderer.py, settings.py, project.py), were rerun with a fresh modification time after every write. Each was still caught, and the suite passed after the restore.
  - trace.cu is compiled from source every run and was not affected.
- GUI checks (offscreen script gui12.py):
  - The Merger timing section shows the three readouts.
  - A 60 s duration gives 0.0669 real s per show s.
  - 3.6 and 2.9 million solar masses give 4.65 days.
  - guiSmoke.py passes with 10 sections and 41 controls.
- Deviations:
  - The merger timing entries are one setting (inspiralDuration) plus three read-only rows, per the gate decision.
  - merger.inspiralPositions reuses binary.orbitState for the geometry.
  - The renderer still places the holes on the fixed circular orbit from binary.holes. Rendering frames along the inspiral is the Phase 13 renderer item, and the README says frames do not follow the timeline yet.
- Known limitation, documented in README: the leading-order law loses accuracy near 6 M, where the real inspiral runs faster.
- Time: implement 2.4 min agent and 0.6 min user (gate questions), audit about 4 min agent. See Time tracking.

## Phase 13 — Plunge, remnant and ringdown

- [x] Edit — merger.py — After handoff, continue the spiral to the barycenter over the plunge duration. (F3)
- [x] Edit — merger.py — Shift mass weight smoothly from both components to one non-spinning remnant with the fitted final mass during the plunge. (F3)
- [x] Edit — trace.cu — Stretch the remnant's field so its shadow starts elongated, with the stretch amplitude supplied per frame. (F3)
- [x] Edit — merger.py — Supply a stretch amplitude that decays as a damped sinusoid timed from the remnant mass. (F3)
- [x] Edit — renderer.py — Render the evolving field and disk at the requested time without dependence on frame order. (F3)
- [x] Edit — settings.py — Add a read-only current-stage indicator (inspiral, plunge or ringdown) and a read-only remnant spin label. (F3)
- [x] Documentation — README.md — State equations, units, applicability, handoff, the non-spinning remnant rendering and other limitations. (F3)
- [x] Verification — tests/testTransition.py — Sample both sides of each join. Require matching limiting positions and field weights within 1e-5 in normalized units, one final remnant and declining ringdown envelope.
- [x] Verification — tests/testTransition.py — Render frames before, during and after plunge in reverse order. Require finite pixels and matching fixed-seed forward renders.

#### Audit log

2026-12-17 audit (session clock 2026-12-18 UTC):
- Tests (unittest discover): 95 passed, 12 of them in tests/testTransition.py.
- Plan verification, joins and remnant:
  - Hole rows (position, mass, stretch, bar axis) sampled 1e-7 M either side of both joins agree within 1e-5 for 36 and 29, 30 and 30, and 100 and 10 solar masses.
  - The show clock is continuous at both stage boundaries.
  - Exactly one massive row remains at and after the merger: at the origin, with the fitted remnant mass.
  - The ringdown envelope falls strictly from 0.3 to 0.003. Its projection on a fixed axis has at least two peaks, each smaller than the last.
- Plan verification, order-free frames: default dome frames at show times 29, 32 and 36 s (96 square, test sky, disk seed 1) rendered forward and then in reverse are bit-identical and finite, and the 29 s and 36 s frames differ.
- Other checks:
  - The separation speed and angular velocity carry across the handoff within 1 percent, and the plunge ends at rest. The plunge cubic never increases for nu 0.25 or 0.0826 (10001 samples).
  - Equal masses: 4.83 percent radiated and spin 0.687, against numerical-relativity values of 4.8 percent and 0.686. Radiated energy over nu tends to 1 - sqrt(8/9) as nu goes to 0.
  - Seen from straight above, the remnant shadow measures 68 by 56 px at the ringdown start and 54 by 54 px at its end.
  - The stage indicator reads inspiral, plunge and ringdown at 29.9, 30.1 to 33.9, and 34.1 s onward.
- Speed (default scene, two holes and disk):
  - Show time 0 s: preview 12 ms, 4096 production 1.6 s.
  - 32 s: preview 18 ms, production 2.1 s.
  - 34 s: preview 16 ms, production 1.4 s.
  - Step-limit rays: 0 at every show time.
- Mutations, each caught (modification time bumped after every write so stale bytecode cannot mask a result):
  - Radiated-energy and spin coefficients changed.
  - Component masses not fading.
  - Bar not rotating.
  - Envelope not decaying.
  - Plunge angle frozen.
  - Straight-line plunge.
  - Kernel stretch disabled.
  - Renderer ignoring show time.
  - Horizon check at time 0.
  - Horizon check unstretched (added in this audit).

  The plunge-angle, straight-line plunge and time-0 horizon mutations passed at first; tests for them were added during implementation.
- Defect found and fixed in this audit: the camera horizon check used the round horizon. A camera 2.3 M_f from the remnant along the bar at the ringdown start passed validation, but every ray started inside the stretched capture region and the frame rendered 100 percent black.
  - merger.stretchedDistance repeats trace.cu's holeOffset and settings.cameraInsideHorizon uses it.
  - testCameraInsideStretchedHorizonRejected fails on the old check and passes on the new one.
- Defect found during implementation and fixed: binary.orbitState divided by zero at separation 0 in the ringdown. binary.pairPositions now gives positions without the orbital speed.
- GUI checks:
  - gui13.py: the stage readout follows show time 0, 32 and 36 s with 47 ms previews and reads single hole in one-hole mode; the remnant readout for 36 and 29 solar masses is 61.92 solar masses, 4.73 percent radiated, spin 0.681.
  - guiSmoke.py passes with 44 controls.
- Renders: renders/phase13_plunge1280.png and renders/phase13_ringdown1280.png.
- Deviations:
  - The user changed the ringdown during implementation from a fixed-axis damped sinusoid to a rotating bar whose fixed-axis projection is that sinusoid; see Decisions.
  - binary.holes moved to merger.holesAt with 8-float rows: position, mass, stretch, bar axis.
  - The Phase 12 clock test now spans all three stages instead of holding at the handoff.
  - A Show time setting and read-only remnant mass row were added beside the planned stage and spin rows, per the gate decisions.
- Known limitations, documented in README:
  - The plunge, the mass blending and the stretched field are an illustration, not a numerical-relativity spacetime.
  - The disk orbits the original total mass.
  - The camera's static-observer correction ignores the stretch.
  - No recoil or precession.
- Time: implement 10.7 min agent and 1.0 min user (gate and ringdown questions), audit about 1.7 min agent. See Time tracking.

## Phase 14 — Gravitational-wave sheet

- [x] Edit — settings.py — Add wave-sheet enable (default off), amplitude exaggeration, grid spacing, sheet color, grid line color, opacity and outer radius. (F4)
- [x] Edit — trace.cu — Inside the integration loop, detect where a ray crosses the displaced sheet z = h(x, y, t) and refine the crossing by bisection. (F4)
- [x] Edit — trace.cu — Displace the sheet with a two-armed outgoing spiral: h proportional to amplitude times cos(2 Phi(t - r) - 2 phi), falling as 1/r outside the orbit, where Phi is the binary's orbital phase at retarded time t - r. (F4)
- [x] Edit — trace.cu — Shade the sheet with its base color, grid lines at the configured spacing and lighting from the analytic surface normal, blended by opacity with what lies behind it. (F4)
- [x] Edit — renderer.py — Pass a table of orbital phase and wave amplitude over retarded time, built from binary.py's circular orbit, to trace.cu. (F4)
- [x] Documentation — README.md — State that the sheet illustrates the quadrupole wave pattern with exaggerated amplitude and is not visible light. (F4)
- [x] Verification — tests/testWaveSheet.py — With zero amplitude, rays aimed straight down far from the holes hit z = 0 within 1e-4 M.
- [x] Verification — tests/testWaveSheet.py — Along a radial line, crest spacing equals the gravitational wavelength (half the orbital period times c) within 2 percent, advancing time by a quarter orbit rotates the pattern by 90 degrees within 1 degree, and between two frame times a crest moves outward by the light-travel distance within 2 percent.
- [x] Verification — tests/testWaveSheet.py — With the sheet disabled, and separately with opacity 0, the render matches the Phase 11 binary render exactly.
- [x] Verification — tests/benchmark.py — Repeat the benchmark with the sheet enabled. Require the same preview and production targets.
- [x] Verification — Manual testing — Render a 1920 by 1080 perspective frame from above the orbital plane and a 512 dome frame. Record how the look compares with the reference image.

#### Audit log

2026-12-18 audit.

Commands and results:

- `.venv/Scripts/python.exe -m unittest discover -s tests`: 104 tests, OK (102 before this phase; testWaveSheet adds 9, one of them written during this audit).
- `.venv/Scripts/python.exe tests/benchmark.py` with the sheet on (`binaryScene`): preview 512 at 4 spp 0.0129 s (target 0.1 s); production 4096 at 16 spp 1.67 s (target 60 s); oversized 9216 in 2 tiles 8.3 s; 0 step-limit rays; all finite; SUCCESS.
- Wave measurements (testWaveSheet, separation 10 M, wave height 20 M): crest spacing 99.34 to 99.36 M against a 99.35 M wavelength (0.012 percent); a quarter orbit turns the pattern 89.95 degrees; a crest moves 24.838 M in 24.836 M of time; zero-height sheet within 2.9e-6 M of its base.
- Sheet off and opacity 0 render bit-identical to renders saved before the Phase 14 kernel edits (`pre14_default.npy`, `pre14_persp.npy` in the session scratchpad). testOffOrTransparentSheetChangesNothing asserts off equals opacity 0 exactly.
- Mutation runs (each restored and compared with cmp, mtime bumped): retarded time t + r, one arm, 1/r squared falloff, no bisection, blend weight without opacity, half the orbital rate in the table, color validation removed, sRGB decode as identity, transmittance not reduced by the sheet, escape radius ignoring the sheet. All caught. The transmittance mutation passed the first test set; testOpacityDimsWhatLiesBehind was added and now catches it.
- GUI smoke (offscreen, scratchpad guiSmoke14.py): 52 controls (44 before), all 8 wave controls present, color buttons show the default colors, Pick updates the value and button, cancel keeps the value, the validator rejects `#12zz56`; SUCCESS.
- Heavy probes: perspective 4096 by 2304 from 250 M in 0.97 s; dome 4096 inside the ripple slab at wave height 50 and show time 33 s in 2.23 s; 0 step-limit rays, finite.
- Manual-test frames rendered by renderCli.py: `renders/phase14_perspective1920.png` (1920 by 1080, 60 degree field, camera 300 M at 35 degrees elevation, 1.32 s) and `renders/phase14_dome512.png` (default dome, 0.89 s).

Fixtures and inputs: `tests/testWaveSheet.py` (vertical rays from z = 50 with recordSheet, white and black 16 by 32 skies, `renders/phase11_default512.png`), the testProject fixture with the 8 wave entries, the benchmark `binaryScene`.

Defects found and fixed:

- The escape radius ignored the sheet. Rays left the scene at 10000 M while a deep or wide sheet still lay ahead, so a sheet at z = -9990 M was missed at x = 5000 M. renderImage now raises the escape radius to twice the sheet's reach (radius and depth plus wave height) when the sheet is on. testDistantSheetIsReached fails without the fix and passes with it.
- The opacity-dims-background behavior had no test. testOpacityDimsWhatLiesBehind checks that a white sky minus a black sky leaves 1 - opacity at opacity 1, 0.5 and 0.25.

Deviations:

- Settings also include Sheet height (default -15 M) from the Phase 14 gate; the zero-amplitude test therefore checks z = sheetHeight, not z = 0.
- The Phase 11 PNG already differs by up to 3 of 65535 on under 1 percent of pixels because of the Phase 13 kernel float changes, so testOffMatchesPhaseElevenRender allows that. Exact equality with the pre-Phase-14 kernel was checked against the scratch npy references instead.
- Each crossing is found from the sign of the height at the ends of one integration step, so a step that passes through a crest and back is missed. In a grazing view inside the slab at wave height 50, a 10 times finer tolerance changed 61 of 57600 pixels by more than 0.05. Recorded as a limitation, not fixed.
- Until Phase 16 the waves come from a circular orbit at the starting separation, as the plan states; they do not follow the inspiral.

Left unchecked: the manual look comparison. The frames are rendered; the user has not yet recorded how they compare with the reference image.

2026-12-18 manual review, user: both frames look fine against the reference, about 5 minutes. The manual item is now checked. The review found the accretion disk cartoonish (fully opaque, hard edges); that is outside this phase and became finding F8 and Phase 15.

## Phase 15 — Disk appearance

- [x] Edit — trace.cu — Replace the disk temperature profile with the thin-disk form T proportional to r^-3/4 (1 - sqrt(r_in / r))^1/4, so emission falls to zero at the inner edge and peaks at 49/36 r_in. (F8)
- [x] Edit — settings.py — Add a disk Edge softness setting (fraction of the disk width) with range, default and tooltip from the Phase 15 gate. (F8)
- [x] Edit — trace.cu — Over the outer softness band, fade both disk emission and disk opacity to zero at the outer radius with a smoothstep. (F8)
- [x] Edit — trace.cu — Scale local disk opacity with local temperature by the law chosen at the gate, so the Disk opacity setting applies at the peak and the cooler outer disk is see-through. (F8)
- [x] Edit — trace.cu — Add finer turbulence: more octaves and cells stretched along the orbit into streaks, with the counts and stretch from the gate. (F8)
- [x] Edit — project.py — Open projects saved before this phase with the edge softness the gate chooses for older files. (F8)
- [x] Documentation — README.md — Describe the temperature profile, edge softness, temperature-dependent opacity and streaked turbulence, and state that the disk is still a flat illustration, not a gas simulation. (F8)
- [x] Verification — tests/testDisk.py — Face-on rays at radii across the disk: emission is 0 at the inner edge and peaks at 49/36 r_in within 1 percent.
- [x] Verification — tests/testDisk.py — With softness s, emission and opacity reach 0 at the outer radius and equal the unsoftened values within 1e-4 inside r_out - s (r_out - r_in); softness 0 reproduces the hard edge exactly.
- [x] Verification — tests/testDisk.py — White-sky minus black-sky transmission through one crossing equals 1 - Disk opacity at the peak radius within 1e-4 and rises outward at every probed radius.
- [x] Verification — tests/testDisk.py — Turbulence: same seed identical, new seed different, mean factor over the disk within 5 percent of 1, and angular correlation length at least the gate's stretch times the radial one within 10 percent.
- [x] Verification — tests — Every test that compares a disk-on render with a stored reference image (including testWaveSheet's Phase 11 comparison) is rerun; each reference either still matches or is regenerated with the change recorded in the audit log; the full suite passes.
- [x] Verification — tests/benchmark.py — Repeat the benchmark with the binary, disk and sheet enabled. Require the same preview and production targets.
- [x] Verification — Manual testing — Render a 1920 by 1080 perspective frame and a 512 dome frame at the defaults. Record whether the disk edges and opacity look natural.

#### Audit log

2026-12-18 audit.

Commands and results:

- `.venv/Scripts/python.exe -m unittest discover -s tests`: 109 tests, OK (104 before this phase: testDisk adds 4, testProject 1).
- `.venv/Scripts/python.exe tests/benchmark.py` with binary, disk and sheet on: preview 512 at 4 spp 0.013 s (target 0.1 s); production 4096 at 16 spp 1.76 s (target 60 s); oversized 9216 in 2 tiles 8.85 s; 0 step-limit rays; SUCCESS.
- Measurements:
  - Inner edge: glow just inside r_in under 0.1 percent of the peak, which lies at 49/36 r_in within 1 percent (20 to 400 M test disk, gravitational shift divided out).
  - Redshift test: passes at 6.05, 8 and 15 M within 0.005 with the new profile divided out.
  - Edge fade: inside the band the soft and hard edges match within 1e-4; at 0.9999 r_out the soft edge glows under 1e-4 of the hard edge and passes over 0.9999 of the light, and the hard edge passes exactly 1 - opacity; a quarter band from the edge keeps 3x^2 - 2x^3 of the opacity within 1e-3.
  - Opacity: transmission at the peak equals 1 - 0.8 within 1e-4, rises at all 100 radii outward, and matches 1 - opacity (T / T_peak)^4 within 1e-4.
  - Turbulence: RMS slope ratio across to along the orbit within 5 percent of the stretch at 1, 4, 8 and 16 (two sampling seeds, 8 disk seeds; limit 10 percent); slope over spread rises from 13.8 to 27.7 from 1 to 5 octaves; mean brightness factor 1.019 at 5 and 8 octaves (limit 5 percent).
- Mutation runs (each restored and compared with cmp, mtime bumped), all caught: wrong peak constant, missing (1 - sqrt(r_in / r)) factor, falloff ignored, linear fade, soft width 0, softness dropped in renderer.py, fixed radial cell count, octaves fixed at 3, glow with uniform opacity, dimming with uniform opacity.
- Edge probes at 512: softness 1 with falloff 8, detail 8, stretch 16 and turbulence 1; softness, falloff 0 with detail 1 and stretch 1; a 3.5 to 4 M disk; a 6 to 10000 M disk at detail 8; opacity 0. All valid, finite, 0 step-limit rays. 4096 at 16 spp with detail 8 and the sheet: 1.81 s.
- GUI smoke (offscreen, scratchpad guiSmoke15.py): 56 controls (52 before), the four new settings at their defaults, an edit reads back; SUCCESS.
- Renders: `renders/phase15_default512.png` (default dome, also the new stored reference), `renders/phase15_perspective1920.png` (defaults), `renders/phase15_sheet1920.png` (the Phase 14 review view with the sheet).

Fixtures and inputs: the 20 to 400 M wide test disk in testDisk (dropped vertical rays from 0.01 M above the plane), the singleHole scene, the testProject fixture with the 4 new entries, a pre-Phase-15 project file without them.

Defects found and fixed: the softness-0 check only required the hard edge to block more than 10 percent of the light; it now requires exactly 1 - opacity, as the plan states.

Deviations:

- project.py needed no change: a missing key already loads its new-project default, which is the gate's choice for older files. testPrePhaseFifteenFileGetsNewDiskDefaults covers it.
- The turbulence item asks for correlation lengths. The half-width of the autocorrelation scattered by up to 20 percent with only 12 cells around the disk, so the test uses the ratio of RMS slopes across and along the orbit. For value noise, which has the same statistics on both lattice axes, that ratio equals the ratio of correlation lengths.
- Reference images: the stored-render test in testWaveSheet now compares against the new renders/phase15_default512.png. renders/phase11_default512.png is kept unchanged under the constraint to preserve existing renders. The Phase 5 reference has no disk and still matches.
- Glow keeps scaling with opacity, the Phase 8 behavior (opacity 0 equals disk off), now with the local opacity, so see-through gas is also dimmer.
- At the same 4500 K the default disk is paler and brighter, since most of it now sits near the peak temperature: mean disk luminance in the default dome 0.38 to 0.51, blue over red 0.43 to 0.73, no clipped pixels. The user reviewed the renders and accepted the look.
- Extra checks beyond the plan wording: the smoothstep shape at a quarter band and the octave detail test.

2026-12-18 manual review, user: the disk looks fine in the Phase 15 renders, about 10 minutes.

## Phase 16 — Gravitational waves through merger

- [x] Edit — merger.py — Build the wave table over retarded time: chirping phase and amplitude during inspiral, continuous through plunge, and ringdown at the remnant's dominant (l = m = 2) Schwarzschild mode. (F4)
- [x] Edit — renderer.py — Use the merger.py wave table in place of the circular-orbit table. (F4)
- [x] Verification — tests/testWaveform.py — Require wave phase and amplitude continuous across both joins within 1e-3, wave frequency increasing through inspiral, and a ringdown decay time within 2 percent of the l = m = 2 mode for the remnant mass.
- [x] Verification — tests/testWaveform.py — Render sheet frames before, during and after plunge in reverse order. Require matching fixed-seed forward renders.
- [x] Verification — Manual testing — Play the merger with the sheet enabled. Record whether ripples tighten through inspiral and fade after ringdown.

#### Audit log

2026-12-18 audit.

Commands and results:

- `.venv/Scripts/python.exe -m unittest discover -s tests`: 120 tests, OK (109 before this phase: testWaveform adds 9, testWaveSheet 2).
- `.venv/Scripts/python.exe tests/benchmark.py` with binary, disk and sheet on: preview 512 at 4 spp 0.0167 s (target 0.1 s); production 4096 at 16 spp 1.77 s (target 60 s); oversized 9216 in 2 tiles 8.91 s; 0 step-limit rays; SUCCESS.
- Waveform (testWaveform): phase and amplitude change under 1e-3 across time 0, the handoff and the merger for 36/29 and 30/3; wave frequency and amplitude rise at all 400 samples from -2000 M to the handoff; amplitude 6/20 at the start and 1 at the handoff; plunge amplitude exactly 1; ringdown decay time within 2 percent of M_f / 0.08896 and oscillation within 2 percent of 0.37367 / M_f; table amplitudes never above the peak at show times 0, 31, 33 and 40 s.
- Sheet geometry: crest spacing 108.43, 112.78 and 117.06 M against the chirp's 108.46, 112.82 and 117.06 M (testWaveSheet, separation 10 M); pattern turn within 1 degree of the phase advance; peak ripples near the orbit in the early ringdown match the analytic surface within 2e-3 of the height; at scene time 3.2e8 M (300 M start) the pattern matches cos(2 Phi) within 0.013.
- Order independence: frames 1 s before the plunge, mid-plunge and 1 s into the ringdown render bit-identical forward and in reverse, and differ from each other.
- Mutation runs (each restored and compared with cmp, mtime bumped), all caught: backward separation clamp restored, no amplitude growth, double damping, orbit angle in the ringdown, plunge amplitude 0.9, table not frame-relative, phase not reduced, slab bound halved, kernel using scene time, falloff exponent ignored, falloff slope without the exponent, wave term sign in the slope, shading removed. The phase-reduction, slab, falloff-slope and shading mutations were caught only after testTablePhaseStaysSmall, testPeakRipplesAreFoundAtTheOrbit and testShadingFollowsTheSurfaceNormal were added.
- GUI smoke (offscreen): 57 controls (56 before), Ripple falloff at 0.5, an edit reads back; SUCCESS.
- Large sheet: the 100000 M table takes 0.65 s to build; a 1024 frame now takes 0.66 s in 4 tiles (the table is built once per frame).
- Renders: `renders/phase16_waves960.mp4` (implement pass, wave height 10, 1/r fall), `renders/phase16_rippleOptions.png` (merger moment, four height and falloff choices), `renders/phase16_wavesDefault960.mp4` (the new defaults: 10 M, falloff 0.5; 44 s at 12 fps, 960 by 540, camera 300 M at 35 degrees).

Fixtures and inputs: testWaveSheet waveView (separation 10 M, wave height 20 M) and vertical rays from z = 50; default settings and a 30/3 pair for the joins; a 300 M start with the disk off and a 40000 M sheet for the long-inspiral check; a #808080 fill and grid at opacity 1 for the shading check.

Defects found and fixed:

- The wave table was built once per render band; with the Phase 16 table loop a 100000 M sheet cost 0.65 s per band. renderImage now builds it once per frame and passes it to renderBand.
- Sheet shading had no test since Phase 14: testShadingFollowsTheSurfaceNormal compares the kernel's shade with a finite-difference normal of the double-precision surface within 2e-3.

Changes from the user's review of the implement-pass video (ripples too faint): a Ripple falloff setting (default 0.5) replaces the fixed 1/r fall outside the orbit, and the Wave height default rose from 3 to 10 M, both chosen at this audit (see Decisions). The sheet header gained the falloff slot (16 floats; trace.cu sheetHeaderSize and renderer.sheetHeaderSize). testFalloffSettingShapesFarRipples checks rings at 100, 300 and 500 M for falloff 0, 0.5 and 1.

Deviations:

- The two Phase 14 wave tests now take their expectations from merger.waveState: crest spacing against the local chirp wavelength, and the quarter-orbit turn against the phase advance at the ring's retarded time rather than exactly 90 degrees.
- In-app playback arrives in Phase 17, so the manual playback check uses the rendered review video.
- Separation now follows the inspiral law backward before time 0 (merger.separationAt), so the far crests at the first frame show the earlier, wider orbit. Rendered frames never use negative times.

Left unchecked: the manual playback check. The user reviewed the implement-pass video and asked for more visible ripples; the re-rendered default video has not been reviewed yet.

2026-12-18 manual review, user: renders/phase16_wavesDefault960.mp4 looks fine (ripples tighten through the inspiral and fade after the ringdown), about 5 minutes; the manual item is now checked. The user then set the Ripple falloff default to 0: settings.py default and tooltip, README and Decisions updated. No test pins the falloff default (tests set it explicitly or read it from the settings); `.venv/Scripts/python.exe -m unittest discover -s tests` after the change: 120 tests, OK. testFalloffSettingShapesFarRipples covers falloff 0, 0.5 and 1.

## Phase 17 — Camera keyframes and playback

- [x] New file — timeline.py — Evaluate orbit-camera keyframes (azimuth, elevation, roll, distance, target) at arbitrary frame times. (F1)
- [x] Edit — settings.py — Add a frame-rate entry defaulting to 30 fps that accepts any positive value with no upper cap. (F1)
- [x] Edit — main.py — Provide scrubbing, frame stepping and range selection at the project frame rate. (F1)
- [x] Edit — main.py — Play in real time by showing the newest finished preview frame and dropping frames that cannot keep up. (F1)
- [x] Verification — tests/testTimeline.py — Require 1800 frames for 60 seconds at the default 30 fps, 7200 frames at 120 fps, and exact camera values at keyframes at both rates.

#### Audit log

2026-12-18 audit:

- Product-decision audit: no unresolved product decisions found. The user, on a phone, asked that the manual playback check move to a final phase if it could not be run here; it moved to the new Phase 23 (decision above).
- Defect: a project file with two keyframes at one time passed timeline.checkKeyframes, and timeline.cameraAt then divided by a zero-length segment (reproduced: ZeroDivisionError). Fixed: checkKeyframes refuses key times closer than keyTimeTolerance. New test testDuplicateKeyTimesAreRefused.
- Test gap: the speed-continuity test also passes when every key tangent is zero (the camera easing to a stop at each key, which the gate ruled out). New test testCurvePassesThroughKeysWithoutStopping requires azimuth to keep rising through the 2 s key.
- Defects fixed during implementation and confirmed here: held values could round one ulp past a key and outside a setting limit (now clamped to the segment's keys); the range end did not follow the show end at startup (QSlider's default maximum 99 was read as the previous last frame; the window now keeps its own last frame); Show time's 4 decimals merged neighbouring frames above 5000 fps (now 6 decimals, exact below 1,000,000 fps).
- tests/testTimeline.py: 17 passed. Covers 1800 frames for 60 s at 30 fps, 7200 at 120 fps, exact keyed values at keys 0, 2, 5.5 and 10 s at both rates, no overshoot, speed continuity, raw azimuth, holds, key replace and delete, playback frame skipping and end clamp, key save and load, older files with no keys, refused out-of-range and duplicate keys, the frame rate taking 1e7 fps and refusing 0.
- Full suite (unittest discover): 137 passed.
- Mutation pass (scratchpad mutate17.py, timeline.py, run against testTimeline and testProject): 9 of 9 caught (zero tangents, linear segments, no playback end clamp, setKey keeping the old key, frame count flooring, no hold after the last key, no duplicate check, no key range check, applyKeys not setting the show time). timeline.py restored, cmp equal.
- Offscreen GUI smoke (scratchpad guiSmoke17.py): SUCCESS. Last frame 1200 and range end 1200 for the default 40 s show; scrub to frame 300 gives 10 s; step forward and back; one key holds the camera over an unkeyed edit; two keys give 360 degrees azimuth halfway between 0 and 720; Delete key enabled only on a key; key list jump; range end follows a change to 120 fps (4800); a 30-frame range played in 1.011 s and stopped on frame 30; keys survive Save, New and Open.
- Stepping at high rates (scratchpad guiSmoke17b.py): SUCCESS, five steps land on frame 5 at 24, 30, 120, 20000 and 500000 fps.
- Real-time playback with lensed GPU previews (scratchpad play17.py, offscreen, RTX 5080 Laptop, default settings, range 0 to 300 at 30 fps): the clock reached 10 s after 10.004 s of wall time, 207 of 301 frames were drawn (the rest dropped), playback stopped on frame 300. This measures the plan's 10-second check automatically, but nobody watched it on screen, so the manual item moved to Phase 23 unchecked.
- Not run: tests/benchmark.py; renderer.py and trace.cu are unchanged in this phase.
- Deviations: the azimuth range widened to plus or minus 36000 degrees, Show time shows 6 decimals, and project files gained a keyframes list (format version unchanged, older files load with none), all following the gate decisions. The playback range is not saved in the project.

## Phase 18 — Sequence rendering and resume

- [x] New file — sequence.py — Write numbered PNG or TIFF frames through still.py under a temp name and rename each on completion. (F1)
- [x] Edit — sequence.py — Write manifest.json in the output folder with a hash of the render settings and inputs. (F1)
- [x] Edit — sequence.py — On resume with a matching hash, skip existing final-named frames. On a mismatch, stop and offer overwrite or a new folder. (F1)
- [x] Edit — main.py — Render the frame range selected in the timeline, so machines can split one sequence by range from the GUI. (F6)
- [x] Edit — renderCli.py — Render a saved project's frame range without the GUI: --project, --frames start-end and --out. (F6)
- [x] Edit — sequence.py — Let jobs with disjoint frame ranges share one output folder: create manifest.json only if absent, and refuse to start when an existing manifest's hash differs. (F6)
- [x] Edit — main.py — Provide pause, resume and cancel without freezing the interface. (F1)
- [x] Edit — main.py — Display progress, GPU memory, elapsed time and estimated time remaining. (F1)
- [x] Verification — tests/testResume.py — Interrupt a ten-frame TIFF job after four frames and leave frame five as a temp file. Resume must render frames five through ten only. A changed setting must stop with the mismatch message.
- [x] Verification — tests/testSplitRender.py — Run two renderCli.py processes at the same time on frames 1 to 5 and 6 to 10 of one project into one folder. Require ten valid frames, one manifest and no temp files. A third job with a changed setting must refuse to start.

#### Audit log

2026-12-18 audit:

- Product-decision audit: no unresolved product decisions found. The user, on a phone, asked that manual checks move to a final phase if they could not be run here; the Phase 18 manual item moved to Phase 23 (decision above).
- Defect: the manifest hash included the base camera settings even when camera keys exist, although every frame takes the camera from the keys. Opening a project in the GUI (which applies the keyed camera) or scrubbing changed the hash, so a GUI job and a renderCli.py job on the same project refused each other's folder. Reproduced with scratchpad hash18.py: hashes differed on cameraAzimuth. Fixed in sequence.renderHash: with keys, timeline.keyedKeys are left out of the hashed settings.
- Defect: numbers written with more decimals than the GUI edits (hand-edited or script-written projects, cameraDistance 87.123456) hashed differently after the GUI rounded them to 4 decimals. Fixed: renderHash rounds floats to settings.floatDecimals, which moved from main.py to settings.py as the single source. hash18.py now prints SUCCESS: GUI and CLI hashes match.
- Defect: a manifest.json written by another program counted as a mismatch, so Overwrite would have replaced it. Fixed: folderState treats a manifest without the sequence format as foreign (refused); the foreign message now says frame files without a sequence manifest.
- New tests in tests/testResume.py: testScrubbedCameraKeepsTheHash, testShowTimeKeepsTheHash, testSkyCountsByContentNotPath, testHashUsesGuiPrecision, testOtherProgramsManifestIsRefused. tests/testResume.py: 13 passed; tests/testSplitRender.py: 1 passed (two concurrent renderCli.py jobs on frames 1-5 and 6-10, 48 px png16, ten readable frames, one manifest, no temp files; a third job with skyExposure changed exits 1 with FAILURE and the mismatch message and leaves the folder unchanged).
- Mutation pass (scratchpad mutate18.py on sequence.py against testResume and testSplitRender): first run 11 of 13 caught; hashing Show time and ignoring the sky content survived, so the two tests above were added; second run 13 of 13 caught. sequence.py restored, cmp equal.
- Timing (hash18.py): sky content hash of the 36 MB starmap EXR plus settings hash 0.024 s; checking all 1200 frames of the default show before a job 0.094 s.
- Plan inputs run automatically (scratchpad manual18.py, offscreen GUI, lensed GPU, RTX 5080 Laptop): dome 4096 square tiff16, frames 960 to 962 (32 s, inside the plunge). Pause after the first frame held 3 s with no new frame; Resume finished all three (20.5 s including the pause). All three frames reopened as 4096 by 4096 16-bit TIFFs. This GPU renders 4096 in one tile (tileCountFor 1), so frame 961 was rendered again in 5 forced bands and written through still.writeImage: maximum difference 0 from the sequence frame, so banding adds no seam. Settings changed, the mismatch dialog's New folder rendered into merger4096-2 and Cancel after the first frame left only readable frames and no temp file; Overwrite on a one-frame range rendered 1 frame and reported 2 frames outside the range with the old settings. Nobody looked at the frames, so the visual rim check is in Phase 23.
- GUI smokes: guiSmoke18.py SUCCESS (512 px lensed TIFF range 0 to 3 with pause and resume, GPU memory in the label, cancel of a 10-frame job after 6 frames with readable frames, foreign folder refused); guiSmoke17.py SUCCESS (playback 1.007 s).
- renderCli.py lensed sequence (cli18 project, 512 px, frames 1020 to 1022): 3 rendered in 0.92 s; rerun skipped all 3; --project still wrote SUCCESS.
- Full suite (unittest discover): 151 passed.
- Deviations: Pause and Cancel act between frames (gate decision). Elapsed time and the time-left estimate include time spent paused. README gained a Render a frame range section ahead of Phase 19's recovery documentation. The manual item moved to Phase 23 unchecked.

## Phase 19 — Video export

- [x] New file — video.py — Encode selected sequences through the specified FFmpeg executable preserving frame rate and dimensions or reporting incompatibility. (F1)
- [x] Documentation — README.md — Describe recovery, storage estimates and video export limits. (F1)
- [x] Verification — tests/testVideo.py — Probe a 30-frame 1280 by 720 test export for 30 fps, 30 frames and unchanged dimensions.

#### Audit log

2026-12-18 audit:

- Product-decision audit: no unresolved product decisions found.
- Defect: a sequence folder whose path holds a percent sign could not be encoded; FFmpeg's image2 input reads % as a frame-number field. Reproduced with a copy of five frames in scratchpad folder pct100%: FFmpeg failed with "Error opening input: No such file or directory". Fixed: video.sequenceInfo doubles % in the folder part of the input pattern. New test testPercentInFolderName (folder "done 100%", 3 frames encoded).
- Defect: cancelling an encode in the GUI reported "Video export failed" in a warning box. Fixed: video.VideoCancelled (a VideoError) is raised for a cancel, and RenderWorker.exportVideo reports it as a status message without the box. testCancelLeavesNoFinishedVideo now requires VideoCancelled.
- Test gap: a manifest.json from another program was not covered; new test testOtherProgramsManifestIsRefused.
- tests/testVideo.py: 8 passed, also with ResourceWarning as an error. The plan's case: 30 frames 1280 by 720 png8 rendered unlensed on the CPU as frames 100 to 129 at 30 fps, encoded, then ffprobe -count_frames: codec h264, yuv420p, 1280 x 720, r_frame_rate 30/1, nb_read_frames 30. Also 29.97 fps kept as 2997/100, gap at frame 2 refused with the missing number, 63 px width refused, folder without a manifest refused, cancelled encode leaves no finished file.
- Mutation pass (scratchpad mutate19.py on video.py against testVideo): first run 8 of 9 caught (accepting any manifest survived); after the new test 9 of 9 (first frame number ignored, frame rate fixed at 25, gaps not refused, odd size not refused, any manifest accepted, written straight to the final name, percent not escaped, cancel ignored, 4:4:4 output). video.py restored, cmp equal.
- GUI smoke (scratchpad guiSmoke19.py, offscreen): 30 frames of a 4096 dome png16 sequence (scratchpad size19frames, default scene, frames 0 to 29) exported in 2.6 s with the message "30 frames 0 to 29, 4096 x 4096 at 30.0 fps", .mp4 added to the chosen name, progress 30 of 30, Pause hidden while encoding; a cancel at the first progress report ended with "Video export cancelled", no warning box and no finished file; a folder without a manifest was refused with a warning.
- README Storage figures were measured: 30 png16 4096 dome frames about 65 MB each (136 s to render and write), one tiff8 frame about 17 MB, the Phase 18 tiff16 frames 85 to 89 MB, the H.264 encode of the 30 frames 4.77 MB (about 290 MB per minute at 30 fps, 2.8 s). The 8192 limit was checked with FFmpeg's test pattern: libx264 encodes 8192 square at level 6.2 with "frame MB size (512x512) > level limit" warnings; 4096 square encodes at level 6.0.
- Full suite (unittest discover): 159 passed. guiSmoke17.py and guiSmoke18.py: SUCCESS at the implement pass; neither file they test changed in this audit beyond main.py's cancel handling.
- Deviations: H.264 is the only format (gate decision), so "selected sequences" means one folder per export. FFmpeg falls back to PATH when C:\ffmpeg\bin\ffmpeg.exe is missing, for the render machines. No manual item in this phase.

## Phase 20 — Demonstration presets

- [x] New file — presets/ — Provide loadable JSON demonstrations of isolated lensing, binary motion, merger and the gravitational-wave sheet using the shared schema. (F1, F4)
- [x] Documentation — README.md — Explain each preset. (F1)
- [x] Verification — tests/testPresets.py — Load every preset and render a finite 512 square frame using the labeled test sky and no external media.

#### Audit log

2026-12-18 audit:

- Audit questions (user, 2026-12-18): loading a preset keeps the user's View pitch, and the manual playback item moves to Phase 23 (both recorded in Decisions).
- Defect: loading a preset reset View pitch to the preset's 0 degrees; View pitch tilts the picture toward the dome front and belongs to the theater setup. Fixed: settings.presetKeptKeys holds viewPitch, and sceneFromPreset keeps it along with the projection, quality and output groups. The menu tooltip, status message and README say so.
- Defect: README said a project saved into presets/ appears in the menu; the menu is built at startup, so it appears after a restart. README corrected.
- Test gap: nothing checked that the preset list ignores other files. New test testOnlyProjectFilesAreListed (a temporary preset folder with notes.txt, scene.json and Demo.bhmerger.json lists only Demo). testPresetKeepsProjectionQualityAndOutput now also requires View pitch 30 kept and every other setting taken from the preset.
- tests/testPresets.py: 7 passed. Covers the four presets listed in name order, every frame of each show valid at 30 fps with the keyed camera, relative sky paths, preset content matching the gate (lensing: one hole, no disk, no sheet, 30 M, no keys; the other three: two holes and at least two keys; sheet enabled in the wave preset; merger show time in the plunge), kept settings, and a finite non-black 512 square dome render of each preset on the labeled test sky with no external media.
- Mutation pass (scratchpad mutate20.py on settings.sceneFromPreset and project.presetPaths against testPresets): 4 of 5 caught at first (listing any file survived); 5 of 5 after the new test. Files restored, cmp equal.
- Merger preset playback (scratchpad play20.py, offscreen GUI, lensed GPU previews, RTX 5080 Laptop): range frames 750 to 1200 (the last 15 s: inspiral end, plunge, ringdown). 512 dome: 99 inspiral, 76 plunge and 128 ringdown previews, 0 failed. 1920 x 1080 perspective (preset loaded over that setup, which it kept): 148, 116 and 182 previews, 0 failed. Both played in about 15 s of wall time. This covers the manual item's pass rule, but the user has not watched it, so the item moved to Phase 23 unchecked.
- GUI smoke (scratchpad guiSmoke20.py): SUCCESS. The Presets submenu lists the four presets; loading Merger over a 1920 x 1080 perspective, 9 spp, View pitch 30 setup gives an Untitled project that keeps those, loads 3 keys, sets show time 32 s (frame 960) and applies the keyed camera; loading Isolated lensing then clears the keys.
- Review render renders/phase20_presets1024.png (2 by 2, each preset as a 512 dome on the star map at its show time): written at the implement pass.
- Full suite (unittest discover): 166 passed.
- Deviations: the presets are complete project files written with project.saveProject; their output settings are stored but never applied on load (gate decision). The preset menu lists presets/ at startup only.

## Phase 21 — Render machine deployment

- [x] New file — setup.bat — On double-click, create .venv with Python 3.14, install requirements.txt, run gpuCheck.py, show SUCCESS or FAILURE and wait for a key press. (F6)
- [x] Documentation — README.md — Give Windows render-machine setup: driver requirement, supported GPUs (Turing or newer, compute capability 7.5 and up), copying a project folder, and splitting a sequence across machines by frame range. (F6)

#### Audit log

2026-12-18 audit:

- Audit question (user, 2026-12-18): the three manual items move to Phase 23 (recorded in Decisions). The user also asked that test files no longer needed be deleted.
- setup.bat, laptop (existing .venv on the per-user Python 3.14): picks %USERPROFILE%\AppData\Local\Programs\Python\Python314\python.exe, reuses .venv, gpuCheck SUCCESS on the RTX 5080 Laptop GPU, exit 0.
- Defect found and fixed at the implement pass: the NucBox's C:\Python314 (the py launcher's 3.14) had no standard library of its own (no Lib folder; os.py loaded from %USERPROFILE%\Documents\Lib, json from a leftover per-user folder that has no python.exe), and a .venv built on it printed "Could not find platform independent libraries". setup.bat now accepts only a Python with Lib\os.py beside python.exe, and refuses an existing .venv whose base lacks it. With no complete 3.14 on the NucBox, setup.bat took the winget path (gate decision) and winget upgraded C:\Python314 to a complete 3.14.11 (Windows Installer events at 09:32:20 NucBox time, user <user>, during the run). The first .venv was set aside; the rebuilt .venv's setup log has no prefix warning (0 matching lines).
- NucBox (<render machine name>, <render machine IP>, RTX 4070 Ti SUPER 16 GB, compute capability 8.9, driver 617.14), over PowerShell remoting: app copied to D:\blackHoleMerger (54 files, 34.8 MB) and shared as \\<render machine IP>\BlackHoleMerger (full access <render machine account>). setup.bat from a fresh .venv: exit 0 in 1 min; gpuCheck SUCCESS, 0 mismatches.
- NucBox tests\benchmark.py (recorded, not required): preview 512 square 4 spp 0.0326 s (target 0.1 s); production 4096 square 16 spp 1.5792 s (target 60 s); oversized 9216 square 2 tiles 7.59 s, peak 8.32 of 15.99 GiB; warm-up 19.9 s; SUCCESS.
- NucBox full suite: 166 passed, 2 skipped for missing reference renders; after copying renders\phase5_default512.png and phase15_default512.png both passed (the NucBox matches the laptop's stored references). Those two reference images stay on the NucBox.
- NucBox GUI preview, offscreen over remoting: GPU label "NVIDIA GeForce RTX 4070 Ti SUPER, 16375 MiB", lensed 512 preview 881 ms (first preview, compile included).
- Split render laptop plus NucBox (command line, 512 dome png16, default scene, frames 0 to 29): laptop frames 0 to 14 through a temporary mapped drive to the share, NucBox frames 15 to 29 locally, at the same time: 30 frames, 1 manifest, no partial or tmp files, so the two machines computed the same hash. Frame 20 rendered on both GPUs: maximum difference 1 of 65535, in 16 of 262144 pixels.
- README Render machines: Turing or newer (compute capability 7.5 and up), a driver from the 580 branch or newer for CUDA 13 (NVIDIA lists no single Windows minimum; CUDA minor version compatibility table and 13.0 release notes), double-click setup, copying a project with its sky, splitting by frame range, and the NucBox measurements.
- Cleanup at the user's request: deleted on the NucBox renders\split21, renders\splitTest21.bhmerger.json, .venvBrokenBase (2.1 GB), setupRun.log and the offscreen preview script; deleted on the laptop renders\splitTest21.bhmerger.json, the two Phase 18 temp folders of 4096 test frames and 82 scratch output files (3.62 GB in all). The scratch test scripts stay for later audits.
- Laptop full suite (unittest discover): 166 passed.
- Moved to Phase 23 unchecked: the NucBox launch.bat check on its own screen, the Dell 7910 setup and benchmark (not set up), and the cross-machine split from the GUI (the plan names the Dell).


## Phase 22 — Spinning merged hole

- [x] Edit — trace.cu — Trace rays around the remnant on exact Kerr geodesics using the fitted spin, with the spin axis along the orbit normal (+Z). (F7)
- [x] Edit — trace.cu — Capture rays at the Kerr outer horizon, r+ = M_f (1 + sqrt(1 - a^2)). (F7)
- [x] Edit — merger.py — Supply the remnant spin per frame, blended in with the remnant's mass weight during the plunge. (F7)
- [x] Edit — renderer.py — Apply the camera correction for the spinning remnant, or document the approximation used. (F7)
- [x] Edit — settings.py — Change the remnant spin row from a label to the rendered value; make the camera horizon check use the Kerr horizon. (F7)
- [x] Documentation — README.md — State the Kerr treatment, how spin enters during the plunge, and the remaining limitations. (F7)
- [x] Verification — tests/testKerr.py — For a = 0, require the Phase 3 Schwarzschild shadow within one pixel. For a = 0.9 viewed edge-on, require the shadow's horizontal offset and flattened edge within 2 percent of the analytic Bardeen shadow outline.
- [x] Verification — tests/benchmark.py — Repeat the benchmark at a show time in the ringdown. Require the Phase 3 preview and production targets.

#### Audit log

2026-12-18 audit:
- Gate (implement): spin fades in with the remnant's mass weight; every frame uses one superposed Kerr-Schild field; the ringdown stretch applies to the Kerr field; the disk keeps orbiting the total mass; one-hole mode stays non-spinning. Recorded under Decisions.
- Implementation:
  - trace.cu integrates Hamilton's equations for g^ab = eta^ab - sum f l^a l^b with RK4 on (x, p), p_t = -1. Rays are traced as future-directed photons around holes with flipped spin (time reversal; kerrSchild.tracedRows flips the spin). Capture is at r+ = m (1 + sqrt(1 - chi^2)) in Kerr-Schild radius. The bar stretch distorts the Kerr field, with gradients mapped back through the symmetric stretch.
  - New kerrSchild.py evaluates the same field on the CPU for the camera. merger.py adds a spin column (holeStride 9, spinColumn 8); the remnant's spin is weight times the fitted spin.
  - renderer.staticObserverDirections builds the static observer's frame from the metric at the camera, exact for one hole spinning or not. settings.py shows the rendered spin ("0.344 now, 0.687 once merged") and refuses a camera inside a horizon or static limit.
- Checks and results:
  - Analytic gradients against central differences of H: worst relative error 6e-10 over 200 random points, spins and momenta.
  - Kernel against a float64 reference integrator (central-difference gradients of H from kerrSchild.holeTerms, tolerance 0.002): 24 rays from (60, -25, 18) M, 12 at the plunge midpoint (three holes) and 12 at the ringdown start (stretch 0.3, spin 0.687). All outcomes agree (7 captured, 17 escaped). The largest escape-direction difference is 0.025 degrees, and the reference conserves H to 4e-10.
  - tests/testKerr.py, 9 tests, all pass:
    - Spin 0, the Phase 3 scene (one hole, camera 30 M, 512 dome): shadow edge within one pixel on all four half-axes.
    - Spin 0.9 edge-on: both edges and the centre offset match the Bardeen L/E of 2.845 and -6.834 within 2 percent of the shadow width, which also fixes the spin's direction. Spin 0 critical impact parameter within 0.002 M on both sides. Radial rays just outside r+ are captured.
    - Static camera at Boyer-Lindquist r = 6 from spin 0.9: the largest and smallest L/E over the equatorial fan match the exact values within 1e-5. Inside the static limit it is refused. Spin follows weight times 0.687, and the readout text matches.
  - Full suite `python -m unittest discover -s tests -p "test*.py"`: 175 passed.
  - tests/benchmark.py on the RTX 5080 Laptop GPU, NASA 4k star map, 0 step-limit rays in every run, SUCCESS:
    - Preview 512: 0.021 s at show time 0 and 0.0228 s one show second into the ringdown (target 0.1 s).
    - Production 4096: 3.05 s and 2.47 s (target 60 s; 1.67 s with the Phase 14 integrator).
    - Oversized 9216: 2 tiles, 15.6 s.
  - Default scene against renders/phase15_default512.png: the differences are around the two holes only; the sky and far field match.
- Defect found and fixed: a camera exactly at a hole's centre (one hole, target X -30 M, distance 30 M) was refused only after numpy printed four divide-by-zero warnings, because the metric was built before the horizon test. kerrSchild.staticFrame now tests the horizon first, using a new kerrSchildRadius helper. The regression test testCameraAtHoleCenterRejectedWithoutWarnings turns warnings into errors.
- Test changes for the new integrator:
  - testBinary expects 9-column rows.
  - testEmission starts its drop rays 1e-4 M above the disk, since a ray in these coordinates drifts inward as it falls.
  - testDisk allows the Phase 5 reference to differ by one 8-bit level on up to 0.2 percent of pixels (0.11 percent measured).
  - testWaveform compares hits from half the orbit radius outward: lensing carries one ray to 0.09 M under the remnant, where the (r / orbit)^2 falloff magnifies float32 rounding. There it measures 2.06e-3 with spin and 1.03e-3 without, while the 99th percentile is 1.7e-5 either way.
  - testWaveSheet compares against the new renders/phase22_default512.png. The Phase 11 and Phase 15 references are kept unchanged.
- Deviations:
  - settings.py refuses a camera inside a static limit as well as inside the Kerr horizon, since a static camera cannot exist there. For a non-spinning hole the two coincide at 2 m.
  - The camera correction is applied, not only documented. Its axes follow the Kerr-Schild coordinate axes (the symmetric square root of the spatial metric), which turns the view by a measured 1.9 degrees at 6 M from spin 0.9, 0.04 degrees at 30 M and 0.003 degrees at 120 M. README states this.
  - The plunge is no longer two separate fields: every frame, the inspiral included, uses the superposed field, as the gate decided.
- Documentation: README lensing, remnant spin, limitations and the refusal list are updated. notes/roadmap.md marks the Kerr remnant done and notes the per-hole spin column for component spins. "a spinning (Kerr) remnant" is removed from the out-of-scope list.
- Not done here: the NucBox holds only the Phase 5 and Phase 15 references, so testWaveSheet's stored-render test will skip there until renders/phase22_default512.png is copied over.

## Phase 23 — Deferred manual checks

- [ ] Verification — Manual testing in main.py (moved from Phase 17) — Set Frame rate 30, Range 0 to 300 and press Play. The time readout must reach 10.000 s about 10 seconds of wall time after pressing Play, and playback must stop on frame 300.
- [ ] Verification — Manual testing in main.py (moved from Phase 18) — Render Range 960 to 962 as a 4096 square dome tiff16 sequence, pressing Pause after the first frame and Resume a few seconds later. All three frames must open, and the dome rim must show no straight seams or steps. Cancel a second job after its first frame; every finished frame must open.
- [ ] Verification — Manual testing in main.py (moved from Phase 20) — Load File > Presets > Merger at 512 square dome and play frames 750 to the end, then load it again at 1920 by 1080 perspective and play the same range. The status line must show no preview failure and the picture must change through inspiral, plunge and ringdown.
- [ ] Verification — (moved from Phase 21) Manual testing on the NucBox with RTX 4070 Ti Super — Run setup.bat and launch.bat. Require gpuCheck SUCCESS and a working GUI preview. Run tests/benchmark.py and record the results.
- [ ] Verification — (moved from Phase 21) Manual testing on the Dell 7910 with RTX 2080 — Run setup.bat and launch.bat. Require gpuCheck SUCCESS and a working GUI preview. Run tests/benchmark.py and record the results, including the tile count on the 8 GB card.
- [ ] Verification — (moved from Phase 21) Manual testing across machines — Copy one project folder from the laptop to both machines. Render the first half of a sequence on one and the second half on the other into one shared folder from the GUI. Require a complete numbered sequence with one manifest.

#### Audit log

_Not audited yet._
