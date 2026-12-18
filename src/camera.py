"""Orbit camera: position and orientation in Z-up, right-handed world space.

The camera sits at distance, azimuth and elevation from the target and looks at it.
viewPitch then tilts the view axis upward so the target moves toward the image bottom
(the dome front). Roll turns the view around the camera-to-target line.
"""
import math

import numpy


def cameraFrame(settings):
	"""Return (position, right, top, axis): world-space camera position and the
	unit vectors for camera-local +x (image right), +y (image top) and +z (view axis)."""
	azimuth = math.radians(settings['cameraAzimuth'])
	elevation = math.radians(settings['cameraElevation'])
	roll = math.radians(settings['cameraRoll'])
	pitch = math.radians(settings['viewPitch'])

	target = numpy.array([settings['targetX'], settings['targetY'], settings['targetZ']], dtype=numpy.float64)
	offset = numpy.array([
		math.cos(elevation) * math.cos(azimuth),
		math.cos(elevation) * math.sin(azimuth),
		math.sin(elevation)
	])
	position = target + settings['cameraDistance'] * offset
	forward = -offset

	# forward x Z normalizes to this for every elevation, so looking straight up or down has no singularity
	right = numpy.array([-math.sin(azimuth), math.cos(azimuth), 0.0])
	up = numpy.cross(right, forward)

	rolledRight = math.cos(roll) * right + math.sin(roll) * up
	rolledUp = math.cos(roll) * up - math.sin(roll) * right

	axis = math.cos(pitch) * forward + math.sin(pitch) * rolledUp
	top = math.cos(pitch) * rolledUp - math.sin(pitch) * forward
	return position, rolledRight, top, axis


def orientRays(localDirections, settings):
	"""Rotate camera-local directions (..., 3) into world space. Returns float32."""
	position, right, top, axis = cameraFrame(settings)
	rotation = numpy.stack([right, top, axis]).astype(numpy.float32)
	# GPU ray arrays need the rotation on the GPU too
	if not isinstance(localDirections, numpy.ndarray):
		import cupy
		rotation = cupy.asarray(rotation)
	return localDirections @ rotation
