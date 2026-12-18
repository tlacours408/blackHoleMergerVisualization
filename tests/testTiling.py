"""Tiled rendering must match an untiled render."""
import unittest

import numpy

import environment
import renderer
import settings
import singleHole

size = 512


def captureMask(rgb):
	# Captured and step-limit rays render exactly black; the test sky has no black directions
	return numpy.all(rgb == 0.0, axis=2)


class TestTiling(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.sky = environment.makeTestSky()
		cls.values = singleHole.settingsFor({'skyPath': '', 'samplesPerPixel': 4})
		cls.whole, cls.wholeInside, cls.wholeStats = renderer.renderImage(cls.values, cls.sky, tileCount=1)

	def compareWith(self, tileCount):
		tiled, tiledInside, tiledStats = renderer.renderImage(self.values, self.sky, tileCount=tileCount)
		self.assertEqual(tiledStats['tileCount'], tileCount)
		self.assertTrue(numpy.array_equal(captureMask(tiled), captureMask(self.whole)))
		self.assertTrue(numpy.array_equal(tiledInside, self.wholeInside))
		self.assertLess(float(numpy.abs(tiled - self.whole).max()), 0.001)
		self.assertEqual(tiledStats['rayCount'], self.wholeStats['rayCount'])

	def testFourTilesMatchUntiled(self):
		self.compareWith(4)

	def testUnevenTilesMatchUntiled(self):
		# 512 rows into 3 bands gives 170, 171 and 171 rows
		self.compareWith(3)

	def testCaptureMaskIsNotEmpty(self):
		self.assertGreater(int(captureMask(self.whole).sum()), 1000)

	def testTileCountGrowsWhenMemoryIsShort(self):
		original = renderer.freeGpuBytes
		try:
			renderer.freeGpuBytes = quarterFrameFreeBytes
			self.assertEqual(renderer.tileCountFor(1000, 1000), 4)
		finally:
			renderer.freeGpuBytes = original


def quarterFrameFreeBytes():
	# Budget of one quarter of a 1000 square frame, after the safety fraction
	return 1000 * 1000 * renderer.bytesPerPixel / 4.0 / renderer.memorySafetyFraction


if __name__ == '__main__':
	unittest.main()
