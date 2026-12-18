"""Inspiral: Peters decay, chirping frequency, handoff at 6 M and the presentation clock."""
import math
import unittest

import numpy
from scipy.integrate import solve_ivp

import binary
import merger
import settings

massPairs = [(30.0, 30.0), (45.0, 15.0), (36.0, 29.0)]
tolerance = 0.001


def peters(time, state, nu):
	"""Separation and orbit angle: da/dt = -(64/5) nu / a^3, dangle/dt = a^-1.5."""
	separation = state[0]
	return [-64.0 / 5.0 * nu / separation ** 3, separation ** -1.5]


class TestMerger(unittest.TestCase):

	def testSeparationFollowsFourthPowerLaw(self):
		for firstMass, secondMass in massPairs:
			nu = merger.symmetricMassRatio(firstMass, secondMass)
			start = 20.0
			times = numpy.linspace(0.0, merger.handoffTime(start, nu), 50)
			for time in times:
				expected = (start ** 4 - 256.0 / 5.0 * nu * time) ** 0.25
				self.assertLess(abs(merger.separationAt(start, nu, time) / expected - 1.0), tolerance)

	def testMatchesIntegratedRadiationLoss(self):
		# Integrating Peters' equations directly must agree with the closed forms for separation and angle
		for firstMass, secondMass in massPairs:
			nu = merger.symmetricMassRatio(firstMass, secondMass)
			start = 20.0
			end = merger.handoffTime(start, nu)
			times = numpy.linspace(0.0, end, 25)
			result = solve_ivp(peters, (0.0, end), [start, 0.0], t_eval=times, args=(nu,), rtol=1e-10, atol=1e-10)
			self.assertTrue(result.success)
			for index in range(len(times)):
				self.assertLess(abs(merger.separationAt(start, nu, times[index]) / result.y[0, index] - 1.0), tolerance)
				angle = merger.orbitAngleAt(start, nu, times[index])
				self.assertLess(abs(angle - result.y[1, index]), tolerance * max(result.y[1, index], 1.0))

	def testFrequencyRisesAndHandoffAtSix(self):
		values = settings.defaultSettings()
		nu = merger.symmetricMassRatio(values['firstMass'], values['secondMass'])
		end = merger.inspiralTime(values)
		times = numpy.linspace(0.0, end, 400)
		frequencies = [binary.angularFrequency(merger.separationAt(values['separation'], nu, time)) for time in times]
		self.assertTrue(numpy.all(numpy.diff(frequencies) > 0.0))
		self.assertAlmostEqual(merger.separationAt(values['separation'], nu, end), merger.handoffSeparation, places=9)
		self.assertEqual(merger.separationAt(values['separation'], nu, 2.0 * end), merger.handoffSeparation)
		self.assertGreater(merger.separationAt(values['separation'], nu, 0.999 * end), merger.handoffSeparation)

	def testHandoffFrequencyMatchesKnownValue(self):
		# Gravitational-wave frequency at 6 M is about 4400 Hz divided by the total mass in solar masses
		totalMass = 65.0
		orbitHz = binary.angularFrequency(merger.handoffSeparation) / binary.secondsPerMass(totalMass) / (2.0 * math.pi)
		self.assertLess(abs(2.0 * orbitHz / (4397.0 / totalMass) - 1.0), tolerance)

	def testPositionsShrinkAndTurn(self):
		values = settings.defaultSettings()
		start = merger.inspiralPositions(values, 0.0)
		numpy.testing.assert_allclose(start, binary.orbitState(values['firstMass'], values['secondMass'], values['separation'], 0.0, values['orbitPhase'])[0], atol=1e-12)
		end = merger.inspiralPositions(values, merger.inspiralTime(values))
		self.assertAlmostEqual(float(numpy.linalg.norm(end[0] - end[1])), merger.handoffSeparation, places=9)
		# Counterclockwise about +Z, like the circular orbit
		early = merger.inspiralPositions(values, 1.0)
		self.assertGreater(float(numpy.cross(start[0], early[0])[2]), 0.0)

	def testPresentationClockIsLinearAndMonotonic(self):
		values = settings.defaultSettings()
		end = merger.inspiralTime(values)
		self.assertEqual(merger.physicalTime(values, 0.0), 0.0)
		self.assertAlmostEqual(merger.physicalTime(values, values['inspiralDuration']), end, places=6)
		self.assertAlmostEqual(merger.physicalTime(values, values['inspiralDuration'] / 4.0), end / 4.0, places=6)
		# Since Phase 13 the clock continues through the plunge and ringdown and holds at the ringdown's end
		physical, show = merger.stageLengths(values)
		samples = [merger.physicalTime(values, seconds) for seconds in numpy.linspace(-5.0, 2.0 * sum(show), 301)]
		self.assertTrue(numpy.all(numpy.diff(samples) >= 0.0))
		self.assertAlmostEqual(samples[-1], sum(physical), places=6)

	def testReadouts(self):
		values = settings.defaultSettings()
		texts = {}
		for readout in settings.readouts:
			texts[readout['key']] = readout['compute'](values)
		# 36 and 29 solar masses from 20 M: about 12544 M, 4.02 s, 34.2 orbits
		self.assertEqual(texts['realInspiralDuration'], '4.02 s')
		self.assertEqual(texts['timeScale'], '0.134 real s per show s')
		self.assertEqual(texts['inspiralOrbits'], '34.2')
		self.assertEqual(merger.readableDuration(2.0 * 86400.0), '2 days')


if __name__ == '__main__':
	unittest.main()
