"""Display conversion: values above one stay in range, curves behave, bloom spreads only bright light."""
import os
import shutil
import tempfile
import unittest

import cv2
import numpy

import color
import projection
import settings
import still


def rampImage(width, height, maximum):
	"""Gray ramp from 0 to maximum across the width, so every tone curve sees values far above one."""
	ramp = numpy.linspace(0.0, maximum, width, dtype=numpy.float32)
	return numpy.repeat(numpy.repeat(ramp[numpy.newaxis, :, numpy.newaxis], height, axis=0), 3, axis=2)


class TestColor(unittest.TestCase):

	def testToneCurveKeysMatchSettings(self):
		self.assertEqual(sorted(color.toneCurves.keys()), sorted(settings.schemaByKey['toneMapping']['choices']))

	def testAboveOneStaysInFileRange(self):
		folder = tempfile.mkdtemp()
		try:
			for curve in color.toneCurves:
				for outputFormat in settings.outputFormats:
					values = settings.mergeSettings({'projection': 'perspective', 'outputWidth': 400, 'outputHeight': 20, 'toneMapping': curve, 'outputFormat': outputFormat, 'bloomStrength': 1.0})
					rgb = rampImage(400, 20, 50.0)
					inside = projection.cameraRays(values)[1]
					display = color.displayImage(rgb, inside, values)
					self.assertGreaterEqual(float(display.min()), 0.0)
					self.assertLessEqual(float(display.max()), 1.0)
					path = os.path.join(folder, curve + settings.outputFormats[outputFormat]['extensions'][0])
					still.writeImage(path, rgb, inside, values)
					image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
					bits = settings.outputFormats[outputFormat]['bits']
					self.assertEqual(image.dtype, numpy.dtype('uint' + str(bits)))
					# The brightest input reaches the top of the format's range except under Reinhard, which approaches it
					top = int(image.max())
					self.assertLessEqual(top, 2 ** bits - 1)
					self.assertGreater(top, 0.9 * (2 ** bits - 1))
		finally:
			shutil.rmtree(folder)

	def testCurvesAreMonotonicAndRollOff(self):
		values = settings.mergeSettings({'bloomStrength': 0.0})
		levels = numpy.array([0.0, 0.1, 0.5, 1.0, 2.0, 4.0, 8.0], dtype=numpy.float32)
		rgb = numpy.repeat(levels[numpy.newaxis, :, numpy.newaxis], 3, axis=2)
		inside = numpy.ones((1, len(levels)), dtype=bool)
		for curve in ('filmic', 'reinhard'):
			values['toneMapping'] = curve
			display = color.displayImage(rgb, inside, values)[0, :, 0]
			self.assertTrue(numpy.all(numpy.diff(display) > 0.0), curve + ' is not increasing: ' + str(display))
			self.assertLess(float(display[3]), 1.0, curve + ' already saturates at 1.0')
		values['toneMapping'] = 'clip'
		display = color.displayImage(rgb, inside, values)[0, :, 0]
		numpy.testing.assert_allclose(display[3:], 1.0, atol=1e-6)

	def testSrgbEncoding(self):
		encoded = color.srgbEncode(numpy.array([0.0, 0.0031308, 0.18, 0.5, 1.0]))
		numpy.testing.assert_allclose(encoded, [0.0, 0.0404500, 0.4613561, 0.7353570, 1.0], atol=1e-6)

	def testExposureDoublesLight(self):
		values = settings.mergeSettings({'toneMapping': 'clip', 'bloomStrength': 0.0})
		rgb = numpy.full((1, 1, 3), 0.1, dtype=numpy.float32)
		inside = numpy.ones((1, 1), dtype=bool)
		values['exposure'] = 1.0
		brighter = color.displayImage(rgb, inside, values)
		values['exposure'] = 0.0
		doubled = color.displayImage(rgb * 2.0, inside, values)
		numpy.testing.assert_allclose(brighter, doubled, atol=1e-6)

	def testBloomSpreadsOnlyBrightLight(self):
		size = 256
		inside = numpy.ones((size, size), dtype=bool)
		dim = numpy.full((size, size, 3), 0.5, dtype=numpy.float32)
		self.assertTrue(numpy.array_equal(color.addBloom(dim, inside, 1.0, 1.0), dim))
		spot = numpy.zeros((size, size, 3), dtype=numpy.float32)
		spot[size // 2, size // 2] = 100.0
		glowing = color.addBloom(spot, inside, 1.0, 1.0)
		self.assertGreater(float(glowing[size // 2, size // 2 + 5, 0]), 0.0)
		self.assertLess(float(glowing[size // 2, size // 2 + 5, 0]), float(glowing[size // 2, size // 2 + 1, 0]))

	def testMemoryStaysNearThreeFrames(self):
		# 16k frames are 3 GiB each, so the display step must not hold many full-size copies
		import tracemalloc
		size = 1024
		rgb = numpy.random.default_rng(1).random((size, size, 3), dtype=numpy.float32) * 3.0
		inside = numpy.ones((size, size), dtype=bool)
		values = settings.defaultSettings()
		tracemalloc.start()
		try:
			color.displayImage(rgb, inside, values)
			peak = tracemalloc.get_traced_memory()[1]
		finally:
			tracemalloc.stop()
		self.assertLess(peak / rgb.nbytes, 3.5)

	def testBloomSizeFollowsImageWidth(self):
		# The same relative spot glows over the same fraction of the frame at preview and export sizes
		fractions = []
		for size in (256, 1024):
			inside = numpy.ones((size, size), dtype=bool)
			spot = numpy.zeros((size, size, 3), dtype=numpy.float32)
			half = size // 64
			spot[size // 2 - half:size // 2 + half, size // 2 - half:size // 2 + half] = 100.0
			halo = color.addBloom(spot, inside, 1.0, 1.0)[size // 2, :, 0] - spot[size // 2, :, 0]
			fractions.append(float(numpy.count_nonzero(halo > 0.01 * halo.max())) / size)
		self.assertAlmostEqual(fractions[0], fractions[1], delta=0.03)


if __name__ == '__main__':
	unittest.main()
