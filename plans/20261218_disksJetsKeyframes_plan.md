# Disks, jets and keyframes

## Goal

Every look setting can be animated over the show (so the wave sheet can fade in, for example). The binary renders with mini disks around each hole and a circumbinary disk whose cavity follows the separation, so no separation freezes the preview. Optional artistic extras sit on top: accretion streams, impact hot spots, a lopsided cavity with a lump, a brightness color map and jets from the merged hole. A README table says which parts are physics, with the math and sources, and which are artistic license, with what they are fitted to; one switch turns every artistic extra off.

## Findings

Evidence collected 2026-12-18; line numbers dated 2026-12-18.

1. F1 — Only the camera can be keyframed. Root cause: timeline.py:14 fixes keyedKeys to the seven orbit-camera values; project.py:58 stores keyframes as camera dictionaries only; the Set key button (main.py:913) stores the camera only. Evidence: user request 2026-12-18 to fade in the wave sheet; sheetOpacity (settings.py:277) is one value for the whole show.
2. F2 — A wide separation freezes the preview. Root cause: settings.py:543 rejects a circumbinary disk whose inner radius is under 2 times the separation, and the preview skips invalid settings (now with a red banner). Evidence: user test 2026-12-18 at separation 144.5 M with the default 40 M inner radius.
3. F3 — The binary has no mini disks. Root cause: the disk is one annulus measured from the barycenter (trace.cu:486 tests the crossing radius against diskInner and diskOuter only). Evidence: the roadmap entry "Per-component disks" and the NASA SVS 4K still (d'Ascoli et al. 2018), which show a mini disk inside each hole's Roche lobe.
4. F4 — The circumbinary disk is axisymmetric apart from turbulence: no streams, no lopsided cavity, no lump. Root cause: emission depends only on crossing radius and comoving angle (trace.cu:486 to 522). Evidence: roadmap entry "Look of the NASA SVS 4K binary simulation".
5. F5 — Disk color is blackbody only. Root cause: trace.cu:522 colors every crossing with blackbodyLookup. Evidence: the NASA SVS still uses a brightness palette from dark blue through purple to orange.
6. F6 — There are no jets. Root cause: trace.cu gathers light only where rays cross the disk or sheet surfaces; nothing emits from a volume. Evidence: roadmap entry "Relativistic jets"; the remnant's spin axis exists since plan 20261217 Phase 22.
7. F7 — Nothing tells a viewer which parts are physics and which are illustration. Root cause: the README's Limitations lists cover only the merger and lensing; `grep -c -i artistic README.md settings.py` returned 0 and 0.

## Decisions

- User, 2026-12-18: no backward compatibility anywhere in the project; it is unshared, so older configs and formats are never migrated.
- User, 2026-12-18, plan gate:
  - The work goes in this new plan; plans/20261217_blackHoleMerger_plan.md keeps its Phase 23 manual checks pending.
  - Keyframable settings: the full roadmap list. Camera extras (view pitch, field of view); sky rotation and exposure; disk look (temperature, brightness, opacity, opacity falloff, edge softness, Doppler strength, turbulence, turbulence detail, streak stretch); wave look (wave height, ripple falloff, sheet height, grid spacing, sheet radius, sheet and grid colors, sheet opacity); color (exposure, bloom strength and size). The new look settings this plan adds are keyframable too. One flag in settings.py decides which entries are keyable.
  - Not keyframable, per the roadmap: hole count and masses, separation, orbit phase, stage durations, show time, projection type, output size and format, quality settings, seeds and on/off switches.
  - Each keyable setting gets an Animate toggle. Set key stores the camera plus every animated setting at the current time. A setting that is not animated keeps one value for the whole show.
  - Circumbinary disk inner edge: the larger of the Disk inner radius setting and 2 times the starting separation. If needed, the outer edge moves out by the same amount, keeping the disk's width. The starting separation is used, so the edge stays put while the orbit shrinks, as a real disk left behind does. A readout shows the edges actually used. This replaces the validation rule that froze the preview.
  - Artistic extras, all in scope: accretion streams, stream impact hot spots, a lopsided cavity with a lump, a brightness color map mode, and jets as an optional setting.
  - Labeling: a README "Physics and artistic license" table lists every visual element, with equations and sources or marked Artistic with what it is fitted to. The tooltip of every artistic setting starts with "Artistic:". One Artistic extras switch turns them off for a physics-only render.
  - Mini disk look settings are separate per hole.
  - Every mini disk follows its Roche-lobe size while it fits and has faded out by the 6 M plunge start, since the inspiral outruns the gas there (Bowen et al. 2018).
  - Jets come from the merged hole only, along its spin axis (plus and minus Z). Jet power follows spin squared (Blandford-Znajek), so jets grow through the plunge as the spin fades in. A Jet flare setting adds an optional artistic flare at the merger; 0 turns it off.
  - Jets get relativistic Doppler beaming with a jet speed setting (default 0.9 c); 0 turns beaming off.
  - Jets may slow renders: rays march the jet volume properly. The 512 preview keeps its 10 fps target; production may take longer than 60 s with jets on.
- Established behavior, carried over from plans/20261217_blackHoleMerger_plan.md:
  - Keys interpolate on the Phase 17 monotone cubic through every key, with no overshoot.
  - Keys sit on frames, a project file holds its keys, and sequence manifests hash keyed values.
  - Each frame depends only on its show time, so frames render in any order and across machines.
  - The disk keeps orbiting the total mass, and the remnant spins about +Z.

## Constraints and out of scope

Keep one parameter schema in settings.py; main.py builds every control from it. Each new setting gets a type, unit, range, default and tooltip there. One JSON round-trip test covers the whole schema. No backward compatibility: the project is unshared, so older project files, keys and formats get no migration or loading support (user, 2026-12-18). The repository's own presets and test projects are rewritten in the new format instead. Preserve source media and existing renders. Use project-local dependencies.

Responsibilities stay where they are: trace.cu holds everything evaluated per integration step; merger.py holds everything that depends on physical time; timeline.py holds key interpolation; settings.py holds the schema and validation.

Out of scope: a volumetric (thick) disk; disk gas dynamics beyond the fitted illustrations; eccentric orbits; spin on the inspiralling holes; jets from the inspiralling holes; a curve editor or per-key easing; keyframing hole masses, separation or timing; motion blur; a fix for turbulence winding into rings (roadmap).

Audit each phase with its named checks. Record inputs, measurements and failures, and record manual evidence separately. The last step of every audit fills in that phase's Time tracking row with tools/sessionTime.py.

## Open questions

Resolve at the named implementation gate before editing that phase.

- Phase 1 — Color keys: interpolate in linear light (physically even blends) or in display sRGB (matches the color picker).
- Phase 1 — Integer keys (turbulence detail): round the interpolated value, or hold each key's value until the next key.
- Phase 2 — Where the Animate toggle sits (a small key button beside each control, or a checkbox column) and how animated settings show in the key list.
- Phase 4 — Mini disk defaults per hole: peak temperature and brightness relative to the circumbinary disk. The roadmap proposes hotter than the circumbinary disk, as in the reference.
- Phase 4 — Mini disks default: on or off for two-hole scenes (the roadmap proposes on).
- Phase 4 — The fade-out curve toward the plunge: how many M of separation before 6 M the fade starts.
- Phase 5 — Whether the Artistic extras switch also turns jets off, or only their artistic parts (the flare and the look settings) while the spin-squared jet power stays.
- Phase 6 — Stream shape: number of spiral turns, width, and brightness relative to the mini disks; whether streams carry turbulence.
- Phase 7 — Cavity eccentricity and lump strength defaults, and the lump's orbital period. Simulations give about 5 binary orbits (Shi et al. 2012; Noble et al. 2012); confirm the citation and value at the gate.
- Phase 8 — The color map's palette stops and how brightness maps onto them (a fixed range or relative to the frame).
- Phase 9 — Jet profile defaults: opening angle, length, brightness falloff along the jet, color, and the flare's shape and length.

## Time tracking

Purpose: compare estimated against actual working time per phase. Measured as in plans/20261217_blackHoleMerger_plan.md: agent time from `python tools/sessionTime.py <session.jsonl> <startIso> <endIso>` over the window from the implement command to the end of the audit; user time from question dialogs plus reported manual testing.

Estimates were made 2026-12-18 on the earlier plan's scale. Phases there took 20 to 50 percent of their estimates.

| Phase | Est. agent | Est. user | Est. total | Actual agent | Actual user | Actual total | Actual vs estimate |
|---|---|---|---|---|---|---|---|
| 1 Keyframe engine for any setting | 50 min | 5 min (gate) | 55 min | | | | |
| 2 Keyframe controls in the GUI | 45 min | 10 min (gate, look) | 55 min | | | | |
| 3 Circumbinary disk follows the separation | 25 min | 5 min (gate) | 30 min | | | | |
| 4 Mini disks | 70 min | 10 min (gate) | 80 min | | | | |
| 5 Physics and artistic license | 30 min | 5 min (gate) | 35 min | | | | |
| 6 Accretion streams and hot spots | 60 min | 10 min (gate, look) | 70 min | | | | |
| 7 Lopsided cavity and lump | 40 min | 10 min (gate, look) | 50 min | | | | |
| 8 Brightness color map | 30 min | 10 min (gate, look) | 40 min | | | | |
| 9 Jets | 80 min | 10 min (gate, look) | 90 min | | | | |
| 10 Look review | 10 min | 40 min (playback reviews) | 50 min | | | | |

## Phase 1 — Keyframe engine for any setting

- [ ] Edit — settings.py — Add a keyable flag to every schema entry named in the Decisions' keyframable list, and a function returning the keyable keys in schema order; no other entry is keyable. (F1)
- [ ] Edit — timeline.py — Replace the fixed camera key list with per-setting tracks: each key holds a time and values for any keyable settings. The Phase 17 monotone cubic interpolates every float track, with no value beyond its neighbouring keys. (F1)
- [ ] Edit — timeline.py — Interpolate color tracks and integer tracks by the rules chosen at the gate. (F1)
- [ ] Edit — timeline.py — Make applyKeys set every animated setting at a show time and leave unanimated settings unchanged. (F1)
- [ ] Edit — project.py — Store keys with per-setting values in the project file. (F1)
- [ ] Edit — presets/ and teset_moveInFromRight.bhmerger.json — Rewrite the keys in the new format with the same camera values. (F1)
- [ ] Edit — sequence.py — Hash keyed values for every animated setting, and leave an animated setting's static value out of the hash, as the camera's is today. (F1)
- [ ] Verification — tests/testTimeline.py — A key track on sheetOpacity from 0 at 0 s to 0.6 at 10 s gives 0 at 0 s, 0.6 at 10 s, values strictly between at 5 s, and 0.6 after 10 s. A color track returns the key colors exactly at keys. An integer track returns integers.
- [ ] Verification — tests/testTimeline.py — The four rewritten presets and teset_moveInFromRight.bhmerger.json give the same camera values at 0, 15, 30 and 60 s as before this phase, to 1e-9 (values recorded before the rewrite).
- [ ] Verification — tests/testResume.py — Changing one key value of an animated non-camera setting changes the sequence hash; changing that setting's static value while it is animated does not.

#### Audit log

_Not audited yet._

## Phase 2 — Keyframe controls in the GUI

- [ ] Edit — main.py — Give every keyable setting's control an Animate toggle, placed as chosen at the gate. (F1)
- [ ] Edit — main.py — Make Set key store the camera plus every animated setting at the current frame, replacing a key there, and update its tooltip to say so. (F1)
- [ ] Edit — main.py — Turning Animate off for a setting with keys asks before removing that setting's values from every key. (F1)
- [ ] Edit — main.py — Show in the key list which settings each key holds, as chosen at the gate. (F1)
- [ ] Edit — main.py — Count Animate changes and key changes as unsaved changes for the exit warning. (F1)
- [ ] Documentation — README.md — Timeline section: how to animate a setting, which settings can be animated, and how keys interpolate. (F1)
- [ ] Verification — offscreen GUI script under tests/ — Animate sheetOpacity, set 0 at frame 0 and 0.6 at frame 300, then scrub to frame 150. The sheetOpacity control shows a value strictly between 0 and 0.6, and the preview request carries that value.

#### Audit log

_Not audited yet._

## Phase 3 — Circumbinary disk follows the separation

- [ ] Edit — settings.py — Remove the validation rule at settings.py:543; separation alone no longer makes settings invalid. (F2)
- [ ] Edit — renderer.py — diskArguments uses inner edge = max(Disk inner radius, 2 × separation setting) and outer edge = max(Disk outer radius, that inner edge + (Disk outer radius − Disk inner radius)). (F2)
- [ ] Edit — settings.py — Add a read-only readout showing the inner and outer edges actually used, and the reason when they differ from the settings. (F2)
- [ ] Documentation — README.md — Binary section: the cavity rule, why it uses the starting separation (the disk decouples, Milosavljević & Phinney 2005), and the readout. (F2)
- [ ] Verification — tests/testDisk.py — Separation 144.5 M with the default 40 to 100 M disk validates with no errors and draws the disk from 289 to 349 M. Separation 20 M draws 40 to 100 M, pixel-identical to renders/phase22_default512.png within the existing tolerance.

#### Audit log

_Not audited yet._

## Phase 4 — Mini disks

- [ ] Edit — settings.py — Add a Mini disks switch (default chosen at the gate) and per-hole Mini disk temperature and brightness for the first and second hole, all keyable except the switch, with defaults chosen at the gate. (F3)
- [ ] Edit — merger.py — Supply each hole's mini disk per frame: inner edge 6 m_i (its innermost stable circular orbit); outer edge the Eggleton (1983) Roche-lobe radius r_L / a = 0.49 q^(2/3) / (0.6 q^(2/3) + ln(1 + q^(1/3))), q = m_i / m_other; a fade factor reaching 0 by the plunge start on the curve chosen at the gate. Nothing is drawn where the outer edge is inside the inner edge. (F3)
- [ ] Edit — trace.cu — At each disk-plane crossing, also test the distance to each hole against its mini disk edges and add its emission with the Phase 15 thin-disk profile, opacity falloff, edge softness and turbulence measured from that hole. (F3)
- [ ] Edit — trace.cu — When Disk texture is set (plans/20261218_diskTexture_plan.md), each mini disk carries it with the same mapping, measured from its hole: comoving angle about the hole for u, log of the distance over the mini disk's inner edge for v, the same repeats and mirrored tiles. (F3)
- [ ] Edit — trace.cu — Doppler shift for mini disk gas from its full velocity, Keplerian about the hole plus the hole's orbital velocity, against the photon direction. The gravitational redshift is taken from the summed field at the crossing. (F3)
- [ ] Documentation — README.md — Mini disks: equations, sources, the fade toward the plunge and its reason, per-hole settings. (F3)
- [ ] Verification — tests/testMiniDisk.py — For 36 and 29 solar masses at 20 M: inner edges 3.32 M and 2.68 M, outer edges 7.96 M and 7.21 M, each within 1 percent. Disappearance separations 8.35 M and 7.43 M within 1 percent. Fade 0 at the plunge start.
- [ ] Verification — tests/testMiniDisk.py — With Mini disks off, the default render matches the circumbinary-only render pixel for pixel.
- [ ] Verification — tests/testMiniDisk.py — In an edge-on view of the orbital plane, each mini disk's approaching side is brighter than its receding side. A ray toward the rear mini disk is deflected by the front hole by more than 0.1 degrees against the same ray with the front hole's mass removed.
- [ ] Verification — tests/benchmark.py — With mini disks on: preview 512 within 0.1 s and production 4096 within 60 s.

#### Audit log

_Not audited yet._

## Phase 5 — Physics and artistic license

- [ ] Edit — settings.py — Add the Artistic extras switch (default on) and an artistic flag on schema entries. Every artistic entry's tooltip starts with "Artistic:". (F7)
- [ ] Edit — renderer.py — With Artistic extras off, every element flagged artistic draws nothing, by the rule chosen at the gate for jets. (F7)
- [ ] Documentation — README.md — Add a "Physics and artistic license" section with a table listing every visual element in the binary scene: lensing, horizon and shadow, spin, inspiral, plunge, ringdown stretch, circumbinary disk, mini disks, Doppler and gravitational shifts, the wave sheet, and each extra from Phases 6 to 9. Each row gives the equation or rule and its source, or marks it Artistic with what it is fitted to. (F7)
- [ ] Verification — tests/testSettings.py — Every entry flagged artistic has a tooltip starting "Artistic:", and no other entry does.
- [ ] Verification — tests/testSettings.py — Every README table row names a setting key or kernel element that exists; the test reads the table from README.md.

#### Audit log

_Not audited yet._

## Phase 6 — Accretion streams and hot spots

- [ ] Edit — settings.py — Add Streams (switch) and stream brightness, plus the shape settings chosen at the gate; all artistic, and the look settings keyable. (F4)
- [ ] Edit — merger.py — Supply per frame two spiral stream paths from the circumbinary disk's inner edge to each mini disk's outer edge, rotating with the pair. Streams end when the mini disks fade out. (F4)
- [ ] Edit — trace.cu — Add stream emission where a ray crosses the orbital plane within a stream's width, lensed like the disks and drawn in front of what lies behind it by its opacity. (F4)
- [ ] Edit — trace.cu — Add a hot spot where each stream meets its mini disk, with a brightness setting (artistic, keyable). (F4)
- [ ] Documentation — README.md — Streams and hot spots in the Physics and artistic license table, fitted to the NASA SVS 4K still (d'Ascoli et al. 2018). (F4)
- [ ] Verification — tests/testStreams.py — Face-on view at 20 M: each stream's pixels connect the circumbinary disk's inner edge to its mini disk, with no gap wider than 2 percent of the image. With Streams off, the render matches the Phase 4 render pixel for pixel. Hot spots sit within 1 M of each mini disk's outer edge.
- [ ] Verification — tests/benchmark.py — With streams and hot spots on, preview and production targets met.

#### Audit log

_Not audited yet._

## Phase 7 — Lopsided cavity and lump

- [ ] Edit — settings.py — Add Cavity eccentricity and Lump strength (artistic, keyable, defaults chosen at the gate; 0 turns each off). (F4)
- [ ] Edit — merger.py — Supply the lump's angle per frame, orbiting at the period chosen at the gate. (F4)
- [ ] Edit — trace.cu — Make the circumbinary disk's inner edge an eccentric ellipse and add an angular brightness and opacity bump at the lump's angle. (F4)
- [ ] Documentation — README.md — Cavity and lump rows in the table, with the simulations they are fitted to. (F4)
- [ ] Verification — tests/testDisk.py — Face-on at eccentricity 0.2, the cavity's widest and narrowest radii differ by a factor of (1 + e) / (1 − e) within 2 percent. The lump side is brighter than the opposite side. At 0 and 0, the render matches Phase 6 pixel for pixel.

#### Audit log

_Not audited yet._

## Phase 8 — Brightness color map

- [ ] Edit — settings.py — Add a Disk color choice: blackbody (default) or brightness map (artistic). (F5)
- [ ] Edit — trace.cu — In brightness map mode, color every disk, stream and hot spot crossing from the palette chosen at the gate by its emitted brightness, in place of blackbody color. (F5)
- [ ] Documentation — README.md — The color map row in the table: it encodes brightness of optically thin gas like the NASA SVS still, not light the eye would see. (F5)
- [ ] Verification — tests/testColor.py — Palette endpoints and stops return their defined colors exactly. In blackbody mode the render matches Phase 7 pixel for pixel.

#### Audit log

_Not audited yet._

## Phase 9 — Jets

- [ ] Edit — settings.py — Add Jets (switch, default off), jet brightness, opening angle, length, jet speed (default 0.9 c), jet flare and color. The look settings are keyable; tooltips mark the look as artistic. (F6)
- [ ] Edit — merger.py — Supply jet power per frame proportional to remnant spin squared (Blandford-Znajek), times the flare envelope at the merger. Power is 0 when the spin is 0. (F6)
- [ ] Edit — trace.cu — March emission through both jet cones along each ray near the plus and minus Z axis of the remnant, with the profile chosen at the gate. The jets are lensed by the field the ray already follows. (F6)
- [ ] Edit — trace.cu — Doppler beaming: intensity scaled by the Doppler factor for the jet speed against the photon direction, so the approaching jet is brighter. Jet speed 0 gives equal jets. (F6)
- [ ] Documentation — README.md — Jet rows in the table: spin-squared power and beaming as physics, profile and flare as artistic. (F6)
- [ ] Verification — tests/testJets.py — Jet power is 0 during the inspiral, equals the jet brightness times spin squared after the merger with flare 0, and is symmetric for the two cones at jet speed 0. At 0.9 c, viewed 30 degrees from the axis, the brightness ratio of the approaching to the receding jet is within 2 percent of the Doppler-factor ratio. With Jets off, the render matches Phase 8 pixel for pixel.
- [ ] Verification — tests/benchmark.py — With jets on, the 512 preview is within 0.1 s. Production 4096 time is recorded, not required.

#### Audit log

_Not audited yet._

## Phase 10 — Look review

- [ ] Manual — teset_moveInFromRight.bhmerger.json with the wave sheet animated from opacity 0 at 30 s to 0.6 at 45 s: play the show in the GUI; the sheet fades in smoothly with no jumps.
- [ ] Manual — The merger preset with every extra on, then with Artistic extras off: play both; the physics-only version keeps the disks, lensing and spin and shows no streams, lump, hot spots, color map or jet flare.
- [ ] Manual — A wide-separation look (separation 150 M): play through the inspiral; mini disks, streams and the cavity look right to the user, and the preview never freezes.
- [ ] Manual — Jets on, camera 30 degrees off the spin axis: the approaching jet is visibly brighter, and the jets grow through the plunge.

#### Audit log

_Not audited yet._
