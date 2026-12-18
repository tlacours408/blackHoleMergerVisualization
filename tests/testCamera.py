"""Orbit camera orientation against the labeled test sky."""
import unittest

import numpy

import camera
import environment
import renderCli
import settings

# Odd size puts one pixel exactly on the view axis
domeSize = 513


def centerLongitude(values, sky):
	rgb, inside = renderCli.renderImage(values, sky)
	middle = domeSize // 2
	return float(rgb[middle, middle, 0]) * 360.0


class TestOrbitCamera(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.sky = environment.makeTestSky()
		cls.pixelDegrees = 360.0 / environment.testSkyWidth

	def settingsAt(self, azimuth):
		return settings.mergeSettings({
			'skyPath': '', 'cameraElevation': 0.0, 'cameraAzimuth': azimuth,
			'outputWidth': domeSize, 'outputHeight': domeSize
		})

	def testStartPointsAtLongitudeZero(self):
		# Camera on the -X side looks along +X, the sky's 0-degree longitude (the red-channel wrap, so check the frame)
		position, right, top, axis = camera.cameraFrame(self.settingsAt(180.0))
		self.assertTrue(numpy.allclose(axis, [1.0, 0.0, 0.0], atol=1e-12))

	def testAzimuthNinetyLandsOnNinetyLongitude(self):
		longitude = centerLongitude(self.settingsAt(270.0), self.sky)
		self.assertLessEqual(abs(longitude - 90.0), self.pixelDegrees, 'center ray at longitude ' + str(longitude))

	def testAzimuthStepMatchesLongitudeStep(self):
		first = centerLongitude(self.settingsAt(200.0), self.sky)
		second = centerLongitude(self.settingsAt(290.0), self.sky)
		self.assertLessEqual(abs((second - first) - 90.0), self.pixelDegrees)

	def testFrameIsOrthonormal(self):
		values = settings.mergeSettings({'cameraAzimuth': 37.0, 'cameraElevation': -90.0, 'cameraRoll': 20.0, 'viewPitch': 10.0})
		position, right, top, axis = camera.cameraFrame(values)
		frame = numpy.stack([right, top, axis])
		self.assertTrue(numpy.allclose(frame @ frame.T, numpy.eye(3), atol=1e-12))


if __name__ == '__main__':
	unittest.main()
