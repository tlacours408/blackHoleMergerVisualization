"""Two-hole lensing on the GPU: exchange symmetry, the isolated limit and the circumbinary disk."""
import unittest

import numpy
from scipy import ndimage

import environment
import renderer
import settings
import singleHole

size = 256
blackSky = numpy.zeros((16, 32, 3), dtype=numpy.float32)
# Equal masses side by side from a camera on the +X axis in the orbital plane
pairView = {
	'skyPath': '', 'projection': 'perspective', 'fieldOfView': 30.0, 'outputWidth': size, 'outputHeight': size,
	'samplesPerPixel': 1, 'cameraElevation': 0.0, 'firstMass': 30.0, 'secondMass': 30.0, 'diskEnabled': False
}


def captureMask(rgb):
	# Captured and step-limit rays render exactly black; the test sky has no black directions
	return numpy.all(rgb == 0.0, axis=2)


def withinOnePixel(first, second):
	"""Every pixel where the masks differ lies on the boundary of both: each mask fits in the other grown by one pixel."""
	grow = numpy.ones((3, 3), dtype=bool)
	return bool(numpy.all(first <= ndimage.binary_dilation(second, grow)) and numpy.all(second <= ndimage.binary_dilation(first, grow)))


def shadowRegions(mask):
	"""Bounding slices of each connected shadow, largest first."""
	labels, count = ndimage.label(mask)
	slices = ndimage.find_objects(labels)
	sizes = ndimage.sum(mask, labels, range(1, count + 1))
	order = numpy.argsort(-sizes)
	return [slices[index] for index in order]


class TestBinaryGpu(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.sky = environment.makeTestSky()

	def render(self, overrides, sky=None):
		if sky is None:
			sky = self.sky
		return renderer.renderImage(settings.mergeSettings(overrides), sky)[0]

	def testEqualMassesMirrorSymmetric(self):
		mask = captureMask(self.render(pairView))
		shadows = shadowRegions(mask)
		self.assertGreaterEqual(len(shadows), 2)
		self.assertTrue(withinOnePixel(mask, mask[:, ::-1]), 'equal holes side by side must give a left-right mirror shadow')

	def testExchangingHolesChangesNothing(self):
		# Swapping which hole is first, with the phase turned half a circle, is the same physical pair
		original = captureMask(self.render(dict(pairView, firstMass=40.0, secondMass=20.0)))
		exchanged = captureMask(self.render(dict(pairView, firstMass=20.0, secondMass=40.0, orbitPhase=270.0)))
		self.assertTrue(withinOnePixel(original, exchanged))

	def testIsolatedLimitMatchesSingleHole(self):
		# Two half-mass holes 1000 M apart; lengths scale with mass, so the camera 15 M from one sees what a mass-1 hole looks like from 30 M
		binaryView = dict(pairView, separation=1000.0, cameraDistance=15.0, targetY=500.0)
		binaryMask = captureMask(self.render(binaryView))
		singleMask = captureMask(renderer.renderImage(singleHole.settingsFor(dict(pairView, cameraDistance=30.0)), self.sky)[0])
		self.assertGreater(int(singleMask.sum()), 1000)
		self.assertTrue(withinOnePixel(binaryMask, singleMask))

	def testCircumbinaryDiskShowsAboveBothShadows(self):
		inclined = dict(pairView, cameraElevation=10.0, fieldOfView=40.0)
		shadows = shadowRegions(captureMask(self.render(inclined)))
		self.assertGreaterEqual(len(shadows), 2)
		lit = self.render(dict(inclined, diskEnabled=True), blackSky).sum(axis=2)
		for rows, columns in shadows[0:2]:
			column = (columns.start + columns.stop) // 2
			above = lit[0:rows.start, column]
			self.assertGreater(float(above.max()), 0.05, 'no far-side disk above the shadow at column ' + str(column))
			self.assertTrue(numpy.all(lit[rows.start + 2:rows.stop - 2, column] == 0.0), 'disk light inside the shadow at column ' + str(column))

	def testDisabledDiskAddsNothing(self):
		dark = self.render(dict(pairView, cameraElevation=10.0), blackSky)
		self.assertEqual(float(numpy.abs(dark).max()), 0.0)

	def testCameraInsideEitherHorizonRejected(self):
		# 36 and 29 solar masses at 20 M put the first hole at (0, 8.92, 0) with a horizon of 1.11 M
		with self.assertRaises(ValueError):
			settings.mergeSettings({'cameraDistance': 0.5, 'targetY': 8.92})
		settings.mergeSettings({'cameraDistance': 0.5, 'targetY': 8.92, 'blackHoles': 'one'})


if __name__ == '__main__':
	unittest.main()
