"""Timeline: frame counts at the project frame rate, camera keyframes, playback frame dropping and key storage."""
import json
import os
import shutil
import tempfile
import unittest

import environment
import project
import settings
import timeline

# Rates the plan names: the 30 fps default and a high rate
frameRates = [30.0, 120.0]
# Keys at frame-exact times at both rates, with azimuth past one turn and a distance hold
keySpecs = [
	(0.0, {'cameraAzimuth': 0.0, 'cameraElevation': 15.0, 'cameraRoll': 0.0, 'cameraDistance': 120.0, 'targetX': 0.0, 'targetY': 0.0, 'targetZ': 0.0}),
	(2.0, {'cameraAzimuth': 90.0, 'cameraElevation': 40.0, 'cameraRoll': 5.0, 'cameraDistance': 80.0, 'targetX': 3.0, 'targetY': -2.0, 'targetZ': 1.0}),
	(5.5, {'cameraAzimuth': 720.0, 'cameraElevation': -10.0, 'cameraRoll': -5.0, 'cameraDistance': 80.0, 'targetX': 0.0, 'targetY': 4.0, 'targetZ': 0.0}),
	(10.0, {'cameraAzimuth': 800.0, 'cameraElevation': 20.0, 'cameraRoll': 0.0, 'cameraDistance': 300.0, 'targetX': 1.0, 'targetY': 1.0, 'targetZ': -1.0})
]
# Samples per key segment for the overshoot and smoothness checks
segmentSamples = 200
slopeStep = 1e-6
slopeTolerance = 1e-3


def makeKeys():
	keyframes = []
	for spec in keySpecs:
		values = settings.defaultSettings()
		values.update(spec[1])
		keyframes = timeline.setKey(keyframes, spec[0], values)
	return keyframes


class TestFrames(unittest.TestCase):

	def testSixtySecondsAtDefaultRate(self):
		self.assertEqual(settings.defaultSettings()['frameRate'], 30.0)
		self.assertEqual(timeline.frameCount(60.0, 30.0), 1800)
		self.assertEqual(timeline.frameTime(1800, 30.0), 60.0)

	def testSixtySecondsAtHighRate(self):
		self.assertEqual(timeline.frameCount(60.0, 120.0), 7200)
		self.assertEqual(timeline.frameTime(7200, 120.0), 60.0)

	def testWholeShowEndsAtRingdownEnd(self):
		values = settings.defaultSettings()
		length = values['inspiralDuration'] + values['plungeDuration'] + values['ringdownDuration']
		self.assertEqual(timeline.showLength(values), length)
		self.assertEqual(timeline.lastFrame(values), timeline.frameCount(length, values['frameRate']))

	def testAfterRingdownExtendsShowAndKeepsTimeRunning(self):
		import merger
		values = settings.defaultSettings()
		ringdownEnd = values['inspiralDuration'] + values['plungeDuration'] + values['ringdownDuration']
		values['afterRingdown'] = 15.0
		self.assertEqual(timeline.showLength(values), ringdownEnd + 15.0)
		self.assertEqual(timeline.lastFrame(values), timeline.frameCount(ringdownEnd + 15.0, values['frameRate']))
		physical, show = merger.stageLengths(values)
		pace = physical[2] / show[2]
		atEnd = merger.physicalTime(values, ringdownEnd)
		# Runs on at the ringdown's pace through the extra time, then holds
		self.assertAlmostEqual(merger.physicalTime(values, ringdownEnd + 5.0) - atEnd, 5.0 * pace, places=9)
		self.assertAlmostEqual(merger.physicalTime(values, ringdownEnd + 100.0) - atEnd, 15.0 * pace, places=9)
		self.assertEqual(merger.stageAt(values, merger.physicalTime(values, ringdownEnd + 10.0)), 'ringdown')

	def testFrameRateHasNoUpperLimit(self):
		values = settings.defaultSettings()
		values['frameRate'] = 1e7
		self.assertEqual(settings.validateSettings(values), [])
		values['frameRate'] = 0.0
		self.assertEqual(len(settings.validateSettings(values)), 1)


class TestKeyframes(unittest.TestCase):

	def testExactValuesAtKeysAtBothRates(self):
		keyframes = makeKeys()
		for fps in frameRates:
			for spec in keySpecs:
				frameTime = timeline.frameTime(timeline.frameAt(spec[0], fps), fps)
				self.assertEqual(timeline.cameraAt(keyframes, frameTime), spec[1], str(spec[0]) + ' s at ' + str(fps) + ' fps')

	def testNoOvershootBetweenKeys(self):
		keyframes = makeKeys()
		for segment in range(len(keyframes) - 1):
			start = keyframes[segment]
			end = keyframes[segment + 1]
			for sample in range(1, segmentSamples):
				time = start['time'] + (end['time'] - start['time']) * sample / segmentSamples
				camera = timeline.cameraAt(keyframes, time)
				for key in timeline.keyedKeys:
					low = min(start['camera'][key], end['camera'][key])
					high = max(start['camera'][key], end['camera'][key])
					self.assertGreaterEqual(camera[key], low, key)
					self.assertLessEqual(camera[key], high, key)

	def testSpeedIsContinuousAtKeys(self):
		keyframes = makeKeys()
		for keyframe in keyframes[1:-1]:
			before = timeline.cameraAt(keyframes, keyframe['time'] - slopeStep)
			after = timeline.cameraAt(keyframes, keyframe['time'] + slopeStep)
			for key in timeline.keyedKeys:
				leftSlope = (keyframe['camera'][key] - before[key]) / slopeStep
				rightSlope = (after[key] - keyframe['camera'][key]) / slopeStep
				self.assertAlmostEqual(leftSlope, rightSlope, delta=slopeTolerance * max(1.0, abs(leftSlope)), msg=key)

	def testCurvePassesThroughKeysWithoutStopping(self):
		# Azimuth rises through the 2 s key, so the camera keeps moving there instead of easing to a halt
		keyframes = makeKeys()
		before = timeline.cameraAt(keyframes, 2.0 - slopeStep)['cameraAzimuth']
		after = timeline.cameraAt(keyframes, 2.0 + slopeStep)['cameraAzimuth']
		self.assertGreater((after - before) / (2.0 * slopeStep), 1.0)

	def testAzimuthIsRaw(self):
		values = settings.defaultSettings()
		keyframes = timeline.setKey([], 0.0, values)
		values['cameraAzimuth'] = 720.0
		keyframes = timeline.setKey(keyframes, 4.0, values)
		self.assertAlmostEqual(timeline.cameraAt(keyframes, 2.0)['cameraAzimuth'], 360.0, places=9)

	def testHoldsOutsideKeysAndNoKeysLeavesCamera(self):
		keyframes = makeKeys()
		self.assertEqual(timeline.cameraAt(keyframes, 30.0), keySpecs[-1][1])
		self.assertIsNone(timeline.cameraAt([], 3.0))
		values = settings.defaultSettings()
		values['cameraAzimuth'] = 12.0
		applied = timeline.applyKeys(values, [], 3.0)
		self.assertEqual(applied['cameraAzimuth'], 12.0)
		self.assertEqual(applied['showTime'], 3.0)
		self.assertEqual(values['showTime'], 0.0)

	def testSetKeyReplacesAndSorts(self):
		keyframes = makeKeys()
		values = settings.defaultSettings()
		values['cameraDistance'] = 55.0
		keyframes = timeline.setKey(keyframes, 2.0, values)
		self.assertEqual(len(keyframes), len(keySpecs))
		self.assertEqual(keyframes[1]['camera']['cameraDistance'], 55.0)
		keyframes = timeline.setKey(keyframes, 1.0, values)
		self.assertEqual([keyframe['time'] for keyframe in keyframes], [0.0, 1.0, 2.0, 5.5, 10.0])
		keyframes = timeline.deleteKey(keyframes, 1.0)
		self.assertEqual(timeline.keyIndexAt(keyframes, 1.0), -1)
		self.assertEqual(len(keyframes), len(keySpecs))


class TestPlayback(unittest.TestCase):

	def testTenSecondsOfWallTimeReachesTenSeconds(self):
		fps = 30.0
		endFrame = timeline.frameAt(10.0, fps)
		self.assertEqual(timeline.playbackFrame(0, endFrame, fps, 10.0), endFrame)
		self.assertEqual(timeline.frameTime(endFrame, fps), 10.0)
		self.assertLess(timeline.playbackFrame(0, endFrame, fps, 9.9), endFrame)

	def testSlowPreviewDropsFrames(self):
		# A preview that takes half a second lands on the frame the clock is at, not the next one in line
		self.assertEqual(timeline.playbackFrame(0, 1200, 30.0, 0.5), 15)
		self.assertEqual(timeline.playbackFrame(100, 1200, 30.0, 1.0), 130)
		self.assertEqual(timeline.playbackFrame(100, 120, 30.0, 5.0), 120)


class TestKeyStorage(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.folder)

	def testKeysRoundTrip(self):
		path = os.path.join(self.folder, 'keys' + project.fileExtension)
		keyframes = makeKeys()
		project.saveProject(path, settings.defaultSettings(), keyframes)
		self.assertEqual(project.loadKeyframes(path), keyframes)

	def testOlderFileHasNoKeys(self):
		path = os.path.join(self.folder, 'older' + project.fileExtension)
		project.saveProject(path, settings.defaultSettings())
		with open(path, encoding='utf-8') as projectFile:
			document = json.load(projectFile)
		del document['keyframes']
		with open(path, 'w', encoding='utf-8') as projectFile:
			json.dump(document, projectFile)
		self.assertEqual(project.loadKeyframes(path), [])
		self.assertEqual(project.loadProject(path)['frameRate'], 30.0)

	def testDuplicateKeyTimesAreRefused(self):
		path = os.path.join(self.folder, 'duplicate' + project.fileExtension)
		project.saveProject(path, settings.defaultSettings(), makeKeys())
		with open(path, encoding='utf-8') as projectFile:
			document = json.load(projectFile)
		document['keyframes'].append(document['keyframes'][1])
		with open(path, 'w', encoding='utf-8') as projectFile:
			json.dump(document, projectFile)
		with self.assertRaises(ValueError):
			project.loadKeyframes(path)

	def testBadKeyIsRefused(self):
		path = os.path.join(self.folder, 'bad' + project.fileExtension)
		keyframes = makeKeys()
		keyframes[1]['camera']['cameraElevation'] = 95.0
		with self.assertRaises(ValueError):
			project.saveProject(path, settings.defaultSettings(), keyframes)
		self.assertFalse(os.path.exists(path))


if __name__ == '__main__':
	unittest.main()
