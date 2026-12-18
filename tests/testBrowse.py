"""Each path setting's Browse button fills its own setting."""
import os
import unittest
from unittest import mock

# Set before Qt loads, so the window builds without a display
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6 import QtWidgets

import main

pickedPath = os.path.join(main.renderCli.appFolder, 'textures', 'denimFabric.jpg')


class TestBrowse(unittest.TestCase):

	@classmethod
	def setUpClass(cls):
		cls.app = QtWidgets.QApplication.instance()
		if cls.app is None:
			cls.app = QtWidgets.QApplication([])

	def setUp(self):
		self.window = main.MainWindow()

	def tearDown(self):
		self.window.workerThread.quit()
		self.window.workerThread.wait()
		self.window.deleteLater()

	def browseButton(self, key):
		tooltip = main.browseTargets[key]['tooltip']
		for button in self.window.findChildren(QtWidgets.QPushButton):
			if button.toolTip() == tooltip:
				return button
		self.fail('No Browse button for ' + key)

	def testDiskTextureBrowseFillsOnlyItsSetting(self):
		skyBefore = self.window.controls['skyPath'][1].text()
		with mock.patch.object(QtWidgets.QFileDialog, 'getOpenFileName', return_value=(pickedPath, '')) as dialog:
			self.browseButton('diskTexturePath').click()
		self.assertEqual(dialog.call_args[0][1], main.browseTargets['diskTexturePath']['caption'])
		self.assertEqual(self.window.controls['diskTexturePath'][1].text(), os.path.normpath(pickedPath))
		self.assertEqual(self.window.controls['skyPath'][1].text(), skyBefore)


if __name__ == '__main__':
	unittest.main()
