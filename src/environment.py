"""Sky lookup by world direction.

World +Z is the sky's north pole. Longitude is measured from +X toward +Y, so
equirectangular images map with longitude increasing to the left, as seen from inside
the sphere (the NASA SVS celestial convention: 0h right ascension at the image center).
"""
import math
import os

import cv2
import numpy

testSkyWidth = 2048
testSkyHeight = 1024
gridStepDegrees = 15
labelStepDegrees = 45


def loadSky(path):
	"""Load an equirectangular image as float32 linear RGB (height, width, 3)."""
	if not os.path.isfile(path):
		raise FileNotFoundError('Sky texture not found: ' + path)
	if path.lower().endswith('.exr'):
		import OpenEXR
		with OpenEXR.File(path) as exrFile:
			channels = exrFile.channels()
			if 'RGB' in channels:
				return numpy.ascontiguousarray(channels['RGB'].pixels, dtype=numpy.float32)
			if 'RGBA' in channels:
				return numpy.ascontiguousarray(channels['RGBA'].pixels[:, :, :3], dtype=numpy.float32)
			raise ValueError('EXR has no RGB channels: ' + path)
	image = cv2.imread(path, cv2.IMREAD_UNCHANGED)
	if image is None:
		raise ValueError('Could not read sky image: ' + path)
	scale = 1.0
	if image.dtype == numpy.uint8:
		scale = 1.0 / 255.0
	elif image.dtype == numpy.uint16:
		scale = 1.0 / 65535.0
	if image.ndim == 2:
		image = numpy.stack([image, image, image], axis=2)
	rgb = image[:, :, 2::-1].astype(numpy.float32) * scale
	return numpy.ascontiguousarray(rgb)


def makeTestSky():
	"""Labeled axis test sky.

	Red = longitude / 360 (0 at longitude 0, rising toward +Y). Green = (latitude + 90) / 180.
	Blue = grid lines every 15 degrees plus degree labels. Red and green are exact
	functions of direction so tests can decode where any ray landed.
	"""
	columns = (numpy.arange(testSkyWidth) + 0.5) / testSkyWidth
	rows = (numpy.arange(testSkyHeight) + 0.5) / testSkyHeight
	longitude = numpy.mod((0.5 - columns) * 360.0, 360.0)
	latitude = 90.0 - rows * 180.0

	sky = numpy.zeros((testSkyHeight, testSkyWidth, 3), dtype=numpy.float32)
	sky[:, :, 0] = (longitude / 360.0)[numpy.newaxis, :]
	sky[:, :, 1] = ((latitude + 90.0) / 180.0)[:, numpy.newaxis]

	blue = numpy.zeros((testSkyHeight, testSkyWidth), dtype=numpy.uint8)
	pixelsPerDegree = testSkyWidth / 360.0
	for degree in range(0, 360, gridStepDegrees):
		column = int(round((0.5 - degree / 360.0) % 1.0 * testSkyWidth)) % testSkyWidth
		blue[:, column] = 255
	for degree in range(-90 + gridStepDegrees, 90, gridStepDegrees):
		row = int(round((90.0 - degree) * pixelsPerDegree))
		blue[row, :] = 255
	for longitudeLabel in range(0, 360, labelStepDegrees):
		column = int(round((0.5 - longitudeLabel / 360.0) % 1.0 * testSkyWidth))
		for latitudeLabel in (-45, 0, 45):
			row = int(round((90.0 - latitudeLabel) * pixelsPerDegree))
			text = 'lon ' + str(longitudeLabel) + ' lat ' + str(latitudeLabel)
			cv2.putText(blue, text, (column + 4, row - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 255, 1, cv2.LINE_AA)
	cv2.putText(blue, 'ZENITH +Z', (testSkyWidth // 2 - 60, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2, cv2.LINE_AA)
	sky[:, :, 2] = blue.astype(numpy.float32) / 255.0
	return sky


def arrayModule(array):
	"""numpy for NumPy arrays, cupy for GPU arrays."""
	if isinstance(array, numpy.ndarray):
		return numpy
	import cupy
	return cupy


def directionToUv(directions, rotationDegrees):
	"""World directions (..., 3) to equirectangular u, v in [0, 1). Works on NumPy or CuPy arrays."""
	xp = arrayModule(directions)
	x = directions[..., 0]
	y = directions[..., 1]
	z = xp.clip(directions[..., 2], -1.0, 1.0)
	longitude = xp.arctan2(y, x) - math.radians(rotationDegrees)
	latitude = xp.arcsin(z)
	u = xp.mod(0.5 - longitude / (2.0 * math.pi), 1.0)
	v = 0.5 - latitude / math.pi
	return u, v


def sampleSky(sky, directions, rotationDegrees, exposureStops):
	"""Bilinear lookup with horizontal wrap. sky and directions must both be NumPy or both CuPy. Returns float32 (..., 3)."""
	xp = arrayModule(directions)
	height, width = sky.shape[0], sky.shape[1]
	u, v = directionToUv(directions, rotationDegrees)
	px = u * width - 0.5
	py = xp.clip(v * height - 0.5, 0.0, height - 1.0)
	x0 = xp.floor(px).astype(xp.int64)
	y0 = xp.floor(py).astype(xp.int64)
	fx = (px - x0).astype(xp.float32)[..., xp.newaxis]
	fy = (py - y0).astype(xp.float32)[..., xp.newaxis]
	x0 = xp.mod(x0, width)
	x1 = xp.mod(x0 + 1, width)
	y1 = xp.minimum(y0 + 1, height - 1)
	top = sky[y0, x0] * (1.0 - fx) + sky[y0, x1] * fx
	bottom = sky[y1, x0] * (1.0 - fx) + sky[y1, x1] * fx
	color = top * (1.0 - fy) + bottom * fy
	return color * xp.float32(2.0 ** exposureStops)
