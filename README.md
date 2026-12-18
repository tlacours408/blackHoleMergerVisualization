# Black hole merger renderer

Physics-informed renderer for a black hole binary from inspiral through ringdown, producing fulldome masters and rectangular stills, sequences and videos.

![Two black holes inside a circumbinary disk](examples/binaryPerspective1920.jpg)

*Two black holes, seen from 65° above the disk, with the Milky Way lensed into a figure-eight around them. Yes, it looks like an owl.*

## Contents

- [Quick start](#quick-start)
- [Examples](#examples)
- [Repository layout](#repository-layout)
- [Setup](#setup)
	- [Render machines](#render-machines)
	- [GPU check](#gpu-check)
	- [Star map](#star-map)
- [Run the app](#run-the-app)
	- [Presets](#presets)
	- [Projections](#projections)
- [Physics and look](#accretion-disk)
	- [Accretion disk](#accretion-disk)
	- [Binary](#binary)
	- [Merger timing](#merger-timing)
	- [Gravitational waves](#gravitational-waves)
- [Rendering](#timeline-and-camera-keys)
	- [Timeline and camera keys](#timeline-and-camera-keys)
	- [Render a still](#render-a-still)
	- [Render a frame range](#render-a-frame-range) ([Recovery](#recovery), [Storage](#storage))
	- [Export video](#export-video)
- [Tests](#tests)

## Quick start

Needs Windows 10 or 11 and an NVIDIA GPU of the Turing generation or newer (RTX 20 series and up) with a current driver.

1. Download or clone this repository.
2. Double-click `launch.bat`. The first run sets everything up: it installs Python 3.14 with winget if it is missing, creates `.venv`, downloads the packages (about 1 GB), checks the GPU and adds a **Black Hole Merger** icon to the desktop. Press a key when setup says SUCCESS and the app opens.
3. From then on, double-click the desktop icon.

In the app, File > Presets loads a ready-made scene, the timeline plays the show, and Render range writes a frame sequence that Export video turns into an MP4.

## Examples

- [examples/moveInFromRight.mp4](examples/moveInFromRight.mp4): 75-second dome master (768 square) of a 50 and 18 solar mass pair drifting in from the right, merging and ringing down, re-encoded small for the repository.
- [examples/moveInFromRight_gravWaveField.mp4](examples/moveInFromRight_gravWaveField.mp4): the same show with the gravitational-wave sheet.
- [examples/presets1024.png](examples/presets1024.png): the four presets.
- [examples/ringdownLensing768.png](examples/ringdownLensing768.png): the merged hole from 40 M, with a secondary image of the Milky Way against the shadow's left edge (explained under Binary, "What lensing looks like").

Planned and deferred features: [docs/notes/roadmap.md](docs/notes/roadmap.md).

License: MIT, see [LICENSE](LICENSE). The star map in `sky/` is NASA public domain; credit under Star map. The example disk texture `textures/denimFabric.jpg` is "Denim Fabric" by Rob Tuytel from [Poly Haven](https://polyhaven.com/a/denim_fabric), CC0.

## Repository layout

- `src/`: the app (`main.py` is the GUI, `renderCli.py` the command line) and the CUDA kernel `trace.cu`.
- `tests/`: unit tests, the benchmark, and `tests/reference/` images the tests compare renders against.
- `presets/`, `sky/`, `textures/`: presets, the star map and disk textures. Relative asset paths resolve from the repository root.
- `projects/`: working scenes. `examples/`: small renders shown in this README. `renders/`: local output, not committed.
- `docs/notes/roadmap.md`: planned and deferred features; the rest of `docs/` is local only. `tools/`: helper scripts not used by the app.

## Setup

Requires Windows, Python 3.14 and an NVIDIA GPU with a current driver. No CUDA Toolkit or Visual Studio install is needed: the CUDA compiler (NVRTC) and runtime come from pip.

Tested on Python 3.14.6, RTX 5080 Laptop GPU (compute capability 12.0), driver 621.01.

From the project folder in PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Render machines

Any Windows 10 or 11 PC with an NVIDIA GPU of the Turing generation or newer (compute capability 7.5 and up: RTX 20 series and later, Quadro RTX and later) can render. The pinned CuPy build uses CUDA 13, which dropped Maxwell, Pascal and Volta cards. Install a current NVIDIA driver from the 580 branch or newer (CUDA 13 needs it; NVIDIA no longer lists a single Windows minimum). Tested drivers: 621.01 on the RTX 5080 Laptop GPU and 617.14 on an RTX 4070 Ti SUPER.

Measured with `tests\benchmark.py` on the RTX 4070 Ti SUPER (16 GB): preview 512 square 0.033 s, production 4096 square 1.58 s, oversized 9216 square in 2 tiles 7.6 s. A frame rendered there differs from the same frame rendered on the RTX 5080 Laptop GPU by at most 1 in 65535 in 16 of 262144 pixels, so machines can share one sequence.

Setup without typing:

1. Copy the app folder to the machine (everything except `.venv`, `__pycache__` and `renders`), for example to `D:\blackHoleMerger`.
2. Double-click `setup.bat`. It finds Python 3.14 or installs it with winget (one Windows permission prompt), creates `.venv` or reuses an existing one, installs `requirements.txt` (about 1 GB the first time) and runs the GPU check. It ends with SUCCESS or FAILURE and waits for a key. Run it again after copying a newer app version.
3. Double-click `launch.bat`.

To render a project made on another machine, copy the project file together with its sky image, keeping the same relative path between them (the sky path is stored relative to the project file). The `.venv` is never copied; each machine builds its own.

To split one sequence across machines, share an output folder (for example `D:\blackHoleMerger\renders` on one machine), open the same project on each machine, set each machine's timeline Range to a different part of the show (for example frames 0 to 599 on one and 600 to 1200 on the other) and press Render range into the shared folder on each. Each job checks the folder's `manifest.json`, so a machine whose project differs is refused instead of mixing frames; see Render a frame range below. The command line does the same with `--frames`.

## GPU check

```powershell
.\.venv\Scripts\python.exe src\gpuCheck.py
```

Compiles a small CUDA kernel, adds one million numbers on the GPU and compares the result with NumPy. Expected output ends with:

```text
SUCCESS: GPU kernel compiled and matched NumPy exactly.
```

On failure it prints `FAILURE:` with the error text and exits with code 1. Common causes: an outdated NVIDIA driver, or running outside `.venv`.

## Star map

The default sky is NASA SVS *Deep Star Maps 2020*, celestial coordinates, 4k:

- Page: https://science.nasa.gov/svs/deep-star-maps-2020 (formerly https://svs.gsfc.nasa.gov/4851)
- File: `starmap_2020_4k.exr`, 4096 by 2048, half-float OpenEXR, about 34 MB
- Direct link: https://assets.science.nasa.gov/content/dam/science/cds/svs/a000000/a004800/a004851/starmap_2020_4k.exr
- The repository includes it as `sky/starmap_2020_4k.exr` (the default `skyPath`). To fetch it again:

```powershell
New-Item -ItemType Directory -Force sky
Invoke-WebRequest https://assets.science.nasa.gov/content/dam/science/cds/svs/a000000/a004800/a004851/starmap_2020_4k.exr -OutFile sky\starmap_2020_4k.exr
```

A relative `skyPath` is resolved against the project folder, so renders find the star map from any working directory. If the file is missing, renders fall back to the labeled test sky and print a notice.

Usage: NASA SVS content is public domain unless otherwise noted. The page names no required credit line; use:

> Star map: NASA's Scientific Visualization Studio (Ernie Wright, USRA). Star data: ESA Hipparcos, Tycho-2 and Gaia DR2; USNO UCAC3.

Sharper versions (8k, 16k and up) are on the same page; set `skyPath` to use one.

## Run the app

Startup:

1. Complete Setup above once, so `.venv` exists.
2. Optionally download the star map (Star map above); without it the labeled test sky is used and the status bar says so.
3. Double-click `launch.bat`.

The left panel holds every setting; the preview on the right uses the "Preview quality" section, which is never saved. The preview width sets its size and its height keeps the output's width-to-height ratio. File > Export still renders one image at the Quality and Output settings, in the Output file type.

Number boxes: drag left or right to change (Shift fine, Ctrl coarse), or click and type.

Projects save as `.bhmerger.json`. The sky path is stored relative to the project file, so a folder holding the project and its sky can be copied to another machine and opened there.

Without a working GPU the app still opens: the status bar says why, the preview shows the sky without lensing and lensed export is disabled.

## Presets

File > Presets loads a demonstration scene as an untitled project, so Save asks for a new file and the preset itself is never overwritten. A preset sets the scene (camera and its keys, black holes, timing, disk, waves, sky and color); Projection, Quality, Output and View pitch stay as they are, so the same preset works for a dome master, a tilted theater or a 1920 x 1080 frame. The presets are ordinary project files in `presets/`; a project saved there appears in the menu under its file name the next time the app starts.

- **Isolated lensing**. One still black hole with no disk and no wave sheet, the camera 30 M away. Only the shadow, the photon ring and the lensed star field show, so this is the place to see how a hole bends the sky. Show time 0 s.
- **Binary motion**. The default pair (36 and 29 solar masses from 20 M) with the circumbinary disk, at 10 s into the 30 s inspiral. The camera keys make a slow quarter orbit across the inspiral (azimuth 0 to 90 degrees at 120 M, elevation 20 degrees).
- **Merger**. The same pair through the whole show: 30 s inspiral, 4 s plunge, 6 s ringdown. Show time 32 s is in the plunge. The camera orbits slowly from azimuth 0 to 120 degrees and pushes in from 120 M to 100 M by the plunge and to 60 M at the end of the ringdown.
- **Gravitational-wave sheet**. The pair without the disk over the rippled wave sheet, at 32 s. The camera is raised 30 to 35 degrees and drifts from azimuth -30 to 30 degrees while closing from 220 M to 180 M, so the spiral crests show across the sheet.

Render range on a preset renders its keyed camera; Play on the timeline previews it.

## Projections

All projections share the orbit camera: the view axis points at the target, tilted by view pitch and turned by roll.

- **Dome**: equidistant 180-degree fisheye, always square. The view axis is the dome zenith at the image center; the bottom edge is the theater front. Width and height are locked together, and the size preset sets both. Corners outside the circle are black or transparent (Dome exterior).
- **Perspective**: ordinary rectilinear camera. Field of view is the horizontal angle across the image width. The vertical angle follows from the aspect ratio, so changing only the height adds or removes sky at the top and bottom and never changes the horizontal extent.
- **Equirectangular**: the full 360 by 180 degree sphere, centered on the view axis, with camera up at the top row. Longitude runs -180 to 180 degrees left to right and latitude 90 to -90 top to bottom. Any width and height are allowed; sizes other than 2:1 stretch the pixels.

Outside dome mode, width and height are independent and the size preset sets the width only.

Output file types: PNG or TIFF at 8 or 16 bits per channel (default 16-bit PNG). TIFF uses lossless LZW compression. Transparent dome corners are written as an alpha channel in all four types. Images are display-ready: exposure, bloom and tone mapping (Color section) are applied, then the sRGB transfer curve, so files need no further conversion for screens, video encoders or dome media servers.

## Accretion disk

The disk is a thin glowing plane in the orbital plane, lensed by the holes, with Doppler beaming and gravitational redshift. Its look follows a thin accretion disk:

- **Temperature**. The gas fades to dark at the inner edge, where it stops being held in orbit, and is hottest just outside it, at 49/36 of the inner radius: T is proportional to r^-3/4 (1 - sqrt(r_in / r))^1/4. Farther out it cools roughly as r^-3/4 and shifts toward red. Temperature sets the hottest ring.
- **Opacity**. Disk opacity applies at the hottest ring. Cooler gas is clearer: local opacity is Disk opacity times (T / T_peak) to the power Opacity falloff (default 4; 0 gives one opacity everywhere). Glow scales with opacity, so see-through gas is also dimmer.
- **Outer edge**. Edge softness is the share of the disk width over which the outer edge fades out in glow and opacity (default 0.3; 0 is a hard edge).
- **Turbulence**. A streaky brightness pattern that orbits with the gas. Turbulence sets its strength, Turbulence detail the number of ever finer layers (default 5), and Streak stretch how many times longer the cells are along the orbit than across it (default 4). The seed picks the pattern.
- **Disk texture** (artistic license). Any PNG, JPG or TIFF image laid on the disk; empty means none. The repository includes `textures/denimFabric.jpg`, a CC0 denim. The image is wrapped around the ring: angle runs along its width, and log radius from the inner edge along its height. Disk texture repeats (even, default 8) sets how many tiles go around, and tile height follows so tiles keep the image's proportions at every radius. Tiles are mirrored, so neighbouring edges match and the ring closes without a seam. The texture orbits with the gas like the turbulence, so the faster inner disk shears it into a spiral over time. It multiplies the disk's light after the physics: the image is converted to linear light and scaled to an average brightness of 1, so the disk keeps its overall brightness and the image its hue. Lensing, Doppler beaming and gravitational redshift still shape the result, so the approaching side stays brighter. Opacity is unchanged. A missing texture file is an error, shown on the preview. Replacing the image under the same file name changes the sequence hash, so a resumed render never mixes the two.

Projects saved before these settings existed open with the defaults above. The disk is still a flat illustration of a thin disk, not a gas simulation: it has no thickness, and its density, cavity edge and turbulence are not computed from fluid dynamics.

## Binary

The Black hole section sets each hole's mass in solar masses and the starting separation in units of the total mass M. Black holes chooses two (the default) or one; one renders a single hole of the total mass at the origin, as before two holes existed. Orbit phase sets the first hole's starting angle; at the default 90 degrees the default camera sees the pair side by side.

New projects show the pair from 120 M with a circumbinary disk from 40 to 100 M.

Assumptions in `binary.py`:

- Units are geometric: G = c = total mass = 1, so sizes and times scale with the pair's total mass. The masses only set the mass ratio, the km label and later the real-time clock.
- The orbit is circular and Newtonian (Kepler's third law, angular frequency a^-1.5 for separation a). Both holes orbit the barycenter at the origin; each sits at the other's mass share of the separation, so the heavier hole is closer to the center.
- The default orbital plane is XY with the orbit counterclockwise seen from +Z.

Unit conversions use the IAU 2015 nominal solar mass parameter GM = 1.3271244e20 m^3/s^2: 1 M is 1.4766 km and 4.9255 microseconds per solar mass of the pair. For the default 36 and 29 solar masses at 20 M that is about 1,920 km.

Valid ranges:

| Setting | Range | Default |
|---|---|---|
| First mass, second mass | 0.1 to 1e11 solar masses, heavier at most 10 times the lighter | 36, 29 |
| Separation | 6 to 1000 M (6 M is where the holes plunge together) | 20 M |
| Orbit phase | -360 to 360 degrees | 90 |
| Disk inner radius with two holes | at least twice the separation | 40 M |

Mass ratio and separation in km are shown read-only and are not saved in project files.

Lensing (`trace.cu`, with the same field on the CPU in `kerrSchild.py`):

- Each hole adds its Kerr-Schild term to flat space: the inverse metric is g^ab = eta^ab - sum f l^a l^b, with f = 2 m r^3 / (r^4 + a^2 z^2) and l the hole's null vector (a = spin times m, spin about +Z). Rays follow Hamilton's equations for this metric with RK4.
- For one hole this is the exact Kerr spacetime (exact Schwarzschild without spin). With two holes the sum is approximate where both pull strongly, close to and between the holes; it is not a numerical-relativity spacetime. The superposition is of the inverse metric, which differs from superposing the metric only where two fields overlap strongly.
- Rays are traced backward from the camera. Backward tracing around spin a is forward tracing around spin -a (time reversal), so the kernel flips the spin and follows future-directed photons.
- Hole positions are frozen while each frame's rays are traced; light travel time across the system is ignored.
- A ray is captured inside a hole's outer horizon, r+ = m (1 + sqrt(1 - spin^2)) in Kerr-Schild radius, with m that hole's share of the total mass.
- The camera is a static observer: its view directions become photon momenta through its own frame in the summed metric, which is exact for one hole, spinning or not. Its axes follow the Kerr-Schild coordinate axes as closely as the metric allows (the symmetric square root of the spatial metric), a convention that turns the view slightly near a spinning hole: measured 1.9 degrees at 6 M from a hole of spin 0.9, 0.04 degrees at 30 M from the default remnant and 0.003 degrees at the default 120 M. A camera inside a static limit (about 2 M per unit mass; on a spinning hole's equator exactly 2 m) cannot hold still and is refused.
- The disk is circumbinary: Keplerian around the total mass at the barycenter, with Doppler shift from the photon's angular momentum where it crosses the disk. The inner edge must be at least twice the separation, the cavity the pair clears.

What lensing looks like, and why:

- Nothing in the renderer places a lensed image. Each pixel's light is traced back through the curved spacetime to where it came from, and the star map is read in that direction. Every lensing effect follows from that one rule.
- A patch of sky behind a hole is seen twice. Light passing the hole on the same side as the source forms the primary image, shifted slightly outward. Light that swings around the far side forms a secondary image on the opposite side of the hole: mirrored, squeezed into a thin arc and pressed against the shadow's edge. Example: in a frame of `projects/test_moveInFromRight.bhmerger.json` at 73.6 s (camera 40 M from the merged hole), the Milky Way runs down the right side of the hole, and a thin orange-brown arc hugs the shadow's left edge. Tracing those pixels shows the arc's light bent 37.8 degrees, arriving from within 11 degrees of the band on the right, which is bent only about 10 degrees.
- A source directly behind a hole is stretched into a full circle, the Einstein ring (tested in `tests/testSchwarzschild.py`, TestEinsteinRing).
- The black shadow is every direction whose light would have come from inside the horizon. Just outside it, light that circled the hole one or more times forms the thin bright photon ring, where the whole sky is compressed. That compression is the grey halo of smeared stars around the shadow. A spinning hole's shadow is shifted sideways and flattened on the side where light orbits with the spin (Bardeen 1973; tested in `tests/testKerr.py`).

Where the math lives, in the order a pixel goes through it:

1. `renderer.staticObserverDirections` turns each pixel's view direction into a photon momentum, using the camera's own frame in the metric from `kerrSchild.staticFrame`.
2. `trace.cu`, function `fieldDerivatives`, gives Hamilton's equations dx/dl = p - sum f s l and dp/dl = sum (1/2 s^2 grad f + f s grad(l) . p), with s = 1 + l . p. `nullMomentum` scales the start momentum to a light ray, and the kernel integrates with RK4 step by step. A ray that crosses a horizon is captured (the shadow); a ray that escapes records the direction its light arrived from.
3. `environment.sampleSky` reads the star map at each escape direction. Two pixels whose rays end in the same direction show the same stars, which is how double images and rings appear.

## Merger timing

`merger.py` shrinks the orbit by gravitational radiation, using the leading-order (Peters 1964) circular-orbit law:

- da/dt = -(64/5) nu / a^3, with nu = m1 m2 / M^2, so a(t)^4 = a0^4 - (256/5) nu t.
- The orbit angle advances at Kepler's a^-1.5, which gives angle(a) = angle0 + (a0^2.5 - a^2.5) / (32 nu).
- The inspiral ends at the 6 M handoff (the innermost stable circular orbit of the total mass), where the plunge takes over.

These formulas are accurate when the holes are far apart. Near 6 M the real inspiral runs faster than this law predicts.

Inspiral duration (Merger timing section) is how long the inspiral lasts in the show. Show time maps to physical time with one constant factor, so the orbits quicken toward the end as they do in nature. For the defaults (36 and 29 solar masses from 20 M), the inspiral takes 4.02 s in nature and 34.2 orbits; a 30 s show runs at 0.134 real seconds per show second. Read-only rows show the real duration, the time scale and the orbit count for the current settings.

After the inspiral come the plunge and the ringdown. All three are in units of the total mass M; seconds come only from the solar masses.

- **Plunge** (100 M of physical time, about one more orbit). The separation falls from 6 M to 0 along a cubic that starts at the inspiral's speed and ends at rest, while the orbit keeps the handoff angular velocity. The field's mass moves smoothly (smoothstep) from the two holes to one remnant at the barycenter, so the two shadows shrink into a growing central one.
- **Remnant** mass from the Barausse, Morozova and Rezzolla 2012 radiated-energy fit for non-spinning holes: E/M = (1 - sqrt(8/9)) nu + 4 nu^2 (4 x 0.04827 + sqrt(8/9) - 1). Equal masses radiate 4.83 percent.
- **Remnant spin** from the Rezzolla et al. 2008 fit: 2 sqrt(3) nu - 3.454 nu^2 + 2.353 nu^3, which gives 0.687 for equal masses. The remnant renders as a Kerr hole spinning about the orbit axis in the orbit's direction, so its shadow is shifted sideways and flattened on the side where light orbits with the spin. During the plunge its spin grows with its share of the mass (spin = weight x fitted spin), so the spin appears smoothly as the two holes become one.
- **Ringdown**. The remnant's field is stretched like a rotating bar, the shape of the l = m = 2 ringing mode. The bar lies along the line between the holes until they merge, then turns in the orbital plane at half the mode frequency while its 30 percent stretch decays. Both rates come from the non-spinning l = 2 mode of the remnant mass: oscillation 0.37367 / M_f, damping 0.08896 / M_f. The stage ends when the stretch has fallen to 1 percent, about 49 M for equal masses.

Plunge duration and ringdown duration are each stage's length in the show, with their own constant time scale: by default 4 s and 6 s of slow motion. After ringdown (default 0 s) adds show time at the end to watch the settled hole; time keeps running at the ringdown's pace through it, so the disk keeps turning, and the timeline, playback range, Render range and video include it. Show time (seconds from the start) picks the moment the preview and export render. Read-only rows show the stage at that moment, the remnant mass and the remnant spin as rendered at that moment beside its final value. Each frame depends only on its show time, so frames can render in any order. With one hole there is no merger.

Limitations:

- The plunge path, the mass blending and the stretched field are a smooth illustration joined to the inspiral. They are not a numerical-relativity spacetime.
- The stretch only changes how light bends: rays are bent and captured as if the remnant's Kerr field extended 1 + stretch times farther along the bar. The field is exact Kerr only once the stretch has decayed (1 percent of its start when the ringdown ends).
- Spin during the plunge is an illustration: in nature the orbit's angular momentum becomes the remnant's spin through a stage only numerical relativity can follow.
- The inspiralling holes do not spin, and the ringdown rates are those of a non-spinning remnant.
- The circumbinary disk keeps orbiting the original total mass. This is the better approximation for the ringdown: news of the merger reaches the 40 M inner edge only after about 40 M, and the gas then takes an orbit (about 250 M) to respond, while the ringdown lasts about 49 M.
- Recoil kicks and spin precession are not modeled.

## Gravitational waves

Turn on Wave sheet in the Gravitational waves group to draw a translucent grid sheet below the holes, rippled by the waves the binary sends out. The sheet is an illustration in the style of the familiar NASA and JPL merger art. Real gravitational waves do not bend a visible surface, and they do not deflect light enough to see; the ripple height here is exaggerated by choice.

- **Pattern**. Height follows the l = m = 2 quadrupole: two spiral arms, cos(2 Phi(t - r) - 2 phi), where Phi is the orbit angle at the retarded time t - r. Crests are half an orbital wavelength apart and move outward at the speed of light. The ripple grows as (r / r_o)^2 inside the larger hole's orbit radius r_o (at the starting separation) and falls off as (r_o / r)^p outside it, where p is Ripple falloff.
- **Through the merger**. The sheet shows the waves' history: each radius r shows what the pair emitted a time r ago, before the start included. In the inspiral the waves chirp: crests tighten as the orbit speeds up, and the ripple grows as strain does, as 6 M / separation. Through the plunge the height holds at its peak and the pattern turns with the holes. In the ringdown the pattern turns at half the remnant's l = m = 2 mode frequency (oscillation 0.37367 / M_f), so the waves ring at the mode frequency, and the height decays at its damping rate (0.08896 / M_f). The last ripples keep travelling outward after the merger.
- **Settings**. Wave height is the ripple height in M at the merger peak (default 10, up to 50); earlier ripples are smaller, 0.3 times it from the default 20 M start. Ripple falloff p (default 0, range 0 to 1) sets how fast ripples shrink away from the holes: 0 keeps full height to the sheet edge, like the JPL art; 0.5 keeps about a fifth at 300 M; 1 is the real 1/r fall, which leaves the far sheet nearly flat (at 300 M under 4 percent of the height at the orbit). Sheet height places the sheet's rest plane on the Z axis (default -15 M, below the orbital plane). Grid spacing (default 10 M) and sheet radius (default 600 M) set the grid and the sheet's edge. Sheet color, grid color and sheet opacity (default teal #0b3d4a, cyan #5fd3e0, 60 percent) take #rrggbb text or the Pick... button.
- **Rendering**. Rays bent by the holes cross the sheet where they cross it, so the grid near the holes is lensed. Each crossing is lit by a fixed light with two-sided shading and dims whatever lies behind it by the sheet opacity; a ray bent back through the sheet sees it again.

Limitations:

- The waveform is stitched from the inspiral's leading-order chirp, a held plunge and the ringdown mode. It is not a numerical-relativity waveform; real waves peak at the merger rather than holding through the plunge.
- With one hole the sheet is flat.
- The sheet adds no lensing of its own and casts no shadow.
- Below Ripple falloff 1 the far ripples are taller than real waves would be, relative to the near ones; this is for visibility.

## Timeline and camera keys

The bar under the preview moves through the show in frames at the Frame rate setting (Output section, default 30 fps, any positive rate with no upper limit). Frame 0 is the start; the last frame is the end of the ringdown, so the default 40 s show at 30 fps runs from frame 0 to 1200. Drag the slider or type a frame to scrub; the arrow buttons step one frame. Scrubbing sets Show time, which keeps 6 decimals, so frames stay distinct below 1,000,000 fps.

- **Range and playback**. Range picks the first and last frame to play; it starts as the whole show and follows the show's end until changed. The range is not saved in the project. Play runs the range in real time from the wall clock: when the preview cannot render a frame in time, the frames in between are skipped, so 10 seconds of show takes 10 seconds to play. Playback stops on the range's last frame.
- **Camera keys**. Set key stores the camera azimuth, elevation, roll, distance and target X, Y and Z at the current frame, replacing a key already there. The camera follows a smooth curve through the keys that never goes past a key value, and holds the first and last key's values before and after them. Azimuth is used as written, so keys at 0 and 720 degrees make two orbits (azimuth accepts plus or minus 36000). While keys exist, camera edits without Set key last only until the frame changes. Delete key removes the key at the current frame; the key list jumps to a key. Keys are saved in the project file; files saved before keys existed open with none. View pitch and all other settings are not keyed.

## Render a still

```powershell
.\.venv\Scripts\python.exe src\renderCli.py --out renders\still.png
.\.venv\Scripts\python.exe src\renderCli.py --settings mySettings.json --out renders\still.png
```

The settings file is JSON holding only the values to change; every other setting uses its default from settings.py. The `--out` extension must match `outputFormat` (`.png`, or `.tif`/`.tiff`). Example: `{"skyPath": "", "viewPitch": 30}` renders the labeled test sky with the target 30 degrees toward the dome front. `--project scene.bhmerger.json` renders a saved project instead, with its camera keys applied at its show time.

## Render a frame range

Render range (File menu, Ctrl+R, or the button under the preview) asks for a folder and renders the timeline Range at the production quality, size and file type. Frames are named `frame_` plus the 6-digit timeline frame number, so `frame_000000.tif` is the show start and `frame_000300.tif` is 10 s at 30 fps. Each frame is written as `frame_000300.partial.tif` and renamed when complete. The bar under the preview shows the frame, frames done, elapsed time, time left and GPU memory. Pause and Cancel act after the frame being rendered; finished frames stay.

The folder's `manifest.json` holds a hash of every setting except Show time and sky path (with camera keys, the keyed camera settings are left out too, since the keys decide them), the camera keys, and the sky file's content. Numbers count at the 4 decimals the GUI shows. Rendering into the same folder again with the same hash skips frames already there, so a cancelled or crashed job resumes. Other outcomes:

- Settings changed since the manifest was written: the GUI offers Overwrite (re-render the range; frames outside it stay and the status line counts them) or New folder (`frames-2`, `frames-3`, ...). The command line refuses.
- Frame files but no manifest: refused, so renders it cannot check are never replaced.
- A keyed camera that puts any frame of the range inside a horizon or static limit: refused before anything is written.

Several machines can split one sequence. Copy the project folder (and its sky file) to each, then render different ranges into one shared folder. Each job creates the manifest only if it is absent and refuses a folder whose hash differs:

```powershell
.\.venv\Scripts\python.exe src\renderCli.py --project scene.bhmerger.json --frames 0-599 --out \\server\renders\scene
.\.venv\Scripts\python.exe src\renderCli.py --project scene.bhmerger.json --frames 600-1200 --out \\server\renders\scene
```

### Recovery

- After a crash, power cut or Cancel, render the same range into the same folder with the same project. Finished frames are skipped; the frame that was cut off exists only as `frame_NNNNNN.partial.*` and is rendered again, replacing it.
- A `.partial` file never counts as a finished frame and can be deleted by hand once no job is running. A `manifest.json.<number>.tmp` file is a manifest write that was cut off and can be deleted the same way.
- Frames rendered on a machine whose GPU, driver or app version differs from the others are accepted when the hash matches; the hash covers settings and inputs, not the software.

### Storage

Measured on the default scene as a 4096 square dome:

| Output | Per frame | 60 s at 30 fps (1800 frames) |
|---|---|---|
| tiff16 | 85 to 89 MB | about 160 GB |
| png16 | about 65 MB | about 117 GB |
| tiff8 | about 17 MB | about 31 GB |
| H.264 video (from those frames) | | about 290 MB |

Size grows with the square of the width: a 2048 dome needs about a quarter of these, an 8192 dome about four times. Busier frames (disk turbulence, wave grid, the merger) compress less than this inspiral-start scene. On the RTX 5080 Laptop the 30 png16 frames took 136 s to render and write, and the video took 2.8 s to encode.

## Export video

Export video (File menu, Ctrl+Shift+E, or the button under the preview) asks for a finished sequence folder and a file name, then encodes the frames to an H.264 MP4 for review. The frame rate, size and file type come from the folder's `manifest.json`, so a folder split-rendered on several machines exports the same way. The video starts at the folder's first frame and runs to its last; the bar shows frames encoded, and Cancel stops the encode. The file is written as `name.partial.mp4` and renamed when complete.

FFmpeg comes from the `imageio-ffmpeg` package that setup.bat installs, so no separate FFmpeg install is needed. To use another build, set the `IMAGEIO_FFMPEG_EXE` environment variable to its `ffmpeg.exe`.

Limits:

- One format, fixed quality: libx264, CRF 18, preset medium, 8-bit 4:2:0. It is a review copy, not a master; keep the frames as the master.
- Refused: a folder with missing frame numbers between its first and last frame (the message lists the first missing ones), an odd width or height (4:2:0 needs even sizes), and a folder without a sequence `manifest.json`.
- Transparent dome corners become black; H.264 has no alpha.
- 16-bit frames are reduced to 8 bits, so very dark gradients can band.
- Many hardware decoders stop at 4096 x 2304. A 4096 square dome encodes, but some players and media servers will not play it; an 8192 dome is beyond H.264's level limits and plays almost nowhere.
- No audio.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -p "test*.py" -v
```

GPU benchmark (512 preview and 4096 production against the speed targets):

```powershell
.\.venv\Scripts\python.exe tests\benchmark.py
```
