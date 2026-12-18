"""Black hole merger GUI: settings panel built from settings.py, live preview and still export.

Usage: python main.py [project.bhmerger.json]
"""
import copy
import functools
import os
import sys
import threading
import time

from PySide6 import QtCore, QtGui, QtWidgets

import project
import renderCli
import settings
import still
import timeline

appTitle = 'Black Hole Merger'
iconPath = os.path.join(renderCli.appFolder, 'icon.ico')
appModelId = 'blackHoleMerger.renderer'
panelWidth = 380
projectFilter = 'Black hole merger project (*' + project.fileExtension + ')'
customSizeText = 'Custom'
# Browse dialog per path setting: caption, start folder under the app folder, button tooltip
browseTargets = {
	'skyPath': {'caption': 'Sky image', 'folder': 'sky', 'tooltip': 'Pick a sky image file.', 'filter': 'Images (*.exr *.png *.tif *.tiff *.jpg *.jpeg)'},
	'diskTexturePath': {'caption': 'Disk texture', 'folder': 'textures', 'tooltip': 'Pick an image to lay on the disk.', 'filter': 'Images (*.png *.tif *.tiff *.jpg *.jpeg)'}
}
gpuOkStyle = 'color: #2a7a2a;'
gpuFailStyle = 'color: #b00020; font-weight: bold;'
# Banner over the preview while the settings are invalid and the preview cannot update
previewErrorStyle = 'background: rgba(176, 0, 32, 220); color: #fff; font-weight: bold; padding: 8px; border-radius: 4px;'
# Spin arrows wide enough to hit, and boxes tall enough to hold them
spinBoxStyle = 'QAbstractSpinBox { min-height: 32px; } QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 28px; }'
# Mouse travel per step when dragging a number box; Shift divides the step by dragFineFactor, Ctrl multiplies it by dragCoarseFactor
dragPixelsPerStep = 4
dragStartPixels = 3
dragFineFactor = 10.0
dragCoarseFactor = 10.0
# Entries with no upper limit (max None) still need one for the spin box
uncappedControlMax = 1e9
# Playback checks the wall clock this often; the shown frame depends only on the clock, so slow previews drop frames
playTickMs = 5
# Key list and time readout precision
timeDecimals = 3
# Show time keeps frames apart below 1,000,000 fps; 4 decimals would merge frames above 5000 fps
showTimeDecimals = 6
# Qt sliders and spin boxes hold 32-bit frame numbers
frameWidgetLimit = 2147483647
# A paused sequence checks for cancel this often
pausePollSeconds = 0.1
gibibyte = 1024.0 ** 3
videoTooltip = 'Encode a finished frame sequence folder to an H.264 MP4 for review, at the frame rate and size in its manifest.json. Folders with missing frames are refused.'
rangeTooltip = 'Render the timeline Range as numbered frames (frame_000000 and up) into a folder, at the production quality, size and file type. Machines can split one sequence by rendering different ranges into the same folder.'


class RenderWorker(QtCore.QObject):
	"""Runs every GPU and CPU render on one background thread, one job at a time."""
	gpuChecked = QtCore.Signal(bool, str)
	previewFinished = QtCore.Signal(object, str)
	exportFinished = QtCore.Signal(bool, str)
	sequenceProgress = QtCore.Signal(int, int, int, float, str)
	sequenceFinished = QtCore.Signal(bool, str)
	videoProgress = QtCore.Signal(int, int)

	def __init__(self):
		super().__init__()
		self.renderer = None
		self.skyCache = {}
		# Set from the interface thread while a sequence runs on the worker thread; Event is thread-safe
		self.runEvent = threading.Event()
		self.cancelEvent = threading.Event()

	@QtCore.Slot()
	def checkGpu(self):
		try:
			import gpuCheck
			result = gpuCheck.checkGpu()
			if result['mismatchCount'] != 0:
				raise RuntimeError('GPU test kernel returned ' + str(result['mismatchCount']) + ' wrong results')
			# Import and compile now so the first preview does not pay for it
			import renderer
			renderer.traceKernel()
			self.renderer = renderer
			self.gpuChecked.emit(True, result['deviceName'] + ', ' + str(result['totalMemoryMib']) + ' MiB')
		except Exception as error:
			self.gpuChecked.emit(False, type(error).__name__ + ': ' + str(error))

	def loadSky(self, values):
		path = values['skyPath']
		if path not in self.skyCache:
			# Keep one sky only; the star map is about 100 MB in memory
			self.skyCache = {path: renderCli.loadSkyForSettings(values)}
		return self.skyCache[path]

	def render(self, values):
		"""Lensed on the GPU when available, otherwise the unlensed sky on the CPU."""
		sky, skyName = self.loadSky(values)
		lensed = values['blackHoleEnabled'] and self.renderer is not None
		if lensed:
			rgb, inside, stats = self.renderer.renderImage(values, sky)
		else:
			rgb, inside = renderCli.renderImage(values, sky)
		return rgb, inside, skyName, lensed

	@QtCore.Slot(object)
	def renderPreview(self, values):
		started = time.perf_counter()
		try:
			rgb, inside, skyName, lensed = self.render(values)
			pixels = still.previewPixels8(rgb, inside, values)
		except Exception as error:
			self.previewFinished.emit(None, 'Preview failed: ' + type(error).__name__ + ': ' + str(error))
			return
		elapsedMs = (time.perf_counter() - started) * 1000.0
		# The unlensed CPU path samples pixel centers only, so samples per pixel does not apply there
		mode = 'unlensed'
		if lensed:
			mode = 'lensed, ' + str(values['samplesPerPixel']) + ' spp'
		message = 'Preview ' + str(values['outputWidth']) + ' px, ' + mode + ', ' + str(round(elapsedMs)) + ' ms. Sky: ' + skyName
		self.previewFinished.emit(pixels, message)

	def gpuMemoryText(self):
		if self.renderer is None:
			return 'GPU memory: not in use'
		import cupy
		free, total = cupy.cuda.runtime.memGetInfo()
		return 'GPU memory ' + str(round((total - free) / gibibyte, 1)) + ' of ' + str(round(total / gibibyte, 1)) + ' GiB'

	def waitWhilePaused(self):
		"""Runs before each frame on the worker thread: blocks while paused, False once cancelled."""
		while not self.runEvent.wait(pausePollSeconds):
			if self.cancelEvent.is_set():
				return False
		return not self.cancelEvent.is_set()

	def renderSequenceFrame(self, values):
		rgb, inside, skyName, lensed = self.render(values)
		return rgb, inside

	def reportSequenceFrame(self, rendered, toRender, frame, elapsed):
		self.sequenceProgress.emit(rendered, toRender, frame, elapsed, self.gpuMemoryText())

	def reportVideoFrames(self, framesDone, frameCount):
		self.videoProgress.emit(framesDone, frameCount)
		return not self.cancelEvent.is_set()

	@QtCore.Slot(str, str)
	def exportVideo(self, folder, path):
		"""Encode a sequence folder; reports through the sequence signals so the progress row serves both."""
		import video
		started = time.perf_counter()
		try:
			info = video.encodeVideo(folder, path, self.reportVideoFrames)
		except video.VideoCancelled as cancelled:
			# A cancel the user asked for is not a failure, so no warning box
			self.sequenceFinished.emit(True, str(cancelled))
			return
		except Exception as error:
			self.sequenceFinished.emit(False, 'Video export failed: ' + type(error).__name__ + ': ' + str(error))
			return
		elapsed = time.perf_counter() - started
		self.sequenceFinished.emit(True, 'Exported ' + path + ' (' + str(info['frameCount']) + ' frames ' + str(info['firstFrame']) + ' to ' + str(info['lastFrame']) + ', ' + str(info['width']) + ' x ' + str(info['height']) + ' at ' + str(info['frameRate']) + ' fps, ' + str(round(elapsed, 1)) + ' s)')

	@QtCore.Slot(object)
	def renderSequence(self, job):
		import sequence
		try:
			result = sequence.renderSequence(job['values'], job['keyframes'], job['folder'], job['startFrame'], job['endFrame'], self.renderSequenceFrame, job['overwrite'], self.waitWhilePaused, self.reportSequenceFrame)
		except Exception as error:
			self.sequenceFinished.emit(False, 'Sequence failed: ' + type(error).__name__ + ': ' + str(error))
			return
		message = str(result['rendered']) + ' frames rendered, ' + str(result['skipped']) + ' already there, into ' + job['folder']
		if result['cancelled']:
			message = 'Sequence cancelled: ' + message
		else:
			message = 'Sequence done: ' + message
		if result['stale'] > 0:
			message += '. ' + str(result['stale']) + ' frames outside the range were rendered with the old settings'
		self.sequenceFinished.emit(True, message)

	@QtCore.Slot(object, str)
	def exportStill(self, values, path):
		started = time.perf_counter()
		try:
			rgb, inside, skyName, lensed = self.render(values)
			still.writeImage(path, rgb, inside, values)
		except Exception as error:
			self.exportFinished.emit(False, 'Export failed: ' + type(error).__name__ + ': ' + str(error))
			return
		elapsed = time.perf_counter() - started
		self.exportFinished.emit(True, 'Exported ' + path + ' (' + str(values['outputWidth']) + ' x ' + str(values['outputHeight']) + ', ' + str(round(elapsed, 2)) + ' s)')


class DragStepper(QtCore.QObject):
	"""Press and drag left or right on a number box to change it; a click without moving starts typing."""

	def __init__(self, spinBox, step):
		super().__init__(spinBox)
		self.spinBox = spinBox
		self.step = step
		self.pressX = None
		self.startValue = 0.0
		self.dragging = False
		# Own typing state: Qt gives the box focus on every real mouse press, before this filter runs, so focus cannot tell a drag from typing
		self.typing = False
		lineEdit = spinBox.lineEdit()
		lineEdit.installEventFilter(self)
		lineEdit.setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
		# Fires on Enter and on focus loss; the spin box hands focus events to its line edit without passing this filter
		spinBox.editingFinished.connect(self.endTyping)

	def endTyping(self):
		self.typing = False
		self.spinBox.lineEdit().setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
		if self.spinBox.hasFocus():
			self.spinBox.clearFocus()

	def eventFilter(self, watched, event):
		# Use watched, not a stored reference: during shutdown Qt can delete the line edit before this filter
		if self.typing:
			return False
		eventType = event.type()
		if eventType == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton:
			self.pressX = event.position().x()
			self.startValue = self.spinBox.value()
			self.dragging = False
			return True
		if eventType == QtCore.QEvent.Type.MouseMove and self.pressX is not None:
			offset = event.position().x() - self.pressX
			if not self.dragging and abs(offset) < dragStartPixels:
				return True
			self.dragging = True
			step = self.step
			if event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier:
				step = step / dragFineFactor
			elif event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
				step = step * dragCoarseFactor
			newValue = self.startValue + int(offset / dragPixelsPerStep) * step
			if isinstance(self.spinBox, QtWidgets.QSpinBox):
				newValue = int(round(newValue))
			self.spinBox.setValue(newValue)
			return True
		if eventType == QtCore.QEvent.Type.MouseButtonRelease and self.pressX is not None:
			if self.dragging:
				# Drop the focus Qt gave at the press, so arrow keys and the wheel do not keep editing this box
				self.spinBox.clearFocus()
			else:
				self.typing = True
				watched.setCursor(QtCore.Qt.CursorShape.IBeamCursor)
				self.spinBox.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
				watched.setCursorPosition(watched.cursorPositionAt(event.position().toPoint()))
			self.pressX = None
			self.dragging = False
			return True
		return False


def makeControl(entry, value):
	"""One editor widget for a settings entry, with range, unit and tooltip from the schema."""
	entryType = entry['type']
	if entryType == 'float':
		widget = QtWidgets.QDoubleSpinBox()
		widget.setDecimals(settings.floatDecimals)
		widget.setRange(entry['min'], controlMax(entry))
		widget.setSingleStep(entry['step'])
		widget.setKeyboardTracking(False)
	elif entryType == 'int':
		widget = QtWidgets.QSpinBox()
		widget.setRange(entry['min'], entry['max'])
		widget.setSingleStep(entry['step'])
		widget.setKeyboardTracking(False)
	elif entryType == 'choice':
		widget = QtWidgets.QComboBox()
		widget.addItems(entry['choices'])
	elif entryType == 'bool':
		widget = QtWidgets.QCheckBox()
	else:
		widget = QtWidgets.QLineEdit()
	if entryType == 'color':
		widget.setValidator(QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(settings.colorPattern.pattern)))
	tooltip = entry['tooltip']
	if entryType in ('float', 'int'):
		if entry['unit'] != '':
			widget.setSuffix(' ' + entry['unit'])
		widget.setStyleSheet(spinBoxStyle)
		DragStepper(widget, entry['step'])
		tooltip += ' Drag left or right to change (Shift fine, Ctrl coarse); click to type.'
	widget.setToolTip(tooltip)
	setControlValue(entry, widget, value)
	return widget


def controlMax(entry):
	if entry['max'] is None:
		return uncappedControlMax
	return entry['max']


def clockText(seconds):
	"""Seconds as h:mm:ss."""
	whole = int(round(seconds))
	return str(whole // 3600) + ':' + str(whole // 60 % 60).zfill(2) + ':' + str(whole % 60).zfill(2)


def formatSeconds(seconds):
	return '{:.{}f} s'.format(seconds, timeDecimals)


def setControlValue(entry, widget, value):
	entryType = entry['type']
	if entryType in ('float', 'int'):
		widget.setValue(value)
	elif entryType == 'choice':
		widget.setCurrentText(value)
	elif entryType == 'bool':
		widget.setChecked(value)
	else:
		widget.setText(value)


def controlValue(entry, widget):
	entryType = entry['type']
	if entryType == 'float':
		return float(widget.value())
	if entryType == 'int':
		return int(widget.value())
	if entryType == 'choice':
		return widget.currentText()
	if entryType == 'bool':
		return widget.isChecked()
	return widget.text()


def connectControl(entry, widget, handler):
	entryType = entry['type']
	if entryType in ('float', 'int'):
		widget.valueChanged.connect(handler)
	elif entryType == 'choice':
		widget.currentIndexChanged.connect(handler)
	elif entryType == 'bool':
		widget.toggled.connect(handler)
	else:
		# Typing a path letter by letter would try to load every partial path
		widget.editingFinished.connect(handler)


class MainWindow(QtWidgets.QMainWindow):
	previewRequested = QtCore.Signal(object)
	exportRequested = QtCore.Signal(object, str)
	sequenceRequested = QtCore.Signal(object)
	videoRequested = QtCore.Signal(str, str)
	gpuCheckRequested = QtCore.Signal()

	def __init__(self):
		super().__init__()
		self.projectPath = ''
		self.controls = {}
		self.previewControls = {}
		self.readoutLabels = {}
		self.colorButtons = {}
		self.previewBusy = False
		self.previewPending = False
		self.exportBusy = False
		self.gpuState = 'checking'
		self.previewImage = None
		self.keyframes = []
		self.lastFrame = 0
		self.playing = False
		self.playStartFrame = 0
		self.playStartWall = 0.0
		self.playTimer = QtCore.QTimer(self)
		self.playTimer.setInterval(playTickMs)
		self.playTimer.timeout.connect(self.onPlayTick)

		self.buildMenus()
		self.buildLayout()
		self.buildStatusBar()
		self.updateTimeline()
		self.startWorker()
		self.markSaved()
		self.updateDependentControls()
		self.updateExportEnabled()

	def buildMenus(self):
		fileMenu = self.menuBar().addMenu('&File')
		self.addMenuAction(fileMenu, '&New project', 'Reset every setting to its default.', QtGui.QKeySequence.StandardKey.New, self.newProject)
		self.addMenuAction(fileMenu, '&Open project...', 'Open a ' + project.fileExtension + ' project file.', QtGui.QKeySequence.StandardKey.Open, self.openProjectDialog)
		presetMenu = fileMenu.addMenu('&Presets')
		presetMenu.setToolTipsVisible(True)
		for presetPath in project.presetPaths():
			action = presetMenu.addAction(project.presetName(presetPath))
			action.setToolTip('Load this demonstration scene as an untitled project. Projection, quality and output settings and view pitch stay as they are.')
			action.triggered.connect(functools.partial(self.loadPreset, presetPath))
		self.addMenuAction(fileMenu, '&Save project', 'Save the current settings to the open project file.', QtGui.QKeySequence.StandardKey.Save, self.saveProject)
		self.addMenuAction(fileMenu, 'Save project &as...', 'Save the current settings to a new project file.', QtGui.QKeySequence.StandardKey.SaveAs, self.saveProjectAs)
		fileMenu.addSeparator()
		self.exportAction = self.addMenuAction(fileMenu, '&Export still...', 'Render one image at the production quality, output size and file type.', QtGui.QKeySequence('Ctrl+E'), self.exportDialog)
		self.rangeAction = self.addMenuAction(fileMenu, '&Render range...', rangeTooltip, QtGui.QKeySequence('Ctrl+R'), self.renderRangeDialog)
		self.videoAction = self.addMenuAction(fileMenu, 'Export &video...', videoTooltip, QtGui.QKeySequence('Ctrl+Shift+E'), self.exportVideoDialog)
		fileMenu.addSeparator()
		self.addMenuAction(fileMenu, 'E&xit', 'Close the application.', QtGui.QKeySequence.StandardKey.Quit, self.close)
		fileMenu.setToolTipsVisible(True)

	def addMenuAction(self, menu, text, tooltip, shortcut, handler):
		action = menu.addAction(text)
		action.setToolTip(tooltip)
		action.setStatusTip(tooltip)
		action.setShortcut(shortcut)
		action.triggered.connect(handler)
		return action

	def buildLayout(self):
		panel = QtWidgets.QWidget()
		panelLayout = QtWidgets.QVBoxLayout(panel)
		forms = {}
		for group in settings.groupTitles:
			forms[group] = self.addSection(panelLayout, settings.groupTitles[group], '')
		# These run before the general handler so the preview never sees a half-updated dome size or an unkeyed camera
		earlyHandlers = {
			'outputWidth': self.onWidthChanged,
			'outputHeight': self.onHeightChanged,
			'projection': self.onProjectionChanged,
			'showTime': self.onShowTimeEdited
		}
		for entry in settings.schema:
			widget = makeControl(entry, entry['default'])
			if entry['key'] == 'showTime':
				widget.setDecimals(showTimeDecimals)
			if entry['key'] == 'outputWidth':
				self.addSizePresetRow(forms[entry['group']])
			if entry['key'] in earlyHandlers:
				connectControl(entry, widget, earlyHandlers[entry['key']])
			connectControl(entry, widget, self.onControlChanged)
			self.addRow(forms[entry['group']], entry, widget)
			self.controls[entry['key']] = (entry, widget)
		for readout in settings.readouts:
			valueLabel = QtWidgets.QLabel()
			valueLabel.setToolTip(readout['tooltip'])
			self.addRow(forms[readout['group']], readout, valueLabel)
			self.readoutLabels[readout['key']] = (readout, valueLabel)
		self.updateReadouts()
		self.updateColorButtons()

		previewForm = self.addSection(panelLayout, 'Preview quality (not saved)', 'Quality used only for the live preview. Exports and project files use the Quality and Output sections.')
		for entry in settings.schema:
			if settings.isQualityEntry(entry):
				widget = makeControl(entry, entry['preview'])
				connectControl(entry, widget, self.onControlChanged)
				self.addRow(previewForm, entry, widget)
				self.previewControls[entry['key']] = (entry, widget)
		panelLayout.addStretch(1)

		scroll = QtWidgets.QScrollArea()
		scroll.setWidget(panel)
		scroll.setWidgetResizable(True)
		scroll.setMinimumWidth(panelWidth)

		self.previewLabel = QtWidgets.QLabel('Starting...')
		self.previewLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
		self.previewLabel.setMinimumSize(256, 256)
		self.previewLabel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
		self.previewLabel.setStyleSheet('background: #000; color: #ccc;')
		self.previewLabel.setToolTip('Live preview at the preview quality settings. The bottom edge is the front of the dome.')
		self.previewError = QtWidgets.QLabel()
		self.previewError.setWordWrap(True)
		self.previewError.setStyleSheet(previewErrorStyle)
		self.previewError.setToolTip('The preview is paused until these settings are fixed; it updates again on its own.')
		self.previewError.hide()
		errorLayout = QtWidgets.QVBoxLayout(self.previewLabel)
		errorLayout.addWidget(self.previewError)
		errorLayout.addStretch(1)

		self.exportButton = QtWidgets.QPushButton('Export still...')
		self.exportButton.setToolTip(self.exportAction.toolTip())
		self.exportButton.clicked.connect(self.exportDialog)

		rightSide = QtWidgets.QWidget()
		rightLayout = QtWidgets.QVBoxLayout(rightSide)
		rightLayout.addWidget(self.previewLabel, 1)
		self.buildTimeline(rightLayout)
		self.buildSequenceRow(rightLayout)
		self.rangeButton = QtWidgets.QPushButton('Render range...')
		self.rangeButton.clicked.connect(self.renderRangeDialog)
		buttonRow = QtWidgets.QHBoxLayout()
		buttonRow.addStretch(1)
		buttonRow.addWidget(self.rangeButton)
		self.videoButton = QtWidgets.QPushButton('Export video...')
		self.videoButton.setToolTip(videoTooltip)
		self.videoButton.clicked.connect(self.exportVideoDialog)
		buttonRow.addWidget(self.videoButton)
		buttonRow.addWidget(self.exportButton)
		rightLayout.addLayout(buttonRow)

		splitter = QtWidgets.QSplitter()
		splitter.addWidget(scroll)
		splitter.addWidget(rightSide)
		splitter.setStretchFactor(1, 1)
		self.setCentralWidget(splitter)
		self.resize(1200, 800)

	def addSizePresetRow(self, form):
		self.sizePreset = QtWidgets.QComboBox()
		self.sizePreset.addItem(customSizeText)
		for size in settings.sizePresets:
			self.sizePreset.addItem(str(size))
		tooltip = 'Sets the output width. Dome images are square, so the height follows; other projections keep their height.'
		self.sizePreset.setToolTip(tooltip)
		self.sizePreset.activated.connect(self.onSizePresetChosen)
		label = QtWidgets.QLabel('Size preset')
		label.setToolTip(tooltip)
		form.addRow(label, self.sizePreset)

	def onSizePresetChosen(self, index):
		if self.sizePreset.itemText(index) == customSizeText:
			return
		self.controls['outputWidth'][1].setValue(int(self.sizePreset.itemText(index)))

	def setSizeQuietly(self, key, value):
		widget = self.controls[key][1]
		widget.blockSignals(True)
		widget.setValue(value)
		widget.blockSignals(False)

	def isDome(self):
		return controlValue(*self.controls['projection']) == 'dome'

	def onWidthChanged(self, value):
		if self.isDome():
			self.setSizeQuietly('outputHeight', value)

	def onHeightChanged(self, value):
		if self.isDome():
			self.setSizeQuietly('outputWidth', value)

	def onProjectionChanged(self, index):
		# Entering dome mode squares the image on the current width
		if self.isDome():
			self.setSizeQuietly('outputHeight', controlValue(*self.controls['outputWidth']))

	def updateDependentControls(self):
		"""Grey out settings the current projection or hole count ignores and show the matching size preset."""
		projectionName = controlValue(*self.controls['projection'])
		self.controls['fieldOfView'][1].setEnabled(projectionName == 'perspective')
		self.controls['domeExterior'][1].setEnabled(projectionName == 'dome')
		twoHoles = controlValue(*self.controls['blackHoles']) == 'two'
		self.controls['separation'][1].setEnabled(twoHoles)
		self.controls['orbitPhase'][1].setEnabled(twoHoles)
		presetText = str(controlValue(*self.controls['outputWidth']))
		if self.sizePreset.findText(presetText) < 0:
			presetText = customSizeText
		self.sizePreset.setCurrentText(presetText)

	def updateReadouts(self):
		values = self.currentValues()
		for key in self.readoutLabels:
			readout, valueLabel = self.readoutLabels[key]
			valueLabel.setText(readout['compute'](values))

	def addSection(self, parentLayout, title, tooltip):
		"""Collapsible section: a toggle button over a form."""
		button = QtWidgets.QToolButton()
		button.setText(title)
		button.setCheckable(True)
		button.setChecked(True)
		button.setArrowType(QtCore.Qt.ArrowType.DownArrow)
		button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
		button.setStyleSheet('QToolButton { border: none; font-weight: bold; }')
		button.setToolTip(tooltip or 'Show or hide the ' + title + ' settings.')
		body = QtWidgets.QWidget()
		form = QtWidgets.QFormLayout(body)
		form.setContentsMargins(12, 0, 0, 8)
		button.toggled.connect(body.setVisible)
		button.toggled.connect(self.onSectionToggled)
		parentLayout.addWidget(button)
		parentLayout.addWidget(body)
		return form

	def onSectionToggled(self, checked):
		arrow = QtCore.Qt.ArrowType.RightArrow
		if checked:
			arrow = QtCore.Qt.ArrowType.DownArrow
		self.sender().setArrowType(arrow)

	def addRow(self, form, entry, widget):
		label = QtWidgets.QLabel(settings.entryLabel(entry))
		label.setToolTip(entry['tooltip'])
		if entry['type'] == 'path':
			browse = QtWidgets.QPushButton('Browse...')
			browse.setToolTip(browseTargets[entry['key']]['tooltip'])
			browse.clicked.connect(functools.partial(self.browsePath, entry['key']))
			row = QtWidgets.QHBoxLayout()
			row.addWidget(widget, 1)
			row.addWidget(browse)
			form.addRow(label, row)
		elif entry['type'] == 'color':
			pick = QtWidgets.QPushButton('Pick...')
			pick.setToolTip('Choose the color from a palette. The button shows the current color.')
			pick.clicked.connect(functools.partial(self.pickColor, entry['key']))
			self.colorButtons[entry['key']] = pick
			row = QtWidgets.QHBoxLayout()
			row.addWidget(widget, 1)
			row.addWidget(pick)
			form.addRow(label, row)
		else:
			form.addRow(label, widget)

	def buildStatusBar(self):
		self.gpuLabel = QtWidgets.QLabel('GPU: checking...')
		self.gpuLabel.setToolTip('Result of the GPU self-test run at startup.')
		self.statusBar().addPermanentWidget(self.gpuLabel)

	def startWorker(self):
		self.workerThread = QtCore.QThread()
		self.worker = RenderWorker()
		self.worker.moveToThread(self.workerThread)
		self.gpuCheckRequested.connect(self.worker.checkGpu)
		self.previewRequested.connect(self.worker.renderPreview)
		self.exportRequested.connect(self.worker.exportStill)
		self.worker.gpuChecked.connect(self.onGpuChecked)
		self.worker.previewFinished.connect(self.onPreviewFinished)
		self.worker.exportFinished.connect(self.onExportFinished)
		self.sequenceRequested.connect(self.worker.renderSequence)
		self.worker.sequenceProgress.connect(self.onSequenceProgress)
		self.worker.sequenceFinished.connect(self.onSequenceFinished)
		self.videoRequested.connect(self.worker.exportVideo)
		self.worker.videoProgress.connect(self.onVideoProgress)
		self.workerThread.start()
		# Queued first, so every preview after it knows whether the GPU works
		self.gpuCheckRequested.emit()
		self.schedulePreview()

	def currentValues(self):
		values = {}
		for key in self.controls:
			entry, widget = self.controls[key]
			values[key] = controlValue(entry, widget)
		return values

	def currentPreviewValues(self):
		values = {}
		for key in self.previewControls:
			entry, widget = self.previewControls[key]
			values[key] = controlValue(entry, widget)
		return values

	def setValues(self, values):
		for key in self.controls:
			entry, widget = self.controls[key]
			# One preview after all controls change, not one per control
			widget.blockSignals(True)
			setControlValue(entry, widget, values[key])
			widget.blockSignals(False)
		self.onControlChanged()

	def onControlChanged(self, *ignored):
		self.updateTimeline()
		self.updateDependentControls()
		self.updateReadouts()
		self.updateColorButtons()
		self.updateExportEnabled()
		self.schedulePreview()

	def schedulePreview(self):
		self.previewPending = True
		self.startPreviewIfIdle()

	def startPreviewIfIdle(self):
		# Newest settings win: while a preview renders, later changes collapse into one pending request
		if self.previewBusy or not self.previewPending:
			return
		self.previewPending = False
		values = settings.previewSettings(self.currentValues(), self.currentPreviewValues())
		errors = settings.validateSettings(values)
		if len(errors) > 0:
			self.statusBar().showMessage('Preview not updated: ' + '; '.join(errors))
			self.previewError.setText('Preview paused: the settings are not valid.\n' + '\n'.join(errors) + '\nChange the setting named above and the preview resumes.')
			self.previewError.show()
			return
		self.previewError.hide()
		self.previewBusy = True
		self.previewRequested.emit(values)

	def onPreviewFinished(self, pixels, message):
		self.previewBusy = False
		self.statusBar().showMessage(message)
		if pixels is not None:
			height, width = pixels.shape[0], pixels.shape[1]
			self.previewImage = QtGui.QImage(pixels.tobytes(), width, height, width * 3, QtGui.QImage.Format.Format_RGB888).copy()
			self.showPreviewImage()
		self.startPreviewIfIdle()

	def showPreviewImage(self):
		if self.previewImage is None:
			return
		pixmap = QtGui.QPixmap.fromImage(self.previewImage)
		self.previewLabel.setPixmap(pixmap.scaled(self.previewLabel.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))

	def resizeEvent(self, event):
		super().resizeEvent(event)
		self.showPreviewImage()

	def onGpuChecked(self, ok, message):
		if ok:
			self.gpuState = 'ok'
			self.gpuLabel.setText('GPU: ' + message)
			self.gpuLabel.setStyleSheet(gpuOkStyle)
		else:
			self.gpuState = 'failed'
			self.gpuLabel.setText('GPU unavailable: ' + message + '. Preview shows the unlensed sky; lensed export is disabled.')
			self.gpuLabel.setStyleSheet(gpuFailStyle)
		self.gpuLabel.setToolTip(self.gpuLabel.text())
		self.updateExportEnabled()

	def updateExportEnabled(self):
		lensed = controlValue(*self.controls['blackHoleEnabled'])
		enabled = not self.exportBusy and (self.gpuState == 'ok' or (self.gpuState == 'failed' and not lensed))
		tooltip = 'Render one image at the production quality, output size and file type.'
		if self.gpuState == 'failed' and lensed:
			tooltip = 'Lensed export needs a working GPU. Turn off the black hole to export the plain sky.'
		elif self.gpuState == 'checking':
			tooltip = 'Waiting for the GPU check to finish.'
		self.exportAction.setEnabled(enabled)
		self.exportButton.setEnabled(enabled)
		self.exportButton.setToolTip(tooltip)
		self.rangeAction.setEnabled(enabled)
		self.rangeButton.setEnabled(enabled)
		if tooltip == self.exportAction.toolTip():
			tooltip = rangeTooltip
		self.rangeButton.setToolTip(tooltip)
		# Encoding needs no GPU, only an idle worker
		self.videoAction.setEnabled(not self.exportBusy)
		self.videoButton.setEnabled(not self.exportBusy)

	def exportDialog(self):
		values = self.currentValues()
		errors = settings.validateSettings(values)
		if len(errors) > 0:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Cannot export:\n' + '\n'.join(errors))
			return
		startFolder = os.path.join(renderCli.appFolder, 'renders')
		extensions = settings.outputFormats[values['outputFormat']]['extensions']
		fileFilter = values['outputFormat'] + ' image (*' + ' *'.join(extensions) + ')'
		path, chosenFilter = QtWidgets.QFileDialog.getSaveFileName(self, 'Export still', startFolder, fileFilter)
		if path == '':
			return
		if os.path.splitext(path)[1].lower() not in extensions:
			path += extensions[0]
		self.exportBusy = True
		self.updateExportEnabled()
		self.statusBar().showMessage('Exporting ' + str(values['outputWidth']) + ' x ' + str(values['outputHeight']) + ' at ' + str(values['samplesPerPixel']) + ' spp...')
		self.exportRequested.emit(values, path)

	def onExportFinished(self, ok, message):
		self.exportBusy = False
		self.updateExportEnabled()
		self.statusBar().showMessage(message)
		if not ok:
			QtWidgets.QMessageBox.warning(self, appTitle, message)

	def pickColor(self, key):
		entry, widget = self.controls[key]
		chosen = QtWidgets.QColorDialog.getColor(QtGui.QColor(widget.text()), self, settings.entryLabel(entry))
		if not chosen.isValid():
			return
		widget.setText(chosen.name())
		self.onControlChanged()

	def updateColorButtons(self):
		for key in self.colorButtons:
			text = self.controls[key][1].text()
			if settings.colorPattern.fullmatch(text) is not None:
				self.colorButtons[key].setStyleSheet('background: ' + text + ';')

	def browsePath(self, key):
		target = browseTargets[key]
		path, chosenFilter = QtWidgets.QFileDialog.getOpenFileName(self, target['caption'], os.path.join(renderCli.appFolder, target['folder']), target['filter'])
		if path == '':
			return
		entry, widget = self.controls[key]
		widget.setText(os.path.normpath(path))
		self.onControlChanged()

	def newProject(self):
		self.stopPlayback()
		self.projectPath = ''
		self.keyframes = []
		self.updateKeyList()
		self.setValues(settings.defaultSettings())
		self.markSaved()

	def openProjectDialog(self):
		path, chosenFilter = QtWidgets.QFileDialog.getOpenFileName(self, 'Open project', self.projectFolder(), projectFilter)
		if path != '':
			self.openProject(path)

	def openProject(self, path):
		try:
			values = project.loadProject(path)
			keyframes = project.loadKeyframes(path)
		except Exception as error:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Could not open ' + path + ':\n' + str(error))
			return
		self.stopPlayback()
		self.projectPath = path
		self.keyframes = keyframes
		self.updateKeyList()
		self.setValues(timeline.applyKeys(values, keyframes, values['showTime']))
		self.markSaved()
		self.statusBar().showMessage('Opened ' + path)

	def loadPreset(self, path, *ignored):
		try:
			values = project.loadProject(path)
			keyframes = project.loadKeyframes(path)
		except Exception as error:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Could not load preset ' + path + ':\n' + str(error))
			return
		values = settings.sceneFromPreset(self.currentValues(), values)
		self.stopPlayback()
		# Untitled, so Save asks for a new file instead of overwriting the preset
		self.projectPath = ''
		self.keyframes = keyframes
		self.updateKeyList()
		self.setValues(timeline.applyKeys(values, keyframes, values['showTime']))
		self.markSaved()
		self.statusBar().showMessage('Loaded preset ' + project.presetName(path) + '; projection, quality, output and view pitch kept')

	def saveProject(self):
		if self.projectPath == '':
			self.saveProjectAs()
			return
		self.writeProject(self.projectPath)

	def saveProjectAs(self):
		path, chosenFilter = QtWidgets.QFileDialog.getSaveFileName(self, 'Save project', self.projectFolder(), projectFilter)
		if path == '':
			return
		if not path.lower().endswith(project.fileExtension):
			# The dialog may add only the last suffix (.json) or none
			if path.lower().endswith('.json'):
				path = path[:-len('.json')]
			path += project.fileExtension
		self.writeProject(path)

	def writeProject(self, path):
		try:
			project.saveProject(path, self.currentValues(), self.keyframes)
		except Exception as error:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Could not save ' + path + ':\n' + str(error))
			return
		self.projectPath = path
		self.markSaved()
		self.statusBar().showMessage('Saved ' + path)

	def projectFolder(self):
		if self.projectPath != '':
			return os.path.dirname(self.projectPath)
		return renderCli.appFolder

	def projectState(self):
		"""What Save would write, minus what scrubbing alone changes: the show time, and the keyed camera values when keys exist."""
		values = dict(self.currentValues())
		del values['showTime']
		if len(self.keyframes) > 0:
			for key in timeline.keyedKeys:
				del values[key]
		return values, copy.deepcopy(self.keyframes)

	def markSaved(self):
		"""Record the state that matches the project file (or an untouched new project) and refresh the title."""
		self.savedState = self.projectState()
		self.updateTitle()

	def hasUnsavedChanges(self):
		return self.projectState() != self.savedState

	def updateTitle(self):
		name = 'Untitled'
		if self.projectPath != '':
			name = os.path.basename(self.projectPath)
		self.setWindowTitle(name + ' - ' + appTitle)

	def buildTimeline(self, layout):
		"""Scrub bar, frame stepping, playback range and camera key controls under the preview."""
		scrubRow = QtWidgets.QHBoxLayout()
		self.frameSlider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
		self.frameSlider.setToolTip('Scrub through the show one frame at a time at the project frame rate (Output section).')
		self.frameSlider.valueChanged.connect(self.goToFrame)
		self.frameBox = QtWidgets.QSpinBox()
		self.frameBox.setToolTip('Current frame. Frame 0 is the start of the show.')
		self.frameBox.setKeyboardTracking(False)
		self.frameBox.setStyleSheet(spinBoxStyle)
		self.frameBox.valueChanged.connect(self.goToFrame)
		self.timeLabel = QtWidgets.QLabel()
		self.timeLabel.setToolTip('Show time of the current frame and the show length to the end of the ringdown.')
		scrubRow.addWidget(self.frameSlider, 1)
		scrubRow.addWidget(self.frameBox)
		scrubRow.addWidget(self.timeLabel)
		layout.addLayout(scrubRow)

		controlRow = QtWidgets.QHBoxLayout()
		self.addButton(controlRow, '|<', 'Go to the start of the playback range.', self.goToRangeStart)
		self.addButton(controlRow, '<', 'Step back one frame.', self.stepBack)
		self.playButton = self.addButton(controlRow, 'Play', 'Play the range in real time. Frames the preview cannot render in time are skipped. Stops at the end of the range.', self.togglePlayback)
		self.addButton(controlRow, '>', 'Step forward one frame.', self.stepForward)
		self.addButton(controlRow, '>|', 'Go to the end of the playback range.', self.goToRangeEnd)
		controlRow.addSpacing(12)
		rangeLabel = QtWidgets.QLabel('Range')
		rangeLabel.setToolTip('First and last frame to play. Defaults to the whole show.')
		controlRow.addWidget(rangeLabel)
		self.rangeStartBox = self.addFrameBox(controlRow, 'First frame of the playback range.')
		self.rangeEndBox = self.addFrameBox(controlRow, 'Last frame of the playback range. Follows the end of the show until changed.')
		self.rangeStartBox.valueChanged.connect(self.onRangeStartChanged)
		self.rangeEndBox.valueChanged.connect(self.onRangeEndChanged)
		controlRow.addSpacing(12)
		self.addButton(controlRow, 'Set key', 'Store the camera azimuth, elevation, roll, distance and target at this frame, replacing a key already here. Camera edits without a key last only until the next frame change.', self.setKey)
		self.deleteKeyButton = self.addButton(controlRow, 'Delete key', 'Remove the camera key at this frame.', self.deleteKey)
		self.keyList = QtWidgets.QComboBox()
		self.keyList.setPlaceholderText('No keys')
		self.keyList.setToolTip('Camera keys. Pick one to go to its frame.')
		self.keyList.activated.connect(self.onKeyChosen)
		controlRow.addWidget(self.keyList)
		controlRow.addStretch(1)
		layout.addLayout(controlRow)

	def addButton(self, row, text, tooltip, handler):
		button = QtWidgets.QPushButton(text)
		button.setToolTip(tooltip)
		button.clicked.connect(handler)
		row.addWidget(button)
		return button

	def addFrameBox(self, row, tooltip):
		box = QtWidgets.QSpinBox()
		box.setToolTip(tooltip)
		box.setKeyboardTracking(False)
		box.setStyleSheet(spinBoxStyle)
		row.addWidget(box)
		return box

	def frameRate(self):
		return controlValue(*self.controls['frameRate'])

	def currentFrame(self):
		return timeline.frameAt(controlValue(*self.controls['showTime']), self.frameRate())

	def keyTime(self):
		"""Show time of the current frame; keys sit exactly on frames so a keyed frame renders its stored values."""
		return timeline.frameTime(self.currentFrame(), self.frameRate())

	def updateTimeline(self):
		lastFrame = min(timeline.lastFrame(self.currentValues()), frameWidgetLimit)
		frame = min(self.currentFrame(), lastFrame)
		boxes = [self.frameSlider, self.frameBox, self.rangeStartBox, self.rangeEndBox]
		# Range limits and the frame follow the settings without re-entering goToFrame
		for box in boxes:
			box.blockSignals(True)
		rangeEndAtLast = self.rangeEndBox.value() == self.lastFrame
		self.lastFrame = lastFrame
		for box in boxes:
			box.setMaximum(lastFrame)
		if rangeEndAtLast:
			self.rangeEndBox.setValue(lastFrame)
		self.frameSlider.setValue(frame)
		self.frameBox.setValue(frame)
		for box in boxes:
			box.blockSignals(False)
		length = timeline.showLength(self.currentValues())
		self.timeLabel.setText(formatSeconds(controlValue(*self.controls['showTime'])) + ' of ' + formatSeconds(length))
		self.deleteKeyButton.setEnabled(timeline.keyIndexAt(self.keyframes, self.keyTime()) >= 0)

	def goToFrame(self, frame):
		frame = max(0, min(frame, self.frameSlider.maximum()))
		entry, widget = self.controls['showTime']
		# Setting the show time runs onShowTimeEdited, which applies the camera keys, then the preview
		widget.setValue(timeline.frameTime(frame, self.frameRate()))
		self.updateTimeline()

	def onShowTimeEdited(self, *ignored):
		camera = timeline.cameraAt(self.keyframes, self.keyTime())
		if camera is None:
			return
		for key in camera:
			entry, widget = self.controls[key]
			widget.blockSignals(True)
			setControlValue(entry, widget, camera[key])
			widget.blockSignals(False)

	def stepBack(self):
		self.goToFrame(self.currentFrame() - 1)

	def stepForward(self):
		self.goToFrame(self.currentFrame() + 1)

	def goToRangeStart(self):
		self.goToFrame(self.rangeStartBox.value())

	def goToRangeEnd(self):
		self.goToFrame(self.rangeEndBox.value())

	def onRangeStartChanged(self, frame):
		if self.rangeEndBox.value() < frame:
			self.rangeEndBox.setValue(frame)

	def onRangeEndChanged(self, frame):
		if self.rangeStartBox.value() > frame:
			self.rangeStartBox.setValue(frame)

	def togglePlayback(self):
		if self.playing:
			self.stopPlayback()
			return
		startFrame = self.currentFrame()
		# Outside the range or already at its end, play the range from the top
		if startFrame < self.rangeStartBox.value() or startFrame >= self.rangeEndBox.value():
			startFrame = self.rangeStartBox.value()
		self.goToFrame(startFrame)
		self.playStartFrame = startFrame
		self.playStartWall = time.perf_counter()
		self.playing = True
		self.playButton.setText('Stop')
		self.playTimer.start()

	def onPlayTick(self):
		endFrame = self.rangeEndBox.value()
		frame = timeline.playbackFrame(self.playStartFrame, endFrame, self.frameRate(), time.perf_counter() - self.playStartWall)
		if frame != self.currentFrame():
			self.goToFrame(frame)
		if frame >= endFrame:
			self.stopPlayback()

	def stopPlayback(self):
		self.playTimer.stop()
		self.playing = False
		self.playButton.setText('Play')

	def setKey(self):
		keyTime = self.keyTime()
		self.keyframes = timeline.setKey(self.keyframes, keyTime, self.currentValues())
		self.updateKeyList()
		self.updateTimeline()
		self.statusBar().showMessage('Camera key set at ' + formatSeconds(keyTime))

	def deleteKey(self):
		keyTime = self.keyTime()
		self.keyframes = timeline.deleteKey(self.keyframes, keyTime)
		self.updateKeyList()
		self.updateTimeline()
		self.statusBar().showMessage('Camera key deleted at ' + formatSeconds(keyTime))

	def updateKeyList(self):
		self.keyList.clear()
		for keyframe in self.keyframes:
			self.keyList.addItem('Key at ' + formatSeconds(keyframe['time']))
		self.keyList.setCurrentIndex(-1)

	def onKeyChosen(self, index):
		self.goToFrame(timeline.frameAt(self.keyframes[index]['time'], self.frameRate()))
		self.keyList.setCurrentIndex(-1)

	def buildSequenceRow(self, layout):
		"""Progress, pause and cancel for a frame-range render; hidden while no sequence runs."""
		self.sequenceRow = QtWidgets.QWidget()
		row = QtWidgets.QHBoxLayout(self.sequenceRow)
		row.setContentsMargins(0, 0, 0, 0)
		self.sequenceBar = QtWidgets.QProgressBar()
		self.sequenceLabel = QtWidgets.QLabel()
		row.addWidget(self.sequenceBar, 1)
		row.addWidget(self.sequenceLabel)
		self.pauseButton = self.addButton(row, 'Pause', 'Pause after the frame being rendered; Resume continues.', self.togglePause)
		self.addButton(row, 'Cancel', 'Stop after the frame being rendered. Finished frames stay; rendering the range again into the same folder resumes.', self.cancelSequence)
		self.sequenceRow.setVisible(False)
		layout.addWidget(self.sequenceRow)

	def renderRangeDialog(self):
		values = self.currentValues()
		errors = settings.validateSettings(values)
		if len(errors) > 0:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Cannot render:\n' + '\n'.join(errors))
			return
		folder = QtWidgets.QFileDialog.getExistingDirectory(self, 'Folder for frames ' + str(self.rangeStartBox.value()) + ' to ' + str(self.rangeEndBox.value()), os.path.join(renderCli.appFolder, 'renders'))
		if folder == '':
			return
		import sequence
		overwrite = False
		state = sequence.folderState(folder, sequence.renderHash(values, self.keyframes))
		if state == 'foreign':
			QtWidgets.QMessageBox.warning(self, appTitle, sequence.foreignMessage + '\nPick an empty folder or a new one.\n' + folder)
			return
		if state == 'mismatch':
			box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, appTitle, sequence.mismatchMessage + '\n' + folder, QtWidgets.QMessageBox.StandardButton.Cancel, self)
			overwriteButton = box.addButton('Overwrite', QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
			overwriteButton.setToolTip('Re-render every frame in the range here. Frames outside the range stay on disk.')
			newFolderButton = box.addButton('New folder', QtWidgets.QMessageBox.ButtonRole.AcceptRole)
			newFolderButton.setToolTip('Render into ' + sequence.newFolderName(folder) + ' instead.')
			box.setDefaultButton(newFolderButton)
			box.exec()
			if box.clickedButton() is overwriteButton:
				overwrite = True
			elif box.clickedButton() is newFolderButton:
				folder = sequence.newFolderName(folder)
			else:
				return
		self.stopPlayback()
		job = {'values': values, 'keyframes': list(self.keyframes), 'folder': folder, 'startFrame': self.rangeStartBox.value(), 'endFrame': self.rangeEndBox.value(), 'overwrite': overwrite}
		self.worker.cancelEvent.clear()
		self.worker.runEvent.set()
		self.exportBusy = True
		self.updateExportEnabled()
		self.sequenceStarted = time.perf_counter()
		self.sequenceBar.setRange(0, 0)
		self.sequenceLabel.setText('Starting...')
		self.pauseButton.setText('Pause')
		self.sequenceRow.setVisible(True)
		self.statusBar().showMessage('Rendering frames ' + str(job['startFrame']) + ' to ' + str(job['endFrame']) + ' into ' + folder)
		self.sequenceRequested.emit(job)

	def onSequenceProgress(self, rendered, toRender, frame, elapsed, gpuText):
		self.sequenceBar.setRange(0, toRender)
		self.sequenceBar.setValue(rendered)
		remaining = elapsed / rendered * (toRender - rendered)
		state = ''
		if not self.worker.runEvent.is_set():
			state = 'Paused. '
		self.sequenceLabel.setText(state + 'Frame ' + str(frame) + ', ' + str(rendered) + ' of ' + str(toRender) + '. Elapsed ' + clockText(elapsed) + ', about ' + clockText(remaining) + ' left. ' + gpuText)

	def exportVideoDialog(self):
		import video
		folder = QtWidgets.QFileDialog.getExistingDirectory(self, 'Sequence folder to encode', os.path.join(renderCli.appFolder, 'renders'))
		if folder == '':
			return
		try:
			info = video.sequenceInfo(folder)
			video.findFfmpeg()
		except video.VideoError as error:
			QtWidgets.QMessageBox.warning(self, appTitle, 'Cannot export video:\n' + str(error))
			return
		path, chosenFilter = QtWidgets.QFileDialog.getSaveFileName(self, 'Export video', os.path.normpath(folder) + video.videoExtension, 'H.264 video (*' + video.videoExtension + ')')
		if path == '':
			return
		if os.path.splitext(path)[1].lower() != video.videoExtension:
			path += video.videoExtension
		self.stopPlayback()
		self.worker.cancelEvent.clear()
		self.exportBusy = True
		self.updateExportEnabled()
		self.sequenceBar.setRange(0, info['frameCount'])
		self.sequenceBar.setValue(0)
		self.sequenceLabel.setText('Encoding...')
		self.pauseButton.setVisible(False)
		self.sequenceRow.setVisible(True)
		self.statusBar().showMessage('Encoding ' + str(info['frameCount']) + ' frames from ' + folder)
		self.videoRequested.emit(folder, path)

	def onVideoProgress(self, framesDone, frameCount):
		self.sequenceBar.setValue(framesDone)
		self.sequenceLabel.setText('Encoding frame ' + str(framesDone) + ' of ' + str(frameCount))

	def onSequenceFinished(self, ok, message):
		self.pauseButton.setVisible(True)
		self.exportBusy = False
		self.updateExportEnabled()
		self.sequenceRow.setVisible(False)
		self.statusBar().showMessage(message)
		if not ok:
			QtWidgets.QMessageBox.warning(self, appTitle, message)

	def togglePause(self):
		if self.worker.runEvent.is_set():
			self.worker.runEvent.clear()
			self.pauseButton.setText('Resume')
			self.statusBar().showMessage('Pausing after the frame being rendered...')
		else:
			self.worker.runEvent.set()
			self.pauseButton.setText('Pause')
			self.statusBar().showMessage('Resumed')

	def cancelSequence(self):
		self.worker.cancelEvent.set()
		# Wake a paused job so it can see the cancel
		self.worker.runEvent.set()
		self.statusBar().showMessage('Cancelling after the frame being rendered...')

	def closeEvent(self, event):
		buttons = QtWidgets.QMessageBox.StandardButton
		if self.hasUnsavedChanges():
			name = 'Untitled'
			if self.projectPath != '':
				name = os.path.basename(self.projectPath)
			answer = QtWidgets.QMessageBox.warning(self, appTitle, name + ' has unsaved changes to its settings or camera keys.\nSave before exiting?',
				buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save)
			if answer == buttons.Cancel:
				event.ignore()
				return
			if answer == buttons.Save:
				self.saveProject()
				# A cancelled Save As dialog or a failed write leaves the changes unsaved: stay open
				if self.hasUnsavedChanges():
					event.ignore()
					return
		else:
			answer = QtWidgets.QMessageBox.question(self, appTitle, 'Exit ' + appTitle + '?')
			if answer != buttons.Yes:
				event.ignore()
				return
		self.stopPlayback()
		# A running sequence stops after its current frame; finished frames stay and the range can resume later
		self.worker.cancelEvent.set()
		self.worker.runEvent.set()
		# Let a running render finish so the GPU context shuts down cleanly
		self.workerThread.quit()
		self.workerThread.wait()
		super().closeEvent(event)


def main():
	if sys.platform == 'win32':
		import ctypes
		# Without its own app ID, Windows groups the window under pythonw.exe and shows Python's taskbar icon
		ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(appModelId)
	app = QtWidgets.QApplication(sys.argv)
	# Window and taskbar icon; the desktop shortcut uses the same file
	app.setWindowIcon(QtGui.QIcon(iconPath))
	window = MainWindow()
	window.show()
	if len(sys.argv) > 1:
		window.openProject(sys.argv[1])
	return app.exec()


if __name__ == '__main__':
	sys.exit(main())
