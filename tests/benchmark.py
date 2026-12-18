"""Live GPU benchmark: 512 preview and 4096 production dome renders of the default scene,
two black holes with the circumbinary disk and the gravitational-wave sheet, at show time 0
(inspiral) and again 1 s into the ringdown, where the merged hole spins and is stretched, and
at show time 0 with the example disk texture.

Usage: python tests/benchmark.py
Targets: preview 10 fps or better (100 ms or less), production 60 s or less,
step-limit rays under 0.01 percent, finite pixels.
Also renders a size whose memory estimate exceeds free GPU memory, which must
complete in more than one tile without running out of memory.
"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

import cupy
import numpy

import renderCli
import renderer
import settings

previewTargetSeconds = 0.1
productionTargetSeconds = 60.0
stepLimitTargetFraction = 0.0001
previewRepeats = 20

# Pinned so the benchmark keeps covering the binary, disk and wave sheet if the defaults change
binaryScene = {'blackHoles': 'two', 'diskEnabled': True, 'waveSheetEnabled': True}
# Same preview values the GUI uses, from settings.py
previewOverrides = dict(settings.defaultPreviewValues(), **binaryScene)
productionOverrides = dict(binaryScene, outputWidth=4096, outputHeight=4096)
# One show second into the ringdown: the merged hole at full spin with most of its stretch left
showDefaults = settings.defaultSettings()
# The committed example texture on the disk
textureScene = {'diskTexturePath': 'textures/denimFabric.jpg'}
ringdownScene = {'showTime': showDefaults['inspiralDuration'] + showDefaults['plungeDuration'] + 1.0}


def measure(label, overrides, sky, repeats):
	values = settings.mergeSettings(overrides)
	memoryPool = cupy.get_default_memory_pool()
	memoryPool.free_all_blocks()
	timings = []
	result = None
	for repeat in range(repeats):
		cupy.cuda.Device(0).synchronize()
		started = time.perf_counter()
		result = renderer.renderImage(values, sky)
		cupy.cuda.Device(0).synchronize()
		timings.append(time.perf_counter() - started)
	rgb, inside, stats = result
	return {
		'label': label,
		'values': values,
		'seconds': float(numpy.median(timings)),
		'peakMib': memoryPool.total_bytes() / (1024.0 * 1024.0),
		'finite': bool(numpy.all(numpy.isfinite(rgb))),
		'stats': stats
	}


def report(measurement, targetSeconds):
	values = measurement['values']
	stats = measurement['stats']
	print(measurement['label'] + ': ' + str(values['outputWidth']) + ' square, ' + str(values['samplesPerPixel']) + ' spp, tolerance ' + str(values['integrationTolerance']) + ', max steps ' + str(values['maxSteps']))
	print('  time ' + str(round(measurement['seconds'], 4)) + ' s (target ' + str(targetSeconds) + ' s)')
	print('  peak GPU pool ' + str(round(measurement['peakMib'], 1)) + ' MiB')
	print('  step-limit rays ' + str(stats['stepLimitCount']) + ' of ' + str(stats['rayCount']) + ' (' + str(round(100.0 * stats['stepLimitFraction'], 5)) + ' percent)')
	print('  finite ' + str(measurement['finite']))
	failures = []
	if measurement['seconds'] > targetSeconds:
		failures.append(measurement['label'] + ' too slow')
	if stats['stepLimitFraction'] >= stepLimitTargetFraction:
		failures.append(measurement['label'] + ' step-limit rays over 0.01 percent')
	if not measurement['finite']:
		failures.append(measurement['label'] + ' has non-finite pixels')
	return failures


def measureOversized(sky):
	"""Smallest multiple of 1024 whose single-pass estimate exceeds free GPU memory."""
	freeBytes = renderer.freeGpuBytes()
	size = int(math.ceil(math.sqrt(freeBytes / renderer.bytesPerPixel) / 1024.0)) * 1024
	if renderer.estimateBytes(size, size) <= freeBytes:
		size += 1024
	values = settings.mergeSettings({'outputWidth': size, 'outputHeight': size})
	memoryPool = cupy.get_default_memory_pool()
	memoryPool.free_all_blocks()
	started = time.perf_counter()
	try:
		rgb, inside, stats = renderer.renderImage(values, sky)
		cupy.cuda.Device(0).synchronize()
	except cupy.cuda.memory.OutOfMemoryError as error:
		print('Oversized: ' + str(size) + ' square ran out of GPU memory: ' + str(error))
		return ['oversized render ran out of memory']
	seconds = time.perf_counter() - started
	print('Oversized: ' + str(size) + ' square, ' + str(values['samplesPerPixel']) + ' spp')
	print('  free GPU ' + str(round(freeBytes / 2.0 ** 30, 2)) + ' GiB, single-pass estimate ' + str(round(renderer.estimateBytes(size, size) / 2.0 ** 30, 2)) + ' GiB')
	# Windows drivers can spill past device memory into system RAM instead of failing, which runs
	# several times slower, so require the tiled peak to fit in real device memory
	deviceBytes = cupy.cuda.runtime.memGetInfo()[1]
	peakBytes = memoryPool.total_bytes()
	print('  tiles ' + str(stats['tileCount']) + ', time ' + str(round(seconds, 2)) + ' s')
	print('  peak GPU pool ' + str(round(peakBytes / 2.0 ** 30, 2)) + ' GiB of ' + str(round(deviceBytes / 2.0 ** 30, 2)) + ' GiB device memory')
	failures = []
	if stats['tileCount'] < 2:
		failures.append('oversized render was not tiled')
	if peakBytes > deviceBytes:
		failures.append('oversized render exceeded device memory')
	if not bool(numpy.all(numpy.isfinite(rgb))):
		failures.append('oversized render has non-finite pixels')
	return failures


def main():
	values = settings.defaultSettings()
	started = time.perf_counter()
	sky, skyName = renderCli.loadSkyForSettings(values)
	print('Sky: ' + skyName + ' loaded in ' + str(round(time.perf_counter() - started, 2)) + ' s')

	started = time.perf_counter()
	renderer.renderImage(settings.mergeSettings(dict(previewOverrides, outputWidth=64, outputHeight=64)), sky)
	cupy.cuda.Device(0).synchronize()
	print('Warm-up (kernel compile, sky upload): ' + str(round(time.perf_counter() - started, 2)) + ' s')

	failures = []
	failures += report(measure('Preview', previewOverrides, sky, previewRepeats), previewTargetSeconds)
	failures += report(measure('Production', productionOverrides, sky, 1), productionTargetSeconds)
	failures += report(measure('Preview ringdown', dict(previewOverrides, **ringdownScene), sky, previewRepeats), previewTargetSeconds)
	failures += report(measure('Production ringdown', dict(productionOverrides, **ringdownScene), sky, 1), productionTargetSeconds)
	failures += report(measure('Preview textured', dict(previewOverrides, **textureScene), sky, previewRepeats), previewTargetSeconds)
	failures += report(measure('Production textured', dict(productionOverrides, **textureScene), sky, 1), productionTargetSeconds)

	failures += measureOversized(sky)

	if len(failures) > 0:
		print('FAILURE: ' + '; '.join(failures))
		return 1
	print('SUCCESS: all benchmark targets met.')
	return 0


if __name__ == '__main__':
	sys.exit(main())
