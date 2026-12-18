"""Merger timeline in geometric units (G = c = total mass M = 1).

Inspiral: a circular orbit shrinking by leading-order gravitational radiation (Peters 1964),
da/dt = -(64/5) nu / a^3 with symmetric mass ratio nu = m1 m2 / M^2. Its solution is
a(t)^4 = a0^4 - (256/5) nu t, and the orbital angle advances at Kepler's a^-1.5, which
integrates to angle(a) = angle0 + (a0^2.5 - a^2.5) / (32 nu). The inspiral stops at the
6 M handoff separation.

Plunge: over plungeLength the separation falls from 6 M to 0 along a cubic that starts at the
inspiral's rate and ends at rest, while the orbit keeps the handoff angular velocity. Mass
weight moves smoothly (smoothstep) from the two holes to one remnant at the barycenter, and
the remnant's spin grows with the same weight.

Remnant: mass from the Barausse, Morozova and Rezzolla 2012 radiated-energy fit and spin from
the Rezzolla et al. 2008 fit, both for non-spinning holes. The remnant renders as a Kerr hole
spinning about +Z, the orbit normal, in the direction of the orbit.

Ringdown: the remnant's field is stretched like a rotating bar, the shape of the l = m = 2
quasinormal mode. The bar lies along the line between the holes until they merge, then turns
in the orbital plane at half the mode's frequency while its amplitude decays at the mode's
damping rate from stretchStart. Seen along any fixed direction this is a damped sinusoid. The
non-spinning mode of the remnant mass sets both rates.

Show time maps to physical time linearly within each stage, with one factor per stage:
inspiralDuration, plungeDuration and ringdownDuration are the stages' show seconds.
"""
import math

import numpy

import binary

# Innermost stable circular orbit of the total mass; the inspiral formula hands off to the plunge here
handoffSeparation = 6.0
# Peters' leading-order coefficients: a^4 falls at (256/5) nu, angle integral divides by 32 nu
separationDecayCoefficient = 256.0 / 5.0
phaseCoefficient = 32.0


# Physical plunge length: about one more orbit at the handoff angular velocity
plungeLength = 100.0
# Remnant shadow starts this much longer along the merger axis than across it
stretchStart = 0.3
# Radiated energy fit for non-spinning holes (Barausse, Morozova and Rezzolla 2012, spin term zero):
# E/M = (1 - sqrt(8/9)) nu + 4 nu^2 (4 p0 + sqrt(8/9) - 1)
radiatedP0 = 0.04827
iscoEnergy = math.sqrt(8.0 / 9.0)
# Final spin fit for non-spinning holes (Rezzolla et al. 2008): 2 sqrt(3) nu + t2 nu^2 + t3 nu^3
spinT2 = -3.454
spinT3 = 2.353
# Non-spinning l = 2 fundamental quasinormal mode, times the remnant mass: oscillation and damping rates
ringdownFrequency = 0.37367
ringdownDamping = 0.08896
# The ringdown stage ends when the stretch envelope has fallen to this fraction
ringdownEndEnvelope = 0.01
# Wave amplitude at the merger peak; the Wave height setting is the ripple height there
wavePeakAmplitude = 1.0
# Floats per hole row, matching holeStride in trace.cu: x, y, z, mass, stretch, stretch axis x, y, z,
# dimensionless spin (0 to 1, about +Z)
holeStride = 9
spinColumn = 8
stageNames = ['inspiral', 'plunge', 'ringdown']


def symmetricMassRatio(firstMass, secondMass):
	total = firstMass + secondMass
	return firstMass * secondMass / (total * total)


def handoffTime(startSeparation, nu):
	"""Geometric time from the start separation to the handoff separation."""
	return (startSeparation ** 4 - handoffSeparation ** 4) / (separationDecayCoefficient * nu)


def separationAt(startSeparation, nu, time):
	"""Separation at geometric time; held at the handoff separation from the handoff on. Before time 0
	the same law runs backward (wider, slower orbits): the wave sheet's far crests left the pair then."""
	fourthPower = startSeparation ** 4 - separationDecayCoefficient * nu * time
	return max(fourthPower, handoffSeparation ** 4) ** 0.25


def orbitAngleAt(startSeparation, nu, time):
	"""Radians the orbit has turned since time 0."""
	separation = separationAt(startSeparation, nu, time)
	return (startSeparation ** 2.5 - separation ** 2.5) / (phaseCoefficient * nu)


def inspiralPositions(values, time):
	"""Barycentric positions, shape (2, 3), of the two holes at geometric time."""
	nu = symmetricMassRatio(values['firstMass'], values['secondMass'])
	separation = separationAt(values['separation'], nu, time)
	angle = values['orbitPhase'] + math.degrees(orbitAngleAt(values['separation'], nu, time))
	return binary.orbitState(values['firstMass'], values['secondMass'], separation, 0.0, angle)[0]


def inspiralTime(values):
	"""Geometric length of the inspiral for these settings."""
	return handoffTime(values['separation'], symmetricMassRatio(values['firstMass'], values['secondMass']))


def remnantMass(nu):
	"""Remnant mass as a fraction of the total mass."""
	radiated = (1.0 - iscoEnergy) * nu + 4.0 * nu * nu * (4.0 * radiatedP0 + iscoEnergy - 1.0)
	return 1.0 - radiated


def remnantSpin(nu):
	"""Dimensionless remnant spin; shown as a label only."""
	return 2.0 * math.sqrt(3.0) * nu + spinT2 * nu * nu + spinT3 * nu ** 3


def ringdownLength(nu):
	"""Physical time for the stretch envelope to fall to ringdownEndEnvelope."""
	return remnantMass(nu) / ringdownDamping * math.log(1.0 / ringdownEndEnvelope)


def stageLengths(values):
	"""Physical length and show seconds of each stage, in stageNames order."""
	nu = symmetricMassRatio(values['firstMass'], values['secondMass'])
	physical = [inspiralTime(values), plungeLength, ringdownLength(nu)]
	show = [values['inspiralDuration'], values['plungeDuration'], values['ringdownDuration']]
	return physical, show


def physicalTime(values, presentationSeconds):
	"""Geometric time at a show time in seconds. Linear within each stage, continuous and non-decreasing;
	0 before the start. After the ringdown it keeps running at the ringdown's pace for afterRingdown
	show seconds, so the disk keeps turning while the settled hole is watched, then holds."""
	physical, show = stageLengths(values)
	elapsed = 0.0
	remaining = max(presentationSeconds, 0.0)
	for index in range(len(show)):
		if remaining <= show[index]:
			return elapsed + remaining / show[index] * physical[index]
		elapsed += physical[index]
		remaining -= show[index]
	ringdownPace = physical[-1] / show[-1]
	return elapsed + min(remaining, values['afterRingdown']) * ringdownPace


def stageAt(values, time):
	"""Stage name at geometric time; the ringdown stage holds after it ends."""
	physical = stageLengths(values)[0]
	if time < physical[0]:
		return stageNames[0]
	if time < physical[0] + physical[1]:
		return stageNames[1]
	return stageNames[2]


def plungeSeparation(nu, fraction):
	"""Cubic from 6 M at the inspiral's rate to 0 at rest, over plunge fraction 0 to 1."""
	startRate = -separationDecayCoefficient / 4.0 * nu / handoffSeparation ** 3 * plungeLength
	cube = fraction ** 3
	square = fraction * fraction
	return handoffSeparation * (2.0 * cube - 3.0 * square + 1.0) + startRate * (cube - 2.0 * square + fraction)


def smoothstep(fraction):
	return fraction * fraction * (3.0 - 2.0 * fraction)


def pairState(values, time):
	"""Separation, first-hole angle in degrees and remnant weight (0 to 1) at geometric time."""
	nu = symmetricMassRatio(values['firstMass'], values['secondMass'])
	start = values['separation']
	inspiralEnd = inspiralTime(values)
	if time <= inspiralEnd:
		angle = values['orbitPhase'] + math.degrees(orbitAngleAt(start, nu, time))
		return separationAt(start, nu, time), angle, 0.0
	fraction = min((time - inspiralEnd) / plungeLength, 1.0)
	handoffAngle = values['orbitPhase'] + math.degrees(orbitAngleAt(start, nu, inspiralEnd))
	angle = handoffAngle + math.degrees(binary.angularFrequency(handoffSeparation) * fraction * plungeLength)
	return plungeSeparation(nu, fraction), angle, smoothstep(fraction)


def ringdownElapsed(values, time):
	"""Geometric time since the ringdown began; 0 before it."""
	physical = stageLengths(values)[0]
	return max(time - physical[0] - physical[1], 0.0)


def stretchAt(values, time):
	"""Remnant stretch amplitude: stretchStart until the ringdown, then decaying at the mode's damping rate."""
	mass = remnantMass(symmetricMassRatio(values['firstMass'], values['secondMass']))
	return stretchStart * math.exp(-ringdownDamping * ringdownElapsed(values, time) / mass)


def stretchAngleAt(values, time):
	"""Bar angle in degrees: the holes' line until the merger, then turning at half the mode frequency."""
	mass = remnantMass(symmetricMassRatio(values['firstMass'], values['secondMass']))
	elapsed = ringdownElapsed(values, time)
	angle = pairState(values, time - elapsed)[1]
	return angle + math.degrees(ringdownFrequency / 2.0 * elapsed / mass)


def waveState(values, time):
	"""Orbital phase in radians that sets the l = m = 2 wave pattern, and the wave amplitude relative to the
	merger peak, at geometric time (any time, including before 0).

	Inspiral: the orbit angle, amplitude growing as strain does, handoff separation / separation. Plunge: the
	orbit angle, amplitude held at the peak. Ringdown: the bar angle, turning at half the mode frequency,
	amplitude decaying at the mode's damping rate. Both are continuous across the joins.
	"""
	elapsed = ringdownElapsed(values, time)
	if elapsed > 0.0:
		mass = remnantMass(symmetricMassRatio(values['firstMass'], values['secondMass']))
		return math.radians(stretchAngleAt(values, time)), wavePeakAmplitude * math.exp(-ringdownDamping * elapsed / mass)
	separation, angle, weight = pairState(values, time)
	if time > inspiralTime(values):
		return math.radians(angle), wavePeakAmplitude
	return math.radians(angle), wavePeakAmplitude * handoffSeparation / separation


def stretchedOffset(point, row):
	"""Offset from a hole row to a point with the bar component shrunk by 1 + stretch, as holeOffset in trace.cu does."""
	offset = numpy.asarray(point, dtype=numpy.float64) - row[0:3]
	along = float(numpy.dot(offset, row[5:8]))
	return offset + (along / (1.0 + row[4]) - along) * row[5:8]


def holesAt(values, time):
	"""Hole rows (holeStride floats) for one frame at geometric time.

	Two holes: rows for the first hole, the second hole and the remnant, always three, with zero
	mass where a body is absent so every column is continuous in time. One hole: the whole mass
	at the origin, unstretched.
	"""
	if values['blackHoles'] == 'one':
		rows = numpy.zeros((1, holeStride))
		rows[0, 3] = 1.0
		return rows
	separation, angle, weight = pairState(values, time)
	positions = binary.pairPositions(values['firstMass'], values['secondMass'], separation, angle)
	fractions = binary.massFractions(values['firstMass'], values['secondMass'])
	nu = symmetricMassRatio(values['firstMass'], values['secondMass'])
	barAngle = math.radians(stretchAngleAt(values, time))
	axisA, axisB = binary.planeBasis(binary.defaultNormal)
	axis = math.cos(barAngle) * axisA + math.sin(barAngle) * axisB
	rows = numpy.zeros((3, holeStride))
	for index in range(2):
		rows[index, 0:3] = positions[index]
		rows[index, 3] = (1.0 - weight) * fractions[index]
	rows[2, 3] = weight * remnantMass(nu)
	rows[2, 4] = stretchAt(values, time)
	rows[2, 5:8] = axis
	rows[2, spinColumn] = weight * remnantSpin(nu)
	return rows


def physicalSeconds(values):
	"""Real duration of the inspiral in seconds for the current masses."""
	return inspiralTime(values) * binary.secondsPerMass(values['firstMass'] + values['secondMass'])


def readableDuration(seconds):
	"""Seconds as the largest unit that keeps the number at 1 or more."""
	units = [('years', 31557600.0), ('days', 86400.0), ('hours', 3600.0), ('min', 60.0), ('s', 1.0), ('ms', 0.001)]
	for name, size in units:
		if seconds >= size:
			return '{:.3g} '.format(seconds / size) + name
	return '{:.3g} ms'.format(seconds * 1000.0)
