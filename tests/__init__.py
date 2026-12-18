"""Puts src/ and tests/ on the import path, so tests import app modules and shared helpers by plain name.

Runs when discovery loads tests as a package: python -m unittest discover -s tests -t .
"""
import os
import sys

testsFolder = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.join(os.path.dirname(testsFolder), 'src'), testsFolder):
	if folder not in sys.path:
		sys.path.insert(0, folder)
