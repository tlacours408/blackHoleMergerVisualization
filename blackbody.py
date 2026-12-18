"""Blackbody color table for the disk: temperature in kelvin to linear sRGB with luminance 1.

Built once on the CPU and looked up per disk hit in trace.cu. Color matching functions use
the multi-lobe Gaussian fit of the CIE 1931 2-degree observer (Wyman, Sloan and Shirley,
"Simple Analytic Approximations to the CIE XYZ Color Matching Functions", JCGT 2013).
"""
import math

import numpy

tableSize = 512
# Covers the 1000 to 100000 K setting range after Doppler shifts of a few times either way
minimumTemperature = 300.0
maximumTemperature = 500000.0
wavelengthsNm = numpy.arange(380.0, 781.0, 1.0)
# Second radiation constant h c / k in nm kelvin
planckC2 = 1.438777e7
# XYZ to linear sRGB (D65 white)
xyzToRgb = numpy.array([
	[3.2404542, -1.5371385, -0.4985314],
	[-0.9692660, 1.8760108, 0.0415560],
	[0.0556434, -0.2040259, 1.0572252]
])
# Rec. 709 luminance weights of linear sRGB
luminanceWeights = numpy.array([0.2126, 0.7152, 0.0722])


def lobe(wavelength, center, widthBelow, widthAbove):
	width = numpy.where(wavelength < center, widthBelow, widthAbove)
	return numpy.exp(-0.5 * ((wavelength - center) / width) ** 2)


def colorMatching(wavelength):
	x = 1.056 * lobe(wavelength, 599.8, 37.9, 31.0) + 0.362 * lobe(wavelength, 442.0, 16.0, 26.7) - 0.065 * lobe(wavelength, 501.1, 20.4, 26.2)
	y = 0.821 * lobe(wavelength, 568.8, 46.9, 40.5) + 0.286 * lobe(wavelength, 530.9, 16.3, 31.1)
	z = 1.217 * lobe(wavelength, 437.0, 11.8, 36.0) + 0.681 * lobe(wavelength, 459.0, 26.0, 13.8)
	return numpy.stack([x, y, z])


def blackbodyColor(temperature):
	"""Linear sRGB of a blackbody, scaled so luminance is 1. Out-of-gamut negatives are clipped to 0."""
	# Planck's law without constant factors; overflow in exp only drives the term to 0
	with numpy.errstate(over='ignore'):
		spectrum = wavelengthsNm ** -5.0 / (numpy.exp(planckC2 / (wavelengthsNm * temperature)) - 1.0)
	xyz = colorMatching(wavelengthsNm) @ spectrum
	rgb = numpy.clip(xyzToRgb @ (xyz / xyz[1]), 0.0, None)
	return rgb / float(luminanceWeights @ rgb)


def buildTable():
	"""Returns (table float32 (tableSize, 3), natural log of the first and last temperatures)."""
	logMinimum = math.log(minimumTemperature)
	logMaximum = math.log(maximumTemperature)
	table = numpy.empty((tableSize, 3), dtype=numpy.float32)
	for index in range(tableSize):
		temperature = math.exp(logMinimum + (logMaximum - logMinimum) * index / (tableSize - 1))
		table[index] = blackbodyColor(temperature)
	return table, logMinimum, logMaximum
