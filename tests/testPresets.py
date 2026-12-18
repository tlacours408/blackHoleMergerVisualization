"""Demonstration presets: each loads, keeps every frame valid and renders a finite 512 square frame on the labeled test sky."""
import json
import os
import shutil
import tempfile
import unittest

import numpy

import environment
import merger
import project
import sequence
import settings
import timeline

try:
	import renderer
	gpuError = None
except Exception as error:
	gpuError = error

presetNames = ['Binary motion', 'Gravitational-wave sheet', 'Isolated lensing', 'Merger']
testSize = 512


def loadPreset(name):
	path = os.path.join(project.presetFolder, name + project.fileExtension)
	return project.loadProject(path), project.loadKeyframes(path)


def presetFrameValues(name):
	"""The preset at its show time with keys applied, as a 512 square dome on the labeled test sky."""
	values, keyframes = loadPreset(name)
	values = timeline.applyKeys(values, keyframes, values['showTime'])
	values.update({'skyPath': '', 'projection': 'dome', 'outputWidth': testSize, 'outputHeight': testSize})
	return values


class TestPresets(unittest.TestCase):

	def testPresetsAreListed(self):
		self.assertEqual([project.presetName(path) for path in project.presetPaths()], presetNames)

	def testOnlyProjectFilesAreListed(self):
		folder = tempfile.mkdtemp()
		savedFolder = project.presetFolder
		try:
			for name in ['notes.txt', 'scene.json', 'Demo' + project.fileExtension]:
				open(os.path.join(folder, name), 'w').close()
			project.presetFolder = folder
			self.assertEqual([project.presetName(path) for path in project.presetPaths()], ['Demo'])
		finally:
			project.presetFolder = savedFolder
			shutil.rmtree(folder)

	def testEveryFrameIsValid(self):
		for name in presetNames:
			values, keyframes = loadPreset(name)
			for frame in range(timeline.lastFrame(values) + 1):
				sequence.frameValues(values, keyframes, frame)

	def testSkyPathIsRelative(self):
		# Presets travel with the app folder, so the star map is referenced from presets/
		for path in project.presetPaths():
			with open(path, encoding='utf-8') as presetFile:
				stored = json.load(presetFile)['settings']['skyPath']
			self.assertFalse(os.path.isabs(stored), path)

	def testContentMatchesGate(self):
		lensing, lensingKeys = loadPreset('Isolated lensing')
		self.assertEqual((lensing['blackHoles'], lensing['diskEnabled'], lensing['waveSheetEnabled'], lensing['cameraDistance']), ('one', False, False, 30.0))
		self.assertEqual(lensingKeys, [])
		for name in ['Binary motion', 'Merger', 'Gravitational-wave sheet']:
			values, keyframes = loadPreset(name)
			self.assertEqual(values['blackHoles'], 'two', name)
			self.assertGreaterEqual(len(keyframes), 2, name)
		self.assertTrue(loadPreset('Gravitational-wave sheet')[0]['waveSheetEnabled'])
		merging = loadPreset('Merger')[0]
		self.assertEqual(merger.stageAt(merging, merger.physicalTime(merging, merging['showTime'])), 'plunge')

	def testPresetKeepsProjectionQualityAndOutput(self):
		current = settings.defaultSettings()
		current.update({'projection': 'perspective', 'fieldOfView': 50.0, 'outputWidth': 1920, 'outputHeight': 1080, 'samplesPerPixel': 9, 'frameRate': 60.0, 'viewPitch': 30.0})
		merged = settings.sceneFromPreset(current, loadPreset('Isolated lensing')[0])
		for entry in settings.schema:
			if entry['group'] in settings.presetKeptGroups or entry['key'] in settings.presetKeptKeys:
				self.assertEqual(merged[entry['key']], current[entry['key']], entry['key'])
		self.assertEqual(merged['viewPitch'], 30.0)
		self.assertEqual(merged['blackHoles'], 'one')
		# Every other setting comes from the preset
		preset = loadPreset('Isolated lensing')[0]
		for entry in settings.schema:
			if entry['group'] not in settings.presetKeptGroups and entry['key'] not in settings.presetKeptKeys:
				self.assertEqual(merged[entry['key']], preset[entry['key']], entry['key'])
		self.assertEqual(settings.validateSettings(merged), [])

	@unittest.skipIf(gpuError is not None, 'GPU renderer unavailable')
	def testEveryPresetRendersFinite(self):
		sky = environment.makeTestSky()
		for name in presetNames:
			values = presetFrameValues(name)
			rgb, inside, stats = renderer.renderImage(values, sky)
			self.assertEqual(rgb.shape[:2], (testSize, testSize), name)
			self.assertTrue(numpy.isfinite(rgb).all(), name)
			self.assertGreater(float(rgb[inside].mean()), 0.0, name)


if __name__ == '__main__':
	unittest.main()
