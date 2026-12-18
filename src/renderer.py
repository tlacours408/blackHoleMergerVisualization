"""GPU ray tracing: compiles trace.cu with CuPy and renders lensed frames."""
import math
import os

import cupy
import cv2
import numpy

import binary
import blackbody
import color
import camera
import environment
import kerrSchild
import merger
import projection
import renderCli

outcomeEscaped = 0
outcomeCaptured = 1
outcomeStepLimit = 2
outcomeAbsorbed = 3
rotationSigns = {'counterclockwise': 1.0, 'clockwise': -1.0}
# The whole mass in one unstretched, non-spinning hole at the origin, for callers that pass no holes
singleHole = [[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]]

threadsPerBlock = 256
minimumEscapeRadius = 10000.0
# Peak GPU bytes per output pixel for one band: measured 180 without the disk and about 200 with its color and
# transmittance outputs (RTX 5080 Laptop GPU, 4096 square, 16 spp, sky texture included), rounded up
bytesPerPixel = 220
# Leave headroom for the driver, the sky texture growing and allocator fragmentation
memorySafetyFraction = 0.8

kernelPath = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'trace.cu')
compiledKernel = None
gpuSkyCache = {'source': None, 'gpuSky': None}
blackbodyCache = {'table': None, 'logMinimum': 0.0, 'logMaximum': 0.0}
# Widest disk texture kept: about 34 MB on the GPU for a 3:2 image; the full-size fabric photo would be 506 MB
diskTextureMaxWidth = 2048
diskTextureCache = {'path': None, 'texture': None}


def traceKernel():
	"""Compile trace.cu on first use. Compilation takes about a second."""
	global compiledKernel
	if compiledKernel is None:
		with open(kernelPath, encoding='utf-8') as sourceFile:
			source = sourceFile.read()
		module = cupy.RawModule(code=source, options=('--use_fast_math',))
		compiledKernel = module.get_function('traceKerrSchild')
	return compiledKernel


def blackbodyTable():
	# Built once per process; 512 entries
	if blackbodyCache['table'] is None:
		table, logMinimum, logMaximum = blackbody.buildTable()
		blackbodyCache['table'] = cupy.asarray(table)
		blackbodyCache['logMinimum'] = logMinimum
		blackbodyCache['logMaximum'] = logMaximum
	return blackbodyCache


def loadDiskTexture(path):
	"""Disk texture as float32 linear RGB (height, width, 3), at most diskTextureMaxWidth wide,
	scaled so its mean Rec. 709 luminance is 1: the image's hue stays and the disk keeps its brightness."""
	encoded = cv2.imread(path, cv2.IMREAD_COLOR)
	if encoded is None:
		raise ValueError('Could not read disk texture: ' + path)
	decodeTable = color.srgbDecode(numpy.arange(256) / 255.0).astype(numpy.float32)
	# Decode before shrinking so neighbouring texels average in linear light
	linear = decodeTable[encoded[:, :, ::-1]]
	height, width = linear.shape[:2]
	if width > diskTextureMaxWidth:
		newHeight = max(1, int(round(height * diskTextureMaxWidth / width)))
		linear = cv2.resize(linear, (diskTextureMaxWidth, newHeight), interpolation=cv2.INTER_AREA)
	meanLuminance = float(numpy.mean(linear @ color.luminanceWeights))
	if meanLuminance <= 0.0:
		raise ValueError('Disk texture is black: ' + path)
	return numpy.ascontiguousarray(linear / meanLuminance, dtype=numpy.float32)


def gpuDiskTexture(path):
	"""The disk texture on the GPU, keeping one image cached by resolved path."""
	if diskTextureCache['path'] != path:
		# Drop the old image first so two never sit in GPU memory at once
		diskTextureCache['texture'] = None
		diskTextureCache['texture'] = cupy.asarray(loadDiskTexture(path))
		diskTextureCache['path'] = path
	return diskTextureCache['texture']


def diskArguments(values):
	"""Disk settings as the kernel's scalar arguments; None when no disk is drawn."""
	if not values['diskEnabled']:
		return None
	return {
		'inner': values['diskInnerRadius'],
		'outer': values['diskOuterRadius'],
		'temperature': values['diskTemperature'],
		'intensity': 2.0 ** values['diskBrightness'],
		'opacity': values['diskOpacity'],
		'dopplerStrength': values['dopplerStrength'],
		'rotationSign': rotationSigns[values['diskRotation']],
		'turbulence': values['diskTurbulence'],
		'seed': values['diskSeed'],
		'opacityFalloff': values['diskOpacityFalloff'],
		'edgeSoftness': values['diskEdgeSoftness'],
		'turbulenceOctaves': values['diskTurbulenceDetail'],
		'streakStretch': values['diskStreakStretch'],
		'texture': diskTextureFor(values),
		'textureRepeats': values['diskTextureRepeats']
	}


def diskTextureFor(values):
	"""The disk texture on the GPU, or None when the setting is empty."""
	path = renderCli.assetPath(values['diskTexturePath'])
	if path == '':
		return None
	return gpuDiskTexture(path)


# Spacing in M of the phase and amplitude samples across the sheet's retarded-time span; resolves the
# fastest phase change, the ringdown's (about 0.2 rad per M), to 0.05 rad per sample
sheetTableSpacing = 0.25
# Table margin past both ends of the span, in M, so interpolation never reads past the edge
sheetTableMargin = 1.0
# Header length, matching sheetHeaderSize in trace.cu
sheetHeaderSize = 16


def sheetArguments(values, sceneTime):
	"""Wave-sheet array for trace.cu (header, then phase and amplitude pairs over retarded time); None when off.

	The table samples merger.waveState over the retarded times the sheet shows, from sceneTime back by
	the sheet radius: the waves chirp through the inspiral, hold through the plunge and ring down.
	With one hole there are no waves and the sheet is flat.
	"""
	if not values['waveSheetEnabled']:
		return None
	separation = values['separation']
	fractions = binary.massFractions(values['firstMass'], values['secondMass'])
	waveHeight = values['waveHeight']
	if values['blackHoles'] == 'one':
		waveHeight = 0.0
	# Retarded times relative to this frame: the kernel reads the table at -r
	offset = -values['sheetRadius'] - sheetTableMargin
	samples = int(math.ceil((values['sheetRadius'] + 2.0 * sheetTableMargin) / sheetTableSpacing)) + 1
	table = numpy.empty((samples, 2))
	for index in range(samples):
		table[index] = merger.waveState(values, sceneTime + offset + index * sheetTableSpacing)
	# Only cos(2 phase) is used, so dropping whole turns keeps the float32 phases small after long inspirals
	table[:, 0] -= 2.0 * math.pi * math.floor(table[0, 0] / (2.0 * math.pi))
	header = numpy.zeros(sheetHeaderSize)
	header[0] = values['sheetHeight']
	header[1] = waveHeight
	# The lighter hole orbits farthest out: the other's share of the starting separation
	header[2] = max(fractions) * separation
	header[3] = values['gridSpacing']
	header[4] = values['sheetRadius']
	header[5] = values['sheetOpacity']
	header[6:9] = color.hexToLinear(values['sheetColor'])
	header[9:12] = color.hexToLinear(values['gridColor'])
	header[12] = offset
	header[13] = sheetTableSpacing
	# The largest amplitude in this table bounds the sheet's slab, so steps clear of it skip the sheet
	header[14] = float(table[:, 1].max())
	header[15] = values['waveFalloff']
	return numpy.concatenate([header, table.ravel()]).astype(numpy.float32)


def traceRays(origins, directions, tolerance, maxSteps, escapeRadius, disk=None, sceneTime=0.0, holes=None, sheet=None, recordSheet=False):
	"""Trace rays around the holes, crossing the disk when disk (from diskArguments) is given.

	holes: rows of merger.holeStride floats (from merger.holesAt), frozen for this frame; None is one
	hole of mass 1 at the origin. Rows with zero mass are skipped. directions set the start momentum
	direction (covariant, Kerr-Schild coordinates); staticObserverDirections supplies them for a camera.
	sheet: from sheetArguments, or
	None for no wave sheet. recordSheet adds a sixth output, (N, 3) float32 first sheet hit points
	(NaN where a ray missed the sheet), for tests.

	origins: (3,) shared origin or (N, 3) per-ray origins. directions: (N, 3). sceneTime is in M
	and moves the disk turbulence with the orbiting gas.
	Returns CuPy arrays (outcomes uint8 (N,), escapeDirections float32 (N, 3), stepCounts int32 (N,),
	diskColors float32 (N, 3), transmittances float32 (N,)).
	"""
	gpuDirections = cupy.ascontiguousarray(cupy.asarray(directions, dtype=cupy.float32).reshape(-1, 3))
	count = gpuDirections.shape[0]
	gpuOrigins = cupy.ascontiguousarray(cupy.asarray(origins, dtype=cupy.float32).reshape(-1, 3))
	originStride = 3
	if gpuOrigins.shape[0] == 1:
		originStride = 0
	elif gpuOrigins.shape[0] != count:
		raise ValueError('origins must be one point or one per direction')

	outcomes = cupy.empty(count, dtype=cupy.uint8)
	escapeDirections = cupy.empty((count, 3), dtype=cupy.float32)
	stepCounts = cupy.empty(count, dtype=cupy.int32)
	diskColors = cupy.empty((count, 3), dtype=cupy.float32)
	transmittances = cupy.empty(count, dtype=cupy.float32)
	table = blackbodyTable()
	diskEnabled = 1
	if disk is None:
		diskEnabled = 0
		# The kernel skips every disk argument when disabled; these only fill the slots
		disk = {'inner': 0.0, 'outer': 0.0, 'temperature': 1.0, 'intensity': 0.0, 'opacity': 0.0, 'dopplerStrength': 0.0, 'rotationSign': 1.0, 'turbulence': 0.0, 'seed': 0,
			'opacityFalloff': 0.0, 'edgeSoftness': 0.0, 'turbulenceOctaves': 1, 'streakStretch': 1.0, 'texture': None, 'textureRepeats': 2}
	textureEnabled = 1
	texture = disk['texture']
	if texture is None:
		textureEnabled = 0
		# One white texel fills the pointer slot; the kernel never reads it when the texture is off
		texture = cupy.ones((1, 1, 3), dtype=cupy.float32)
	if holes is None:
		holes = singleHole
	gpuHoles = cupy.ascontiguousarray(cupy.asarray(kerrSchild.tracedRows(holes), dtype=cupy.float32))
	sheetSamples = 0
	gpuSheet = cupy.zeros(1, dtype=cupy.float32)
	if sheet is not None:
		sheetSamples = (len(sheet) - sheetHeaderSize) // 2
		gpuSheet = cupy.asarray(sheet, dtype=cupy.float32)
	sheetPoints = cupy.zeros(1, dtype=cupy.float32)
	if recordSheet:
		sheetPoints = cupy.empty((count, 3), dtype=cupy.float32)
	blockCount = (count + threadsPerBlock - 1) // threadsPerBlock
	traceKernel()((blockCount,), (threadsPerBlock,), (
		gpuOrigins, numpy.int32(originStride), gpuDirections, numpy.int32(count),
		numpy.float32(tolerance), numpy.int32(maxSteps), numpy.float32(escapeRadius),
		numpy.int32(diskEnabled), numpy.float32(disk['inner']), numpy.float32(disk['outer']),
		numpy.float32(disk['temperature']), numpy.float32(disk['intensity']), numpy.float32(disk['opacity']),
		numpy.float32(disk['dopplerStrength']), numpy.float32(disk['rotationSign']), numpy.float32(disk['turbulence']),
		numpy.uint32(disk['seed']), numpy.float32(sceneTime),
		numpy.float32(disk['opacityFalloff']), numpy.float32(disk['edgeSoftness']), numpy.int32(disk['turbulenceOctaves']), numpy.float32(disk['streakStretch']),
		texture, numpy.int32(texture.shape[1]), numpy.int32(texture.shape[0]), numpy.int32(textureEnabled), numpy.float32(disk['textureRepeats']),
		table['table'], numpy.int32(blackbody.tableSize), numpy.float32(table['logMinimum']), numpy.float32(table['logMaximum']),
		gpuHoles, numpy.int32(gpuHoles.shape[0]),
		gpuSheet, numpy.int32(sheetSamples), sheetPoints, numpy.int32(int(recordSheet)),
		outcomes, escapeDirections, stepCounts, diskColors, transmittances
	))
	if recordSheet:
		return outcomes, escapeDirections, stepCounts, diskColors, transmittances, sheetPoints
	return outcomes, escapeDirections, stepCounts, diskColors, transmittances


def sampleOffsets(count):
	"""Deterministic subpixel positions: pixel center for one sample, Halton (2, 3) points otherwise."""
	if count == 1:
		return [(0.5, 0.5)]
	offsets = []
	for index in range(1, count + 1):
		offsets.append((haltonValue(index, 2), haltonValue(index, 3)))
	return offsets


def haltonValue(index, base):
	result = 0.0
	fraction = 1.0 / base
	while index > 0:
		result += fraction * (index % base)
		index //= base
		fraction /= base
	return result


def gpuSky(sky):
	# Upload each sky once; the star map is about 100 MB as float32
	if gpuSkyCache['source'] is not sky:
		gpuSkyCache['gpuSky'] = cupy.asarray(sky, dtype=cupy.float32)
		gpuSkyCache['source'] = sky
	return gpuSkyCache['gpuSky']


def staticObserverDirections(directions, position, holes=None):
	"""Turn unit directions measured by a static observer at position into start momentum directions.

	The observer's frame comes from the superposed Kerr-Schild metric at the camera
	(kerrSchild.staticFrame): a direction d becomes the photon 4-momentum k = u + e, with u the
	observer's 4-velocity and e the unit spatial vector along d, and its lowered spatial part p_i
	sets the ray. This is exact for one hole, spinning or not, and uses the same approximate
	field as the integrator for several. Raises ValueError inside a static limit.
	holes: rows of merger.holeStride floats; None is one hole of mass 1 at the origin.
	"""
	if holes is None:
		holes = singleHole
	metric, frameMap = kerrSchild.staticFrame(position, kerrSchild.tracedRows(holes))
	timeRate = 1.0 / math.sqrt(-metric[0, 0])
	spatial = directions @ cupy.asarray(frameMap.T, dtype=cupy.float32)
	# The frame's time part keeps e orthogonal to u: e_t = -g_ti w^i / g_tt
	timePart = timeRate - (spatial @ cupy.asarray(metric[0, 1:], dtype=cupy.float32)) / numpy.float32(metric[0, 0])
	momentum = timePart[..., cupy.newaxis] * cupy.asarray(metric[1:, 0], dtype=cupy.float32) + spatial @ cupy.asarray(metric[1:, 1:], dtype=cupy.float32)
	return momentum / cupy.linalg.norm(momentum, axis=-1, keepdims=True)


def freeGpuBytes():
	"""Device free memory plus blocks CuPy's pool holds but is not using."""
	free, total = cupy.cuda.runtime.memGetInfo()
	return free + cupy.get_default_memory_pool().free_bytes()


def estimateBytes(width, rows):
	"""Peak GPU memory to render one band of the image."""
	return width * rows * bytesPerPixel


def tileCountFor(width, height):
	"""Fewest horizontal bands whose estimate fits the free-memory budget."""
	budget = freeGpuBytes() * memorySafetyFraction
	tileCount = int(math.ceil(estimateBytes(width, height) / budget))
	return min(max(tileCount, 1), height)


def renderBand(values, skyOnGpu, position, escapeRadius, rowStart, rowEnd, sceneTime, sheet):
	"""Render rows rowStart..rowEnd of the full image. Returns GPU (rgb, inside) and step counts.
	sheet: the frame's sheetArguments, built once per frame since a large sheet's table takes a while."""
	width = values['outputWidth']
	rowCount = rowEnd - rowStart
	accumulated = cupy.zeros((rowCount, width, 3), dtype=cupy.float32)
	offsets = sampleOffsets(values['samplesPerPixel'])
	disk = diskArguments(values)
	# Hole positions are frozen at the frame's time while its rays are traced
	holes = merger.holesAt(values, sceneTime)
	stepLimitCount = 0
	insideRayCount = 0
	for offsetX, offsetY in offsets:
		localDirections, inside = projection.cameraRays(values, offsetX, offsetY, cupy, rowStart, rowEnd)
		worldDirections = staticObserverDirections(camera.orientRays(localDirections, values), position, holes)
		outcomes, escapeDirections, stepCounts, diskColors, transmittances = traceRays(
			position, worldDirections, values['integrationTolerance'], values['maxSteps'], escapeRadius, disk, sceneTime, holes, sheet
		)
		outcomes = outcomes.reshape(rowCount, width)
		color = environment.sampleSky(skyOnGpu, escapeDirections.reshape(rowCount, width, 3), values['skyRotation'], values['skyExposure'])
		color[outcomes != outcomeEscaped] = 0.0
		# Sky seen through the disk is dimmed by what the disk let through; disk light adds on top
		color *= transmittances.reshape(rowCount, width, 1)
		color += diskColors.reshape(rowCount, width, 3)
		accumulated += color
		stepLimitCount += int(cupy.count_nonzero((outcomes == outcomeStepLimit) & inside))
		insideRayCount += int(cupy.count_nonzero(inside))
		# Drop this sample's temporaries before the next one so peak memory stays one sample deep
		del localDirections, inside, worldDirections, outcomes, escapeDirections, stepCounts, diskColors, transmittances, color

	accumulated /= float(len(offsets))
	# Exterior mask from pixel centers, matching the unlensed render
	insideCenter = projection.cameraRays(values, xp=cupy, rowStart=rowStart, rowEnd=rowEnd)[1]
	return accumulated, insideCenter, stepLimitCount, insideRayCount


def renderImage(values, sky, tileCount=None, sceneTime=None):
	"""Lensed render in the selected projection. Returns (rgb float32 NumPy (height, width, 3), inside mask, stats dict).

	tileCount forces a number of horizontal bands; by default bands are added only when
	the memory estimate exceeds free GPU memory. sceneTime is geometric time; None renders the
	moment the showTime setting picks. Each call depends only on its arguments, so frames can
	render in any order.
	"""
	if sceneTime is None:
		sceneTime = merger.physicalTime(values, values['showTime'])
	width = values['outputWidth']
	height = values['outputHeight']
	position, right, top, axis = camera.cameraFrame(values)
	escapeRadius = max(minimumEscapeRadius, 2.0 * float(numpy.linalg.norm(position)))
	# A ray must not escape while it can still reach the sheet's far edge or a deep sheet
	if values['waveSheetEnabled']:
		sheetReach = math.hypot(values['sheetRadius'], abs(values['sheetHeight']) + values['waveHeight'])
		escapeRadius = max(escapeRadius, 2.0 * sheetReach)
	skyOnGpu = gpuSky(sky)
	sheet = sheetArguments(values, sceneTime)
	if tileCount is None:
		tileCount = tileCountFor(width, height)

	rgb = numpy.empty((height, width, 3), dtype=numpy.float32)
	insideMask = numpy.empty((height, width), dtype=bool)
	stepLimitCount = 0
	insideRayCount = 0
	for tileIndex in range(tileCount):
		rowStart = (height * tileIndex) // tileCount
		rowEnd = (height * (tileIndex + 1)) // tileCount
		bandRgb, bandInside, bandStepLimit, bandRays = renderBand(values, skyOnGpu, position, escapeRadius, rowStart, rowEnd, sceneTime, sheet)
		rgb[rowStart:rowEnd] = cupy.asnumpy(bandRgb)
		insideMask[rowStart:rowEnd] = cupy.asnumpy(bandInside)
		stepLimitCount += bandStepLimit
		insideRayCount += bandRays
		del bandRgb, bandInside

	stats = {
		'rayCount': insideRayCount,
		'stepLimitCount': stepLimitCount,
		'stepLimitFraction': stepLimitCount / max(insideRayCount, 1),
		'tileCount': tileCount
	}
	return rgb, insideMask, stats
