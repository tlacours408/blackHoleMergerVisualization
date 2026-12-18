"""Command-line still and sequence render.

Still:    python renderCli.py [--settings overrides.json | --project scene.bhmerger.json] [--out renders/still.png]
Sequence: python renderCli.py --project scene.bhmerger.json --frames 0-300 --out renders/sceneFrames
A still's --out extension must match the outputFormat setting (.png or .tif). A sequence's --out is a folder;
jobs on other frame ranges of the same project may share it (see sequence.py).
"""
import argparse
import json
import os
import sys
import time

import camera
import environment
import projection
import settings
import still


# Code lives in src/; assets, presets and renders sit one level up in the repository root
appFolder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def assetPath(path):
	"""Absolute path of a path setting's file, or '' when the setting is empty."""
	if path == '':
		return ''
	# Relative asset paths belong to the app folder, so renders work from any working directory
	if not os.path.isabs(path):
		path = os.path.normpath(os.path.join(appFolder, path))
	return path


def loadSkyForSettings(values):
	path = assetPath(values['skyPath'])
	if path == '':
		return environment.makeTestSky(), 'labeled test sky'
	if not os.path.isfile(path):
		print('Sky texture not found: ' + path + ' (using labeled test sky; see README to download the star map)')
		# The name carries the reason too, because the GUI runs without a console to show the print
		return environment.makeTestSky(), 'labeled test sky (not found: ' + path + ')'
	return environment.loadSky(path), path


def renderImage(values, sky):
	"""Straight (unlensed) rays. Returns (rgb float32, inside mask)."""
	localDirections, inside = projection.cameraRays(values)
	worldDirections = camera.orientRays(localDirections, values)
	rgb = environment.sampleSky(sky, worldDirections, values['skyRotation'], values['skyExposure'])
	return rgb, inside


def renderFrame(values, sky):
	"""Lensed on the GPU when the black hole is on, else the unlensed sky. Returns (rgb, inside, stats or None)."""
	if values['blackHoleEnabled']:
		# Imported here so unlensed renders work without a GPU
		import renderer
		return renderer.renderImage(values, sky)
	rgb, inside = renderImage(values, sky)
	return rgb, inside, None


def parseFrames(text):
	"""'start-end' as two whole frame numbers, inclusive."""
	parts = text.split('-')
	if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
		raise ValueError('--frames must be start-end, for example 0-300')
	return int(parts[0]), int(parts[1])


def renderFrames(args):
	# Imported here so still renders do not load the sequence module
	import project
	import sequence
	startFrame, endFrame = parseFrames(args.frames)
	values = project.loadProject(args.project)
	keyframes = project.loadKeyframes(args.project)
	sky, skyName = loadSkyForSettings(values)
	started = time.perf_counter()

	def renderOne(frameSettings):
		return renderFrame(frameSettings, sky)[:2]

	def reportFrame(rendered, toRender, frame, elapsed):
		print('Frame ' + str(frame) + ' done (' + str(rendered) + ' of ' + str(toRender) + ', ' + str(round(elapsed, 1)) + ' s)', flush=True)

	result = sequence.renderSequence(values, keyframes, args.out, startFrame, endFrame, renderOne, progress=reportFrame)
	print('Sky: ' + skyName)
	print('Time: ' + str(round(time.perf_counter() - started, 2)) + ' s')
	print('SUCCESS: frames ' + str(startFrame) + ' to ' + str(endFrame) + ' in ' + args.out + ': ' + str(result['rendered']) + ' rendered, ' + str(result['skipped']) + ' already there')
	return 0


def main():
	parser = argparse.ArgumentParser(description='Render one still image, or a frame range of a saved project.')
	parser.add_argument('--settings', default='', help='JSON file of setting overrides; omitted settings use defaults')
	parser.add_argument('--project', default='', help='Saved project file (.bhmerger.json); used instead of --settings')
	parser.add_argument('--frames', default='', help='Frame range start-end of the project timeline, inclusive; needs --project, and --out is then a folder')
	parser.add_argument('--out', default='renders/still.png', help='Output image path (.png or .tif to match outputFormat), or the folder for --frames')
	args = parser.parse_args()

	if args.frames != '':
		try:
			if args.project == '':
				raise ValueError('--frames needs --project')
			return renderFrames(args)
		except Exception as error:
			print('FAILURE: ' + type(error).__name__ + ': ' + str(error))
			return 1

	try:
		if args.project != '':
			# Imported here so plain still renders do not need the project module
			import project
			import timeline
			values = project.loadProject(args.project)
			# The still matches what the GUI shows for this project: the keyed camera at its show time
			values = timeline.applyKeys(values, project.loadKeyframes(args.project), values['showTime'])
		else:
			overrides = {}
			if args.settings != '':
				with open(args.settings, encoding='utf-8') as settingsFile:
					overrides = json.load(settingsFile)
			values = settings.mergeSettings(overrides)
		started = time.perf_counter()
		sky, skyName = loadSkyForSettings(values)
		rgb, inside, stats = renderFrame(values, sky)
		still.writeImage(args.out, rgb, inside, values)
		elapsed = time.perf_counter() - started
	except Exception as error:
		print('FAILURE: ' + type(error).__name__ + ': ' + str(error))
		return 1

	print('Sky: ' + skyName)
	print('Size: ' + str(values['outputWidth']) + ' x ' + str(values['outputHeight']) + ' ' + values['projection'] + ', ' + values['outputFormat'])
	if stats is not None:
		print('Black hole: on, ' + str(values['samplesPerPixel']) + ' samples per pixel, ' + str(stats['stepLimitCount']) + ' of ' + str(stats['rayCount']) + ' rays hit the step limit, ' + str(stats['tileCount']) + ' tile(s)')
	else:
		print('Black hole: off')
	print('Time: ' + str(round(elapsed, 2)) + ' s')
	print('SUCCESS: wrote ' + args.out)
	return 0


if __name__ == '__main__':
	sys.exit(main())
