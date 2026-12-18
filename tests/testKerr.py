"""Kerr remnant: Schwarzschild limit, Bardeen shadow edges, static camera and the merger's spin."""
import math
import unittest

import numpy

import kerrSchild
import merger
import renderer
import settings
import singleHole

startDistance = 5000.0
escapeRadius = 10000.0
tolerance = 0.01
maxSteps = 100000
# Spin for the edge-on Bardeen check, as the plan names it
testSpin = 0.9
# Impact parameter scan step in M; the found edges are good to half of it
scanStep = 0.002
# Bardeen check: edges and offset within this share of the shadow's width
shadowTolerance = 0.02


def holeRow(spin):
	"""One unstretched hole of mass 1 at the origin with the given dimensionless spin about +Z."""
	row = numpy.zeros(merger.holeStride)
	row[3] = 1.0
	row[merger.spinColumn] = spin
	return row


def equatorialPhotonOrbit(spin, prograde):
	"""Radius and L/E (xi, positive along the spin) of the equatorial circular photon orbit (Bardeen 1972)."""
	sign = -1.0
	if not prograde:
		sign = 1.0
	radius = 2.0 * (1.0 + math.cos(2.0 / 3.0 * math.acos(sign * spin)))
	xi = -(radius ** 3 - 3.0 * radius ** 2 + spin * spin * radius + spin * spin) / (spin * (radius - 1.0))
	return radius, xi


def capturedImpacts(spin, low, high):
	"""Equatorial rays from far on the +X side travelling -X, offset along Y. Returns impacts and capture flags.

	The traced momentum is (-1, 0, 0) at y = b, so the physical photon's L/E is -(x p_y - y p_x) = -b.
	"""
	impacts = numpy.arange(low, high, scanStep)
	origins = numpy.zeros((impacts.size, 3))
	origins[:, 0] = startDistance
	origins[:, 1] = impacts
	directions = numpy.zeros((impacts.size, 3))
	directions[:, 0] = -1.0
	outcomes = renderer.traceRays(origins, directions, tolerance, maxSteps, escapeRadius, holes=[holeRow(spin)])[0].get()
	return impacts, outcomes == renderer.outcomeCaptured


class TestSchwarzschildLimit(unittest.TestCase):

	def testPhaseThreeShadowWithZeroSpin(self):
		import camera
		import cupy
		import projection
		size = 512
		# The Phase 3 scene: one hole, camera 30 M out, 512 dome, here with an explicit zero-spin row
		values = singleHole.settingsFor({'skyPath': '', 'cameraAzimuth': 180.0, 'cameraElevation': 0.0})
		position = camera.cameraFrame(values)[0]
		holes = [holeRow(0.0)]
		localDirections, inside = projection.domeRays(size, xp=cupy)
		worldDirections = renderer.staticObserverDirections(camera.orientRays(localDirections, values), position, holes)
		outcomes = renderer.traceRays(position, worldDirections, values['integrationTolerance'], values['maxSteps'], escapeRadius, holes=holes)[0]
		outcomes = outcomes.get().reshape(size, size)
		distance = values['cameraDistance']
		expectedDegrees = math.degrees(math.asin(3.0 * math.sqrt(3.0) / distance * math.sqrt(1.0 - 2.0 / distance)))
		expectedPixels = expectedDegrees / 90.0 * (size / 2.0)
		middle = size // 2
		for line in (outcomes[middle, middle:], outcomes[middle, middle - 1::-1], outcomes[middle:, middle], outcomes[middle - 1::-1, middle]):
			edge = float(numpy.where(line == renderer.outcomeCaptured)[0].max()) + 1.0
			self.assertLessEqual(abs(edge - expectedPixels), 1.0, 'shadow edge ' + str(edge) + ' px, expected ' + str(round(expectedPixels, 2)))


class TestBardeenShadow(unittest.TestCase):

	def testEdgeOnShadowEdgesAndOffset(self):
		proRadius, proXi = equatorialPhotonOrbit(testSpin, True)
		retroRadius, retroXi = equatorialPhotonOrbit(testSpin, False)
		# Analytic values for a = 0.9: prograde orbit 1.558 M with xi 2.85, retrograde 3.910 M with xi -6.83
		self.assertAlmostEqual(proRadius, 1.558, places=2)
		self.assertAlmostEqual(retroRadius, 3.910, places=2)
		impacts, captured = capturedImpacts(testSpin, -proXi - 1.0, -retroXi + 1.0)
		xiCaptured = -impacts[captured]
		width = retroXi - proXi
		foundPro = float(xiCaptured.max()) + 0.5 * scanStep
		foundRetro = float(xiCaptured.min()) - 0.5 * scanStep
		message = 'found xi ' + str(round(foundRetro, 4)) + ' to ' + str(round(foundPro, 4)) + ', Bardeen ' + str(round(retroXi, 4)) + ' to ' + str(round(proXi, 4))
		# One unbroken captured band: the shadow's equator
		self.assertEqual(int(numpy.count_nonzero(numpy.diff(captured.astype(int)) != 0)), 2, message)
		# The flattened (prograde) edge and the far edge
		self.assertLess(abs(foundPro - proXi), shadowTolerance * abs(width), message)
		self.assertLess(abs(foundRetro - retroXi), shadowTolerance * abs(width), message)
		# Horizontal offset of the shadow's center, toward the retrograde side
		offset = 0.5 * (foundPro + foundRetro)
		self.assertLess(abs(offset - 0.5 * (proXi + retroXi)), shadowTolerance * abs(width), message)
		self.assertLess(offset, -1.5, message)

	def testZeroSpinIsSymmetric(self):
		critical = 3.0 * math.sqrt(3.0)
		impacts, captured = capturedImpacts(0.0, -critical - 0.5, critical + 0.5)
		self.assertLess(abs(float(impacts[captured].max()) + 0.5 * scanStep - critical), scanStep)
		self.assertLess(abs(float(impacts[captured].min()) - 0.5 * scanStep + critical), scanStep)

	def testHorizonCaptureRadius(self):
		row = holeRow(testSpin)
		self.assertAlmostEqual(kerrSchild.horizonRadius(row), 1.0 + math.sqrt(1.0 - testSpin * testSpin), places=12)
		# Radial rays from just outside r+ escape outward and fall inward when aimed in
		outside = kerrSchild.horizonRadius(row) + 0.05
		origins = numpy.array([[outside, 0.0, 0.0], [0.0, 0.0, 2.0 * outside]])
		inward = numpy.array([[-1.0, 0.0, 0.0], [0.0, 0.0, -1.0]])
		outcomes = renderer.traceRays(origins, inward, tolerance, maxSteps, escapeRadius, holes=[row])[0].get()
		self.assertTrue(numpy.all(outcomes == renderer.outcomeCaptured))


class TestStaticCamera(unittest.TestCase):

	def testTangentialRaysMatchBoyerLindquist(self):
		import cupy
		# Static camera on the equator at Boyer-Lindquist radius 6, which is Kerr-Schild rho = sqrt(r^2 + a^2).
		# The camera's axes are a convention, so compare what no rotation changes: the largest and smallest
		# L/E over every view direction in the equatorial plane, which belong to the tangential rays.
		radius = 6.0
		spin = testSpin
		position = numpy.array([math.sqrt(radius * radius + spin * spin), 0.0, 0.0])
		rows = [holeRow(spin)]
		gtt = -(1.0 - 2.0 / radius)
		gtphi = -2.0 * spin / radius
		gphiphi = radius * radius + spin * spin + 2.0 * spin * spin / radius
		angles = numpy.radians(numpy.arange(0.0, 360.0, 0.05))
		fan = numpy.stack([numpy.cos(angles), numpy.sin(angles), numpy.zeros_like(angles)], axis=1)
		corrected = renderer.staticObserverDirections(cupy.asarray(fan, dtype=cupy.float32), position, rows).get().astype(numpy.float64)
		# Scale to the null momentum with p_t = -1, as trace.cu does
		quadratic = numpy.ones(len(angles))
		linear = numpy.zeros(len(angles))
		constant = numpy.ones(len(angles))
		for row in kerrSchild.tracedRows(rows):
			strength, null, holeRadius = kerrSchild.holeTerms(position, row)
			along = corrected @ null[1:]
			quadratic -= strength * along * along
			linear += strength * along
			constant += strength
		scale = (linear + numpy.sqrt(linear * linear + quadratic * constant)) / quadratic
		momentum = scale[:, numpy.newaxis] * corrected
		xi = -(position[0] * momentum[:, 1] - position[1] * momentum[:, 0])
		for sense, found in ((1.0, float(xi.max())), (-1.0, float(xi.min()))):
			expected = (gtphi / math.sqrt(-gtt) + sense * math.sqrt(gphiphi - gtphi * gtphi / gtt)) / math.sqrt(-gtt)
			self.assertAlmostEqual(found, expected, delta=1e-5 * abs(expected))

	def testCameraInsideStaticLimitRejected(self):
		rows = kerrSchild.tracedRows([holeRow(testSpin)])
		# The equatorial static limit is 2 M (Boyer-Lindquist); Kerr-Schild rho = sqrt(r^2 + a^2)
		with self.assertRaises(ValueError):
			kerrSchild.staticFrame(numpy.array([math.sqrt(1.9 ** 2 + testSpin ** 2), 0.0, 0.0]), rows)
		kerrSchild.staticFrame(numpy.array([math.sqrt(2.1 ** 2 + testSpin ** 2), 0.0, 0.0]), rows)

	def testCameraAtHoleCenterRejectedWithoutWarnings(self):
		import warnings
		# The metric is singular at the center, so the horizon test must run before it is built
		with warnings.catch_warnings():
			warnings.simplefilter('error')
			with self.assertRaises(ValueError):
				singleHole.settingsFor({'cameraDistance': 30.0, 'cameraAzimuth': 0.0, 'cameraElevation': 0.0, 'targetX': -30.0})


class TestMergerSpin(unittest.TestCase):

	def testSpinFollowsMassWeight(self):
		values = settings.defaultSettings()
		nu = merger.symmetricMassRatio(values['firstMass'], values['secondMass'])
		finalSpin = merger.remnantSpin(nu)
		inspiralEnd = merger.inspiralTime(values)
		for time in (0.0, inspiralEnd + 0.25 * merger.plungeLength, inspiralEnd + 0.5 * merger.plungeLength, inspiralEnd + merger.plungeLength + 10.0):
			rows = merger.holesAt(values, time)
			weight = merger.pairState(values, time)[2]
			self.assertAlmostEqual(rows[2, merger.spinColumn], weight * finalSpin, places=12)
			self.assertEqual(float(rows[0, merger.spinColumn]), 0.0)
			self.assertEqual(float(rows[1, merger.spinColumn]), 0.0)
		self.assertAlmostEqual(merger.holesAt(values, inspiralEnd + merger.plungeLength + 10.0)[2, merger.spinColumn], finalSpin, places=12)

	def testReadoutShowsRenderedSpin(self):
		values = settings.defaultSettings()
		self.assertTrue(settings.remnantSpinText(values).startswith('0.000 now'))
		values['showTime'] = values['inspiralDuration'] + values['plungeDuration'] + 1.0
		finalText = '{:.3f}'.format(merger.remnantSpin(merger.symmetricMassRatio(values['firstMass'], values['secondMass'])))
		self.assertEqual(settings.remnantSpinText(values), finalText + ' now, ' + finalText + ' once merged')


if __name__ == '__main__':
	unittest.main()
