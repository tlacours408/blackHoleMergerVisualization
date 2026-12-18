"""Schwarzschild kernel: capture threshold and Einstein ring."""
import math
import unittest

import numpy

import renderer
import settings
import singleHole

criticalImpact = 3.0 * math.sqrt(3.0)
startDistance = 5000.0
escapeRadius = 10000.0
tolerance = 0.01
maxSteps = 100000


def outcomesFor(impacts):
	"""Rays from far on the -X side travelling +X, offset by impact parameter along Y."""
	impacts = numpy.asarray(impacts, dtype=numpy.float64)
	origins = numpy.zeros((impacts.size, 3))
	origins[:, 0] = -startDistance
	origins[:, 1] = impacts
	directions = numpy.zeros((impacts.size, 3))
	directions[:, 0] = 1.0
	outcomes, escapeDirections, stepCounts = renderer.traceRays(origins, directions, tolerance, maxSteps, escapeRadius)[:3]
	return outcomes.get()


class TestCaptureThreshold(unittest.TestCase):

	def testCriticalImpactParameter(self):
		low = 4.0
		high = 7.0
		self.assertEqual(outcomesFor([low])[0], renderer.outcomeCaptured)
		self.assertEqual(outcomesFor([high])[0], renderer.outcomeEscaped)
		for iteration in range(30):
			middle = 0.5 * (low + high)
			if outcomesFor([middle])[0] == renderer.outcomeCaptured:
				low = middle
			else:
				high = middle
		found = 0.5 * (low + high)
		self.assertLess(abs(found - criticalImpact) / criticalImpact, 0.01, 'critical impact parameter ' + str(found))

	def testEscapeAboveFallBelow(self):
		above = [criticalImpact * 1.01, criticalImpact * 1.5, criticalImpact * 3.0, -criticalImpact * 1.01, -criticalImpact * 3.0]
		below = [criticalImpact * 0.99, criticalImpact * 0.5, 0.0, -criticalImpact * 0.99, -criticalImpact * 0.5]
		self.assertTrue(numpy.all(outcomesFor(above) == renderer.outcomeEscaped))
		self.assertTrue(numpy.all(outcomesFor(below) == renderer.outcomeCaptured))


class TestStepLimit(unittest.TestCase):

	def testNearCriticalRayHitsStepLimit(self):
		# Just above critical, the ray circles the photon sphere far longer than 300 steps
		origins = numpy.array([[-startDistance, criticalImpact * 1.000001, 0.0]])
		directions = numpy.array([[1.0, 0.0, 0.0]])
		outcomes, escapeDirections, stepCounts = renderer.traceRays(origins, directions, tolerance, 300, escapeRadius)[:3]
		self.assertEqual(int(outcomes.get()[0]), renderer.outcomeStepLimit)
		self.assertEqual(int(stepCounts.get()[0]), 300)


class TestStaticObserver(unittest.TestCase):

	def testShadowRadiusAtTenM(self):
		import camera
		import cupy
		import projection
		size = 512
		values = singleHole.settingsFor({'skyPath': '', 'cameraDistance': 10.0, 'cameraAzimuth': 180.0, 'cameraElevation': 0.0})
		position = camera.cameraFrame(values)[0]
		localDirections, inside = projection.domeRays(size, xp=cupy)
		worldDirections = renderer.staticObserverDirections(camera.orientRays(localDirections, values), position)
		outcomes, escapeDirections, stepCounts = renderer.traceRays(position, worldDirections, values['integrationTolerance'], values['maxSteps'], escapeRadius)[:3]
		outcomes = outcomes.get().reshape(size, size)
		expectedDegrees = math.degrees(math.asin(criticalImpact / 10.0 * math.sqrt(1.0 - 2.0 / 10.0)))
		expectedPixels = expectedDegrees / 90.0 * (size / 2.0)
		center = (size - 1) / 2.0
		middle = size // 2
		# Shadow edge along each half-axis: distance from center of the last captured pixel center plus half a pixel
		edges = []
		for line in (outcomes[middle, middle:], outcomes[middle, middle - 1::-1], outcomes[middle:, middle], outcomes[middle - 1::-1, middle]):
			captured = numpy.where(line == renderer.outcomeCaptured)[0]
			edges.append(float(captured.max()) + 1.0)
		for edge in edges:
			self.assertLessEqual(abs(edge - expectedPixels), 1.0, 'shadow edge ' + str(edge) + ' px, expected ' + str(round(expectedPixels, 2)))
		self.assertAlmostEqual(expectedDegrees, 27.7, places=1)

	def testRadialRaysUnchanged(self):
		import cupy
		position = numpy.array([10.0, 0.0, 0.0])
		directions = cupy.asarray([[-1.0, 0.0, 0.0], [1.0, 0.0, 0.0]], dtype=cupy.float32)
		corrected = renderer.staticObserverDirections(directions, position).get()
		self.assertTrue(numpy.allclose(corrected, directions.get(), atol=1e-7))

	def testCameraInsideHorizonRejected(self):
		with self.assertRaises(ValueError):
			singleHole.settingsFor({'cameraDistance': 1.5})
		with self.assertRaises(ValueError):
			singleHole.settingsFor({'cameraDistance': 3.0, 'cameraElevation': 0.0, 'cameraAzimuth': 0.0, 'targetX': -2.0})
		singleHole.settingsFor({'cameraDistance': 1.5, 'blackHoleEnabled': False})


class TestEinsteinRing(unittest.TestCase):

	def testCenteredSymmetricRing(self):
		size = 512
		# Camera on the -X side looking at the hole; the point source sits directly behind it along +X
		values = singleHole.settingsFor({'skyPath': '', 'cameraAzimuth': 180.0, 'cameraElevation': 0.0, 'samplesPerPixel': 1})
		sourceDirection = numpy.array([1.0, 0.0, 0.0])
		pointSky = numpy.zeros((1024, 2048, 3), dtype=numpy.float32)
		# Render with a dark sky; the ring comes from escape directions, not sky colors
		rgb, inside, stats = renderer.renderImage(values, pointSky)
		self.assertTrue(numpy.all(numpy.isfinite(rgb)))

		import camera
		import cupy
		import projection
		position, right, top, axis = camera.cameraFrame(values)
		localDirections, insideMask = projection.domeRays(size, xp=cupy)
		worldDirections = camera.orientRays(localDirections, values)
		outcomes, escapeDirections, stepCounts = renderer.traceRays(position, worldDirections, values['integrationTolerance'], values['maxSteps'], 10000.0)[:3]
		outcomes = outcomes.get().reshape(size, size)
		escape = escapeDirections.get().reshape(size, size, 3)
		angleToSource = numpy.degrees(numpy.arccos(numpy.clip(escape @ sourceDirection, -1.0, 1.0)))
		angleToSource[outcomes != renderer.outcomeEscaped] = 999.0

		# Ring radius per azimuth bin: where the escape direction comes closest to the source
		center = (size - 1) / 2.0
		rows, columns = numpy.mgrid[0:size, 0:size]
		radius = numpy.hypot(columns - center, rows - center)
		azimuth = numpy.arctan2(rows - center, columns - center)
		binCount = 36
		binIndex = ((azimuth + math.pi) / (2.0 * math.pi) * binCount).astype(int) % binCount
		ringRadii = []
		ringPoints = []
		for binNumber in range(binCount):
			selection = (binIndex == binNumber) & (radius > 5.0) & (radius < size / 2.0 - 2.0)
			candidates = numpy.where(selection, angleToSource, 999.0)
			flatIndex = int(numpy.argmin(candidates))
			ringRadii.append(radius.flat[flatIndex])
			ringPoints.append((columns.flat[flatIndex], rows.flat[flatIndex]))
		ringRadii = numpy.array(ringRadii)
		ringPoints = numpy.array(ringPoints, dtype=float)

		meanRadius = float(ringRadii.mean())
		self.assertGreater(meanRadius, 20.0)
		self.assertLessEqual(float(numpy.abs(ringRadii - meanRadius).max()), 2.0, 'ring radii ' + str(ringRadii))
		ringCenter = ringPoints.mean(axis=0)
		self.assertLessEqual(abs(ringCenter[0] - center), 2.0)
		self.assertLessEqual(abs(ringCenter[1] - center), 2.0)


if __name__ == '__main__':
	unittest.main()
