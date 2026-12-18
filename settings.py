"""Single parameter schema for GUI, project files and rendering.

Each entry: key, group, type, unit, min, max, default, choices, tooltip.
Numeric entries also carry 'step': the change per arrow click, wheel notch or drag step.
Quality entries also carry 'preview': the value the live preview uses instead. Preview
values are never written to project files.
Distances are in units of total mass M (G = c = M = 1). Angles are degrees.
"""
import copy
import math
import os
import re

import binary
import kerrSchild
import merger

# Output file types: accepted extensions (first is the default) and bits per channel. The outputFormat setting chooses one by key
outputFormats = {
	'png16': {'extensions': ['.png'], 'bits': 16},
	'png8': {'extensions': ['.png'], 'bits': 8},
	'tiff16': {'extensions': ['.tif', '.tiff'], 'bits': 16},
	'tiff8': {'extensions': ['.tif', '.tiff'], 'bits': 8}
}

# Shared by both mass entries so the stated limit follows binary.maxMassRatio
massTooltip = 'Sizes are in units of the total mass, so the masses set the real-time clock, the km label and how unequal the pair is. The heavier hole may be at most ' + str(int(binary.maxMassRatio)) + ' times the lighter.'

# Smallest frame rate accepted; frame rates have no upper limit
minFrameRate = 0.001

# Color entries are '#rrggbb' text
colorPattern = re.compile('#[0-9a-fA-F]{6}')

# Decimal places the GUI edits numbers at; sequence hashes round to it so a project hashes the same in the GUI and on the command line
floatDecimals = 4

# Width presets offered next to the width and height fields; any other size can be typed
sizePresets = [256, 512, 1024, 2048, 4096, 8192]

schema = [
	{
		'key': 'cameraDistance', 'group': 'camera', 'type': 'float', 'unit': 'M',
		'min': 0.5, 'max': 100000.0, 'default': 120.0, 'choices': None, 'step': 1.0,
		'tooltip': 'How far the camera is from the target, in units of the total black hole mass.'
	},
	{
		'key': 'cameraAzimuth', 'group': 'camera', 'type': 'float', 'unit': 'deg',
		'min': -36000.0, 'max': 36000.0, 'default': 0.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Camera position around the target, measured in the orbital plane from the +X axis toward +Y. Values past 360 count whole turns, so camera keys at 0 and 720 make two orbits.'
	},
	{
		'key': 'cameraElevation', 'group': 'camera', 'type': 'float', 'unit': 'deg',
		'min': -90.0, 'max': 90.0, 'default': 15.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Camera height above the orbital plane. 90 looks straight down on the orbit; -90 looks straight up.'
	},
	{
		'key': 'cameraRoll', 'group': 'camera', 'type': 'float', 'unit': 'deg',
		'min': -180.0, 'max': 180.0, 'default': 0.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Spins the view around the line from the camera to the target.'
	},
	{
		'key': 'viewPitch', 'group': 'camera', 'type': 'float', 'unit': 'deg',
		'min': -90.0, 'max': 90.0, 'default': 0.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Aims the view above the target. At 0 the target is at the dome zenith; at 45 it sits 45 degrees up at the dome front.'
	},
	{
		'key': 'targetX', 'group': 'camera', 'type': 'float', 'unit': 'M',
		'min': -100000.0, 'max': 100000.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'X position of the point the camera orbits and looks at.'
	},
	{
		'key': 'targetY', 'group': 'camera', 'type': 'float', 'unit': 'M',
		'min': -100000.0, 'max': 100000.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Y position of the point the camera orbits and looks at.'
	},
	{
		'key': 'targetZ', 'group': 'camera', 'type': 'float', 'unit': 'M',
		'min': -100000.0, 'max': 100000.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Z (up) position of the point the camera orbits and looks at.'
	},
	{
		'key': 'projection', 'group': 'projection', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'dome', 'choices': ['dome', 'perspective', 'equirectangular'],
		'tooltip': 'Image projection. Dome: equidistant 180-degree fisheye, square, theater front at the bottom edge. Perspective: ordinary camera view. Equirectangular: the full 360 by 180 degree sphere centered on the view direction.'
	},
	{
		'key': 'fieldOfView', 'group': 'projection', 'type': 'float', 'unit': 'deg',
		'min': 1.0, 'max': 179.0, 'default': 60.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Perspective only: the angle across the image width. The vertical angle follows from the width-to-height ratio, so changing only the height crops or extends the top and bottom.'
	},
	{
		'key': 'domeExterior', 'group': 'projection', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'black', 'choices': ['black', 'transparent'],
		'tooltip': 'Dome only: what fills the corners outside the dome circle, opaque black or transparent for compositing.'
	},
	{
		'key': 'skyPath', 'group': 'sky', 'type': 'path', 'unit': '',
		'min': None, 'max': None, 'default': 'sky/starmap_2020_4k.exr', 'choices': None,
		'tooltip': 'Equirectangular sky image (EXR, PNG, TIFF or JPG). Leave empty to use the labeled test sky.'
	},
	{
		'key': 'skyRotation', 'group': 'sky', 'type': 'float', 'unit': 'deg',
		'min': -360.0, 'max': 360.0, 'default': 0.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Turns the sky around the vertical (Z) axis.'
	},
	{
		'key': 'skyExposure', 'group': 'sky', 'type': 'float', 'unit': 'stops',
		'min': -10.0, 'max': 10.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Sky brightness in photographic stops. Each +1 doubles brightness.'
	},
	{
		'key': 'blackHoleEnabled', 'group': 'blackHole', 'type': 'bool', 'unit': '',
		'min': None, 'max': None, 'default': True, 'choices': None,
		'tooltip': 'Bend light around the black holes. Off renders the plain sky.'
	},
	{
		'key': 'blackHoles', 'group': 'blackHole', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'two', 'choices': ['two', 'one'],
		'tooltip': 'Two: the orbiting pair set by the masses and separation below. One: a single hole of the total mass at the origin.'
	},
	{
		'key': 'firstMass', 'group': 'blackHole', 'type': 'float', 'unit': 'solar masses',
		'min': 0.1, 'max': 100000000000.0, 'default': 36.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Mass of the first black hole. ' + massTooltip
	},
	{
		'key': 'secondMass', 'group': 'blackHole', 'type': 'float', 'unit': 'solar masses',
		'min': 0.1, 'max': 100000000000.0, 'default': 29.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Mass of the second black hole. ' + massTooltip
	},
	{
		'key': 'separation', 'group': 'blackHole', 'type': 'float', 'unit': 'M',
		'min': merger.handoffSeparation, 'max': 1000.0, 'default': 20.0, 'choices': None, 'step': 0.5,
		'tooltip': 'Starting distance between the two holes, in units of the total mass. The orbit shrinks from here; at 6 M the holes plunge together. The disk inner edge must be at least twice this.'
	},
	{
		'key': 'orbitPhase', 'group': 'blackHole', 'type': 'float', 'unit': 'deg',
		'min': -360.0, 'max': 360.0, 'default': 90.0, 'choices': None, 'step': 5.0,
		'tooltip': 'Starting angle of the first hole around the center, from the +X axis toward +Y. At 90 the default camera sees the holes side by side; at 0 they line up one behind the other.'
	},
	{
		'key': 'inspiralDuration', 'group': 'merger', 'type': 'float', 'unit': 's',
		'min': 0.1, 'max': 1000000.0, 'default': 30.0, 'choices': None, 'step': 1.0,
		'tooltip': 'How long the inspiral lasts in the finished show, from the starting separation to the plunge at 6 M. Time runs at one constant speed-up, so the orbits quicken toward the end as in nature.'
	},
	{
		'key': 'plungeDuration', 'group': 'merger', 'type': 'float', 'unit': 's',
		'min': 0.1, 'max': 1000000.0, 'default': 4.0, 'choices': None, 'step': 0.5,
		'tooltip': 'How long the plunge lasts in the show: the last orbit from 6 M until the holes meet and merge into one.'
	},
	{
		'key': 'ringdownDuration', 'group': 'merger', 'type': 'float', 'unit': 's',
		'min': 0.1, 'max': 1000000.0, 'default': 6.0, 'choices': None, 'step': 0.5,
		'tooltip': 'How long the ringdown lasts in the show: the merged hole starts stretched and rings itself round.'
	},
	{
		'key': 'afterRingdown', 'group': 'merger', 'type': 'float', 'unit': 's',
		'min': 0.0, 'max': 1000000.0, 'default': 0.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Extra show time after the ringdown to look at the settled hole. Time keeps running at the ringdown\'s pace, so the disk keeps turning. 0 ends the show when the ringdown ends.'
	},
	{
		'key': 'showTime', 'group': 'merger', 'type': 'float', 'unit': 's',
		'min': 0.0, 'max': 10000000.0, 'default': 0.0, 'choices': None, 'step': 0.5,
		'tooltip': 'The moment of the show to preview and export, in seconds from the start. The inspiral, plunge and ringdown durations above set when each stage begins.'
	},
	{
		'key': 'diskEnabled', 'group': 'disk', 'type': 'bool', 'unit': '',
		'min': None, 'max': None, 'default': True, 'choices': None,
		'tooltip': 'Show a thin glowing accretion disk in the orbital (XY) plane. Needs the black hole and a GPU.'
	},
	{
		'key': 'diskInnerRadius', 'group': 'disk', 'type': 'float', 'unit': 'M',
		'min': 3.5, 'max': 1000.0, 'default': 40.0, 'choices': None, 'step': 0.5,
		'tooltip': 'Inner edge of the disk. With two holes it must be at least twice the separation: the pair clears a cavity that wide. With one hole 6 M is the innermost stable circular orbit; gas inside it falls in instead of glowing.'
	},
	{
		'key': 'diskOuterRadius', 'group': 'disk', 'type': 'float', 'unit': 'M',
		'min': 4.0, 'max': 10000.0, 'default': 100.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Outer edge of the disk. Must be larger than the inner edge.'
	},
	{
		'key': 'diskTemperature', 'group': 'disk', 'type': 'float', 'unit': 'K',
		'min': 1000.0, 'max': 100000.0, 'default': 4500.0, 'choices': None, 'step': 100.0,
		'tooltip': 'Color temperature of the hottest ring, just outside the inner edge. Like a real thin disk, the gas fades to dark at the inner edge and cools outward roughly as r^-3/4, shifting toward red. About 4500 K is gold-orange, 6500 K white, 10000 K and up blue-white.'
	},
	{
		'key': 'diskBrightness', 'group': 'disk', 'type': 'float', 'unit': 'stops',
		'min': -10.0, 'max': 10.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Overall disk brightness in photographic stops. Each +1 doubles it. Does not change color.'
	},
	{
		'key': 'diskOpacity', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 1.0, 'choices': None, 'step': 0.05,
		'tooltip': 'Opacity of the hottest ring. 1 hides what is behind it there. Lower values make glowing see-through gas, so stars and the far side of the disk show through. Cooler gas is clearer, by Opacity falloff.'
	},
	{
		'key': 'diskOpacityFalloff', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 8.0, 'default': 4.0, 'choices': None, 'step': 0.5,
		'tooltip': 'How fast the gas turns see-through as it cools: opacity is Disk opacity times (temperature / peak temperature) to this power. 0 is the same opacity everywhere; 4 makes dim gas as clear as it is dim.'
	},
	{
		'key': 'diskEdgeSoftness', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 0.3, 'choices': None, 'step': 0.05,
		'tooltip': 'Share of the disk width over which the outer edge fades out, in brightness and opacity. 0 is a hard edge; 0.3 fades the outer 30 percent.'
	},
	{
		'key': 'dopplerStrength', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 1.0, 'choices': None, 'step': 0.05,
		'tooltip': 'Doppler shift and beaming from the orbiting gas: 1 is physical (the side moving toward the camera is much brighter and bluer), 0 turns it off. Gravitational redshift always applies.'
	},
	{
		'key': 'diskRotation', 'group': 'disk', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'counterclockwise', 'choices': ['counterclockwise', 'clockwise'],
		'tooltip': 'Direction the disk orbits, as seen from above (+Z). Reversing it swaps the bright and dim sides.'
	},
	{
		'key': 'diskTurbulence', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 0.5, 'choices': None, 'step': 0.05,
		'tooltip': 'Strength of the streaky brightness pattern in the gas. 0 is a smooth disk. The pattern orbits with the gas, so inner parts sweep ahead of outer parts over time.'
	},
	{
		'key': 'diskTurbulenceDetail', 'group': 'disk', 'type': 'int', 'unit': 'octaves',
		'min': 1, 'max': 8, 'default': 5, 'choices': None, 'step': 1,
		'tooltip': 'Layers of ever finer turbulence, each half the size of the last. More layers add fine wisps; 1 is only the coarsest blotches.'
	},
	{
		'key': 'diskStreakStretch', 'group': 'disk', 'type': 'float', 'unit': '',
		'min': 1.0, 'max': 16.0, 'default': 4.0, 'choices': None, 'step': 0.5,
		'tooltip': 'How many times longer the turbulence cells are along the orbit than across it. 1 gives round blotches; higher values give thin streaks like sheared gas lanes.'
	},
	{
		'key': 'diskSeed', 'group': 'disk', 'type': 'int', 'unit': '',
		'min': 0, 'max': 999999, 'default': 1, 'choices': None, 'step': 1,
		'tooltip': 'Picks a different turbulence pattern. The same seed always gives the same pattern.'
	},
	{
		'key': 'diskTexturePath', 'group': 'disk', 'type': 'path', 'unit': '',
		'min': None, 'max': None, 'default': '', 'choices': None,
		'tooltip': 'Image (PNG, JPG or TIFF) laid on the disk: wrapped around the ring in mirrored tiles, orbiting with the gas and multiplied into its light, so lensing, beaming and redshift still apply. Artistic license. Leave empty for no texture.'
	},
	{
		'key': 'diskTextureRepeats', 'group': 'disk', 'type': 'int', 'unit': '',
		'min': 2, 'max': 64, 'default': 8, 'choices': None, 'step': 2,
		'tooltip': 'How many tiles of the disk texture go around the ring. Must be even, so the mirrored tiles close. Tile height follows from the image proportions.'
	},
	{
		'key': 'waveSheetEnabled', 'group': 'waves', 'type': 'bool', 'unit': '',
		'min': None, 'max': None, 'default': False, 'choices': None,
		'tooltip': 'Show a grid sheet rippled by the gravitational waves from the orbiting pair. It is an illustration of the wave pattern with exaggerated height, not light anyone could see. Needs a GPU.'
	},
	{
		'key': 'waveHeight', 'group': 'waves', 'type': 'float', 'unit': 'M',
		'min': 0.0, 'max': 50.0, 'default': 10.0, 'choices': None, 'step': 0.5,
		'tooltip': 'How far the ripples lift and lower the sheet at the orbit at the merger peak, hugely exaggerated so the waves can be seen. Earlier ripples are smaller; farther out they fade by Ripple falloff.'
	},
	{
		'key': 'waveFalloff', 'group': 'waves', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'How fast ripples shrink away from the holes: height times (orbit radius / distance) to this power. 0, the default, keeps full height to the sheet edge like the familiar JPL art; 0.5 fades them outward; 1 is the real 1 / distance fall, which leaves far ripples nearly flat.'
	},
	{
		'key': 'sheetHeight', 'group': 'waves', 'type': 'float', 'unit': 'M',
		'min': -10000.0, 'max': 10000.0, 'default': -15.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Height of the flat sheet relative to the orbital plane. Below 0 it hangs under the holes and disk.'
	},
	{
		'key': 'gridSpacing', 'group': 'waves', 'type': 'float', 'unit': 'M',
		'min': 0.5, 'max': 10000.0, 'default': 10.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Distance between grid lines on the sheet.'
	},
	{
		'key': 'sheetRadius', 'group': 'waves', 'type': 'float', 'unit': 'M',
		'min': 1.0, 'max': 100000.0, 'default': 600.0, 'choices': None, 'step': 10.0,
		'tooltip': 'How far the sheet reaches from the center. One wavelength of the waves is about 281 M at a 20 M separation and 46 M just before the plunge.'
	},
	{
		'key': 'sheetColor', 'group': 'waves', 'type': 'color', 'unit': '',
		'min': None, 'max': None, 'default': '#0b3d4a', 'choices': None,
		'tooltip': 'Fill color of the sheet between the grid lines, as #rrggbb.'
	},
	{
		'key': 'gridColor', 'group': 'waves', 'type': 'color', 'unit': '',
		'min': None, 'max': None, 'default': '#5fd3e0', 'choices': None,
		'tooltip': 'Color of the grid lines, as #rrggbb.'
	},
	{
		'key': 'sheetOpacity', 'group': 'waves', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 1.0, 'default': 0.6, 'choices': None, 'step': 0.05,
		'tooltip': '1 hides everything behind the sheet; lower values let stars, holes and disk show through.'
	},
	{
		'key': 'exposure', 'group': 'color', 'type': 'float', 'unit': 'stops',
		'min': -10.0, 'max': 10.0, 'default': 0.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Brightness of the whole image in photographic stops, applied before bloom and tone mapping. Each +1 doubles it.'
	},
	{
		'key': 'toneMapping', 'group': 'color', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'filmic', 'choices': ['filmic', 'reinhard', 'clip'],
		'tooltip': 'How light brighter than white is rolled off. Filmic: smooth film-like highlights and gentle contrast. Reinhard: softer, keeps colors closest to the raw render. Clip: cut off flat at white.'
	},
	{
		'key': 'bloomStrength', 'group': 'color', 'type': 'float', 'unit': '',
		'min': 0.0, 'max': 2.0, 'default': 0.15, 'choices': None, 'step': 0.05,
		'tooltip': 'Soft glow around light brighter than white, like a camera lens. 0 turns it off.'
	},
	{
		'key': 'bloomSize', 'group': 'color', 'type': 'float', 'unit': '% width',
		'min': 0.1, 'max': 10.0, 'default': 1.0, 'choices': None, 'step': 0.1,
		'tooltip': 'Size of the glow as a percent of the image width, so previews and full-size exports look the same.'
	},
	{
		'key': 'integrationTolerance', 'group': 'quality', 'type': 'float', 'unit': '',
		'min': 0.001, 'max': 0.1, 'default': 0.01, 'choices': None, 'step': 0.001,
		'tooltip': 'Ray step size as a fraction of distance from the hole. Smaller is more accurate and slower.'
	},
	{
		'key': 'maxSteps', 'group': 'quality', 'type': 'int', 'unit': 'steps',
		'min': 100, 'max': 1000000, 'default': 5000, 'choices': None, 'step': 100, 'preview': 2000,
		'tooltip': 'Most integration steps per ray. Rays still circling the hole at this limit render black.'
	},
	{
		'key': 'samplesPerPixel', 'group': 'quality', 'type': 'int', 'unit': 'samples',
		'min': 1, 'max': 256, 'default': 16, 'choices': None, 'step': 1, 'preview': 4,
		'tooltip': 'Rays averaged per pixel. More samples smooth the thin photon ring and star edges.'
	},
	{
		'key': 'outputWidth', 'group': 'output', 'type': 'int', 'unit': 'px',
		'min': 16, 'max': 65536, 'default': 512, 'choices': None, 'step': 64, 'preview': 512,
		'tooltip': 'Output image width in pixels. Dome images are square, so the height follows the width.'
	},
	{
		'key': 'outputHeight', 'group': 'output', 'type': 'int', 'unit': 'px',
		'min': 16, 'max': 65536, 'default': 512, 'choices': None, 'step': 64,
		'tooltip': 'Output image height in pixels. Dome images are square, so the width follows the height.'
	},
	{
		'key': 'outputFormat', 'group': 'output', 'type': 'choice', 'unit': '',
		'min': None, 'max': None, 'default': 'png16', 'choices': list(outputFormats.keys()),
		'tooltip': 'File type and bits per color channel. 16-bit avoids banding in dark gradients. TIFF uses lossless LZW compression. Transparent dome corners are saved as alpha in every type.'
	},
	{
		'key': 'frameRate', 'group': 'output', 'type': 'float', 'unit': 'fps',
		'min': minFrameRate, 'max': None, 'default': 30.0, 'choices': None, 'step': 1.0,
		'tooltip': 'Frames per show second for scrubbing, playback and frame ranges. Any positive rate; there is no upper limit.'
	}
]



def massRatioText(values):
	return '{:.2f} to 1'.format(binary.massRatio(values['firstMass'], values['secondMass']))


def separationKmText(values):
	totalMass = values['firstMass'] + values['secondMass']
	return '{:,.0f} km'.format(values['separation'] * binary.metersPerMass(totalMass) / 1000.0)


def realInspiralText(values):
	return merger.readableDuration(merger.physicalSeconds(values))


def timeScaleText(values):
	return '{:.3g} real s per show s'.format(merger.physicalSeconds(values) / values['inspiralDuration'])


def inspiralOrbitsText(values):
	nu = merger.symmetricMassRatio(values['firstMass'], values['secondMass'])
	turns = merger.orbitAngleAt(values['separation'], nu, merger.inspiralTime(values)) / (2.0 * math.pi)
	return '{:.1f}'.format(turns)


def currentStageText(values):
	if values['blackHoles'] == 'one':
		return 'single hole (no merger)'
	return merger.stageAt(values, merger.physicalTime(values, values['showTime']))


def remnantMassText(values):
	fraction = merger.remnantMass(merger.symmetricMassRatio(values['firstMass'], values['secondMass']))
	totalMass = values['firstMass'] + values['secondMass']
	return '{:.4g} solar masses ({:.2f}% radiated)'.format(fraction * totalMass, 100.0 * (1.0 - fraction))


def remnantSpinText(values):
	if values['blackHoles'] == 'one':
		return '0 (single hole, not spinning)'
	rows = merger.holesAt(values, merger.physicalTime(values, values['showTime']))
	finalSpin = merger.remnantSpin(merger.symmetricMassRatio(values['firstMass'], values['secondMass']))
	return '{:.3f} now, {:.3f} once merged'.format(rows[-1, merger.spinColumn], finalSpin)


# Values computed from settings and shown read-only under their group; never saved in project files
readouts = [
	{
		'key': 'massRatio', 'group': 'blackHole', 'type': 'readout', 'compute': massRatioText,
		'tooltip': 'Heavier mass divided by the lighter one, from the two masses above.'
	},
	{
		'key': 'separationInKm', 'group': 'blackHole', 'type': 'readout', 'compute': separationKmText,
		'tooltip': 'The starting separation in kilometres for the current masses. 1 M is about 1.48 km per solar mass of the pair.'
	},
	{
		'key': 'realInspiralDuration', 'group': 'merger', 'type': 'readout', 'compute': realInspiralText,
		'tooltip': 'How long this inspiral takes in nature for the current masses and separation.'
	},
	{
		'key': 'timeScale', 'group': 'merger', 'type': 'readout', 'compute': timeScaleText,
		'tooltip': 'Real seconds shown per second of the show. Below 1 is slow motion.'
	},
	{
		'key': 'inspiralOrbits', 'group': 'merger', 'type': 'readout', 'compute': inspiralOrbitsText,
		'tooltip': 'Full orbits from the starting separation to the plunge.'
	},
	{
		'key': 'currentStage', 'group': 'merger', 'type': 'readout', 'compute': currentStageText,
		'tooltip': 'Stage at the show time: inspiral, plunge or ringdown. The ringdown stage continues after it has settled.'
	},
	{
		'key': 'remnantMass', 'group': 'merger', 'type': 'readout', 'compute': remnantMassText,
		'tooltip': 'Mass of the merged hole. The rest is carried away by gravitational waves (fit by Barausse, Morozova and Rezzolla 2012).'
	},
	{
		'key': 'remnantSpin', 'group': 'merger', 'type': 'readout', 'compute': remnantSpinText,
		'tooltip': 'Spin of the merged hole, 0 to 1 (fit by Rezzolla et al. 2008), as rendered at the show time. It grows with the merged hole\'s share of the mass during the plunge; the hole spins about the orbit axis in the direction of the orbit.'
	}
]

# Section titles in schema order; the GUI builds one collapsible section per group
groupTitles = {
	'camera': 'Camera',
	'projection': 'Projection',
	'sky': 'Sky',
	'blackHole': 'Black hole',
	'merger': 'Merger timing',
	'disk': 'Accretion disk',
	'waves': 'Gravitational waves',
	'color': 'Color',
	'quality': 'Quality',
	'output': 'Output'
}

# With two holes the circumbinary disk's inner edge must be at least this many separations out
diskCavityFactor = 2.0

schemaByKey = {}
for schemaEntry in schema:
	schemaByKey[schemaEntry['key']] = schemaEntry


def defaultSettings():
	values = {}
	for entry in schema:
		values[entry['key']] = copy.deepcopy(entry['default'])
	return values


def isQualityEntry(entry):
	return 'preview' in entry


def defaultPreviewValues():
	"""Preview overrides for quality entries, keyed like settings."""
	values = {}
	for entry in schema:
		if isQualityEntry(entry):
			values[entry['key']] = entry['preview']
	return values


def previewSettings(values, previewValues):
	"""Copy of values with preview overrides applied; values itself is unchanged.

	The preview width override scales the image; the height keeps the production aspect ratio.
	"""
	merged = dict(values)
	for key in previewValues:
		merged[key] = previewValues[key]
	if 'outputWidth' in previewValues:
		scaledHeight = int(round(previewValues['outputWidth'] * values['outputHeight'] / values['outputWidth']))
		merged['outputHeight'] = max(scaledHeight, schemaByKey['outputHeight']['min'])
	return merged


def entryLabel(entry):
	"""Readable label from the camelCase key: cameraDistance -> Camera distance."""
	key = entry['key']
	words = ''
	for character in key:
		if character.isupper():
			words += ' ' + character.lower()
		else:
			words += character
	return words[0].upper() + words[1:]


def checkEntry(entry, value):
	entryType = entry['type']
	if entryType == 'float':
		if isinstance(value, bool) or not isinstance(value, (int, float)):
			return entry['key'] + ' must be a number'
		# NaN fails every comparison, so the range check below would let it through
		if not math.isfinite(value):
			return entry['key'] + ' must be a finite number'
	elif entryType == 'int':
		if isinstance(value, bool) or not isinstance(value, int):
			return entry['key'] + ' must be a whole number'
	elif entryType == 'bool':
		if not isinstance(value, bool):
			return entry['key'] + ' must be true or false'
		return None
	elif entryType == 'choice':
		if value not in entry['choices']:
			return entry['key'] + ' must be one of ' + ', '.join(entry['choices'])
		return None
	elif entryType == 'path':
		if not isinstance(value, str):
			return entry['key'] + ' must be text'
		return None
	elif entryType == 'color':
		if not isinstance(value, str) or colorPattern.fullmatch(value) is None:
			return entry['key'] + ' must be a color as #rrggbb'
		return None
	# A max of None means no upper limit
	if entry['max'] is None:
		if value < entry['min']:
			return entry['key'] + ' must be at least ' + str(entry['min']) + ' ' + entry['unit']
		return None
	if value < entry['min'] or value > entry['max']:
		return entry['key'] + ' must be between ' + str(entry['min']) + ' and ' + str(entry['max']) + ' ' + entry['unit']
	return None


def validateSettings(values):
	"""Return a list of error messages; empty means valid."""
	errors = []
	for key in values:
		if key not in schemaByKey:
			errors.append('Unknown setting: ' + key)
	for entry in schema:
		if entry['key'] not in values:
			errors.append('Missing setting: ' + entry['key'])
			continue
		message = checkEntry(entry, values[entry['key']])
		if message is not None:
			errors.append(message)
	if len(errors) == 0 and values['projection'] == 'dome' and values['outputWidth'] != values['outputHeight']:
		errors.append('Dome images must be square: outputWidth and outputHeight must match')
	if len(errors) == 0 and values['diskInnerRadius'] >= values['diskOuterRadius']:
		errors.append('Disk inner radius must be smaller than the outer radius')
	if len(errors) == 0 and values['diskTextureRepeats'] % 2 != 0:
		errors.append('Disk texture repeats must be even, so mirrored tiles close around the ring')
	if len(errors) == 0 and values['diskTexturePath'] != '':
		# Imported here because renderCli imports this module; it is the single source for resolving asset paths
		import renderCli
		texturePath = renderCli.assetPath(values['diskTexturePath'])
		if not os.path.isfile(texturePath):
			errors.append('Disk texture not found: ' + texturePath)
	if len(errors) == 0 and not binary.massRatioAllowed(values['firstMass'], values['secondMass']):
		errors.append('The heavier black hole may be at most ' + str(int(binary.maxMassRatio)) + ' times the lighter one')
	if len(errors) == 0 and values['diskEnabled'] and values['blackHoles'] == 'two' and values['diskInnerRadius'] < diskCavityFactor * values['separation']:
		errors.append('With two black holes the disk inner radius must be at least ' + str(int(diskCavityFactor)) + ' times the separation (' + str(diskCavityFactor * values['separation']) + ' M)')
	if len(errors) == 0 and values['blackHoleEnabled'] and cameraInsideHorizon(values):
		errors.append('Camera is at or inside a black hole horizon or static limit (about 2 M per unit mass from a hole); move it farther out')
	return errors


def cameraRadius(values):
	"""Camera distance from the origin (the barycenter)."""
	# Imported here because camera.py is the single source for camera placement
	import camera
	position = camera.cameraFrame(values)[0]
	return math.sqrt(float(position[0]) ** 2 + float(position[1]) ** 2 + float(position[2]) ** 2)


def cameraInsideHorizon(values):
	"""True when the camera is within any hole's Kerr horizon, or where no static camera can exist
	(a static limit), at the show time in the field trace.cu traces, stretched as it stretches."""
	import camera
	position = camera.cameraFrame(values)[0]
	rows = kerrSchild.tracedRows(merger.holesAt(values, merger.physicalTime(values, values['showTime'])))
	try:
		kerrSchild.staticFrame(position, rows)
	except ValueError:
		return True
	return False


# A preset sets the scene; these groups stay as the user has them, so a dome or 1920 x 1080 setup survives
presetKeptGroups = ['projection', 'quality', 'output']
# View pitch tilts the picture toward the dome front: part of the theater setup, not the scene
presetKeptKeys = ['viewPitch']


def sceneFromPreset(currentValues, presetValues):
	"""Preset values with the user's projection, quality and output settings and view pitch kept."""
	merged = dict(presetValues)
	for entry in schema:
		if entry['group'] in presetKeptGroups or entry['key'] in presetKeptKeys:
			merged[entry['key']] = currentValues[entry['key']]
	return merged


def mergeSettings(overrides):
	"""Defaults with overrides applied. Raises ValueError listing every problem."""
	values = defaultSettings()
	for key in overrides:
		values[key] = overrides[key]
	errors = validateSettings(values)
	if len(errors) > 0:
		raise ValueError('; '.join(errors))
	return values
