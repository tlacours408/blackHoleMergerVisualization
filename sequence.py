"""Frame sequences: numbered PNG or TIFF frames, a manifest per output folder, resume and split rendering.

Frames are named frame_ plus the 6-digit timeline frame number (frame_000000 is the show start).
Each frame is written under a temp name and renamed when complete, so a final-named file is
always a whole frame. manifest.json holds a hash of everything that changes the pictures; jobs
with a matching hash, on this or another machine, add frames to the same folder and skip
frames already there.
"""
import hashlib
import json
import os
import re
import time

import renderCli
import settings
import still
import timeline

framePrefix = 'frame_'
frameDigits = 6
manifestName = 'manifest.json'
manifestFormat = 'blackHoleMerger sequence'
manifestVersion = 1
# Before the image extension, so still.py still sees .png or .tif
tempMarker = '.partial'
framePattern = re.compile(re.escape(framePrefix) + '([0-9]{' + str(frameDigits) + '})\\.(png|tif|tiff)', re.IGNORECASE)
# Settings left out of the hash: each frame sets its own show time, and the sky counts by content, not path
unhashedKeys = ['showTime', 'skyPath']
skyHashChunkBytes = 1 << 20
# A job that finds a manifest another job is still writing retries this long
manifestReadSeconds = 5.0
manifestRetrySeconds = 0.05
mismatchMessage = 'The settings do not match this folder\'s manifest.json: its frames were rendered with different settings.'
foreignMessage = 'The folder holds frame files without a sequence manifest.json, so they cannot be checked against these settings.'


class SequenceError(Exception):
	"""A job that must not start; the message says why."""


def frameName(frame, values):
	extension = settings.outputFormats[values['outputFormat']]['extensions'][0]
	return framePrefix + str(frame).zfill(frameDigits) + extension


def tempName(frame, values):
	name = frameName(frame, values)
	stem, extension = os.path.splitext(name)
	return stem + tempMarker + extension


def fileDigest(path):
	"""SHA-256 of a file's contents, read in chunks so large images never sit in memory twice."""
	digest = hashlib.sha256()
	with open(path, 'rb') as assetFile:
		chunk = assetFile.read(skyHashChunkBytes)
		while len(chunk) > 0:
			digest.update(chunk)
			chunk = assetFile.read(skyHashChunkBytes)
	return digest.hexdigest()


def skyHash(values):
	path = renderCli.assetPath(values['skyPath'])
	if path == '' or not os.path.isfile(path):
		return 'labeled test sky'
	return fileDigest(path)


def hashNumber(value):
	# Numbers count at the GUI's precision; a project opened in the GUI holds them rounded
	if isinstance(value, float):
		return round(value, settings.floatDecimals)
	return value


def renderHash(values, keyframes):
	"""Hash of the settings, camera keys, sky and disk texture content that decide every frame's pixels."""
	skipped = list(unhashedKeys)
	# With keys, the keyed camera settings come from the keys on every frame, so scrubbing cannot change the hash
	if len(keyframes) > 0:
		skipped += timeline.keyedKeys
	hashed = {}
	for key in values:
		if key not in skipped:
			hashed[key] = hashNumber(values[key])
	hashedKeys = []
	for keyframe in keyframes:
		camera = {}
		for key in keyframe['camera']:
			camera[key] = hashNumber(keyframe['camera'][key])
		hashedKeys.append({'time': keyframe['time'], 'camera': camera})
	document = {'settings': hashed, 'keyframes': hashedKeys, 'sky': skyHash(values)}
	# Added only when set, so untextured sequences keep their hash; validation guarantees the file exists
	texturePath = renderCli.assetPath(values['diskTexturePath'])
	if texturePath != '':
		document['diskTexture'] = fileDigest(texturePath)
	return hashlib.sha256(json.dumps(document, sort_keys=True).encode('utf-8')).hexdigest()


def finishedFrames(folder):
	"""Frame numbers that have a final-named file in folder."""
	frames = set()
	if not os.path.isdir(folder):
		return frames
	for name in os.listdir(folder):
		match = framePattern.fullmatch(name)
		if match is not None:
			frames.add(int(match.group(1)))
	return frames


def readManifest(path):
	"""The manifest at path; waits briefly for one another job has created but not yet filled."""
	deadline = time.monotonic() + manifestReadSeconds
	while True:
		try:
			with open(path, encoding='utf-8') as manifestFile:
				return json.load(manifestFile)
		except ValueError:
			if time.monotonic() > deadline:
				raise SequenceError('Unreadable ' + manifestName + ' in ' + os.path.dirname(path))
			time.sleep(manifestRetrySeconds)


def manifestDocument(values, hashValue):
	return {
		'format': manifestFormat,
		'version': manifestVersion,
		'hash': hashValue,
		'frameRate': values['frameRate'],
		'outputFormat': values['outputFormat'],
		'outputWidth': values['outputWidth'],
		'outputHeight': values['outputHeight']
	}


def writeManifestFile(path, document):
	temporaryPath = path + '.' + str(os.getpid()) + '.tmp'
	with open(temporaryPath, 'w', encoding='utf-8', newline='\n') as manifestFile:
		json.dump(document, manifestFile, indent='\t')
		manifestFile.write('\n')
	return temporaryPath


def folderState(folder, hashValue):
	"""'new' (no manifest, no frames), 'match', 'mismatch' or 'foreign' (frames but no manifest)."""
	path = os.path.join(folder, manifestName)
	if os.path.isfile(path):
		manifest = readManifest(path)
		# Another program's manifest.json is not ours to replace
		if not isinstance(manifest, dict) or manifest.get('format') != manifestFormat:
			return 'foreign'
		if manifest.get('hash') == hashValue:
			return 'match'
		return 'mismatch'
	if len(finishedFrames(folder)) > 0:
		return 'foreign'
	return 'new'


def prepareFolder(folder, values, hashValue, overwrite=False):
	"""Make folder ready for a job. Creates the manifest only if absent. Raises SequenceError on a
	mismatch (unless overwrite) or on frames without a manifest. Returns True when existing frames count as done."""
	os.makedirs(folder, exist_ok=True)
	path = os.path.join(folder, manifestName)
	state = folderState(folder, hashValue)
	if state == 'foreign':
		raise SequenceError(foreignMessage + ' Folder: ' + folder)
	if state == 'mismatch' and not overwrite:
		raise SequenceError(mismatchMessage + ' Folder: ' + folder)
	if state == 'mismatch':
		temporaryPath = writeManifestFile(path, manifestDocument(values, hashValue))
		os.replace(temporaryPath, path)
		return False
	if state == 'new':
		temporaryPath = writeManifestFile(path, manifestDocument(values, hashValue))
		# On Windows rename refuses an existing target, so of two jobs starting together only one creates the manifest
		try:
			os.rename(temporaryPath, path)
		except FileExistsError:
			os.remove(temporaryPath)
			if readManifest(path).get('hash') != hashValue:
				raise SequenceError(mismatchMessage + ' Folder: ' + folder)
	return True


def newFolderName(folder):
	"""folder-2, folder-3, ... : the first that does not exist yet."""
	number = 2
	while os.path.exists(folder + '-' + str(number)):
		number += 1
	return folder + '-' + str(number)


def staleFrameCount(folder, startFrame, endFrame):
	"""Frames left outside the range after an overwrite; they were rendered with other settings."""
	count = 0
	for frame in finishedFrames(folder):
		if frame < startFrame or frame > endFrame:
			count += 1
	return count


def frameValues(values, keyframes, frame):
	"""Settings for one frame: its show time and the keyed camera. Raises SequenceError if invalid."""
	frameSettings = timeline.applyKeys(values, keyframes, timeline.frameTime(frame, values['frameRate']))
	errors = settings.validateSettings(frameSettings)
	if len(errors) > 0:
		raise SequenceError('Frame ' + str(frame) + ': ' + '; '.join(errors))
	return frameSettings


def renderSequence(values, keyframes, folder, startFrame, endFrame, renderFrame, overwrite=False, shouldContinue=None, progress=None):
	"""Render frames startFrame..endFrame (inclusive) into folder.

	renderFrame(frameSettings) returns (rgb, inside). shouldContinue() runs before each frame; False cancels
	(a caller can block in it to pause). progress(rendered, toRender, frame, elapsedSeconds) runs after each frame.
	Returns a dict: rendered, skipped, cancelled, stale.
	"""
	if endFrame < startFrame:
		raise SequenceError('The last frame comes before the first')
	errors = settings.validateSettings(values) + timeline.checkKeyframes(list(keyframes))
	if len(errors) > 0:
		raise SequenceError('; '.join(errors))
	# Every frame is checked before the folder is touched, so a bad keyed camera cannot stop a job halfway
	for frame in range(startFrame, endFrame + 1):
		frameValues(values, keyframes, frame)
	hashValue = renderHash(values, keyframes)
	keepExisting = prepareFolder(folder, values, hashValue, overwrite)
	frames = []
	skipped = 0
	done = set()
	if keepExisting:
		done = finishedFrames(folder)
	for frame in range(startFrame, endFrame + 1):
		if frame in done:
			skipped += 1
		else:
			frames.append(frame)
	started = time.perf_counter()
	rendered = 0
	cancelled = False
	for frame in frames:
		if shouldContinue is not None and not shouldContinue():
			cancelled = True
			break
		frameSettings = frameValues(values, keyframes, frame)
		rgb, inside = renderFrame(frameSettings)
		temporaryPath = os.path.join(folder, tempName(frame, values))
		still.writeImage(temporaryPath, rgb, inside, frameSettings)
		os.replace(temporaryPath, os.path.join(folder, frameName(frame, values)))
		rendered += 1
		if progress is not None:
			progress(rendered, len(frames), frame, time.perf_counter() - started)
	stale = 0
	if not keepExisting:
		stale = staleFrameCount(folder, startFrame, endFrame)
	return {'rendered': rendered, 'skipped': skipped, 'cancelled': cancelled, 'stale': stale}
