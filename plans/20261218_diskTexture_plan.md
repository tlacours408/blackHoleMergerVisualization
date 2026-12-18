# Disk texture

## Goal

A Disk texture setting takes any image and lays it on the accretion disk: wrapped around the ring in mirrored tiles, orbiting with the gas, and multiplied into the disk's light so lensing, Doppler beaming and redshift still act on it. Pointed at renders/Texturelabs_Fabric_120XL.jpg, the disk renders as glowing denim; with the setting empty, renders are unchanged.

## Findings

Evidence collected 2026-12-18; line numbers dated 2026-12-18.

1. F1 — The disk cannot take an image. Root cause: every disk crossing is colored by blackbodyLookup alone (trace.cu:522), and the only per-crossing variation is the turbulence factor (trace.cu:508 to 511). Evidence: user request 2026-12-18 to texture the disk with Texturelabs_Fabric_120XL.jpg.
2. F2 — There is no setting or loader for a disk image. Root cause: the schema has one path entry, skyPath (settings.py:97); relative paths resolve only through renderCli.skyFilePath (renderCli.py:24); renderer.diskArguments (renderer.py:59) passes scalars only. Evidence: grep for 'path' in settings.py returns skyPath and the type check at settings.py:506.
3. F3 — The GUI's Browse button works for the sky only. Root cause: main.py:585 wires every path-type row to browseSky, which writes into skyPath (main.py:772 to 778). Evidence: reading main.py.
4. F4 — The fabric image cannot go to the GPU as it is. Root cause: it is 7952 by 5304 pixels, 506 MB as float32 RGB, and its colors are sRGB-encoded, while the disk is shaded in linear light. Evidence: cv2.imread shape (5304, 7952, 3); mean RGB (115, 84, 68) of 255, a blue denim.
5. F5 — The photo's edges do not match, so plain tiling shows a seam at each tile edge. Evidence: viewing the image; it is a crop of cloth, not a seamless tile.
6. F6 — The repository has no example texture, and the Texturelabs fabric may not be committed. Root cause: its terms forbid redistribution "(even for free)" and bundling "with a 3D or graphics program, tool, app, or 3D engine". Evidence: https://texturelabs.org/terms/, read 2026-12-18; renders/ is ignored (.gitignore:7).
7. F7 — Replacing the texture image under the same path does not change the sequence hash, so a resumed render would mix old and new frames. Root cause: sequence.renderHash (sequence.py:89) hashes the sky file's contents through skyHash but no other asset file. Evidence: reading sequence.py during the Phase 1 audit, 2026-12-18.

## Decisions

- New plan, run before plans/20261218_disksJetsKeyframes_plan.md; that plan resumes at its Phase 1 afterwards (user, 2026-12-18).
- A real setting, not a one-off hack (user, 2026-12-18).
- Wrapped around the ring: angle maps to the image's width, log radius from the inner edge to its height (user, 2026-12-18; log radius matches the turbulence coordinates at trace.cu:228).
- The texture orbits with the gas, using the same comoving angle as the turbulence (trace.cu:509), so it shears into a spiral over time (user, 2026-12-18).
- Multiply into the emitted light; opacity is unchanged (user, 2026-12-18).
- Color: keep the image's hue and normalize it so its mean linear luminance (Rec. 709 weights) is 1, so the disk keeps its overall brightness and the denim stays blue (user, 2026-12-18).
- Tiling: a Disk texture repeats setting gives how many tiles go around the ring; the radial tile size follows from the image's aspect ratio so tiles keep the image's proportions at every radius. Tiles are mirrored so neighbouring edges match (user, 2026-12-18). A mirrored pattern closes around the ring only with an even tile count, so the count must be even (follows from that choice).
- The disksJetsKeyframes plan's Phase 4 mini disks use the same texture (user, 2026-12-18).
- An empty path means no texture. A path to a missing or unreadable file is a validation error, shown in the preview's red banner, rather than a silent fallback (from the request: a render meant to show the texture must not quietly drop it).
- Commit a CC0 example texture: Poly Haven "Denim Fabric" by Rob Tuytel as textures/denimFabric.jpg, 2048 square, credited in LICENSE and README.md. The Texturelabs fabric stays local in renders/ (user, 2026-12-18; F6).
- The disk texture file's contents join the sequence hash, as the sky's do (established behavior at sequence.py:89; F7).
- The image is loaded downscaled to at most 2048 pixels wide, keeping its aspect ratio, so it costs about 34 MB on the GPU (F4).

## Constraints and out of scope

Keep one parameter schema in settings.py; main.py builds every control from it. No backward compatibility (user, 2026-12-18). Preserve source media and existing renders: the fabric image stays where it is and is not committed (renders/ is ignored). Use project-local dependencies.

Out of scope: mipmapping or other anti-aliasing for the texture beyond production supersampling; textures on the wave sheet; a texture for opacity; a fix for the texture winding into thin rings over long shows (the same effect as the turbulence, roadmap); keyframing the texture settings.

Audit each phase with its named checks. The last step of every audit fills in that phase's Time tracking row with tools/sessionTime.py.

## Time tracking

Purpose: compare estimated against actual working time per phase, measured as in plans/20261218_disksJetsKeyframes_plan.md.

| Phase | Est. agent | Est. user | Est. total | Actual agent | Actual user | Actual total | Actual vs estimate |
|---|---|---|---|---|---|---|---|
| 1 Setting and texture loading | 30 min | 2 min | 32 min | 5.5 min | 1 min (one plain answer) | 6.5 min | 20 percent |
| 2 Texture on the disk | 45 min | 10 min (look) | 55 min | 5.2 min | 2 min (look) | 7.2 min | 13 percent |

## Phase 1 — Setting and texture loading

- [x] Edit — renderCli.py — Generalize skyFilePath into one helper that resolves any path setting against the app folder (empty stays empty), and use it for the sky. (F2)
- [x] Edit — settings.py — Add diskTexturePath (group disk, type path, default empty) with a tooltip saying what the image does and that empty means none. (F2)
- [x] Edit — settings.py — Add diskTextureRepeats (group disk, type int, min 2, max 64, step 2, default 8) with a tooltip. (F2, F5)
- [x] Edit — settings.py — validateSettings rejects an odd diskTextureRepeats with the message "Disk texture repeats must be even, so mirrored tiles close around the ring". (F5)
- [x] Edit — settings.py — validateSettings rejects a non-empty diskTexturePath whose resolved file is missing with the message "Disk texture not found: " plus the resolved path. (F2)
- [x] Edit — renderer.py — Add a loader that reads the image with cv2, downscales it with area filtering to at most 2048 pixels wide, converts sRGB to linear, divides by its mean Rec. 709 luminance, and keeps one texture on the GPU, cached by resolved path. An unreadable file raises ValueError naming the path. (F2, F4)
- [x] New file — textures/denimFabric.jpg — CC0 Poly Haven denim at 2048 by 2048, with the credit in LICENSE and in README.md's license line. (F6)
- [x] Verification — tests/testDisk.py — Loading textures/denimFabric.jpg gives 2048 by 2048; loading renders/Texturelabs_Fabric_120XL.jpg, when present, gives width 2048, height 1366 within 1 pixel, mean luminance 1 within 1e-5, and a blue-to-red channel mean ratio within 1 percent of the full-size linearized image's.
- [x] Verification — tests/testSettings.py — Defaults validate with no errors; repeats 7 gives the even-repeats message; a missing path gives the not-found message; an empty path is valid.
- [x] Verification — full suite — .venv/Scripts/python.exe -m unittest discover tests passes, including the testProject round trip with both new entries.

#### Audit log

##### 2026-12-18

- Commands: .venv/Scripts/python.exe -m unittest discover tests: 178 tests OK (run after the implement pass, again after the project.py fix, and again after the example-texture change). unittest discover -v tests -k testDiskTexture: 2 OK, neither skipped.
- Inputs: textures/denimFabric.jpg (committed, 2048 square), renders/Texturelabs_Fabric_120XL.jpg (local, 7952 by 5304), the four repository project files, a missing path renders/noSuchTexture.png, repeats 7.
- Measured: Texturelabs fabric loads at 2048 by 1366, mean channels 0.75, 1.00, 1.69 (blue kept); Poly Haven denim loads at 2048 by 2048, mean channels 0.55, 1.07, 1.65. Mean luminance 1 within 1e-5 for both; blue-to-red ratio within 1 percent of the full-size linear image.
- All four .bhmerger.json files load with an empty texture path and 8 repeats. The GUI builds offscreen with diskTexturePath and diskTextureRepeats controls.
- Defect found in the implement pass and fixed: project.loadProject validated before resolving paths against the project folder, so a project with a relative texture path failed its own file-exists check (testProject round trip). Paths are now resolved first.
- Deviations: renderCli.skyFilePath was replaced by assetPath(path) instead of kept as a wrapper; its two callers were updated. The loader test was reworded to use the committed texture so it never skips; the Texturelabs check runs only where that file exists. The example texture item and F6 were added at the user's request during this audit, after the Texturelabs terms ruled out committing that file.
- Found and moved to Phase 2: F7, the sequence hash ignores the texture file's contents; Phase 2 gains an edit and a verification item.
- Known until Phase 2: the Disk texture row's Browse button writes into skyPath (main.py:585), which Phase 2 fixes.


## Phase 2 — Texture on the disk

- [x] Edit — renderer.py — diskArguments passes the texture (or a 1-texel placeholder and an off flag when the path is empty), its width and height, and the repeat count to the kernel call at renderer.py:178. (F1)
- [x] Edit — trace.cu — At each disk crossing with the texture on: u = comoving angle / 2π × repeats, v = ln(r / inner edge) × repeats / 2π × (width / height); sample bilinearly with mirrored wrap in both directions; multiply the emitted blackbody color by the sample. Opacity is untouched. (F1, F5)
- [x] Edit — main.py — Each path-type row's Browse button fills its own setting, with a dialog caption and start folder per setting (sky: the sky folder; disk texture: the app folder). (F3)
- [x] Edit — plans/20261218_disksJetsKeyframes_plan.md — Phase 4 gains an edit item applying the disk texture to each mini disk with the same mapping, measured from that hole. (F1)
- [x] Documentation — README.md — Disk section: what the Disk texture and Disk texture repeats settings do, that the texture is artistic license riding on the physical light (lensing, beaming and redshift still apply), and the mirrored-tile and orbit behavior.
- [x] Verification — tests/testDisk.py — With the texture path empty, the default 512 render matches renders/phase22_default512.png within the existing tolerance.
- [x] Verification — tests/testDisk.py — A uniform grey test image (written to a temporary folder) gives a render equal to the untextured render within 1e-5 per channel.
- [x] Verification — tests/testDisk.py — Face-on render of the fabric at two scene times 100 M apart: along the ring at r = 70 M, the pattern's angular shift measured by circular cross-correlation equals Ω Δt = 100 / 70^1.5 rad within 1 degree.
- [x] Verification — tests/testDisk.py — Face-on render with repeats 8: pixel pairs straddling the +X axis at r = 60 to 90 M differ no more than pairs straddling any other tile edge (no seam at the wrap).
- [x] Verification — offscreen GUI script under tests/ — With QFileDialog.getOpenFileName patched to return a path, the Disk texture row's Browse writes that path into diskTexturePath and leaves skyPath unchanged.
- [x] Edit — sequence.py — renderHash includes a SHA-256 of the disk texture file's contents when diskTexturePath is set, as skyHash does for the sky. (F7)
- [x] Verification — tests/testResume.py — Rewriting the texture file with different pixels under the same path changes the sequence hash; an empty path gives the same hash as before this phase.
- [x] Verification — tests/benchmark.py — With the fabric texture on: preview 512 within 0.1 s and production 4096 within 60 s.
- [x] Manual — Render a still of the default scene with diskTexturePath = textures/denimFabric.jpg (and the local Texturelabs fabric if wanted); the user confirms the disk reads as denim with the bright approaching side still visible.

#### Audit log

##### 2026-12-18

- Commands: .venv/Scripts/python.exe -m unittest discover tests: 183 tests OK. unittest discover -v tests -k Texture -k Seam: 6 OK. tests/testBrowse.py alone: 1 OK, exits cleanly. tests/benchmark.py: SUCCESS; preview 0.0216 s, production 2.97 s, preview ringdown 0.0231 s, production ringdown 2.45 s, preview textured 0.0246 s, production textured 2.98 s (targets 0.1 s and 60 s); oversized 9216 square in 2 tiles, 15.4 s.
- Inputs: textures/denimFabric.jpg (repeats 2 and 8), a temporary 8 by 8 grey PNG (value 128), temporary 4 by 4 PNGs of value 100 then 200 for the hash, a corrupt file with text bytes, renders/Texturelabs_Fabric_120XL.jpg for the look renders.
- Measured: pattern shift at r = 70 M after 100 M is 9.8 degrees against 9.783 expected. Mean relative luminance jump across the ring's closing edge (the -X axis) 0.0, across the other mirrored tile edges 0.00002 to 0.00037; mid-tile jumps reach 1.09 from the denim's texel-level grain (neighbouring texels differ up to tenfold), not from sampling. Grey texture equals the untextured disk within rtol 1e-5 at 45, 70 and 95 M on non-zero samples. A one-off script confirmed the empty-path hash equals the Phase 1 hash formula. A corrupt texture raises "Could not read disk texture: <path>", which the GUI worker shows as "Preview failed: ValueError: ..." (main.py:115).
- Defect found and fixed during implementation: the new ring tests first ran on the single-hole fixture's 6 to 20 M disk, so the samples at 45 to 95 M were all zero and the grey and seam tests passed vacuously. The tests now pin a 40 to 100 M disk and the grey test asserts non-zero samples.
- Deviations: the default-render item is covered by the existing reference comparison in tests/testWaveSheet.py (renders/phase22_default512.png, default settings with an empty texture path) instead of a duplicate in tests/testDisk.py. The seam check is at the -X axis, where atan2 wraps and the tile coordinate jumps by the repeat count; the plan's +X axis is an ordinary tile edge. The disk texture Browse dialog starts in textures/ instead of the app folder, since the Phase 1 audit created that folder. The empty-path hash check is a one-off script rather than a stored literal, because a literal hash breaks with every new setting.
- Manual look item: renders/denimDisk_polyHaven.png and renders/denimDisk_texturelabs.png (default scene, perspective, elevation 25, 1280 by 720, 16 spp). The user reviewed them on 2026-12-18 and reported "it looks good"; checked on that report.
- Noted, out of scope per Constraints: the denim's grain is finer than a pixel at these views, so animations may shimmer without texture filtering.

