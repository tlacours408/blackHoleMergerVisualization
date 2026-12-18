"""Still image writer: PNG and TIFF at 8 or 16 bits per channel."""
import os
import struct

import cv2
import numpy

import color
import settings

# TIFF tags and values used to mark the fourth channel as alpha
tiffExtraSamplesTag = 338
tiffShortType = 3
tiffUnassociatedAlpha = 2
# Classic TIFF (magic 42) and BigTIFF (magic 43) differ in offset and count sizes
tiffLayouts = {
	42: {'headerOffset': 4, 'offsetFormat': 'I', 'countFormat': 'H', 'entryFormat': 'HHI4s', 'entrySize': 12},
	43: {'headerOffset': 8, 'offsetFormat': 'Q', 'countFormat': 'Q', 'entryFormat': 'HHQ8s', 'entrySize': 20}
}


def pixels8(rgb, inside):
	"""Float RGB to 8-bit RGB, clipped to 0..1 and black outside the dome. No color processing; see previewPixels8."""
	return quantize(rgb, inside, 8)


def quantize(rgb, inside, bits):
	"""Clip to 0..1 and scale to unsigned integers of the given depth; black outside the dome."""
	if bits == 16:
		maximum = 65535.0
		dtype = numpy.uint16
	else:
		maximum = 255.0
		dtype = numpy.uint8
	pixels = numpy.round(numpy.clip(rgb, 0.0, 1.0) * maximum).astype(dtype)
	pixels[~inside] = 0
	return pixels


def writePixels(path, rgb, inside, exterior, outputFormat):
	"""Write float RGB (height, width, 3) in outputFormat (a key of settings.outputFormats).

	rgb is display-encoded (see color.displayImage); values are clipped to 0..1. Pixels where inside is
	False become black, or fully transparent with an alpha channel when exterior is 'transparent'.
	"""
	formatInfo = settings.outputFormats[outputFormat]
	if os.path.splitext(path)[1].lower() not in formatInfo['extensions']:
		raise ValueError('Output path ' + path + ' does not match format ' + outputFormat + '; use a ' + formatInfo['extensions'][0] + ' file name')
	pixels = quantize(rgb, inside, formatInfo['bits'])
	bgr = pixels[:, :, ::-1]
	if exterior == 'transparent':
		alpha = numpy.where(inside, numpy.iinfo(pixels.dtype).max, 0).astype(pixels.dtype)
		image = numpy.dstack([bgr, alpha])
	else:
		image = numpy.ascontiguousarray(bgr)
	folder = os.path.dirname(os.path.abspath(path))
	os.makedirs(folder, exist_ok=True)
	parameters = []
	isTiff = formatInfo['extensions'][0] == '.tif'
	if isTiff:
		# LZW with horizontal differencing: lossless, and the predictor shrinks smooth 16-bit gradients
		parameters = [
			cv2.IMWRITE_TIFF_COMPRESSION, cv2.IMWRITE_TIFF_COMPRESSION_LZW,
			cv2.IMWRITE_TIFF_PREDICTOR, cv2.IMWRITE_TIFF_PREDICTOR_HORIZONTAL
		]
	if not cv2.imwrite(path, image, parameters):
		raise IOError('Could not write ' + outputFormat + ': ' + path)
	if isTiff and image.shape[2] == 4:
		markTiffAlpha(path)


def writePng8(path, rgb, inside, exterior):
	"""8-bit PNG; kept for callers that need the Phase 2 format regardless of settings."""
	writePixels(path, rgb, inside, exterior, 'png8')


def writeImage(path, rgb, inside, values):
	"""Write a linear render as a display image (color.py) in the project's outputFormat. Alpha applies only to dome corners."""
	exterior = 'black'
	if values['projection'] == 'dome':
		exterior = values['domeExterior']
	writePixels(path, color.displayImage(rgb, inside, values), inside, exterior, values['outputFormat'])


def previewPixels8(rgb, inside, values):
	"""The same display image as writeImage, as 8-bit RGB for the GUI preview."""
	return pixels8(color.displayImage(rgb, inside, values), inside)


def readTiffEntries(data, endian, layout):
	offset = struct.unpack(endian + layout['offsetFormat'], data[layout['headerOffset']:layout['headerOffset'] + struct.calcsize(layout['offsetFormat'])])[0]
	countSize = struct.calcsize(layout['countFormat'])
	count = struct.unpack(endian + layout['countFormat'], data[offset:offset + countSize])[0]
	entries = []
	for index in range(count):
		start = offset + countSize + index * layout['entrySize']
		entries.append(struct.unpack(endian + layout['entryFormat'], data[start:start + layout['entrySize']]))
	return entries


def markTiffAlpha(path):
	"""Add the ExtraSamples tag that OpenCV omits, so other programs read channel four as alpha.

	The first image directory is rewritten at the end of the file with the extra entry;
	pixel data and every existing offset stay where they are.
	"""
	with open(path, 'rb') as tiffFile:
		data = tiffFile.read()
	endian = '<'
	if data[:2] == b'MM':
		endian = '>'
	magic = struct.unpack(endian + 'H', data[2:4])[0]
	layout = tiffLayouts[magic]
	entries = readTiffEntries(data, endian, layout)
	for entry in entries:
		if entry[0] == tiffExtraSamplesTag:
			return
	valueSize = struct.calcsize(layout['entryFormat'][-2:])
	value = struct.pack(endian + 'H', tiffUnassociatedAlpha).ljust(valueSize, b'\0')
	entries.append((tiffExtraSamplesTag, tiffShortType, 1, value))
	entries.sort()

	# Directories must start on a word boundary
	newOffset = len(data) + (len(data) % 2)
	directory = struct.pack(endian + layout['countFormat'], len(entries))
	for entry in entries:
		directory += struct.pack(endian + layout['entryFormat'], *entry)
	directory += struct.pack(endian + layout['offsetFormat'], 0)
	headerPointer = struct.pack(endian + layout['offsetFormat'], newOffset)
	with open(path, 'r+b') as tiffFile:
		tiffFile.seek(0, os.SEEK_END)
		if len(data) % 2 == 1:
			tiffFile.write(b'\0')
		tiffFile.write(directory)
		tiffFile.seek(layout['headerOffset'])
		tiffFile.write(headerPointer)
