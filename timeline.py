"""Show timeline: frames at the project frame rate and orbit-camera keyframes.

A keyframe is {'time': show seconds, 'camera': {key: value for every key in keyedKeys}}.
Keyframe lists are kept sorted by time. Each keyed value follows a monotone cubic
(Fritsch-Carlson) through the keys, so speed changes smoothly at a key and no value
goes past its neighbouring keys. Azimuth is used as written: 0 then 720 is two orbits.
"""
import math

import merger
import settings

# The orbit-camera settings a keyframe stores; view pitch and everything else stay unkeyed
keyedKeys = ['cameraAzimuth', 'cameraElevation', 'cameraRoll', 'cameraDistance', 'targetX', 'targetY', 'targetZ']
# Key times closer than this are the same key; far below one frame at any practical rate
keyTimeTolerance = 1e-9


def frameCount(seconds, fps):
	"""Frame intervals in a span: 60 s at 30 fps is 1800."""
	return int(round(seconds * fps))


def frameTime(frame, fps):
	return frame / fps


def frameAt(seconds, fps):
	"""Nearest frame to a show time."""
	return int(round(seconds * fps))


def showLength(values):
	"""Show seconds from the start to the end of the ringdown plus the after-ringdown time."""
	return sum(merger.stageLengths(values)[1]) + values['afterRingdown']


def lastFrame(values):
	"""Frame at the end of the show (ringdown plus after-ringdown time): the default end of the playback range."""
	return frameCount(showLength(values), values['frameRate'])


def playbackFrame(startFrame, endFrame, fps, elapsed):
	"""Frame due after elapsed wall seconds of playback from startFrame. Frames the preview
	could not render in time are skipped because this depends only on the wall clock."""
	return min(startFrame + int(math.floor(elapsed * fps)), endFrame)


def keyIndexAt(keyframes, time):
	"""Index of the key at time, or -1."""
	for index in range(len(keyframes)):
		if abs(keyframes[index]['time'] - time) <= keyTimeTolerance:
			return index
	return -1


def setKey(keyframes, time, values):
	"""New sorted list with a key at time holding the keyed values; replaces a key already there."""
	camera = {}
	for key in keyedKeys:
		camera[key] = float(values[key])
	updated = []
	for keyframe in keyframes:
		if abs(keyframe['time'] - time) > keyTimeTolerance:
			updated.append(keyframe)
	updated.append({'time': float(time), 'camera': camera})
	updated.sort(key=keyTime)
	return updated


def deleteKey(keyframes, time):
	updated = []
	for keyframe in keyframes:
		if abs(keyframe['time'] - time) > keyTimeTolerance:
			updated.append(keyframe)
	return updated


def keyTime(keyframe):
	return keyframe['time']


def monotoneSlopes(times, points):
	"""Tangent at each key: zero at a local peak or dip, else the PCHIP weighted harmonic mean."""
	count = len(times)
	deltas = []
	for index in range(count - 1):
		deltas.append((points[index + 1] - points[index]) / (times[index + 1] - times[index]))
	slopes = [deltas[0]]
	for index in range(1, count - 1):
		before = deltas[index - 1]
		after = deltas[index]
		if before * after <= 0.0:
			slopes.append(0.0)
			continue
		spanBefore = times[index] - times[index - 1]
		spanAfter = times[index + 1] - times[index]
		slopes.append(3.0 * (spanBefore + spanAfter) / ((2.0 * spanAfter + spanBefore) / before + (spanAfter + 2.0 * spanBefore) / after))
	slopes.append(deltas[-1])
	return slopes


def cameraAt(keyframes, time):
	"""Keyed camera values at a show time; holds the first and last key outside the keys.
	Returns None when there are no keys."""
	if len(keyframes) == 0:
		return None
	if time <= keyframes[0]['time']:
		return dict(keyframes[0]['camera'])
	if time >= keyframes[-1]['time']:
		return dict(keyframes[-1]['camera'])
	segment = 0
	while keyframes[segment + 1]['time'] <= time:
		segment += 1
	start = keyframes[segment]
	end = keyframes[segment + 1]
	# Exact at a key, so a keyed frame renders the stored values bit for bit
	if time == start['time']:
		return dict(start['camera'])
	times = []
	for keyframe in keyframes:
		times.append(keyframe['time'])
	span = end['time'] - start['time']
	fraction = (time - start['time']) / span
	fraction2 = fraction * fraction
	fraction3 = fraction2 * fraction
	startWeight = 2.0 * fraction3 - 3.0 * fraction2 + 1.0
	startSlopeWeight = fraction3 - 2.0 * fraction2 + fraction
	endWeight = -2.0 * fraction3 + 3.0 * fraction2
	endSlopeWeight = fraction3 - fraction2
	camera = {}
	for key in keyedKeys:
		points = []
		for keyframe in keyframes:
			points.append(keyframe['camera'][key])
		slopes = monotoneSlopes(times, points)
		value = startWeight * points[segment] + startSlopeWeight * span * slopes[segment] + endWeight * points[segment + 1] + endSlopeWeight * span * slopes[segment + 1]
		# The curve stays between its keys; the clamp removes rounding that would step past a held value or a setting limit
		low = min(points[segment], points[segment + 1])
		high = max(points[segment], points[segment + 1])
		camera[key] = min(max(value, low), high)
	return camera


def applyKeys(values, keyframes, time):
	"""Copy of values at a show time, with the keyed camera when keys exist."""
	result = dict(values)
	result['showTime'] = time
	camera = cameraAt(keyframes, time)
	if camera is not None:
		result.update(camera)
	return result


def checkKeyframes(keyframes):
	"""Error messages for a stored keyframe list; empty means valid."""
	if not isinstance(keyframes, list):
		return ['keyframes must be a list']
	errors = []
	for keyframe in keyframes:
		if not isinstance(keyframe, dict) or not isinstance(keyframe.get('camera'), dict):
			errors.append('each keyframe needs a time and a camera')
			continue
		time = keyframe.get('time')
		if isinstance(time, bool) or not isinstance(time, (int, float)) or not math.isfinite(time) or time < 0.0:
			errors.append('keyframe time must be a number of seconds, 0 or more')
			continue
		if sorted(keyframe['camera'].keys()) != sorted(keyedKeys):
			errors.append('keyframe at ' + str(time) + ' s must hold exactly ' + ', '.join(keyedKeys))
			continue
		for key in keyedKeys:
			message = settings.checkEntry(settings.schemaByKey[key], keyframe['camera'][key])
			if message is not None:
				errors.append('keyframe at ' + str(time) + ' s: ' + message)
	if len(errors) > 0:
		return errors
	# Two keys at one time would leave a zero-length segment to interpolate across
	times = sorted(map(keyTime, keyframes))
	for index in range(1, len(times)):
		if times[index] - times[index - 1] <= keyTimeTolerance:
			errors.append('two keyframes at ' + str(times[index]) + ' s')
	return errors
