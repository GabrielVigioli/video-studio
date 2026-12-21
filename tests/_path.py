"""Lets each test import app.py and the modules in studio/, from any folder."""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "studio"), ROOT]
