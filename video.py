"""Video export: encode a finished frame sequence folder (sequence.py) to H.264 MP4 with FFmpeg.

Frame rate, size and file type come from the folder's manifest.json, so the video matches the
frames wherever they were rendered. Folders with gaps, odd sizes or no sequence manifest are refused.
"""
import os
import shutil
import subprocess

import sequence

# Workspace FFmpeg; render machines without it fall back to an ffmpeg on PATH
ffmpegPath = 'C:\\ffmpeg\\bin\\ffmpeg.exe'
videoExtension = '.mp4'
videoCodec = 'libx264'
# Fixed review quality: CRF 18 is visually clean on star fields; 4:2:0 8-bit plays on every H.264 player
constantRateFactor = '18'
encoderPreset = 'medium'
pixelFormat = 'yuv420p'
# Missing frame numbers named in the refusal message
listedMissingCount = 10
# Writing under this name and renaming on success keeps a cut-off encode from looking finished
tempMarker = '.partial'
errorTailCharacters = 2000


class VideoError(Exception):
	"""A folder that cannot be encoded, or an FFmpeg failure; the message says why."""


class VideoCancelled(VideoError):
	"""The progress callback asked the encode to stop."""


def findFfmpeg():
	if os.path.isfile(ffmpegPath):
		return ffmpegPath
	onPath = shutil.which('ffmpeg')
	if onPath is None:
		raise VideoError('FFmpeg not found at ' + ffmpegPath + ' or on PATH')
	return onPath


def sequenceInfo(folder):
	"""First and last frame, frame count, frame rate, size and frame file pattern of a sequence folder."""
	path = os.path.join(folder, sequence.manifestName)
	if not os.path.isfile(path):
		raise VideoError('No ' + sequence.manifestName + ' in ' + folder + '; pick a folder made by Render range')
	manifest = sequence.readManifest(path)
	if not isinstance(manifest, dict) or manifest.get('format') != sequence.manifestFormat:
		raise VideoError(sequence.manifestName + ' in ' + folder + ' is not a sequence manifest')
	frames = []
	for frame in sorted(sequence.finishedFrames(folder)):
		# Only frames in the manifest's file type belong to this sequence
		if os.path.isfile(os.path.join(folder, sequence.frameName(frame, manifest))):
			frames.append(frame)
	if len(frames) == 0:
		raise VideoError('No finished frames in ' + folder)
	firstFrame = frames[0]
	lastFrame = frames[-1]
	present = set(frames)
	missing = []
	for frame in range(firstFrame, lastFrame + 1):
		if frame not in present:
			missing.append(frame)
	if len(missing) > 0:
		shown = ', '.join(map(str, missing[:listedMissingCount]))
		if len(missing) > listedMissingCount:
			shown += ' and ' + str(len(missing) - listedMissingCount) + ' more'
		raise VideoError(str(len(missing)) + ' frames missing between ' + str(firstFrame) + ' and ' + str(lastFrame) + ': ' + shown + '. Render them first.')
	width = manifest['outputWidth']
	height = manifest['outputHeight']
	if width % 2 != 0 or height % 2 != 0:
		raise VideoError('H.264 4:2:0 needs an even width and height; this sequence is ' + str(width) + ' x ' + str(height))
	extension = os.path.splitext(sequence.frameName(firstFrame, manifest))[1]
	return {
		'firstFrame': firstFrame,
		'lastFrame': lastFrame,
		'frameCount': len(frames),
		'frameRate': manifest['frameRate'],
		'width': width,
		'height': height,
		# FFmpeg reads % in the input name as a frame-number field, so a literal % in the folder is doubled
		'pattern': os.path.join(folder.replace('%', '%%'), sequence.framePrefix + '%0' + str(sequence.frameDigits) + 'd' + extension)
	}


def encodeCommand(info, outputPath, ffmpeg):
	return [
		ffmpeg, '-hide_banner', '-loglevel', 'error', '-y',
		'-framerate', repr(float(info['frameRate'])),
		'-start_number', str(info['firstFrame']),
		'-i', info['pattern'],
		'-frames:v', str(info['frameCount']),
		'-c:v', videoCodec, '-crf', constantRateFactor, '-preset', encoderPreset,
		'-pix_fmt', pixelFormat,
		# Index at the front so players can start before the whole file loads
		'-movflags', '+faststart',
		'-progress', 'pipe:1', '-nostats',
		outputPath
	]


def tempPath(outputPath):
	stem, extension = os.path.splitext(outputPath)
	return stem + tempMarker + extension


def encodeVideo(folder, outputPath, progress=None):
	"""Encode folder's sequence to outputPath (.mp4). progress(framesDone, frameCount) runs as FFmpeg
	reports; returning False from it stops the encode and raises VideoError. Returns the sequenceInfo."""
	if os.path.splitext(outputPath)[1].lower() != videoExtension:
		raise VideoError('Video file name must end in ' + videoExtension)
	info = sequenceInfo(folder)
	ffmpeg = findFfmpeg()
	partialPath = tempPath(outputPath)
	stopped = False
	# The with block closes both pipes; -loglevel error keeps stderr short enough not to block while stdout is read
	with subprocess.Popen(encodeCommand(info, partialPath, ffmpeg), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
		for line in process.stdout:
			if not line.startswith('frame=') or progress is None:
				continue
			if progress(int(line.strip()[len('frame='):]), info['frameCount']) is False:
				stopped = True
				process.kill()
				break
		errors = process.stderr.read()
		process.wait()
	if stopped:
		raise VideoCancelled('Video export cancelled; ' + partialPath + ' is incomplete')
	if process.returncode != 0:
		raise VideoError('FFmpeg failed (exit ' + str(process.returncode) + '): ' + errors[-errorTailCharacters:].strip())
	os.replace(partialPath, outputPath)
	return info
