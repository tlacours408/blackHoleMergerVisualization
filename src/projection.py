"""Pixel to camera-local ray directions.

Local frame: +x is image right, +y is image top, +z is the view axis (dome zenith,
perspective center, equirectangular center). For the dome, image bottom is the theater
front. Orientation is applied in camera.py.
"""
import numpy


def domeRays(size, offsetX=0.5, offsetY=0.5, xp=numpy, rowStart=0, rowEnd=None):
	"""Equidistant 180-degree fisheye for a square image.

	offsetX and offsetY place the sample inside each pixel (0.5 is the center).
	xp is the array module: numpy, or cupy to build the rays on the GPU.
	rowStart and rowEnd select a horizontal band of the full image (tiled rendering);
	coordinates stay those of the full image.
	Returns (directions, inside): float32 (rows, size, 3) unit vectors and a bool
	(rows, size) mask that is False outside the dome circle.
	"""
	if rowEnd is None:
		rowEnd = size
	rowCount = rowEnd - rowStart
	# Sample positions, normalized so the dome circle touches the image edges
	columns = (xp.arange(size, dtype=xp.float64) + offsetX) / size * 2.0 - 1.0
	rows = (xp.arange(rowStart, rowEnd, dtype=xp.float64) + offsetY) / size * 2.0 - 1.0
	x = xp.broadcast_to(columns[xp.newaxis, :], (rowCount, size))
	y = xp.broadcast_to(-rows[:, xp.newaxis], (rowCount, size))
	radius = xp.sqrt(x * x + y * y)
	inside = radius <= 1.0

	# Equidistant: angle from the zenith grows linearly with radius, 90 degrees at the rim
	theta = xp.minimum(radius, 1.0) * (numpy.pi / 2.0)
	sinTheta = xp.sin(theta)
	safeRadius = xp.where(radius > 0.0, radius, 1.0)

	directions = xp.empty((rowCount, size, 3), dtype=xp.float32)
	directions[:, :, 0] = sinTheta * x / safeRadius
	directions[:, :, 1] = sinTheta * y / safeRadius
	directions[:, :, 2] = xp.cos(theta)
	return directions, inside


def pixelGrid(width, height, offsetX, offsetY, xp, rowStart, rowEnd):
	"""Sample positions in 0..1 across the full image for rows rowStart..rowEnd."""
	columns = (xp.arange(width, dtype=xp.float64) + offsetX) / width
	rows = (xp.arange(rowStart, rowEnd, dtype=xp.float64) + offsetY) / height
	rowCount = rowEnd - rowStart
	u = xp.broadcast_to(columns[xp.newaxis, :], (rowCount, width))
	v = xp.broadcast_to(rows[:, xp.newaxis], (rowCount, width))
	return u, v


def packDirections(x, y, z, xp):
	directions = xp.empty(x.shape + (3,), dtype=xp.float32)
	directions[..., 0] = x
	directions[..., 1] = y
	directions[..., 2] = z
	return directions


def perspectiveRays(width, height, fieldOfView, offsetX=0.5, offsetY=0.5, xp=numpy, rowStart=0, rowEnd=None):
	"""Rectilinear view along +z. fieldOfView (degrees) spans the image width; the
	vertical angle follows from the aspect ratio with square pixels, so changing only
	the height never changes the horizontal extent. Every pixel is inside."""
	if rowEnd is None:
		rowEnd = height
	u, v = pixelGrid(width, height, offsetX, offsetY, xp, rowStart, rowEnd)
	halfWidth = numpy.tan(numpy.radians(fieldOfView) / 2.0)
	x = (u * 2.0 - 1.0) * halfWidth
	y = (1.0 - v * 2.0) * halfWidth * height / width
	length = xp.sqrt(x * x + y * y + 1.0)
	directions = packDirections(x / length, y / length, 1.0 / length, xp)
	return directions, xp.ones(u.shape, dtype=bool)


def equirectangularRays(width, height, offsetX=0.5, offsetY=0.5, xp=numpy, rowStart=0, rowEnd=None):
	"""Full sphere: longitude -180..180 degrees left to right with the view axis (+z) at
	the center, latitude 90 (camera top, +y) at the top row to -90 at the bottom.
	Any width and height map to 360 by 180 degrees; non-2:1 sizes stretch the pixels."""
	if rowEnd is None:
		rowEnd = height
	u, v = pixelGrid(width, height, offsetX, offsetY, xp, rowStart, rowEnd)
	longitude = (u - 0.5) * (2.0 * numpy.pi)
	latitude = (0.5 - v) * numpy.pi
	cosLatitude = xp.cos(latitude)
	directions = packDirections(cosLatitude * xp.sin(longitude), xp.sin(latitude), cosLatitude * xp.cos(longitude), xp)
	return directions, xp.ones(u.shape, dtype=bool)


def cameraRays(values, offsetX=0.5, offsetY=0.5, xp=numpy, rowStart=0, rowEnd=None):
	"""Camera-local rays for the projection named in values. Returns (directions, inside)."""
	width = values['outputWidth']
	height = values['outputHeight']
	kind = values['projection']
	if kind == 'dome':
		return domeRays(width, offsetX, offsetY, xp, rowStart, rowEnd)
	if kind == 'perspective':
		return perspectiveRays(width, height, values['fieldOfView'], offsetX, offsetY, xp, rowStart, rowEnd)
	if kind == 'equirectangular':
		return equirectangularRays(width, height, offsetX, offsetY, xp, rowStart, rowEnd)
	raise ValueError('Unknown projection: ' + kind)
