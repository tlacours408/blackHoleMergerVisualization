"""Split rendering: two renderCli.py processes share one output folder by frame range."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import cv2

import project
import renderCli
import sequence
import settings

frameSize = 48
ranges = ['1-5', '6-10']
allFrames = range(1, 11)
processSeconds = 300


def splitValues():
	values = settings.defaultSettings()
	values.update({'blackHoleEnabled': False, 'skyPath': '', 'projection': 'perspective', 'outputWidth': frameSize, 'outputHeight': frameSize, 'outputFormat': 'png16'})
	return values


def renderCommand(projectPath, frames, folder):
	return [sys.executable, os.path.join(renderCli.appFolder, 'renderCli.py'), '--project', projectPath, '--frames', frames, '--out', folder]


class TestSplitRender(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.output = os.path.join(self.folder, 'frames')

	def tearDown(self):
		shutil.rmtree(self.folder)

	def testTwoJobsShareOneFolder(self):
		values = splitValues()
		projectPath = os.path.join(self.folder, 'split' + project.fileExtension)
		project.saveProject(projectPath, values)
		jobs = []
		for frames in ranges:
			jobs.append(subprocess.Popen(renderCommand(projectPath, frames, self.output), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
		for job in jobs:
			output = job.communicate(timeout=processSeconds)[0]
			self.assertEqual(job.returncode, 0, output)
			self.assertIn('SUCCESS', output)
		names = os.listdir(self.output)
		self.assertEqual(sorted(names), sorted([sequence.manifestName] + [sequence.frameName(frame, values) for frame in allFrames]))
		for frame in allFrames:
			image = cv2.imread(os.path.join(self.output, sequence.frameName(frame, values)), cv2.IMREAD_UNCHANGED)
			self.assertEqual(image.shape[:2], (frameSize, frameSize))

		values['skyExposure'] = values['skyExposure'] + 1.0
		changedPath = os.path.join(self.folder, 'changed' + project.fileExtension)
		project.saveProject(changedPath, values)
		third = subprocess.run(renderCommand(changedPath, '1-10', self.output), capture_output=True, text=True, timeout=processSeconds)
		self.assertEqual(third.returncode, 1)
		self.assertIn('FAILURE', third.stdout)
		self.assertIn(sequence.mismatchMessage, third.stdout)
		self.assertEqual(sorted(os.listdir(self.output)), sorted(names))


if __name__ == '__main__':
	unittest.main()
