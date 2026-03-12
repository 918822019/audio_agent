# -- Path setup --------------------------------------------------------------
import os
import sys

# Insert project root so autodoc can import `audio_agent`
sys.path.insert(0, os.path.abspath("../../"))


# -- Project information -----------------------------------------------------
project = "audio_agent 文档"
author = "audio_agent"
language = "zh_CN"


# -- General configuration ---------------------------------------------------
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
]

templates_path = ["_templates"]
exclude_patterns = []


# -- Options for HTML output -------------------------------------------------
html_theme = "alabaster"
html_static_path = ["_static"]
