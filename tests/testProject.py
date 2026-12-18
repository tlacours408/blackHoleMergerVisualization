"""Project save and load: round trip, preview values never saved, portable folders."""
import json
import os
import shutil
import tempfile
import unittest

import cv2
import numpy

import camera
import environment
import project
import renderCli
import settings

# Every schema entry changed from its default
changedValues = {
	'cameraDistance': 42.5,
	'cameraAzimuth': 33.0,
	'cameraElevation': -12.5,
	'cameraRoll': 7.25,
	'viewPitch': 20.0,
	'targetX': 0.5,
	'targetY': -0.75,
	'targetZ': 0.25,
	'projection': 'perspective',
	'fieldOfView': 75.0,
	'domeExterior': 'transparent',
	'skyRotation': 123.0,
	'skyExposure': 1.5,
	'blackHoleEnabled': False,
	'blackHoles': 'one',
	'orbitPhase': 45.0,
	'inspiralDuration': 12.5,
	'plungeDuration': 3.5,
	'ringdownDuration': 7.5,
	'afterRingdown': 12.0,
	'showTime': 2.5,
	'firstMass': 50.0,
	'secondMass': 10.0,
	'separation': 30.5,
	'diskEnabled': False,
	'diskInnerRadius': 7.0,
	'diskOuterRadius': 25.0,
	'diskTemperature': 6000.0,
	'diskBrightness': 1.0,
	'diskOpacity': 0.5,
	'dopplerStrength': 0.5,
	'diskRotation': 'clockwise',
	'diskTurbulence': 0.2,
	'diskSeed': 42,
	'diskOpacityFalloff': 2.5,
	'diskEdgeSoftness': 0.45,
	'diskTurbulenceDetail': 3,
	'diskStreakStretch': 7.5,
	'diskTextureRepeats': 12,
	'exposure': 0.5,
	'toneMapping': 'reinhard',
	'bloomStrength': 0.4,
	'bloomSize': 2.0,
	'integrationTolerance': 0.005,
	'maxSteps': 7000,
	'samplesPerPixel': 9,
	'outputWidth': 640,
	'outputHeight': 480,
	'outputFormat': 'tiff8',
	'waveSheetEnabled': True,
	'waveHeight': 4.5,
	'waveFalloff': 0.8,
	'frameRate': 120.0,
	'sheetHeight': -20.0,
	'gridSpacing': 12.0,
	'sheetRadius': 700.0,
	'sheetColor': '#112233',
	'gridColor': '#aabbcc',
	'sheetOpacity': 0.4
}
centerDirection = numpy.array([[0.0, 0.0, 1.0]], dtype=numpy.float32)


def writeTestSky(path):
	# 16-bit PNG keeps the labeled sky's gradients exact enough to show any misplaced pixel
	os.makedirs(os.path.dirname(path), exist_ok=True)
	sky = environment.makeTestSky()
	pixels = numpy.round(sky[:, :, ::-1] * 65535.0).astype(numpy.uint16)
	cv2.imwrite(path, pixels)


class TestProject(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.folder)

	def testRoundTripEveryEntry(self):
		skyPath = os.path.join(self.folder, 'sky', 'test.png')
		writeTestSky(skyPath)
		values = settings.mergeSettings(changedValues)
		values['skyPath'] = skyPath
		texturePath = os.path.join(self.folder, 'textures', 'test.png')
		writeTestSky(texturePath)
		values['diskTexturePath'] = texturePath
		defaults = settings.defaultSettings()
		for entry in settings.schema:
			self.assertNotEqual(values[entry['key']], defaults[entry['key']], entry['key'] + ' is not changed from default')

		path = os.path.join(self.folder, 'roundTrip' + project.fileExtension)
		project.saveProject(path, values)
		loaded = project.loadProject(path)
		self.assertEqual(loaded, values)
		numpy.testing.assert_array_equal(camera.orientRays(centerDirection, loaded), camera.orientRays(centerDirection, values))

	def testQualityEntriesSaveProductionValues(self):
		values = settings.mergeSettings(changedValues)
		path = os.path.join(self.folder, 'quality' + project.fileExtension)
		project.saveProject(path, values)
		with open(path, encoding='utf-8') as projectFile:
			stored = json.load(projectFile)['settings']
		previewValues = settings.defaultPreviewValues()
		self.assertGreater(len(previewValues), 0)
		for key in previewValues:
			self.assertEqual(stored[key], values[key])
			self.assertNotEqual(stored[key], previewValues[key], key + ' production value equals its preview value, so the test cannot tell them apart')
		self.assertEqual(sorted(stored.keys()), sorted(settings.schemaByKey.keys()))

	def testDefaultSkyStoredRelativeToProject(self):
		path = os.path.join(self.folder, 'defaults' + project.fileExtension)
		project.saveProject(path, settings.defaultSettings())
		with open(path, encoding='utf-8') as projectFile:
			stored = json.load(projectFile)['settings']
		expected = os.path.normpath(os.path.join(renderCli.appFolder, settings.defaultSettings()['skyPath']))
		# Paths on another drive have no relative form, so they stay absolute
		sameDrive = os.path.splitdrive(self.folder)[0].lower() == os.path.splitdrive(expected)[0].lower()
		self.assertEqual(os.path.isabs(stored['skyPath']), not sameDrive)
		self.assertEqual(os.path.normcase(project.loadProject(path)['skyPath']), os.path.normcase(expected))

	def testCopiedFolderRendersIdentically(self):
		try:
			import renderer
		except Exception as error:
			self.skipTest('GPU unavailable: ' + str(error))
		original = os.path.join(self.folder, 'original')
		skyPath = os.path.join(original, 'sky', 'test.png')
		writeTestSky(skyPath)
		values = settings.mergeSettings({'samplesPerPixel': 1, 'outputWidth': 512, 'outputHeight': 512, 'skyRotation': 40.0})
		values['skyPath'] = skyPath
		projectPath = os.path.join(original, 'show' + project.fileExtension)
		project.saveProject(projectPath, values)

		copied = os.path.join(self.folder, 'elsewhere', 'copied')
		shutil.copytree(original, copied)
		images = []
		for folder in (original, copied):
			loaded = project.loadProject(os.path.join(folder, 'show' + project.fileExtension))
			self.assertTrue(os.path.normcase(loaded['skyPath']).startswith(os.path.normcase(folder)), loaded['skyPath'])
			sky, skyName = renderCli.loadSkyForSettings(loaded)
			rgb, inside, stats = renderer.renderImage(loaded, sky)
			images.append(rgb)
		numpy.testing.assert_array_equal(images[0], images[1])

	def testOlderFileOpensAsOneHole(self):
		# A Phase 8 to 10 file: disk on from 6 to 20 M, camera at 30 M, no blackHoles or orbitPhase entries
		older = settings.defaultSettings()
		older.update({'skyPath': '', 'cameraDistance': 30.0, 'diskInnerRadius': 6.0, 'diskOuterRadius': 20.0})
		del older['blackHoles']
		del older['orbitPhase']
		path = os.path.join(self.folder, 'older' + project.fileExtension)
		with open(path, 'w', encoding='utf-8') as projectFile:
			json.dump({'format': project.formatName, 'version': project.formatVersion, 'settings': older}, projectFile)
		loaded = project.loadProject(path)
		self.assertEqual(loaded['blackHoles'], 'one')
		self.assertEqual(loaded['diskInnerRadius'], 6.0)

	def testPrePhaseFifteenFileGetsNewDiskDefaults(self):
		# A file saved before the Phase 15 disk settings existed opens with their new-project defaults
		older = settings.mergeSettings({'skyPath': '', 'diskOpacity': 0.7})
		newKeys = ['diskOpacityFalloff', 'diskEdgeSoftness', 'diskTurbulenceDetail', 'diskStreakStretch']
		for key in newKeys:
			del older[key]
		path = os.path.join(self.folder, 'prePhaseFifteen' + project.fileExtension)
		with open(path, 'w', encoding='utf-8') as projectFile:
			json.dump({'format': project.formatName, 'version': project.formatVersion, 'settings': older}, projectFile)
		loaded = project.loadProject(path)
		defaults = settings.defaultSettings()
		for key in newKeys:
			self.assertEqual(loaded[key], defaults[key])
		self.assertEqual(loaded['diskOpacity'], 0.7)
		self.assertEqual(loaded['blackHoles'], 'two')

	def testSavedTwoHolesStayTwo(self):
		values = settings.mergeSettings({'skyPath': ''})
		self.assertEqual(values['blackHoles'], 'two')
		path = os.path.join(self.folder, 'pair' + project.fileExtension)
		project.saveProject(path, values)
		self.assertEqual(project.loadProject(path)['blackHoles'], 'two')

	def testRejectsOtherVersion(self):
		path = os.path.join(self.folder, 'future' + project.fileExtension)
		with open(path, 'w', encoding='utf-8') as projectFile:
			json.dump({'format': project.formatName, 'version': project.formatVersion + 1, 'settings': {}}, projectFile)
		with self.assertRaises(ValueError):
			project.loadProject(path)


if __name__ == '__main__':
	unittest.main()
