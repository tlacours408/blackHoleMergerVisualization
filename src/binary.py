"""Circular binary orbit in geometric units (G = c = total mass M = 1).

Each component orbits the barycenter at the origin. Solar masses enter only through the
unit conversions below, which turn M into metres and seconds for labels and the clock.
"""
import math

import numpy

# IAU 2015 nominal solar mass parameter GM in m^3/s^2 is known far more precisely than G or the mass alone
solarMassParameter = 1.3271244e20
speedOfLight = 299792458.0
solarMassMeters = solarMassParameter / speedOfLight ** 2
solarMassSeconds = solarMassMeters / speedOfLight

# Heavier over lighter mass; settings.validateSettings rejects larger ratios
maxMassRatio = 10.0
# Relative slack so typed pairs such as 0.235 and 2.35, whose float ratio is 10.000000000000002, still count as 10 to 1
massRatioRounding = 1e-9


def massRatioAllowed(firstMass, secondMass):
	return massRatio(firstMass, secondMass) <= maxMassRatio * (1.0 + massRatioRounding)

# Default orbital plane is XY, so the orbit normal is +Z
defaultNormal = (0.0, 0.0, 1.0)


def massRatio(firstMass, secondMass):
	"""Heavier over lighter mass, always 1 or more."""
	return max(firstMass, secondMass) / min(firstMass, secondMass)


def massFractions(firstMass, secondMass):
	"""Each component's share of the total mass; the pair sums to 1."""
	total = firstMass + secondMass
	return (firstMass / total, secondMass / total)


def metersPerMass(totalSolarMasses):
	"""Length of 1 M in metres for a binary of this total mass."""
	return totalSolarMasses * solarMassMeters


def secondsPerMass(totalSolarMasses):
	"""Duration of 1 M in seconds for a binary of this total mass."""
	return totalSolarMasses * solarMassSeconds


def angularFrequency(separation):
	"""Kepler's third law with total mass 1: omega^2 a^3 = 1."""
	return separation ** -1.5


def orbitalPeriod(separation):
	return 2.0 * math.pi / angularFrequency(separation)


def planeBasis(normal):
	"""Two unit vectors spanning the orbital plane; orbit runs counterclockwise seen from the normal side."""
	unitNormal = numpy.asarray(normal, dtype=numpy.float64)
	unitNormal = unitNormal / numpy.linalg.norm(unitNormal)
	# Start from +X unless the normal is near it, so the XY plane gets the usual X and Y axes
	reference = numpy.array([1.0, 0.0, 0.0])
	if abs(unitNormal[0]) > 0.9:
		reference = numpy.array([0.0, 1.0, 0.0])
	first = reference - unitNormal * numpy.dot(reference, unitNormal)
	first = first / numpy.linalg.norm(first)
	second = numpy.cross(unitNormal, first)
	return first, second


def pairPositions(firstMass, secondMass, separation, angle, normal=defaultNormal):
	"""Barycentric positions, shape (2, 3), with the first component at angle degrees in the plane.

	Valid at any separation, including 0 where the pair has merged.
	"""
	fractions = massFractions(firstMass, secondMass)
	axisA, axisB = planeBasis(normal)
	radial = math.cos(math.radians(angle)) * axisA + math.sin(math.radians(angle)) * axisB
	positions = numpy.zeros((2, 3))
	# Each component's distance from the barycenter is the other component's mass share of the separation
	positions[0] = fractions[1] * separation * radial
	positions[1] = -fractions[0] * separation * radial
	return positions


def orbitState(firstMass, secondMass, separation, time, phase=0.0, normal=defaultNormal):
	"""Barycentric positions and velocities, shape (2, 3) each, at geometric time.

	phase is the first component's angle in degrees at time 0, measured in the plane from the
	first basis vector. The second component sits opposite. Masses may be in any common unit.
	"""
	fractions = massFractions(firstMass, secondMass)
	omega = angularFrequency(separation)
	angle = math.radians(phase) + omega * time
	axisA, axisB = planeBasis(normal)
	radial = math.cos(angle) * axisA + math.sin(angle) * axisB
	tangential = -math.sin(angle) * axisA + math.cos(angle) * axisB
	# Each component's distance from the barycenter is the other component's mass share of the separation
	radii = (fractions[1] * separation, -fractions[0] * separation)
	positions = numpy.zeros((2, 3))
	velocities = numpy.zeros((2, 3))
	for index in range(2):
		positions[index] = radii[index] * radial
		velocities[index] = radii[index] * omega * tangential
	return positions, velocities
