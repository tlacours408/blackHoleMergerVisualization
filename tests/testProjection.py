"""Dome projection geometry against the labeled test sky (decoded from red/green)."""
import math
import os
import tempfile
import unittest

import cv2
import numpy

import camera
import environment
import projection
import renderCli
import settings
import still

domeSize = 512


def decodeLatitude(rgb):
	return rgb[..., 1] * 180.0 - 90.0


class TestDomeProjection(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.sky = environment.makeTestSky()
		# Camera below the target looking straight up, so the dome zenith is world +Z
		cls.values = settings.mergeSettings({'skyPath': '', 'cameraElevation': -90.0, 'domeExterior': 'transparent'})
		cls.rgb, cls.inside = renderCli.renderImage(cls.values, cls.sky)

	def testZenithAtCenter(self):
		latitude = decodeLatitude(self.rgb)
		latitude[~self.inside] = -999.0
		row, column = numpy.unravel_index(numpy.argmax(latitude), latitude.shape)
		center = (domeSize - 1) / 2.0
		self.assertLessEqual(abs(row - center), 1.0)
		self.assertLessEqual(abs(column - center), 1.0)
		halfPixelDegrees = 0.5 * 90.0 / (domeSize / 2.0)
		self.assertGreater(float(latitude[row, column]), 90.0 - 2.0 * halfPixelDegrees)

	def testRimAtNinetyDegrees(self):
		latitude = decodeLatitude(self.rgb)
		pixelDegrees = 90.0 / (domeSize / 2.0)
		middle = domeSize // 2
		rims = {
			'left': latitude[middle, 0],
			'right': latitude[middle, domeSize - 1],
			'top': latitude[0, middle],
			'bottom': latitude[domeSize - 1, middle]
		}
		for name in rims:
			zenithAngle = 90.0 - float(rims[name])
			# Rim pixel center sits half a pixel inside the circle; one pixel of tolerance on the 90-degree horizon
			self.assertLessEqual(abs(zenithAngle - 90.0), pixelDegrees, name + ' rim at ' + str(zenithAngle) + ' degrees')

	def testInsideMaskIsCircle(self):
		self.assertFalse(bool(self.inside[0, 0]))
		self.assertFalse(bool(self.inside[domeSize - 1, domeSize - 1]))
		self.assertTrue(bool(self.inside[domeSize // 2, 0]))
		expectedArea = math.pi / 4.0
		self.assertAlmostEqual(float(self.inside.mean()), expectedArea, places=2)

	def testTransparentExterior(self):
		path = os.path.join(tempfile.mkdtemp(), 'dome.png')
		still.writePng8(path, self.rgb, self.inside, 'transparent')
		image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
		self.assertEqual(image.shape, (domeSize, domeSize, 4))
		self.assertTrue(numpy.all(image[:, :, 3][~self.inside] == 0))
		self.assertTrue(numpy.all(image[:, :, 3][self.inside] == 255))

	def testBlackExterior(self):
		path = os.path.join(tempfile.mkdtemp(), 'dome.png')
		still.writePng8(path, self.rgb, self.inside, 'black')
		image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
		self.assertEqual(image.shape, (domeSize, domeSize, 3))
		self.assertTrue(numpy.all(image[~self.inside] == 0))

	def testViewPitchMovesTargetToFront(self):
		# With 45 degrees of pitch the target should sit 45 degrees from the zenith at the image bottom (front)
		values = settings.mergeSettings({'skyPath': '', 'cameraElevation': 0.0, 'viewPitch': 45.0})
		position, right, top, axis = camera.cameraFrame(values)
		target = numpy.array([values['targetX'], values['targetY'], values['targetZ']])
		toTarget = (target - position) / numpy.linalg.norm(target - position)
		localX = float(numpy.dot(toTarget, right))
		localY = float(numpy.dot(toTarget, top))
		localZ = float(numpy.dot(toTarget, axis))
		self.assertAlmostEqual(math.degrees(math.acos(localZ)), 45.0, places=6)
		self.assertAlmostEqual(localX, 0.0, places=9)
		self.assertLess(localY, 0.0)


def decodeLongitude(rgb):
	return rgb[..., 0] * 360.0


class TestPerspectiveProjection(unittest.TestCase):

	def testConeAroundAxisIsCircle(self):
		# Looking straight up, latitude 70 is a 20-degree cone around the view axis; rectilinear images show cones as circles
		width, height, fieldOfView, coneLatitude = 640, 360, 90.0, 70.0
		sky = environment.makeTestSky()
		values = settings.mergeSettings({'skyPath': '', 'cameraElevation': -90.0, 'projection': 'perspective', 'fieldOfView': fieldOfView, 'outputWidth': width, 'outputHeight': height})
		latitude = decodeLatitude(renderCli.renderImage(values, sky)[0])
		expectedRadius = math.tan(math.radians(90.0 - coneLatitude)) / math.tan(math.radians(fieldOfView / 2.0)) * width / 2.0
		for step in range(8):
			angle = math.radians(step * 45.0)
			radius = 0.0
			while radius < width:
				column = int(width / 2.0 + radius * math.cos(angle))
				row = int(height / 2.0 - radius * math.sin(angle))
				if latitude[row, column] < coneLatitude:
					break
				radius += 0.25
			self.assertAlmostEqual(radius, expectedRadius, delta=1.5, msg='direction ' + str(step * 45) + ' degrees')

	def testHeightDoesNotChangeHorizontalExtent(self):
		short = projection.perspectiveRays(800, 400, 60.0)[0]
		tall = projection.perspectiveRays(800, 600, 60.0)[0]
		numpy.testing.assert_allclose(short[199], tall[299], atol=1e-6)
		numpy.testing.assert_allclose(short[200], tall[300], atol=1e-6)
		# Left edge of the image sits at half the field of view; column 0 center is half a pixel inside
		edgeAngle = math.degrees(math.atan(math.tan(math.radians(30.0)) * (1.0 - 1.0 / 800.0)))
		for rays in (short, tall):
			middleRow = rays.shape[0] // 2
			angle = math.degrees(math.atan2(-float(rays[middleRow, 0, 0]), float(rays[middleRow, 0, 2])))
			self.assertAlmostEqual(angle, edgeAngle, places=3)


class TestEquirectangularProjection(unittest.TestCase):

	def testFullLongitudeCoverage(self):
		width, height = 1500, 900
		sky = environment.makeTestSky()
		# Level camera: local top is world +Z, so image rows are world latitude
		values = settings.mergeSettings({'skyPath': '', 'cameraElevation': 0.0, 'projection': 'equirectangular', 'outputWidth': width, 'outputHeight': height})
		rgb = renderCli.renderImage(values, sky)[0]
		self.assertEqual(rgb.shape, (height, width, 3))
		longitude = decodeLongitude(rgb[height // 2])
		bins = numpy.bincount((longitude // 10.0).astype(int) % 36, minlength=36)
		self.assertTrue(numpy.all(bins > 0), 'empty 10-degree longitude bins: ' + str(numpy.nonzero(bins == 0)[0] * 10))
		steps = numpy.mod(numpy.diff(longitude) + 180.0, 360.0) - 180.0
		self.assertAlmostEqual(float(numpy.median(numpy.abs(steps))), 360.0 / width, delta=0.01)
		self.assertGreater(float(decodeLatitude(rgb[0]).min()), 89.0)
		self.assertLess(float(decodeLatitude(rgb[height - 1]).max()), -89.0)


if __name__ == '__main__':
	unittest.main()
