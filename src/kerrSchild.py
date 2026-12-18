"""Superposed Kerr-Schild field on the CPU, for the camera (trace.cu evaluates the same field per step).

Each hole of mass m and dimensionless spin chi (a = chi m, axis +Z) contributes the Kerr-Schild
term f l l: the inverse metric is g^ab = eta^ab - sum f l^a l^b, with eta = diag(-1, 1, 1, 1),
f = 2 m r^3 / (r^4 + a^2 Z^2), l_a = (1, (r X + a Y) / (r^2 + a^2), (r Y - a X) / (r^2 + a^2), Z / r)
and r from r^4 - (rho^2 - a^2) r^2 - a^2 Z^2 = 0. For one hole this is exact Kerr in ingoing
Kerr-Schild coordinates; for several it is an approximation. Hole offsets (X, Y, Z) are stretched
as merger.stretchedOffset stretches them.

Rays are traced backward from the camera. Backward tracing in Kerr with spin a equals forward
tracing in Kerr with spin -a (time reversal), so traced rows carry the spin times tracedSpinSign,
and the traced photon is future-directed with momentum p_t = -1.
"""
import numpy

import merger

# Time reversal turns a backward-traced ray around a hole of spin a into a forward ray around spin -a
tracedSpinSign = -1.0
minkowski = numpy.diag([-1.0, 1.0, 1.0, 1.0])


def tracedRows(rows):
	"""Hole rows with the spin column flipped for backward tracing, zero-mass rows dropped, float64."""
	rows = numpy.array(rows, dtype=numpy.float64).reshape(-1, merger.holeStride)
	rows = rows[rows[:, 3] > 0.0]
	rows[:, merger.spinColumn] *= tracedSpinSign
	return rows


def kerrSchildRadius(offset, spin):
	"""Root r of r^4 - (rho^2 - a^2) r^2 - a^2 z^2 = 0 for an offset from a hole with spin length a."""
	spinSquared = spin * spin
	difference = float(numpy.dot(offset, offset)) - spinSquared
	return numpy.sqrt(0.5 * difference + numpy.sqrt(0.25 * difference * difference + spinSquared * offset[2] * offset[2]))


def holeTerms(point, row):
	"""Kerr-Schild f, covariant l (4,) and Kerr-Schild radius r of one traced hole row at a point outside its horizon."""
	offset = merger.stretchedOffset(point, row)
	mass = row[3]
	spin = row[merger.spinColumn] * mass
	spinSquared = spin * spin
	radius = kerrSchildRadius(offset, spin)
	radiusSquared = radius * radius
	quartic = radiusSquared * radiusSquared + spinSquared * offset[2] * offset[2]
	strength = 2.0 * mass * radiusSquared * radius / quartic
	cylinder = radiusSquared + spinSquared
	null = numpy.array([
		1.0,
		(radius * offset[0] + spin * offset[1]) / cylinder,
		(radius * offset[1] - spin * offset[0]) / cylinder,
		offset[2] / radius
	])
	return strength, null, radius


def horizonRadius(row):
	"""Kerr outer horizon r+ = m (1 + sqrt(1 - chi^2)) in Kerr-Schild radius."""
	spin = row[merger.spinColumn]
	return row[3] * (1.0 + numpy.sqrt(1.0 - spin * spin))


def lowerMetric(point, rows):
	"""Covariant metric g_ab (4, 4) of the superposed field at a point, for traced rows."""
	inverse = minkowski.copy()
	for row in rows:
		strength, null, radius = holeTerms(point, row)
		raised = minkowski @ null
		inverse -= strength * numpy.outer(raised, raised)
	return numpy.linalg.inv(inverse)


def insideHorizon(point, rows):
	"""True when the point is at or inside any traced hole's outer horizon."""
	for row in rows:
		offset = merger.stretchedOffset(point, row)
		if kerrSchildRadius(offset, row[merger.spinColumn] * row[3]) <= horizonRadius(row):
			return True
	return False


def staticFrame(point, rows):
	"""Lower metric and the static observer's spatial frame map at a point.

	Returns (metric (4, 4), frameMap (3, 3)): frameMap times a unit direction d gives the
	contravariant spatial part w of the observer's unit vector along d. It is the inverse square
	root of the spatial metric seen by the static observer, so directions that are eigenvectors
	of it, such as the radial direction of one hole, are not turned. Raises ValueError where no
	static observer exists (inside a static limit or horizon).
	"""
	# The horizon test comes first: the metric is singular at a hole's center
	if insideHorizon(point, rows):
		raise ValueError('Camera is at or inside a black hole horizon; move it farther out')
	metric = lowerMetric(point, rows)
	if metric[0, 0] >= 0.0:
		raise ValueError('Camera is at or inside a black hole static limit; move it farther out')
	spatial = metric[1:, 1:] - numpy.outer(metric[0, 1:], metric[0, 1:]) / metric[0, 0]
	eigenvalues, eigenvectors = numpy.linalg.eigh(spatial)
	frameMap = eigenvectors @ numpy.diag(1.0 / numpy.sqrt(eigenvalues)) @ eigenvectors.T
	return metric, frameMap
