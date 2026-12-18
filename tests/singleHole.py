"""Shared fixture: the single-hole scene the Phase 3 to 9 tests were written against.

Phase 11 made two holes, a 40 to 100 M circumbinary disk and a 120 M camera the defaults; the
single-hole tests pin the earlier scene here so their expectations still apply.
"""
import settings

singleHoleScene = {'blackHoles': 'one', 'cameraDistance': 30.0, 'diskInnerRadius': 6.0, 'diskOuterRadius': 20.0}


def settingsFor(overrides):
	"""mergeSettings over the single-hole scene; overrides win."""
	merged = dict(singleHoleScene)
	merged.update(overrides)
	return settings.mergeSettings(merged)
