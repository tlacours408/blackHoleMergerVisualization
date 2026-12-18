"""Accretion disk geometry: disabled disk, far-side lensing and turbulence behavior."""
import math
import os
import shutil
import tempfile
import unittest

import cv2
import numpy

import blackbody
import color
import environment
import renderCli
import settings
import singleHole

try:
	import renderer
	gpuError = None
except Exception as error:
	gpuError = error

blackSky = numpy.zeros((64, 128, 3), dtype=numpy.float32)
# Camera 10 degrees above the disk plane at the default 30 M, looking at the hole
inclinedView = {
	'skyPath': '', 'projection': 'perspective', 'fieldOfView': 60.0, 'cameraElevation': 10.0,
	'outputWidth': 512, 'outputHeight': 512, 'samplesPerPixel': 1, 'diskTurbulence': 0.0
}


# A wide disk so the profile, the edge band and many turbulence cells fit on one radial line
wideDisk = {'diskInnerRadius': 20.0, 'diskOuterRadius': 400.0, 'dopplerStrength': 0.0, 'diskTurbulence': 0.0}
# Rays start this far above the plane, so they cross it essentially where they start
dropHeight = 0.01


def diskSamples(values, xs, ys):
	"""Disk luminance and transmittance for rays dropped straight onto the disk at each (x, y)."""
	origins = numpy.stack([xs, ys, numpy.full(len(xs), dropHeight)], axis=1).astype(numpy.float32)
	directions = numpy.zeros((len(xs), 3), dtype=numpy.float32)
	directions[:, 2] = -1.0
	result = renderer.traceRays(origins, directions, values['integrationTolerance'], values['maxSteps'], renderer.minimumEscapeRadius, renderer.diskArguments(values))
	return result[3].get().astype(numpy.float64) @ blackbody.luminanceWeights, result[4].get().astype(numpy.float64)


def ringSamples(values, radius, angles, sceneTime):
	"""Disk RGB for rays dropped straight onto the disk at one radius and many angles."""
	xs = radius * numpy.cos(angles)
	ys = radius * numpy.sin(angles)
	origins = numpy.stack([xs, ys, numpy.full(len(xs), dropHeight)], axis=1).astype(numpy.float32)
	directions = numpy.zeros((len(xs), 3), dtype=numpy.float32)
	directions[:, 2] = -1.0
	result = renderer.traceRays(origins, directions, values['integrationTolerance'], values['maxSteps'], renderer.minimumEscapeRadius, renderer.diskArguments(values), sceneTime)
	return result[3].get().astype(numpy.float64)


# A smooth 40 to 100 M disk with no beaming, so only the texture varies around a ring
plainRing = {'skyPath': '', 'diskTurbulence': 0.0, 'dopplerStrength': 0.0, 'diskInnerRadius': 40.0, 'diskOuterRadius': 100.0}
exampleTexture = os.path.join(renderCli.appFolder, 'textures', 'denimFabric.jpg')


def turbulenceFactor(values, base, xs, ys):
	"""Brightness with turbulence over brightness without it, at each (x, y)."""
	return diskSamples(values, xs, ys)[0] / diskSamples(base, xs, ys)[0]


def angleAboveCenter(row, size, fieldOfView):
	"""Angle above the image center of a pixel row's center on the middle column of a square perspective image."""
	offset = (size / 2.0 - (row + 0.5)) / (size / 2.0)
	return math.degrees(math.atan(offset * math.tan(math.radians(fieldOfView / 2.0))))


@unittest.skipIf(gpuError is not None, 'GPU unavailable')
class TestDisk(unittest.TestCase):

	def testDisabledDiskMatchesZeroOpacity(self):
		sky = environment.makeTestSky()
		values = singleHole.settingsFor({'skyPath': '', 'outputWidth': 256, 'outputHeight': 256, 'samplesPerPixel': 1, 'diskEnabled': False})
		bare = renderer.renderImage(values, sky)[0]
		values['diskEnabled'] = True
		values['diskOpacity'] = 0.0
		invisible = renderer.renderImage(values, sky)[0]
		numpy.testing.assert_array_equal(bare, invisible)

	def testDisabledDiskMatchesPhaseFiveRender(self):
		# tests/reference/phase5_default512.png was written before the disk existed, with the same camera, sky and quality.
		# Since Phase 22 a different integrator (Kerr-Schild) traces the same exact Schwarzschild field, so float rounding
		# may differ by one 8-bit level on a few edge pixels: 278 of 262144 (0.11 percent) when it was introduced
		reference = os.path.join(renderCli.appFolder, 'tests', 'reference', 'phase5_default512.png')
		values = singleHole.settingsFor({'diskEnabled': False})
		skyPath = os.path.join(renderCli.appFolder, values['skyPath'])
		if not os.path.isfile(reference) or not os.path.isfile(skyPath):
			self.skipTest('Phase 5 render or star map missing')
		rgb, inside, stats = renderer.renderImage(values, environment.loadSky(skyPath))
		import still
		pixels = still.pixels8(rgb, inside)[:, :, ::-1]
		difference = numpy.abs(pixels.astype(int) - cv2.imread(reference).astype(int))
		self.assertLessEqual(int(difference.max()), 1)
		self.assertLess(int(numpy.count_nonzero(difference.max(axis=2))), pixels.shape[0] * pixels.shape[1] // 500)

	def testFarSideShowsAboveShadow(self):
		values = singleHole.settingsFor(inclinedView)
		rgb = renderer.renderImage(values, blackSky)[0]
		size = values['outputWidth']
		column = rgb[:, size // 2].sum(axis=1)
		angles = numpy.array([angleAboveCenter(row, size, values['fieldOfView']) for row in range(size)])
		# Shadow radius for a static observer at 30 M
		shadowDegrees = math.degrees(math.asin(3.0 * math.sqrt(3.0) / 30.0 * math.sqrt(1.0 - 2.0 / 30.0)))
		# Without bending the far side would sit 1.7 to 4 degrees above center, hidden inside the shadow
		hidden = (angles > 1.0) & (angles < 5.0)
		self.assertTrue(numpy.all(column[hidden] == 0.0), 'disk light inside the shadow above center')
		lensed = (angles > shadowDegrees + 1.0) & (angles < 25.0)
		self.assertGreater(float(column[lensed].max()), 0.05, 'no lensed far-side disk above the shadow')

		values['diskEnabled'] = False
		self.assertEqual(float(renderer.renderImage(values, blackSky)[0].max()), 0.0)

	def testCameraInDiskPlaneSeesNoFalseCrossing(self):
		# At elevation 0 inside the disk radius, rays leaving the plane upward must not count their start as a crossing
		values = singleHole.settingsFor({'skyPath': '', 'cameraDistance': 15.0, 'cameraElevation': 0.0, 'outputWidth': 128, 'outputHeight': 128, 'samplesPerPixel': 1, 'diskTurbulence': 0.0})
		rgb = renderer.renderImage(values, blackSky)[0]
		self.assertEqual(float(rgb[:40, 54:74].max()), 0.0)

	def testOpacityBlocksSky(self):
		# Uniform white sky and a nearly dark disk: a pixel on the near side shows sky times the light the disk lets through
		whiteSky = numpy.ones((64, 128, 3), dtype=numpy.float32)
		# Uniform opacity and a hard edge: the setting applies at every radius
		values = singleHole.settingsFor(dict(inclinedView, diskBrightness=-10.0, diskOpacityFalloff=0.0, diskEdgeSoftness=0.0))
		size = values['outputWidth']
		# Near side of the disk crosses the middle column well below the shadow
		row = int(size * 0.7)
		for opacity, expected in ((1.0, 0.0), (0.0, 1.0)):
			values['diskOpacity'] = opacity
			pixel = renderer.renderImage(values, whiteSky)[0][row, size // 2]
			self.assertTrue(numpy.allclose(pixel, expected, atol=0.01), 'opacity ' + str(opacity) + ' gave ' + str(pixel))
		# Half opacity passes half the light per crossing; this ray crosses the near side and again behind the hole
		values['diskOpacity'] = 0.5
		pixel = renderer.renderImage(values, whiteSky)[0][row, size // 2]
		crossings = math.log(float(pixel.mean())) / math.log(0.5)
		self.assertAlmostEqual(crossings, round(crossings), delta=0.02)
		self.assertGreaterEqual(round(crossings), 1)

	def testTurbulenceIsSeededAndTimeContinuous(self):
		values = singleHole.settingsFor(dict(inclinedView, diskTurbulence=0.8, outputWidth=256, outputHeight=256))
		start = renderer.renderImage(values, blackSky, sceneTime=0.0)[0]
		numpy.testing.assert_array_equal(start, renderer.renderImage(values, blackSky, sceneTime=0.0)[0])
		soon = renderer.renderImage(values, blackSky, sceneTime=0.01)[0]
		later = renderer.renderImage(values, blackSky, sceneTime=50.0)[0]
		smallChange = float(numpy.abs(soon - start).mean())
		largeChange = float(numpy.abs(later - start).mean())
		self.assertGreater(largeChange, 20.0 * smallChange)
		reseeded = renderer.renderImage(dict(values, diskSeed=values['diskSeed'] + 1), blackSky)[0]
		self.assertGreater(float(numpy.abs(reseeded - start).mean()), 0.1 * float(start.mean()))
		smooth = dict(values, diskTurbulence=0.0)
		numpy.testing.assert_array_equal(renderer.renderImage(smooth, blackSky, sceneTime=0.0)[0], renderer.renderImage(smooth, blackSky, sceneTime=50.0)[0])


	def testTemperatureFallsToZeroAtInnerEdgeAndPeaksOutside(self):
		values = singleHole.settingsFor(dict(wideDisk, diskOpacityFalloff=0.0, diskEdgeSoftness=0.0))
		inner = values['diskInnerRadius']
		radii = inner * numpy.linspace(1.0001, 2.0, 4000)
		luminance = diskSamples(values, radii, numpy.zeros_like(radii))[0]
		# Divide out the gravitational shift g^4 = (1 - 2/r)^2 to leave the rest emission, T^4
		rest = luminance / (1.0 - 2.0 / radii) ** 2
		self.assertLess(float(rest[0] / rest.max()), 1e-3)
		peak = float(radii[int(numpy.argmax(rest))])
		self.assertLess(abs(peak / (49.0 / 36.0 * inner) - 1.0), 0.01)

	def testOuterEdgeFadesOverSoftBand(self):
		softness = 0.3
		values = singleHole.settingsFor(dict(wideDisk, diskEdgeSoftness=softness, diskOpacityFalloff=0.0))
		hard = dict(values, diskEdgeSoftness=0.0)
		inner = values['diskInnerRadius']
		outer = values['diskOuterRadius']
		bandStart = outer - softness * (outer - inner)
		inside = numpy.linspace(inner * 1.5, bandStart * 0.999, 200)
		softLight, softPass = diskSamples(values, inside, numpy.zeros_like(inside))
		hardLight, hardPass = diskSamples(hard, inside, numpy.zeros_like(inside))
		numpy.testing.assert_allclose(softLight, hardLight, rtol=1e-4)
		numpy.testing.assert_allclose(softPass, hardPass, atol=1e-4)
		# At the outer radius the soft edge has faded out; the hard edge has not
		edge = numpy.array([outer * 0.9999])
		softLight, softPass = diskSamples(values, edge, numpy.zeros(1))
		hardLight, hardPass = diskSamples(hard, edge, numpy.zeros(1))
		self.assertLess(float(softLight[0]), 1e-4 * float(hardLight[0]))
		self.assertGreater(float(softPass[0]), 1.0 - 1e-4)
		# Softness 0 is the old hard edge: full opacity right up to the outer radius
		self.assertEqual(float(hardPass[0]), 1.0 - values['diskOpacity'])
		# Through the band opacity falls steadily, as a smoothstep: a quarter of the band from the outer edge keeps 3x^2 - 2x^3 of it
		band = numpy.linspace(bandStart, outer * 0.9999, 50)
		self.assertTrue(bool(numpy.all(numpy.diff(diskSamples(values, band, numpy.zeros_like(band))[1]) > 0.0)))
		quarter = numpy.array([outer - 0.25 * (outer - bandStart)])
		softBlocked = 1.0 - diskSamples(values, quarter, numpy.zeros(1))[1][0]
		hardBlocked = 1.0 - diskSamples(hard, quarter, numpy.zeros(1))[1][0]
		self.assertAlmostEqual(float(softBlocked / hardBlocked), 3.0 * 0.25 ** 2 - 2.0 * 0.25 ** 3, delta=1e-3)

	def testOpacityFallsWithTemperature(self):
		from testEmission import restShare
		opacity = 0.8
		values = singleHole.settingsFor(dict(wideDisk, diskOpacity=opacity, diskEdgeSoftness=0.0))
		falloff = values['diskOpacityFalloff']
		inner = values['diskInnerRadius']
		peakRadius = 49.0 / 36.0 * inner
		passed = diskSamples(values, numpy.array([peakRadius]), numpy.zeros(1))[1]
		self.assertAlmostEqual(float(passed[0]), 1.0 - opacity, delta=1e-4)
		outward = numpy.linspace(peakRadius * 1.01, values['diskOuterRadius'] * 0.99, 100)
		passed = diskSamples(values, outward, numpy.zeros_like(outward))[1]
		self.assertTrue(bool(numpy.all(numpy.diff(passed) > 0.0)))
		expected = numpy.array([1.0 - opacity * restShare(radius, inner) ** falloff for radius in outward])
		numpy.testing.assert_allclose(passed, expected, atol=1e-4)

	def testTurbulenceStreaksFollowStretch(self):
		# Value noise has the same statistics along both lattice axes, so the ratio of the RMS slope across
		# the orbit to the RMS slope along it equals the ratio of cell lengths along and across: the stretch
		# One octave has only 12 cells around the disk, so average over 8 seeds and most of the disk width for enough cells
		base = singleHole.settingsFor(dict(wideDisk, diskOpacityFalloff=0.0, diskEdgeSoftness=0.0))
		generator = numpy.random.default_rng(7)
		count = 20000
		radii = numpy.exp(generator.uniform(math.log(30.0), math.log(380.0), count))
		angles = generator.uniform(0.0, 2.0 * math.pi, count)
		nudge = 0.01
		for stretch in (1.0, base['diskStreakStretch'], 8.0, 16.0):
			acrossSquares = 0.0
			alongSquares = 0.0
			for seed in range(1, 9):
				values = dict(base, diskTurbulence=0.5, diskTurbulenceDetail=1, diskStreakStretch=stretch, diskSeed=seed)
				here = turbulenceFactor(values, base, radii * numpy.cos(angles), radii * numpy.sin(angles))
				outward = turbulenceFactor(values, base, (radii + nudge) * numpy.cos(angles), (radii + nudge) * numpy.sin(angles))
				turned = angles + nudge / radii
				around = turbulenceFactor(values, base, radii * numpy.cos(turned), radii * numpy.sin(turned))
				# Slopes scale with 1/r for both directions alike; weight by r so every ring counts the same
				acrossSquares += float(numpy.mean(((outward - here) * radii) ** 2))
				alongSquares += float(numpy.mean(((around - here) * radii) ** 2))
			ratio = math.sqrt(acrossSquares / alongSquares)
			self.assertLess(abs(ratio / stretch - 1.0), 0.1, 'stretch ' + str(stretch) + ' measured ' + str(ratio))
		# More detail layers add fine structure: RMS slope across the orbit relative to the pattern's spread
		# doubles from 1 to 5 octaves (measured 13.8 to 27.7 per unit log radius)
		fineness = []
		for octaves in (1, base['diskTurbulenceDetail']):
			values = dict(base, diskTurbulence=0.5, diskTurbulenceDetail=octaves)
			here = turbulenceFactor(values, base, radii * numpy.cos(angles), radii * numpy.sin(angles))
			outward = turbulenceFactor(values, base, (radii + nudge) * numpy.cos(angles), (radii + nudge) * numpy.sin(angles))
			slope = math.sqrt(float(numpy.mean(((outward - here) * radii / nudge) ** 2)))
			fineness.append(slope / float(here.std()))
		self.assertGreater(fineness[1], 1.5 * fineness[0])
		# The default detail keeps the average brightness: mean factor over the disk within 5 percent of 1
		values = dict(base, diskTurbulence=0.5)
		xs, ys = numpy.meshgrid(numpy.linspace(-390.0, 390.0, 400), numpy.linspace(-390.0, 390.0, 400))
		radius = numpy.hypot(xs, ys).ravel()
		onDisk = (radius > 30.0) & (radius < 390.0)
		turbulent = diskSamples(values, xs.ravel()[onDisk], ys.ravel()[onDisk])[0]
		plain = diskSamples(base, xs.ravel()[onDisk], ys.ravel()[onDisk])[0]
		self.assertLess(abs(float((turbulent / plain).mean()) - 1.0), 0.05)

	def testDiskTextureLoadsShrunkLinearAndNormalized(self):
		# The committed example is exactly diskTextureMaxWidth square; a local wide photo also checks the shrink
		path = os.path.join(renderCli.appFolder, 'textures', 'denimFabric.jpg')
		texture = renderer.loadDiskTexture(path)
		self.assertEqual(texture.shape, (2048, 2048, 3))
		self.assertTextureNormalized(path, texture)
		widePath = os.path.join(renderCli.appFolder, 'renders', 'Texturelabs_Fabric_120XL.jpg')
		if not os.path.isfile(widePath):
			return
		texture = renderer.loadDiskTexture(widePath)
		self.assertEqual(texture.shape[1], renderer.diskTextureMaxWidth)
		self.assertLessEqual(abs(texture.shape[0] - 1366), 1)
		self.assertTextureNormalized(widePath, texture)

	def testUniformTextureLeavesDiskUnchanged(self):
		folder = tempfile.mkdtemp()
		try:
			greyPath = os.path.join(folder, 'grey.png')
			cv2.imwrite(greyPath, numpy.full((8, 8, 3), 128, dtype=numpy.uint8))
			angles = numpy.linspace(0.0, 2.0 * math.pi, 720, endpoint=False)
			plain = singleHole.settingsFor(plainRing)
			textured = singleHole.settingsFor(dict(plainRing, diskTexturePath=greyPath))
			for radius in (45.0, 70.0, 95.0):
				expected = ringSamples(plain, radius, angles, 0.0)
				self.assertGreater(float(expected.min()), 0.0)
				numpy.testing.assert_allclose(ringSamples(textured, radius, angles, 0.0), expected, rtol=1e-5, atol=1e-7)
		finally:
			shutil.rmtree(folder)

	def testTextureOrbitsWithTheGas(self):
		values = singleHole.settingsFor(dict(plainRing, diskTexturePath=exampleTexture, diskTextureRepeats=2))
		radius = 70.0
		elapsed = 100.0
		count = 3600
		angles = numpy.arange(count) * (2.0 * math.pi / count)
		weights = blackbody.luminanceWeights
		before = ringSamples(values, radius, angles, 0.0) @ weights
		after = ringSamples(values, radius, angles, elapsed) @ weights
		before -= before.mean()
		after -= after.mean()
		# Circular cross-correlation: the lag that best maps the earlier ring onto the later one
		correlation = numpy.real(numpy.fft.ifft(numpy.fft.fft(after) * numpy.conj(numpy.fft.fft(before))))
		lag = int(numpy.argmax(correlation))
		if lag > count // 2:
			lag -= count
		measured = math.degrees(lag * 2.0 * math.pi / count)
		expected = math.degrees(elapsed / radius ** 1.5)
		self.assertLess(abs(measured - expected), 1.0)

	def testNoSeamWhereTheRingCloses(self):
		values = singleHole.settingsFor(dict(plainRing, diskTexturePath=exampleTexture, diskTextureRepeats=8))
		repeats = values['diskTextureRepeats']
		step = math.radians(0.02)
		radii = numpy.linspace(60.0, 90.0, 31)
		# atan2 wraps at the -X axis, where the tile coordinate jumps by the repeat count
		edges = [math.pi] + [index * 2.0 * math.pi / repeats for index in range(1, repeats // 2)]
		jumps = []
		for edge in edges:
			total = 0.0
			for radius in radii:
				pair = ringSamples(values, radius, numpy.array([edge - step, edge + step]), 0.0) @ blackbody.luminanceWeights
				total += abs(pair[1] - pair[0]) / max(abs(pair[0]), 1e-12)
			jumps.append(total / len(radii))
		self.assertLessEqual(jumps[0], max(jumps[1:]))

	def assertTextureNormalized(self, path, texture):
		self.assertLess(abs(float(numpy.mean(texture @ color.luminanceWeights)) - 1.0), 1e-5)
		full = color.srgbDecode(cv2.imread(path, cv2.IMREAD_COLOR)[:, :, ::-1] / 255.0)
		fullRatio = float(full[:, :, 2].mean() / full[:, :, 0].mean())
		ratio = float(texture[:, :, 2].mean() / texture[:, :, 0].mean())
		self.assertLess(abs(ratio / fullRatio - 1.0), 0.01)


if __name__ == '__main__':
	unittest.main()
