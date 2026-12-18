"""Circular binary orbit: Kepler period, barycenter, Newtonian motion and unit conversions."""
import math
import unittest

import numpy
from scipy.integrate import solve_ivp

import binary
import merger
import settings

# Equal and 3 to 1 pairs in solar masses, as named in the plan's verification item
massPairs = [(30.0, 30.0), (45.0, 15.0)]
separations = [6.0, 20.0, 300.0]
periodTolerance = 0.001


def newtonianRates(time, state, fractions):
	"""Two point masses with total mass 1: each accelerates toward the other by the other's mass over r^2."""
	first = state[0:3]
	second = state[3:6]
	offset = second - first
	distanceCubed = numpy.linalg.norm(offset) ** 3
	rates = numpy.zeros(12)
	rates[0:6] = state[6:12]
	rates[6:9] = fractions[1] * offset / distanceCubed
	rates[9:12] = -fractions[0] * offset / distanceCubed
	return rates


class TestBinary(unittest.TestCase):

	def testPeriodMatchesKeplerInSeconds(self):
		for firstMass, secondMass in massPairs:
			totalMass = firstMass + secondMass
			for separation in separations:
				meters = separation * binary.metersPerMass(totalMass)
				keplerSeconds = 2.0 * math.pi * math.sqrt(meters ** 3 / (binary.solarMassParameter * totalMass))
				binarySeconds = binary.orbitalPeriod(separation) * binary.secondsPerMass(totalMass)
				self.assertLess(abs(binarySeconds / keplerSeconds - 1.0), periodTolerance)

	def testOrbitReturnsAfterOnePeriod(self):
		for firstMass, secondMass in massPairs:
			period = binary.orbitalPeriod(20.0)
			start = binary.orbitState(firstMass, secondMass, 20.0, 0.0, 37.0)[0]
			half = binary.orbitState(firstMass, secondMass, 20.0, 0.5 * period, 37.0)[0]
			later = binary.orbitState(firstMass, secondMass, 20.0, period, 37.0)[0]
			numpy.testing.assert_allclose(later, start, atol=1e-9)
			numpy.testing.assert_allclose(half, -start, atol=1e-9)

	def testNewtonianIntegrationFollowsOrbit(self):
		# Integrating the two-body equations from the computed start must reproduce the computed orbit, so velocities and period agree with gravity
		for firstMass, secondMass in massPairs:
			separation = 20.0
			period = binary.orbitalPeriod(separation)
			positions, velocities = binary.orbitState(firstMass, secondMass, separation, 0.0)
			start = numpy.concatenate([positions.ravel(), velocities.ravel()])
			fractions = binary.massFractions(firstMass, secondMass)
			sampleTimes = numpy.linspace(0.0, period, 9)
			result = solve_ivp(newtonianRates, (0.0, period), start, t_eval=sampleTimes, args=(fractions,), rtol=1e-11, atol=1e-11)
			self.assertTrue(result.success)
			for index in range(len(sampleTimes)):
				expected = binary.orbitState(firstMass, secondMass, separation, sampleTimes[index])[0].ravel()
				numpy.testing.assert_allclose(result.y[0:6, index], expected, atol=periodTolerance * separation)

	def testBarycenterAndSeparation(self):
		for firstMass, secondMass in massPairs:
			for time in (0.0, 13.0, 400.0):
				positions, velocities = binary.orbitState(firstMass, secondMass, 20.0, time, 90.0, (1.0, 2.0, 3.0))
				fractions = binary.massFractions(firstMass, secondMass)
				numpy.testing.assert_allclose(fractions[0] * positions[0] + fractions[1] * positions[1], 0.0, atol=1e-12)
				numpy.testing.assert_allclose(fractions[0] * velocities[0] + fractions[1] * velocities[1], 0.0, atol=1e-12)
				self.assertAlmostEqual(numpy.linalg.norm(positions[0] - positions[1]), 20.0, places=10)
				# Positions stay in the plane perpendicular to the given normal
				normal = numpy.array([1.0, 2.0, 3.0])
				self.assertAlmostEqual(float(numpy.dot(positions[0], normal)), 0.0, places=10)

	def testHeavierHoleSitsCloserAndOrbitIsCounterclockwise(self):
		positions, velocities = binary.orbitState(45.0, 15.0, 20.0, 0.0)
		numpy.testing.assert_allclose(positions[0], [5.0, 0.0, 0.0], atol=1e-12)
		numpy.testing.assert_allclose(positions[1], [-15.0, 0.0, 0.0], atol=1e-12)
		self.assertGreater(numpy.cross(positions[0], velocities[0])[2], 0.0)

	def testEarthYear(self):
		# Independent of Kepler's formula: Earth at 1 AU around 1 solar mass orbits in one sidereal year, 365.256 days
		astronomicalUnitMeters = 1.495978707e11
		earthSolarMasses = 3.003e-6
		separation = astronomicalUnitMeters / binary.metersPerMass(1.0 + earthSolarMasses)
		days = binary.orbitalPeriod(separation) * binary.secondsPerMass(1.0 + earthSolarMasses) / 86400.0
		self.assertLess(abs(days / 365.256 - 1.0), periodTolerance)

	def testUnitConversions(self):
		# 1 solar mass is 1476.6 m and 4.9255 microseconds in geometric units
		self.assertAlmostEqual(binary.metersPerMass(1.0), 1476.625, places=2)
		self.assertAlmostEqual(binary.secondsPerMass(1.0) * 1e6, 4.92549, places=4)

	def testMassRatioLimit(self):
		self.assertEqual(settings.validateSettings(settings.defaultSettings()), [])
		values = settings.defaultSettings()
		values['firstMass'] = 10.0
		values['secondMass'] = 100.0
		self.assertEqual(settings.validateSettings(values), [])
		values['firstMass'] = 0.235
		values['secondMass'] = 2.35
		self.assertEqual(settings.validateSettings(values), [])
		values['secondMass'] = 2.36
		self.assertEqual(len(settings.validateSettings(values)), 1)

	def testDiskMustClearTheOrbit(self):
		values = settings.defaultSettings()
		values['diskInnerRadius'] = 2.0 * values['separation'] - 0.5
		self.assertEqual(len(settings.validateSettings(values)), 1)
		values['blackHoles'] = 'one'
		self.assertEqual(settings.validateSettings(values), [])
		values['blackHoles'] = 'two'
		values['diskEnabled'] = False
		self.assertEqual(settings.validateSettings(values), [])

	def testHolesForOneAndTwo(self):
		values = settings.defaultSettings()
		rows = merger.holesAt(values, 0.0)
		# Two holes and a remnant that has no mass yet
		self.assertEqual(rows.shape, (3, merger.holeStride))
		self.assertEqual(float(rows[2, 3]), 0.0)
		self.assertAlmostEqual(float(rows[:, 3].sum()), 1.0, places=12)
		# Orbit phase 90 puts the first hole on +Y
		self.assertGreater(rows[0, 1], 0.0)
		self.assertAlmostEqual(float(rows[0, 0]), 0.0, places=9)
		values['blackHoles'] = 'one'
		numpy.testing.assert_array_equal(merger.holesAt(values, 0.0), [[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]])

	def testReadouts(self):
		values = settings.defaultSettings()
		texts = {}
		for readout in settings.readouts:
			texts[readout['key']] = readout['compute'](values)
		self.assertEqual(texts['massRatio'], '1.24 to 1')
		# 20 M for 65 solar masses: 20 * 65 * 1.476625 km
		self.assertEqual(texts['separationInKm'], '1,920 km')


if __name__ == '__main__':
	unittest.main()
