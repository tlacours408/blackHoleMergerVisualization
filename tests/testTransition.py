"""Inspiral to plunge to ringdown: continuous joins, one remnant, decaying ringdown, order-free frames."""
import math
import unittest

import numpy

import environment
import merger
import renderer
import settings

# Each join sampled this far either side, in M
joinOffset = 1e-7
joinTolerance = 1e-5
massPairs = [(36.0, 29.0), (30.0, 30.0), (100.0, 10.0)]


def joinTimes(values):
	physical = merger.stageLengths(values)[0]
	return [physical[0], physical[0] + physical[1]]


def captureMask(rgb):
	# Captured rays render exactly black; the labeled test sky has no black directions
	return numpy.all(rgb == 0.0, axis=2)


class TestTransition(unittest.TestCase):

	def testJoinsAreContinuous(self):
		for firstMass, secondMass in massPairs:
			values = settings.mergeSettings({'firstMass': firstMass, 'secondMass': secondMass})
			for join in joinTimes(values):
				before = merger.holesAt(values, join - joinOffset)
				after = merger.holesAt(values, join + joinOffset)
				numpy.testing.assert_allclose(after, before, atol=joinTolerance, err_msg='holes jump at ' + str(join) + ' M')

	def testPlungeContinuesTheInspiralMotion(self):
		# Separation speed and angular velocity carry across the handoff, and the plunge ends at rest
		step = 1e-3
		for firstMass, secondMass in massPairs:
			values = settings.mergeSettings({'firstMass': firstMass, 'secondMass': secondMass})
			handoff, mergeTime = joinTimes(values)
			rates = []
			for time in (handoff - step, handoff + step):
				before = merger.pairState(values, time - step / 2.0)
				after = merger.pairState(values, time + step / 2.0)
				rates.append(((after[0] - before[0]) / step, (after[1] - before[1]) / step))
			self.assertLess(abs(rates[1][0] / rates[0][0] - 1.0), 0.01, 'separation speed jumps at the handoff')
			self.assertLess(abs(rates[1][1] / rates[0][1] - 1.0), 0.01, 'orbit angular velocity jumps at the handoff')
			endRate = (merger.pairState(values, mergeTime)[0] - merger.pairState(values, mergeTime - step)[0]) / step
			self.assertLess(abs(endRate), 1e-4)

	def testCameraHorizonCheckUsesShowTime(self):
		# A camera at the barycenter is clear of both holes during the inspiral but inside the merged hole
		atCenter = {'cameraDistance': 0.5, 'showTime': 0.0}
		settings.mergeSettings(atCenter)
		with self.assertRaises(ValueError):
			settings.mergeSettings(dict(atCenter, showTime=40.0))

	def testCameraInsideStretchedHorizonRejected(self):
		# Along the bar at the ringdown start the horizon reaches 2 M_f (1 + stretch); 2.3 M_f is inside it but outside the round horizon
		values = settings.defaultSettings()
		ringdownShow = values['inspiralDuration'] + values['plungeDuration']
		row = merger.holesAt(values, merger.physicalTime(values, ringdownShow))[2]
		barAzimuth = math.degrees(math.atan2(row[6], row[5]))
		alongBar = {'cameraDistance': 2.3 * row[3], 'cameraAzimuth': barAzimuth, 'cameraElevation': 0.0, 'showTime': ringdownShow}
		with self.assertRaises(ValueError):
			settings.mergeSettings(alongBar)
		# Across the bar the same distance is outside
		settings.mergeSettings(dict(alongBar, cameraAzimuth=barAzimuth + 90.0))

	def testShowClockIsContinuousAtStageBoundaries(self):
		values = settings.defaultSettings()
		show = merger.stageLengths(values)[1]
		for boundary in (show[0], show[0] + show[1]):
			self.assertLess(abs(merger.physicalTime(values, boundary + 1e-9) - merger.physicalTime(values, boundary - 1e-9)), joinTolerance)

	def testStagesFollowShowTime(self):
		values = settings.defaultSettings()
		expected = [(29.9, 'inspiral'), (30.1, 'plunge'), (33.9, 'plunge'), (34.1, 'ringdown'), (500.0, 'ringdown')]
		for showTime, stage in expected:
			self.assertEqual(merger.stageAt(values, merger.physicalTime(values, showTime)), stage)

	def testOneFinalRemnant(self):
		for firstMass, secondMass in massPairs:
			values = settings.mergeSettings({'firstMass': firstMass, 'secondMass': secondMass})
			nu = merger.symmetricMassRatio(firstMass, secondMass)
			for time in (joinTimes(values)[1], joinTimes(values)[1] + 10.0, 1e9):
				rows = merger.holesAt(values, time)
				massive = rows[rows[:, 3] > 0.0]
				self.assertEqual(len(massive), 1)
				self.assertAlmostEqual(float(massive[0, 3]), merger.remnantMass(nu), places=12)
				numpy.testing.assert_allclose(massive[0, 0:3], 0.0, atol=1e-12)

	def testMassWeightMovesSmoothlyToRemnant(self):
		values = settings.defaultSettings()
		start, end = joinTimes(values)
		previousRemnant = -1.0
		for time in numpy.linspace(start, end, 101):
			rows = merger.holesAt(values, time)
			# The remnant only gains weight while the holes lose it
			self.assertGreaterEqual(rows[2, 3], previousRemnant)
			previousRemnant = rows[2, 3]
			separation = float(numpy.linalg.norm(rows[0, 0:3] - rows[1, 0:3]))
			self.assertLessEqual(separation, merger.handoffSeparation + 1e-9)

	def testRingdownEnvelopeDeclines(self):
		values = settings.defaultSettings()
		ringdownStart = joinTimes(values)[1]
		physical = merger.stageLengths(values)[0]
		times = numpy.linspace(ringdownStart, ringdownStart + physical[2], 200)
		envelope = [merger.stretchAt(values, time) for time in times]
		self.assertAlmostEqual(envelope[0], merger.stretchStart, places=12)
		self.assertTrue(numpy.all(numpy.diff(envelope) < 0.0))
		self.assertAlmostEqual(envelope[-1], merger.stretchStart * merger.ringdownEndEnvelope, places=9)
		# Seen along a fixed direction the rotating bar is a damped sinusoid: successive peaks shrink
		projected = []
		for time in times:
			angle = math.radians(merger.stretchAngleAt(values, time))
			projected.append(merger.stretchAt(values, time) * math.cos(2.0 * angle))
		projected = numpy.array(projected)
		peaks = [projected[index] for index in range(1, len(projected) - 1) if projected[index] > projected[index - 1] and projected[index] >= projected[index + 1]]
		self.assertGreaterEqual(len(peaks), 2)
		self.assertTrue(numpy.all(numpy.diff(peaks) < 0.0))

	def testRemnantFitsMatchPublishedValues(self):
		# Equal non-spinning holes: numerical relativity gives about 4.8 percent radiated and spin 0.686
		self.assertAlmostEqual(1.0 - merger.remnantMass(0.25), 0.0483, places=3)
		self.assertAlmostEqual(merger.remnantSpin(0.25), 0.686, places=2)
		# Small mass ratio limit: energy radiated tends to the ISCO binding energy times nu
		smallNu = 1e-6
		self.assertAlmostEqual((1.0 - merger.remnantMass(smallNu)) / smallNu, 1.0 - math.sqrt(8.0 / 9.0), places=5)

	def testRemnantShadowStartsElongated(self):
		# Looking straight down the orbit axis, the bar lies across the view
		view = {
			'skyPath': '', 'projection': 'perspective', 'fieldOfView': 60.0, 'outputWidth': 192, 'outputHeight': 192,
			'samplesPerPixel': 1, 'cameraElevation': 90.0, 'cameraDistance': 30.0, 'diskEnabled': False
		}
		sky = environment.makeTestSky()
		values = settings.mergeSettings(view)
		ringdownStart = joinTimes(values)[1]
		ratios = []
		for time in (ringdownStart, ringdownStart + merger.stageLengths(values)[0][2]):
			mask = captureMask(renderer.renderImage(values, sky, sceneTime=time)[0])
			rows = numpy.nonzero(mask.any(axis=1))[0]
			columns = numpy.nonzero(mask.any(axis=0))[0]
			height = rows.max() - rows.min() + 1
			width = columns.max() - columns.min() + 1
			ratios.append(max(height, width) / min(height, width))
		self.assertGreater(ratios[0], 1.15, 'shadow not elongated at the start of the ringdown')
		self.assertLess(ratios[1], 1.05, 'shadow not round at the end of the ringdown')

	def testFramesRenderInAnyOrder(self):
		values = settings.mergeSettings({'skyPath': '', 'outputWidth': 96, 'outputHeight': 96, 'samplesPerPixel': 1})
		sky = environment.makeTestSky()
		# Before, during and after the plunge, in show seconds
		showTimes = [29.0, 32.0, 36.0]
		forward = {}
		for showTime in showTimes:
			forward[showTime] = renderer.renderImage(dict(values, showTime=showTime), sky)[0]
		for showTime in reversed(showTimes):
			frame = renderer.renderImage(dict(values, showTime=showTime), sky)[0]
			self.assertTrue(bool(numpy.all(numpy.isfinite(frame))))
			numpy.testing.assert_array_equal(frame, forward[showTime])
		self.assertFalse(numpy.array_equal(forward[29.0], forward[36.0]))


if __name__ == '__main__':
	unittest.main()
