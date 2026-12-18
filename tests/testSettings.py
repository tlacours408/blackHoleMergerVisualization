"""Settings validation and sky path resolution."""
import os
import unittest

import renderCli
import settings


class TestSettings(unittest.TestCase):

	def testDefaultsAreValid(self):
		self.assertEqual(settings.validateSettings(settings.defaultSettings()), [])

	def testNonFiniteRejected(self):
		for badValue in (float('nan'), float('inf')):
			values = settings.defaultSettings()
			values['cameraElevation'] = badValue
			self.assertEqual(len(settings.validateSettings(values)), 1)

	def testDiskTextureRules(self):
		values = settings.defaultSettings()
		self.assertEqual(values['diskTexturePath'], '')
		values['diskTextureRepeats'] = 7
		self.assertEqual(settings.validateSettings(values), ['Disk texture repeats must be even, so mirrored tiles close around the ring'])
		values = settings.defaultSettings()
		values['diskTexturePath'] = 'renders/noSuchTexture.png'
		expected = 'Disk texture not found: ' + renderCli.assetPath('renders/noSuchTexture.png')
		self.assertEqual(settings.validateSettings(values), [expected])

	def testDomeMustBeSquare(self):
		with self.assertRaises(ValueError):
			settings.mergeSettings({'outputWidth': 512, 'outputHeight': 300})

	def testRelativeSkyPathUsesAppFolder(self):
		values = settings.defaultSettings()
		expected = os.path.normpath(os.path.join(renderCli.appFolder, values['skyPath']))
		if not os.path.isfile(expected):
			self.skipTest('star map not downloaded')
		startFolder = os.getcwd()
		try:
			os.chdir(os.path.dirname(renderCli.appFolder))
			sky, skyName = renderCli.loadSkyForSettings(values)
		finally:
			os.chdir(startFolder)
		self.assertEqual(os.path.normcase(skyName), os.path.normcase(expected))


if __name__ == '__main__':
	unittest.main()
