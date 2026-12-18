"""Video export: a 30-frame 1280 by 720 sequence encodes at its frame rate, frame count and size; bad folders are refused."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

import environment
import renderCli
import sequence
import settings
import video

sky = environment.makeTestSky()
# The plan's probe case; frames start at 100 so the encode must honour the first frame number
probeWidth = 1280
probeHeight = 720
probeFirstFrame = 100
probeFrameCount = 30
smallSize = 64


def sequenceValues(width, height, frameRate):
	values = settings.defaultSettings()
	values.update({'blackHoleEnabled': False, 'skyPath': '', 'projection': 'perspective', 'outputWidth': width, 'outputHeight': height, 'outputFormat': 'png8', 'frameRate': frameRate})
	return values


def renderFrame(values):
	return renderCli.renderImage(values, sky)


def renderFolder(folder, values, firstFrame, lastFrame):
	sequence.renderSequence(values, [], folder, firstFrame, lastFrame, renderFrame)


class ProgressLog:
	"""Records progress reports; stop makes the first report cancel the encode."""

	def __init__(self, stop=False):
		self.reports = []
		self.stop = stop

	def report(self, framesDone, frameCount):
		self.reports.append((framesDone, frameCount))
		return not self.stop


# The pip FFmpeg ships without ffprobe, so stream details come from FFmpeg's own report of a stream copy
streamPattern = re.compile(r'Video: (\w+).*?, (\w+)\(.*?, (\d+)x(\d+).*?, ([\d.]+) fps')
framePattern = re.compile(r'frame=\s*(\d+)')


def probe(path):
	command = [video.findFfmpeg(), '-hide_banner', '-i', path, '-map', '0:v:0', '-c', 'copy', '-f', 'null', '-']
	report = subprocess.run(command, capture_output=True, text=True, check=True).stderr
	stream = streamPattern.search(report)
	frames = framePattern.findall(report)
	return {'codec_name': stream.group(1), 'pix_fmt': stream.group(2), 'width': int(stream.group(3)), 'height': int(stream.group(4)), 'fps': stream.group(5), 'nb_read_frames': frames[-1]}


class TestVideo(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.folder = tempfile.mkdtemp()
		cls.probeFolder = os.path.join(cls.folder, 'probe')
		renderFolder(cls.probeFolder, sequenceValues(probeWidth, probeHeight, 30.0), probeFirstFrame, probeFirstFrame + probeFrameCount - 1)

	@classmethod
	def tearDownClass(cls):
		shutil.rmtree(cls.folder)

	def testThirtyFrame720pExport(self):
		path = os.path.join(self.folder, 'probe.mp4')
		log = ProgressLog()
		info = video.encodeVideo(self.probeFolder, path, log.report)
		stream = probe(path)
		self.assertEqual(stream['codec_name'], 'h264')
		self.assertEqual(stream['pix_fmt'], 'yuv420p')
		self.assertEqual((stream['width'], stream['height']), (probeWidth, probeHeight))
		self.assertEqual(stream['fps'], '30')
		self.assertEqual(int(stream['nb_read_frames']), probeFrameCount)
		self.assertEqual((info['firstFrame'], info['lastFrame']), (probeFirstFrame, probeFirstFrame + probeFrameCount - 1))
		self.assertEqual(log.reports[-1], (probeFrameCount, probeFrameCount))
		self.assertFalse(os.path.exists(video.tempPath(path)))

	def testFractionalFrameRateKept(self):
		folder = os.path.join(self.folder, 'ntsc')
		renderFolder(folder, sequenceValues(smallSize, smallSize, 29.97), 0, 4)
		path = os.path.join(self.folder, 'ntsc.mp4')
		video.encodeVideo(folder, path)
		stream = probe(path)
		self.assertEqual(stream['fps'], '29.97')
		self.assertEqual(int(stream['nb_read_frames']), 5)

	def testGapIsRefused(self):
		folder = os.path.join(self.folder, 'gap')
		values = sequenceValues(smallSize, smallSize, 30.0)
		renderFolder(folder, values, 0, 1)
		renderFolder(folder, values, 3, 3)
		with self.assertRaises(video.VideoError) as caught:
			video.encodeVideo(folder, os.path.join(self.folder, 'gap.mp4'))
		self.assertIn('1 frames missing between 0 and 3: 2.', str(caught.exception))
		self.assertFalse(os.path.exists(os.path.join(self.folder, 'gap.mp4')))

	def testOddSizeIsRefused(self):
		folder = os.path.join(self.folder, 'odd')
		renderFolder(folder, sequenceValues(smallSize - 1, smallSize, 30.0), 0, 1)
		with self.assertRaises(video.VideoError) as caught:
			video.sequenceInfo(folder)
		self.assertIn('even width and height', str(caught.exception))

	def testFolderWithoutManifestIsRefused(self):
		with self.assertRaises(video.VideoError):
			video.sequenceInfo(tempfile.mkdtemp(dir=self.folder))

	def testPercentInFolderName(self):
		folder = os.path.join(self.folder, 'done 100%')
		renderFolder(folder, sequenceValues(smallSize, smallSize, 30.0), 0, 2)
		path = os.path.join(self.folder, 'percent.mp4')
		video.encodeVideo(folder, path)
		self.assertEqual(int(probe(path)['nb_read_frames']), 3)

	def testOtherProgramsManifestIsRefused(self):
		folder = tempfile.mkdtemp(dir=self.folder)
		with open(os.path.join(folder, sequence.manifestName), 'w', encoding='utf-8') as other:
			other.write('{"name": "another tool"}')
		with self.assertRaises(video.VideoError) as caught:
			video.sequenceInfo(folder)
		self.assertIn('not a sequence manifest', str(caught.exception))

	def testCancelLeavesNoFinishedVideo(self):
		path = os.path.join(self.folder, 'cancelled.mp4')
		with self.assertRaises(video.VideoCancelled):
			video.encodeVideo(self.probeFolder, path, ProgressLog(True).report)
		self.assertFalse(os.path.exists(path))


if __name__ == '__main__':
	unittest.main()
