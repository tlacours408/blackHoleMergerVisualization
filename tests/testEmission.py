"""Disk emission: Doppler beaming direction and gravitational redshift against the formulas in trace.cu."""
import math
import unittest

import numpy

import blackbody
import settings
import singleHole

try:
	import cupy
	import renderer
	gpuError = None
except Exception as error:
	gpuError = error

blackSky = numpy.zeros((64, 128, 3), dtype=numpy.float32)
# Camera on +X, 10 degrees above the disk; image right is world +Y
inclinedView = {
	'skyPath': '', 'projection': 'perspective', 'fieldOfView': 60.0, 'cameraElevation': 10.0,
	'outputWidth': 256, 'outputHeight': 256, 'samplesPerPixel': 1, 'diskTurbulence': 0.0
}


def restShare(radius, innerRadius):
	"""Thin-disk temperature over its peak: (r / r_in)^-3/4 (1 - sqrt(r_in / r))^1/4, peaking at 49/36 r_in."""
	def profile(r):
		return (r / innerRadius) ** -0.75 * (1.0 - math.sqrt(innerRadius / r)) ** 0.25
	return profile(radius) / profile(49.0 / 36.0 * innerRadius)


def halfBrightness(values):
	rgb = renderer.renderImage(values, blackSky)[0]
	half = rgb.shape[1] // 2
	return float(rgb[:, :half].sum()), float(rgb[:, half:].sum())


@unittest.skipIf(gpuError is not None, 'GPU unavailable')
class TestEmission(unittest.TestCase):

	def testApproachingSideBrighter(self):
		# Counterclockwise gas at -Y (image left) moves toward the camera on +X
		left, right = halfBrightness(singleHole.settingsFor(inclinedView))
		self.assertGreater(left, 1.5 * right)

	def testReversedRotationReversesAsymmetry(self):
		left, right = halfBrightness(singleHole.settingsFor(dict(inclinedView, diskRotation='clockwise')))
		self.assertGreater(right, 1.5 * left)

	def testNoDopplerIsSymmetric(self):
		left, right = halfBrightness(singleHole.settingsFor(dict(inclinedView, dopplerStrength=0.0)))
		self.assertAlmostEqual(left / right, 1.0, delta=0.01)

	def testRedshiftStrongerAtSmallerRadius(self):
		# Rays dropping straight onto the disk carry no angular momentum, so only gravitational and orbital-time shifts apply
		# Just outside the 6 M inner edge: a ray started exactly at 6 bends inward and crosses at 5.99999.
		# In Kerr-Schild coordinates this ray also drifts inward by about f/2 of its drop, so it starts 1e-4 M up.
		radii = [6.05, 8.0, 15.0]
		directions = cupy.asarray([[0.0, 0.0, -1.0]] * len(radii), dtype=cupy.float32)
		origins = cupy.asarray([[radius, 0.0, 0.0001] for radius in radii], dtype=cupy.float32)
		# Uniform opacity and a hard edge, so brightness is the temperature profile alone
		values = singleHole.settingsFor({'diskTurbulence': 0.0, 'diskOpacityFalloff': 0.0, 'diskEdgeSoftness': 0.0})
		innerRadius = values['diskInnerRadius']
		disk = renderer.diskArguments(values)
		for strength in (1.0, 0.0):
			disk['dopplerStrength'] = strength
			colors = renderer.traceRays(origins, directions, 0.01, 5000, 10000.0, disk)[3].get()
			luminance = colors @ blackbody.luminanceWeights
			shifts = []
			for index in range(len(radii)):
				radius = radii[index]
				# Rest temperature as a share of the peak; dividing out its fourth power leaves g^4
				shift = (luminance[index] / restShare(radius, innerRadius) ** 4.0) ** 0.25
				expected = math.sqrt(1.0 - 2.0 / radius)
				if strength == 1.0:
					expected = math.sqrt(1.0 - 3.0 / radius)
				self.assertAlmostEqual(shift, expected, delta=0.005, msg='r ' + str(radius) + ' strength ' + str(strength))
				shifts.append(shift)
			self.assertTrue(shifts[0] < shifts[1] < shifts[2])


if __name__ == '__main__':
	unittest.main()
