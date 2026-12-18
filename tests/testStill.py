"""Still writer: reopen PNG and TIFF files and check size, depth, alpha and compression."""
import os
import shutil
import struct
import tempfile
import unittest

import cv2
import numpy

import color
import projection
import settings
import still

tiffCompressionTag = 259
tiffLzw = 5


def gradientImage(width, height):
	"""Smooth color ramp so every pixel value is predictable after quantizing."""
	columns = numpy.linspace(0.0, 1.0, width, dtype=numpy.float32)
	rows = numpy.linspace(0.0, 1.0, height, dtype=numpy.float32)
	rgb = numpy.empty((height, width, 3), dtype=numpy.float32)
	rgb[:, :, 0] = columns[numpy.newaxis, :]
	rgb[:, :, 1] = rows[:, numpy.newaxis]
	rgb[:, :, 2] = 0.25
	return rgb


def tiffTags(path):
	with open(path, 'rb') as tiffFile:
		data = tiffFile.read()
	endian = '<'
	if data[:2] == b'MM':
		endian = '>'
	layout = still.tiffLayouts[struct.unpack(endian + 'H', data[2:4])[0]]
	tags = {}
	for tag, fieldType, count, value in still.readTiffEntries(data, endian, layout):
		tags[tag] = struct.unpack(endian + 'H', value[:2])[0]
	return tags


class TestStill(unittest.TestCase):

	def setUp(self):
		self.folder = tempfile.mkdtemp()

	def tearDown(self):
		shutil.rmtree(self.folder)

	def writeAndRead(self, name, overrides):
		values = settings.mergeSettings(overrides)
		rgb = gradientImage(values['outputWidth'], values['outputHeight'])
		inside = projection.cameraRays(values)[1]
		path = os.path.join(self.folder, name)
		still.writeImage(path, rgb, inside, values)
		image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
		expected = still.quantize(color.displayImage(rgb, inside, values), inside, settings.outputFormats[values['outputFormat']]['bits'])
		return path, image, inside, expected

	def testDomePng16Transparent(self):
		path, image, inside, expected = self.writeAndRead('dome.png', {'outputFormat': 'png16', 'domeExterior': 'transparent'})
		self.assertEqual(image.shape, (512, 512, 4))
		self.assertEqual(image.dtype, numpy.uint16)
		numpy.testing.assert_array_equal(image[:, :, 2::-1], expected)
		self.assertTrue(numpy.all(image[:, :, 3][inside] == 65535))
		self.assertTrue(numpy.all(image[:, :, 3][~inside] == 0))

	def testDomePng8Black(self):
		path, image, inside, expected = self.writeAndRead('dome8.png', {'outputFormat': 'png8'})
		self.assertEqual(image.shape, (512, 512, 3))
		self.assertEqual(image.dtype, numpy.uint8)
		numpy.testing.assert_array_equal(image[:, :, ::-1], expected)

	def testDomeTiff16At4096(self):
		path, image, inside, expected = self.writeAndRead('dome.tif', {'outputFormat': 'tiff16', 'domeExterior': 'transparent', 'outputWidth': 4096, 'outputHeight': 4096})
		self.assertEqual(image.shape, (4096, 4096, 4))
		self.assertEqual(image.dtype, numpy.uint16)
		numpy.testing.assert_array_equal(image[:, :, 2::-1], expected)
		tags = tiffTags(path)
		self.assertEqual(tags[tiffCompressionTag], tiffLzw)
		self.assertEqual(tags[still.tiffExtraSamplesTag], still.tiffUnassociatedAlpha)

	def testPerspectiveTiff8At1920By1080(self):
		# domeExterior is ignored outside the dome, so no alpha channel is written
		path, image, inside, expected = self.writeAndRead('wide.tif', {'outputFormat': 'tiff8', 'projection': 'perspective', 'domeExterior': 'transparent', 'outputWidth': 1920, 'outputHeight': 1080})
		self.assertEqual(image.shape, (1080, 1920, 3))
		self.assertEqual(image.dtype, numpy.uint8)
		numpy.testing.assert_array_equal(image[:, :, ::-1], expected)
		tags = tiffTags(path)
		self.assertEqual(tags[tiffCompressionTag], tiffLzw)
		self.assertNotIn(still.tiffExtraSamplesTag, tags)

	def testMarkAlphaInBigTiff(self):
		# OpenCV switches to BigTIFF only past 4 GB, so build a minimal one by hand: one directory holding ImageWidth
		path = os.path.join(self.folder, 'big.tif')
		widthEntry = struct.pack('<HHQ8s', 256, 3, 1, struct.pack('<H', 7).ljust(8, b'\0'))
		data = b'II' + struct.pack('<HHHQ', 43, 8, 0, 16) + struct.pack('<Q', 1) + widthEntry + struct.pack('<Q', 0)
		with open(path, 'wb') as tiffFile:
			tiffFile.write(data)
		still.markTiffAlpha(path)
		tags = tiffTags(path)
		self.assertEqual(tags, {256: 7, still.tiffExtraSamplesTag: still.tiffUnassociatedAlpha})

	def testExtensionMustMatchFormat(self):
		values = settings.mergeSettings({'outputFormat': 'tiff16'})
		rgb = gradientImage(512, 512)
		inside = projection.cameraRays(values)[1]
		with self.assertRaises(ValueError):
			still.writeImage(os.path.join(self.folder, 'wrong.png'), rgb, inside, values)


if __name__ == '__main__':
	unittest.main()
