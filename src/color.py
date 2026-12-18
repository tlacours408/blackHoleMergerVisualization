"""Scene-linear render to display image: exposure, bloom, tone mapping and sRGB encoding.

Input is linear light where 1.0 is the brightest value a display shows untouched (the disk's
rest-frame inner edge at 0 stops). Output is sRGB-encoded 0..1, ready to quantize.
"""
import math

import cv2
import numpy

# Only light above display white blooms, so normal stars and the dim disk stay crisp
bloomThreshold = 1.0
# Bloom is blurred at reduced resolution so that wide halos on 8k frames stay fast; this is the blur sigma there
bloomWorkingSigma = 4.0
# A second, wider halo gives a soft lens-like falloff instead of a single Gaussian edge
bloomWideFactor = 4.0
# Tone mapping and encoding run on blocks of rows so a 16k frame needs only small temporaries
toneRowsPerBlock = 256
# Rec. 709 luminance weights of linear sRGB
luminanceWeights = numpy.array([0.2126, 0.7152, 0.0722], dtype=numpy.float32)


def filmic(rgb):
	"""ACES filmic fit by Krzysztof Narkowicz (2016), per channel."""
	return (rgb * (2.51 * rgb + 0.03)) / (rgb * (2.43 * rgb + 0.59) + 0.14)


def reinhard(rgb):
	"""Reinhard L / (1 + L) on luminance: hue is kept, brightness is compressed and never quite reaches white."""
	luminance = rgb @ luminanceWeights
	mapped = luminance / (1.0 + luminance)
	scale = numpy.where(luminance > 0.0, mapped / numpy.maximum(luminance, 1e-12), 0.0)
	return rgb * scale[..., numpy.newaxis]


def clip(rgb):
	return rgb


# Keys must match the toneMapping choices in settings.py
toneCurves = {'filmic': filmic, 'reinhard': reinhard, 'clip': clip}


def srgbEncode(linear):
	"""IEC 61966-2-1 sRGB transfer curve for values in 0..1."""
	return numpy.where(linear <= 0.0031308, linear * 12.92, 1.055 * numpy.power(linear, 1.0 / 2.4) - 0.055)


def srgbDecode(encoded):
	"""Inverse of srgbEncode: display values in 0..1 to linear light."""
	encoded = numpy.asarray(encoded, dtype=numpy.float64)
	return numpy.where(encoded <= 0.04045, encoded / 12.92, numpy.power((encoded + 0.055) / 1.055, 2.4))


def hexToLinear(hexColor):
	"""'#rrggbb' as linear RGB, three floats in 0..1."""
	encoded = [int(hexColor[index:index + 2], 16) / 255.0 for index in (1, 3, 5)]
	return [float(value) for value in srgbDecode(encoded)]


def blurred(image, sigma):
	"""Gaussian blur with the given sigma in pixels, computed at reduced resolution for wide sigmas."""
	height, width = image.shape[0], image.shape[1]
	scale = max(1.0, sigma / bloomWorkingSigma)
	smallWidth = max(1, int(round(width / scale)))
	smallHeight = max(1, int(round(height / scale)))
	small = cv2.resize(image, (smallWidth, smallHeight), interpolation=cv2.INTER_AREA)
	small = cv2.GaussianBlur(small, (0, 0), sigma / scale, borderType=cv2.BORDER_CONSTANT)
	return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)


def addBloomInPlace(rgb, inside, strength, sizePercent):
	"""Add a glow of the light above bloomThreshold to float32 rgb. sizePercent is the halo sigma as a percent of image width."""
	excess = numpy.maximum(rgb - bloomThreshold, 0.0).astype(numpy.float32)
	excess[~inside] = 0.0
	sigma = sizePercent / 100.0 * rgb.shape[1]
	# One blurred copy at a time keeps peak memory near three frames
	for haloSigma in (sigma, sigma * bloomWideFactor):
		halo = blurred(excess, haloSigma)
		halo *= numpy.float32(0.5 * strength)
		rgb += halo
		del halo


def addBloom(rgb, inside, strength, sizePercent):
	"""Copy of rgb with bloom added."""
	result = rgb.astype(numpy.float32)
	addBloomInPlace(result, inside, strength, sizePercent)
	return result


def displayImage(rgb, inside, values):
	"""Linear render (height, width, 3) to sRGB-encoded float32 in 0..1, black outside the dome."""
	exposed = rgb.astype(numpy.float32)
	exposed *= numpy.float32(math.pow(2.0, values['exposure']))
	if values['bloomStrength'] > 0.0:
		addBloomInPlace(exposed, inside, values['bloomStrength'], values['bloomSize'])
	curve = toneCurves[values['toneMapping']]
	for rowStart in range(0, exposed.shape[0], toneRowsPerBlock):
		block = exposed[rowStart:rowStart + toneRowsPerBlock]
		mapped = curve(numpy.maximum(block, 0.0))
		block[...] = srgbEncode(numpy.clip(mapped, 0.0, 1.0))
	exposed[~inside] = 0.0
	return exposed
