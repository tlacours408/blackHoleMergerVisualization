"""Sequence resume: an interrupted TIFF job resumes at the first unfinished frame, and changed settings stop it."""
import os
import shutil
import tempfile
import unittest

import cv2
import numpy

import environment
import renderCli
import sequence
import settings
import timeline

# Small unlensed frames keep the job on the CPU and fast
frameSize = 48
firstFrame = 1
lastFrame = 10
interruptAfter = 4


def jobValues():
	values = settings.defaultSettings()
	values.update({'blackHoleEnabled': False, 'skyPath': '', 'projection': 'perspective', 'outputWidth': frameSize, 'outputHeight': frameSize, 'outputFormat': 'tiff16'})
	return values


sky = environment.makeTestSky()


def renderFrame(values):
	return renderCli.renderImage(values, sky)


class FrameLog:
	"""Records which frames a job rendered, and can stop it after a set number."""

	def __init__(self, limit=None):
		self.frames = []
		self.limit = limit

	def shouldContinue(self):
		return self.limit is None or len(self.frames) < self.limit

	def progress(self, rendered, toRender, frame, elapsed):
		self.frames.append(frame)


class TestResume(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.folder)

	def framePath(self, values, frame):
		return os.path.join(self.folder, sequence.frameName(frame, values))

	def testInterruptedJobResumesAtFrameFive(self):
		values = jobValues()
		first = FrameLog(interruptAfter)
		result = sequence.renderSequence(values, [], self.folder, firstFrame, lastFrame, renderFrame, shouldContinue=first.shouldContinue, progress=first.progress)
		self.assertTrue(result['cancelled'])
		self.assertEqual(first.frames, [1, 2, 3, 4])
		# A frame cut off mid-write leaves only its temp file
		with open(os.path.join(self.folder, sequence.tempName(5, values)), 'wb') as partial:
			partial.write(b'cut off')
		second = FrameLog()
		result = sequence.renderSequence(values, [], self.folder, firstFrame, lastFrame, renderFrame, progress=second.progress)
		self.assertEqual(second.frames, [5, 6, 7, 8, 9, 10])
		self.assertEqual(result['skipped'], 4)
		self.assertFalse(result['cancelled'])
		names = sorted(os.listdir(self.folder))
		self.assertEqual(names, sorted([sequence.manifestName] + [sequence.frameName(frame, values) for frame in range(firstFrame, lastFrame + 1)]))
		for frame in range(firstFrame, lastFrame + 1):
			image = cv2.imread(self.framePath(values, frame), cv2.IMREAD_UNCHANGED)
			self.assertEqual(image.shape[:2], (frameSize, frameSize))

	def testChangedSettingStops(self):
		values = jobValues()
		sequence.renderSequence(values, [], self.folder, firstFrame, firstFrame + 1, renderFrame)
		values['skyExposure'] = values['skyExposure'] + 1.0
		with self.assertRaises(sequence.SequenceError) as caught:
			sequence.renderSequence(values, [], self.folder, firstFrame, lastFrame, renderFrame)
		self.assertIn(sequence.mismatchMessage, str(caught.exception))
		self.assertEqual(sequence.finishedFrames(self.folder), {1, 2})

	def testChangedKeysStop(self):
		values = jobValues()
		sequence.renderSequence(values, [], self.folder, firstFrame, firstFrame, renderFrame)
		keyframes = timeline.setKey([], 0.0, values)
		with self.assertRaises(sequence.SequenceError):
			sequence.renderSequence(values, keyframes, self.folder, firstFrame, lastFrame, renderFrame)

	def testOverwriteRendersRangeAndKeepsOthers(self):
		values = jobValues()
		sequence.renderSequence(values, [], self.folder, 1, 4, renderFrame)
		values['skyExposure'] = values['skyExposure'] + 1.0
		log = FrameLog()
		result = sequence.renderSequence(values, [], self.folder, 3, 4, renderFrame, overwrite=True, progress=log.progress)
		self.assertEqual(log.frames, [3, 4])
		self.assertEqual(result['stale'], 2)
		self.assertEqual(sequence.finishedFrames(self.folder), {1, 2, 3, 4})
		self.assertEqual(sequence.folderState(self.folder, sequence.renderHash(values, [])), 'match')

	def testFramesWithoutManifestAreRefused(self):
		values = jobValues()
		with open(self.framePath(values, 0), 'wb') as foreign:
			foreign.write(b'not ours')
		with self.assertRaises(sequence.SequenceError) as caught:
			sequence.renderSequence(values, [], self.folder, 0, 2, renderFrame)
		self.assertIn(sequence.foreignMessage, str(caught.exception))
		self.assertEqual(os.listdir(self.folder), [sequence.frameName(0, values)])

	def testScrubbedCameraKeepsTheHash(self):
		# With keys, the camera controls show keyed values after a scrub; frames never use the base values
		values = jobValues()
		keyframes = timeline.setKey([], 0.0, values)
		scrubbed = dict(values)
		scrubbed['cameraAzimuth'] = 123.0
		self.assertEqual(sequence.renderHash(values, keyframes), sequence.renderHash(scrubbed, keyframes))
		self.assertNotEqual(sequence.renderHash(values, []), sequence.renderHash(scrubbed, []))

	def testShowTimeKeepsTheHash(self):
		# Each frame sets its own show time, so where the timeline sat when the job started does not matter
		values = jobValues()
		moved = dict(values)
		moved['showTime'] = 12.5
		self.assertEqual(sequence.renderHash(values, []), sequence.renderHash(moved, []))

	def testSkyCountsByContentNotPath(self):
		first = os.path.join(self.folder, 'skyA.png')
		second = os.path.join(self.folder, 'skyB.png')
		for skyPath in [first, second]:
			with open(skyPath, 'wb') as skyFile:
				skyFile.write(b'same sky bytes')
		values = jobValues()
		values['skyPath'] = first
		copied = dict(values)
		copied['skyPath'] = second
		self.assertEqual(sequence.renderHash(values, []), sequence.renderHash(copied, []))
		with open(second, 'wb') as skyFile:
			skyFile.write(b'other sky bytes')
		self.assertNotEqual(sequence.renderHash(values, []), sequence.renderHash(copied, []))

	def testDiskTextureCountsByContent(self):
		texturePath = os.path.join(self.folder, 'texture.png')
		cv2.imwrite(texturePath, numpy.full((4, 4, 3), 100, dtype=numpy.uint8))
		values = jobValues()
		values['diskTexturePath'] = texturePath
		before = sequence.renderHash(values, [])
		cv2.imwrite(texturePath, numpy.full((4, 4, 3), 200, dtype=numpy.uint8))
		self.assertNotEqual(sequence.renderHash(values, []), before)

	def testHashUsesGuiPrecision(self):
		values = jobValues()
		finer = dict(values)
		finer['cameraDistance'] = values['cameraDistance'] + 0.1 ** (settings.floatDecimals + 2)
		self.assertEqual(sequence.renderHash(values, []), sequence.renderHash(finer, []))
		finer['cameraDistance'] = values['cameraDistance'] + 0.1 ** settings.floatDecimals
		self.assertNotEqual(sequence.renderHash(values, []), sequence.renderHash(finer, []))

	def testOtherProgramsManifestIsRefused(self):
		values = jobValues()
		with open(os.path.join(self.folder, sequence.manifestName), 'w', encoding='utf-8') as other:
			other.write('{"name": "another tool"}')
		with self.assertRaises(sequence.SequenceError):
			sequence.renderSequence(values, [], self.folder, 0, 1, renderFrame, overwrite=True)
		with open(os.path.join(self.folder, sequence.manifestName), encoding='utf-8') as other:
			self.assertEqual(other.read(), '{"name": "another tool"}')

	def testFramesAreNamedByTimelineFrame(self):
		values = jobValues()
		self.assertEqual(sequence.frameName(0, values), 'frame_000000.tif')
		values['outputFormat'] = 'png8'
		self.assertEqual(sequence.frameName(300, values), 'frame_000300.png')

	def testFramesUseTheirShowTimeAndKeyedCamera(self):
		values = jobValues()
		keyframes = timeline.setKey([], 0.0, values)
		values['cameraAzimuth'] = 90.0
		keyframes = timeline.setKey(keyframes, 1.0, values)
		frameSettings = sequence.frameValues(values, keyframes, 15)
		self.assertEqual(frameSettings['showTime'], 0.5)
		self.assertEqual(frameSettings['cameraAzimuth'], timeline.cameraAt(keyframes, 0.5)['cameraAzimuth'])

	def testBadKeyedFrameStopsBeforeWriting(self):
		values = jobValues()
		# One hole at the origin: a keyed distance of 0.5 M puts the camera inside its 2 M horizon
		values['blackHoleEnabled'] = True
		values['blackHoles'] = 'one'
		keyframes = timeline.setKey([], 0.0, values)
		values['cameraDistance'] = settings.schemaByKey['cameraDistance']['min']
		keyframes = timeline.setKey(keyframes, 1.0, values)
		values['cameraDistance'] = settings.defaultSettings()['cameraDistance']
		with self.assertRaises(sequence.SequenceError):
			sequence.renderSequence(values, keyframes, self.folder, 0, 30, renderFrame)
		self.assertEqual(os.listdir(self.folder), [])


if __name__ == '__main__':
	unittest.main()
