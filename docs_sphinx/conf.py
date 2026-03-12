import os
import sys

# add project root to sys.path for autodoc
sys.path.insert(0, os.path.abspath(".."))

project = "audio_agent"
extensions = ["sphinx.ext.autodoc"]
templates_path = ["_templates"]
exclude_patterns = []
html_theme = "alabaster"
