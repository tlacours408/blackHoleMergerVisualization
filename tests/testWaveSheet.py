"""Gravitational-wave sheet: flat at zero height, wavelength, rotation, outward motion, opacity, reach, and no effect when off."""
import math
import os
import unittest

import cv2
import numpy

import binary
import color
import environment
import merger
import renderCli
import renderer
import settings

# Separation 10 M gives about a 99 M wavelength, so several crests fit inside the 600 M sheet. The waves chirp
# (Phase 16), so expectations come from merger.waveState at each crest's retarded time
waveView = {'separation': 10.0, 'waveSheetEnabled': True, 'waveHeight': 20.0}
startHeight = 50.0
tolerance = 0.02


def sheetHits(values, time, xs, ys):
	"""First sheet hit points of rays fired straight down from startHeight above each (x, y)."""
	count = len(xs)
	origins = numpy.zeros((count, 3), dtype=numpy.float32)
	origins[:, 0] = xs
	origins[:, 1] = ys
	origins[:, 2] = startHeight
	directions = numpy.zeros((count, 3), dtype=numpy.float32)
	directions[:, 2] = -1.0
	result = renderer.traceRays(
		origins, directions, values['integrationTolerance'], values['maxSteps'], renderer.minimumEscapeRadius,
		None, time, merger.holesAt(values, time), renderer.sheetArguments(values, time), recordSheet=True
	)
	return result[5].get().astype(numpy.float64)


def ripple(values, hits, time):
	"""Displacement divided by its radial falloff and the wave amplitude at retarded time: a pure cos(2 Phi(t - r) - 2 phi) times waveHeight."""
	orbitRadius = max(binary.massFractions(values['firstMass'], values['secondMass'])) * values['separation']
	radius = numpy.hypot(hits[:, 0], hits[:, 1])
	falloff = numpy.where(radius < orbitRadius, (radius / orbitRadius) ** 2, (orbitRadius / radius) ** values['waveFalloff'])
	amplitude = numpy.array([merger.waveState(values, time - value)[1] for value in radius])
	return (hits[:, 2] - values['sheetHeight']) / (falloff * amplitude), radius


def phaseRate(values, time):
	"""Orbital phase rate (the wave pattern's angular speed) at geometric time, by central difference."""
	step = 0.01
	return (merger.waveState(values, time + step)[0] - merger.waveState(values, time - step)[0]) / (2.0 * step)


def crestRadii(signal, radius):
	"""Radii of local maxima, refined by a parabola through the three samples around each."""
	crests = []
	for index in range(1, len(signal) - 1):
		if signal[index] > signal[index - 1] and signal[index] >= signal[index + 1] and signal[index] > 0.0:
			left, middle, right = signal[index - 1], signal[index], signal[index + 1]
			offset = 0.5 * (left - right) / (left - 2.0 * middle + right)
			crests.append(radius[index] + offset * (radius[index + 1] - radius[index - 1]) / 2.0)
	return numpy.array(crests)


def angleDifference(later, earlier):
	return (later - earlier + 180.0) % 360.0 - 180.0


class TestWaveSheet(unittest.TestCase):

	def testFlatSheetAtZeroHeight(self):
		values = settings.mergeSettings(dict(waveView, waveHeight=0.0))
		xs = numpy.linspace(150.0, 550.0, 81)
		hits = sheetHits(values, 0.0, xs, numpy.zeros_like(xs))
		self.assertFalse(bool(numpy.any(numpy.isnan(hits))))
		self.assertLess(float(numpy.abs(hits[:, 2] - values['sheetHeight']).max()), 1e-4)

	def testCrestSpacingIsTheWavelength(self):
		# Along +x consecutive crests are half a wave period apart in retarded time: pi over the local phase rate
		values = settings.mergeSettings(waveView)
		xs = numpy.arange(60.0, 590.0, 0.25)
		hits = sheetHits(values, 0.0, xs, numpy.zeros_like(xs))
		signal, radius = ripple(values, hits, 0.0)
		crests = crestRadii(signal, radius)
		self.assertGreaterEqual(len(crests), 4)
		spacing = numpy.diff(crests)
		middles = 0.5 * (crests[1:] + crests[:-1])
		wavelengths = numpy.array([math.pi / phaseRate(values, -middle) for middle in middles])
		self.assertLess(float(numpy.abs(spacing / wavelengths - 1.0).max()), tolerance)

	def testQuarterOrbitTurnsPatternNinetyDegrees(self):
		values = settings.mergeSettings(waveView)
		period = binary.orbitalPeriod(values['separation'])
		ringRadius = 300.0
		angles = numpy.radians(numpy.arange(0.0, 360.0, 0.05))
		peaks = []
		for time in (0.0, period / 4.0):
			hits = sheetHits(values, time, ringRadius * numpy.cos(angles), ringRadius * numpy.sin(angles))
			signal = ripple(values, hits, time)[0]
			hitAngles = numpy.degrees(numpy.arctan2(hits[:, 1], hits[:, 0]))
			peaks.append(float(hitAngles[int(numpy.argmax(signal))]))
		# Two arms: a crest repeats every 180 degrees, so compare modulo 180. The pattern at a radius turns by the
		# phase advance at its retarded time, close to 90 degrees here and slightly less as the orbit was wider then
		turn = (peaks[1] - peaks[0]) % 180.0
		advance = math.degrees(merger.waveState(values, period / 4.0 - ringRadius)[0] - merger.waveState(values, -ringRadius)[0]) % 180.0
		self.assertLess(abs(turn - advance), 1.0)
		self.assertLess(abs(advance - 90.0), 10.0)

	def testCrestsMoveOutwardAtLightSpeed(self):
		values = settings.mergeSettings(waveView)
		wavelength = math.pi / binary.angularFrequency(values['separation'])
		delay = wavelength / 4.0
		xs = numpy.arange(60.0, 590.0, 0.25)
		crests = []
		for time in (0.0, delay):
			hits = sheetHits(values, time, xs, numpy.zeros_like(xs))
			signal, radius = ripple(values, hits, time)
			crests.append(crestRadii(signal, radius))
		first = crests[0][numpy.argmin(numpy.abs(crests[0] - 300.0))]
		moved = crests[1][numpy.argmin(numpy.abs(crests[1] - (first + delay)))]
		self.assertLess(abs((moved - first) / delay - 1.0), tolerance)

	def testFalloffSettingShapesFarRipples(self):
		# On rings far outside the orbit the ripple's peak, divided by (orbit radius / r)^p and the wave amplitude,
		# is the full Wave height for every falloff exponent; a kernel ignoring p fails for two of the three
		angles = numpy.radians(numpy.arange(0.0, 360.0, 0.25))
		for falloff in (0.0, 0.5, 1.0):
			values = settings.mergeSettings(dict(waveView, waveFalloff=falloff))
			for ringRadius in (100.0, 300.0, 500.0):
				hits = sheetHits(values, 0.0, ringRadius * numpy.cos(angles), ringRadius * numpy.sin(angles))
				peak = float(numpy.abs(ripple(values, hits, 0.0)[0]).max())
				self.assertLess(abs(peak / values['waveHeight'] - 1.0), tolerance, 'falloff ' + str(falloff) + ' radius ' + str(ringRadius))

	def testShadingFollowsTheSurfaceNormal(self):
		# One color for fill and grid, opacity 1, disk off: the sheet color returned is shade times that color,
		# shade = ambient + (1 - ambient) |cos| between the surface normal and the fixed light (trace.cu sheetColor)
		values = settings.mergeSettings(dict(waveView, sheetColor='#808080', gridColor='#808080', sheetOpacity=1.0, diskEnabled=False))
		light = numpy.array([0.4, -0.3, 1.0])
		ambient = 0.35
		angles = numpy.radians(numpy.arange(0.0, 360.0, 2.0))
		radii = numpy.repeat([40.0, 120.0, 300.0], len(angles))
		xs = radii * numpy.tile(numpy.cos(angles), 3)
		ys = radii * numpy.tile(numpy.sin(angles), 3)
		origins = numpy.stack([xs, ys, numpy.full(len(xs), startHeight)], axis=1).astype(numpy.float32)
		directions = numpy.zeros((len(xs), 3), dtype=numpy.float32)
		directions[:, 2] = -1.0
		result = renderer.traceRays(origins, directions, values['integrationTolerance'], values['maxSteps'], renderer.minimumEscapeRadius,
			None, 0.0, merger.holesAt(values, 0.0), renderer.sheetArguments(values, 0.0), recordSheet=True)
		shade = result[3].get().astype(numpy.float64)[:, 0] / color.hexToLinear('#808080')[0]
		hits = result[5].get().astype(numpy.float64)
		orbitRadius = max(binary.massFractions(values['firstMass'], values['secondMass'])) * values['separation']

		def height(x, y):
			radius = math.hypot(x, y)
			falloff = (orbitRadius / radius) ** values['waveFalloff']
			phase, amplitude = merger.waveState(values, -radius)
			return values['waveHeight'] * amplitude * falloff * math.cos(2.0 * phase - 2.0 * math.atan2(y, x))

		step = 0.01
		for index in range(len(hits)):
			x, y = hits[index, 0], hits[index, 1]
			slopeX = (height(x + step, y) - height(x - step, y)) / (2.0 * step)
			slopeY = (height(x, y + step) - height(x, y - step)) / (2.0 * step)
			normal = numpy.array([-slopeX, -slopeY, 1.0])
			facing = float(normal @ light) / (numpy.linalg.norm(normal) * numpy.linalg.norm(light))
			self.assertAlmostEqual(shade[index], ambient + (1.0 - ambient) * abs(facing), delta=2e-3)

	def testOffOrTransparentSheetChangesNothing(self):
		sky = environment.makeTestSky()
		values = settings.mergeSettings({'skyPath': '', 'projection': 'perspective', 'outputWidth': 160, 'outputHeight': 90, 'cameraElevation': 20.0, 'samplesPerPixel': 1})
		off = renderer.renderImage(values, sky)[0]
		transparent = renderer.renderImage(dict(values, waveSheetEnabled=True, sheetOpacity=0.0), sky)[0]
		numpy.testing.assert_array_equal(transparent, off)
		shown = renderer.renderImage(dict(values, waveSheetEnabled=True), sky)[0]
		self.assertFalse(numpy.array_equal(shown, off))

	def testOpacityDimsWhatLiesBehind(self):
		# Aimed at the sheet 300 M from the holes with the disk off: a white minus a black sky leaves what the sheet lets through
		view = {'skyPath': '', 'projection': 'perspective', 'fieldOfView': 20.0, 'outputWidth': 64, 'outputHeight': 64, 'samplesPerPixel': 1,
			'cameraElevation': 60.0, 'cameraDistance': 250.0, 'targetX': 300.0, 'diskEnabled': False, 'waveSheetEnabled': True}
		whiteSky = numpy.ones((16, 32, 3), dtype=numpy.float32)
		blackSky = numpy.zeros((16, 32, 3), dtype=numpy.float32)
		for opacity in (1.0, 0.5, 0.25):
			values = settings.mergeSettings(dict(view, sheetOpacity=opacity))
			through = renderer.renderImage(values, whiteSky)[0] - renderer.renderImage(values, blackSky)[0]
			numpy.testing.assert_allclose(through, 1.0 - opacity, atol=1e-5)

	def testDistantSheetIsReached(self):
		# Looking straight down 5000 M from the holes at an opaque sheet deeper than the default escape radius: no sky gets through
		depth = -0.999 * renderer.minimumEscapeRadius
		view = {'skyPath': '', 'projection': 'perspective', 'fieldOfView': 5.0, 'outputWidth': 32, 'outputHeight': 32, 'samplesPerPixel': 1,
			'cameraElevation': 90.0, 'cameraDistance': 100.0, 'targetX': 5000.0, 'diskEnabled': False, 'waveSheetEnabled': True, 'waveHeight': 0.0,
			'sheetHeight': depth, 'sheetRadius': 20000.0, 'sheetOpacity': 1.0}
		values = settings.mergeSettings(view)
		whiteSky = numpy.ones((16, 32, 3), dtype=numpy.float32)
		blackSky = numpy.zeros((16, 32, 3), dtype=numpy.float32)
		through = renderer.renderImage(values, whiteSky)[0] - renderer.renderImage(values, blackSky)[0]
		self.assertLess(float(numpy.abs(through).max()), 1e-5)

	def testOffMatchesStoredDefaultRender(self):
		# tests/reference/phase22_default512.png is the default scene after the Phase 22 move to the superposed Kerr-Schild
		# field; the Phase 11 and Phase 15 renders before it are kept unchanged. The tolerance allows float drift from
		# later kernel edits on a few edge pixels.
		reference = os.path.join(renderCli.appFolder, 'tests', 'reference', 'phase22_default512.png')
		values = settings.defaultSettings()
		skyPath = os.path.join(renderCli.appFolder, values['skyPath'])
		if not os.path.isfile(reference) or not os.path.isfile(skyPath):
			self.skipTest('Phase 22 default render or star map missing')
		sky = environment.loadSky(skyPath)
		for overrides in ({}, {'waveSheetEnabled': True, 'sheetOpacity': 0.0}):
			rgb, inside, stats = renderer.renderImage(dict(values, **overrides), sky)
			import still
			pixels = still.quantize(color.displayImage(rgb, inside, values), inside, 16)[:, :, ::-1].astype(int)
			difference = numpy.abs(pixels - cv2.imread(reference, cv2.IMREAD_UNCHANGED).astype(int))
			self.assertLessEqual(int(difference.max()), 3)
			self.assertLess(int(numpy.count_nonzero(difference.max(axis=2))), pixels.shape[0] * pixels.shape[1] // 100)

	def testColorSettingsAreValidated(self):
		values = settings.defaultSettings()
		values['gridColor'] = 'cyan'
		self.assertEqual(len(settings.validateSettings(values)), 1)
		numpy.testing.assert_allclose(color.hexToLinear('#ffffff'), [1.0, 1.0, 1.0])
		numpy.testing.assert_allclose(color.hexToLinear('#808080'), [0.2158605] * 3, atol=1e-6)


if __name__ == '__main__':
	unittest.main()
