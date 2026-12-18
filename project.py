"""Project files: versioned JSON holding production settings.

Asset paths are stored relative to the project file so a project folder can be copied
to another machine. In memory, a relative asset path means relative to the app folder
(see renderCli.loadSkyForSettings), so paths are converted on save and load.
"""
import json
import os

import renderCli
import settings
import timeline

formatName = 'blackHoleMerger project'
# Demonstration scenes shipped with the app; the file name without the extension is the menu name
presetFolder = os.path.join(renderCli.appFolder, 'presets')
formatVersion = 1
fileExtension = '.bhmerger.json'
# Files saved before a setting existed get these values instead of the new-project default,
# so they open and render as they did when saved. Files from before Phase 11 had one hole.
olderFileValues = {'blackHoles': 'one'}


def pathEntries():
	entries = []
	for entry in settings.schema:
		if entry['type'] == 'path':
			entries.append(entry)
	return entries


def absoluteFrom(path, baseFolder):
	if path == '' or os.path.isabs(path):
		return path
	return os.path.normpath(os.path.join(baseFolder, path))


def saveProject(path, values, keyframes=()):
	"""Write production values and camera keyframes to path. Raises ValueError for invalid values."""
	keyframes = list(keyframes)
	errors = settings.validateSettings(values) + timeline.checkKeyframes(keyframes)
	if len(errors) > 0:
		raise ValueError('; '.join(errors))
	projectFolder = os.path.dirname(os.path.abspath(path))
	stored = {}
	for entry in settings.schema:
		stored[entry['key']] = values[entry['key']]
	for entry in pathEntries():
		assetPath = absoluteFrom(values[entry['key']], renderCli.appFolder)
		if assetPath == '':
			continue
		# relpath fails across drives; an absolute path is the only option then
		try:
			assetPath = os.path.relpath(assetPath, projectFolder).replace(os.sep, '/')
		except ValueError:
			pass
		stored[entry['key']] = assetPath
	document = {'format': formatName, 'version': formatVersion, 'settings': stored, 'keyframes': keyframes}
	os.makedirs(projectFolder, exist_ok=True)
	# Write then rename so a failed save never leaves a half-written project
	temporaryPath = path + '.tmp'
	with open(temporaryPath, 'w', encoding='utf-8', newline='\n') as projectFile:
		json.dump(document, projectFile, indent='\t')
		projectFile.write('\n')
	os.replace(temporaryPath, path)


def readDocument(path):
	with open(path, encoding='utf-8') as projectFile:
		document = json.load(projectFile)
	if not isinstance(document, dict) or document.get('format') != formatName:
		raise ValueError('Not a black hole merger project: ' + path)
	if document.get('version') != formatVersion:
		raise ValueError('Unsupported project version ' + str(document.get('version')) + ' (this app reads version ' + str(formatVersion) + ')')
	return document


def loadProject(path):
	"""Read a project file. Returns validated settings with absolute asset paths."""
	document = readDocument(path)
	stored = dict(olderFileValues)
	stored.update(document['settings'])
	projectFolder = os.path.dirname(os.path.abspath(path))
	# Resolve before validating: validation checks that the disk texture file exists
	for entry in pathEntries():
		if isinstance(stored.get(entry['key']), str):
			stored[entry['key']] = absoluteFrom(stored[entry['key']], projectFolder)
	return settings.mergeSettings(stored)


def loadKeyframes(path):
	"""Camera keyframes from a project file, sorted by time. Files saved before keyframes existed have none."""
	keyframes = readDocument(path).get('keyframes', [])
	errors = timeline.checkKeyframes(keyframes)
	if len(errors) > 0:
		raise ValueError('; '.join(errors))
	return sorted(keyframes, key=timeline.keyTime)


def presetPaths():
	"""Preset project files in presetFolder, sorted by name."""
	if not os.path.isdir(presetFolder):
		return []
	paths = []
	for name in sorted(os.listdir(presetFolder)):
		if name.endswith(fileExtension):
			paths.append(os.path.join(presetFolder, name))
	return paths


def presetName(path):
	return os.path.basename(path)[:-len(fileExtension)]
