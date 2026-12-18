"""Wave table through the merger: continuous joins, inspiral chirp, ringdown decay and order-independent sheet frames."""
import math
import unittest

import numpy

import environment
import merger
import settings

try:
	import renderer
	gpuError = None
except Exception as error:
	gpuError = error

# Joins are checked this close on either side, in M
joinGap = 1e-6
joinTolerance = 1e-3
# Equal and unequal pairs, both from the default 20 M start
massPairs = [(36.0, 29.0), (30.0, 3.0)]


def joinTimes(values):
	physical = merger.stageLengths(values)[0]
	return [0.0, physical[0], physical[0] + physical[1]]


def phaseRate(values, time):
	step = 0.01
	return (merger.waveState(values, time + step)[0] - merger.waveState(values, time - step)[0]) / (2.0 * step)


class TestWaveform(unittest.TestCase):

	def testContinuousAcrossJoins(self):
		for firstMass, secondMass in massPairs:
			values = settings.mergeSettings({'firstMass': firstMass, 'secondMass': secondMass})
			for join in joinTimes(values):
				before = merger.waveState(values, join - joinGap)
				after = merger.waveState(values, join + joinGap)
				label = str((firstMass, secondMass, join))
				self.assertLess(abs(after[0] - before[0]), joinTolerance, 'phase ' + label)
				self.assertLess(abs(after[1] - before[1]), joinTolerance, 'amplitude ' + label)

	def testInspiralChirps(self):
		values = settings.defaultSettings()
		end = merger.inspiralTime(values)
		# From before the start (the far crests' history) to just before the handoff
		times = numpy.linspace(-2000.0, end - 1.0, 400)
		rates = numpy.array([phaseRate(values, time) for time in times])
		amplitudes = numpy.array([merger.waveState(values, time)[1] for time in times])
		self.assertTrue(bool(numpy.all(numpy.diff(rates) > 0.0)), 'wave frequency must rise through the inspiral')
		self.assertTrue(bool(numpy.all(numpy.diff(amplitudes) > 0.0)), 'wave amplitude must rise through the inspiral')
		# Amplitude is handoff / separation, reaching the merger peak at the handoff
		self.assertAlmostEqual(merger.waveState(values, 0.0)[1], merger.handoffSeparation / values['separation'], places=12)
		self.assertAlmostEqual(merger.waveState(values, end)[1], merger.wavePeakAmplitude, places=9)

	def testPlungeHoldsPeak(self):
		values = settings.defaultSettings()
		start, merge = joinTimes(values)[1:]
		for time in numpy.linspace(start + 1.0, merge - 1.0, 20):
			self.assertEqual(merger.waveState(values, time)[1], merger.wavePeakAmplitude)

	def testRingdownDecaysAtTheMode(self):
		for firstMass, secondMass in massPairs:
			values = settings.mergeSettings({'firstMass': firstMass, 'secondMass': secondMass})
			mass = merger.remnantMass(merger.symmetricMassRatio(firstMass, secondMass))
			merge = joinTimes(values)[2]
			times = merge + numpy.linspace(1.0, merger.ringdownLength(merger.symmetricMassRatio(firstMass, secondMass)), 50)
			logAmplitude = numpy.log([merger.waveState(values, time)[1] for time in times])
			decayTime = -1.0 / numpy.polyfit(times, logAmplitude, 1)[0]
			self.assertLess(abs(decayTime / (mass / merger.ringdownDamping) - 1.0), 0.02)
			# The pattern turns at half the l = m = 2 mode frequency, so the waves oscillate at the mode frequency
			self.assertLess(abs(2.0 * phaseRate(values, merge + 10.0) / (merger.ringdownFrequency / mass) - 1.0), 0.02)

	def testTableNeverExceedsPeak(self):
		values = settings.mergeSettings({'waveSheetEnabled': True})
		for showTime in (0.0, 31.0, 33.0, 40.0):
			sheet = renderer.sheetArguments(values, merger.physicalTime(values, showTime))
			amplitudes = sheet[renderer.sheetHeaderSize + 1::2]
			self.assertLessEqual(float(amplitudes.max()), merger.wavePeakAmplitude + 1e-6)

	def testTablePhaseStaysSmall(self):
		# Whole turns are dropped so float32 keeps the phase exact; cos(2 phase) is unchanged
		values = settings.mergeSettings({'separation': 300.0, 'diskEnabled': False, 'waveSheetEnabled': True})
		time = merger.physicalTime(values, 0.5 * values['inspiralDuration'])
		sheet = renderer.sheetArguments(values, time)
		phases = sheet[renderer.sheetHeaderSize::2].astype(numpy.float64)
		self.assertTrue(0.0 <= phases[0] < 2.0 * math.pi)
		offset = float(sheet[12])
		for index in (0, len(phases) // 2, len(phases) - 1):
			exact = merger.waveState(values, time + offset + index * renderer.sheetTableSpacing)[0]
			self.assertAlmostEqual(math.cos(2.0 * phases[index]), math.cos(2.0 * exact), delta=1e-5)

	@unittest.skipIf(gpuError is not None, 'GPU unavailable')
	def testPeakRipplesAreFoundAtTheOrbit(self):
		# Early ringdown, amplitude near the peak, where the falloff is 1: the full Wave height displacement
		import testWaveSheet
		values = settings.mergeSettings({'waveSheetEnabled': True, 'waveHeight': 10.0, 'diskEnabled': False})
		time = joinTimes(values)[2] + 1.0
		orbitRadius = 0.5 * values['separation']
		# From 0.9 of the orbit out: closer in, the stretched remnant captures some of these vertical rays
		radii = numpy.linspace(0.9, 3.0, 40) * orbitRadius
		angles = numpy.radians(numpy.arange(0.0, 360.0, 3.0))
		xs = numpy.outer(radii, numpy.cos(angles)).ravel()
		ys = numpy.outer(radii, numpy.sin(angles)).ravel()
		hits = testWaveSheet.sheetHits(values, time, xs, ys)
		self.assertFalse(bool(numpy.any(numpy.isnan(hits))))
		signal, radius = testWaveSheet.ripple(values, hits, time)
		phi = numpy.arctan2(hits[:, 1], hits[:, 0])
		expected = numpy.array([math.cos(2.0 * merger.waveState(values, time - radius[index])[0] - 2.0 * phi[index]) for index in range(len(radius))])
		self.assertGreater(float(numpy.abs(signal).max()), 0.9 * values['waveHeight'])
		# Lensing carries a few rays under the remnant, where dividing by the (r / orbit)^2 falloff magnifies float32
		# height rounding; from half the orbit out, float32 and the table's linear interpolation leave about 1e-3 of the height
		outer = radius >= 0.5 * orbitRadius
		self.assertGreater(int(numpy.count_nonzero(outer)), len(radius) // 2)
		self.assertLess(float(numpy.abs(signal / values['waveHeight'] - expected)[outer].max()), 2e-3)

	@unittest.skipIf(gpuError is not None, 'GPU unavailable')
	def testPatternHoldsFarIntoLongInspiral(self):
		# From 300 M the inspiral lasts about 6e8 M; float32 scene times there would scramble the phase
		import testWaveSheet
		values = settings.mergeSettings({'separation': 300.0, 'diskEnabled': False, 'waveSheetEnabled': True, 'waveHeight': 50.0, 'sheetRadius': 40000.0})
		time = merger.physicalTime(values, 0.5 * values['inspiralDuration'])
		self.assertGreater(time, 1e8)
		xs = numpy.linspace(2000.0, 30000.0, 400)
		hits = testWaveSheet.sheetHits(values, time, xs, numpy.zeros_like(xs))
		signal, radius = testWaveSheet.ripple(values, hits, time)
		expected = numpy.array([math.cos(2.0 * merger.waveState(values, time - value)[0]) for value in radius])
		self.assertLess(float(numpy.abs(signal / values['waveHeight'] - expected).max()), 0.05)

	@unittest.skipIf(gpuError is not None, 'GPU unavailable')
	def testFramesRenderInAnyOrder(self):
		sky = environment.makeTestSky()
		values = settings.mergeSettings({'skyPath': '', 'projection': 'perspective', 'outputWidth': 128, 'outputHeight': 72,
			'samplesPerPixel': 1, 'cameraDistance': 300.0, 'cameraElevation': 35.0, 'waveSheetEnabled': True, 'waveHeight': 10.0})
		physical, show = merger.stageLengths(values)
		# Before, during and after the plunge
		showTimes = [show[0] - 1.0, show[0] + 0.5 * show[1], show[0] + show[1] + 1.0]
		forward = [renderer.renderImage(values, sky, sceneTime=merger.physicalTime(values, time))[0] for time in showTimes]
		backward = [renderer.renderImage(values, sky, sceneTime=merger.physicalTime(values, time))[0] for time in reversed(showTimes)]
		backward.reverse()
		for index in range(len(showTimes)):
			numpy.testing.assert_array_equal(forward[index], backward[index])
		# The three moments differ, so the check is not comparing one frame with itself
		self.assertFalse(numpy.array_equal(forward[0], forward[1]))
		self.assertFalse(numpy.array_equal(forward[1], forward[2]))


if __name__ == '__main__':
	unittest.main()
