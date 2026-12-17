"""Locating and loading GIR files."""

import glob
import os
import sys
import xml.etree.ElementTree as ET

from . import gir


def default_gir_dirs(gir_file):
    dirs = [os.path.dirname(os.path.abspath(gir_file))]
    dirs += [p for p in os.environ.get("GI_GIR_PATH", "").split(os.pathsep) if p]
    data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(os.pathsep)
    dirs += [os.path.join(d, "gir-1.0") for d in data_dirs if d]
    for libdir in ("/usr/lib", "/usr/lib64", "/usr/local/lib"):
        dirs += sorted(glob.glob(os.path.join(libdir, "*", "gir-1.0")))
        dirs.append(os.path.join(libdir, "gir-1.0"))
    return [d for d in dirs if os.path.isdir(d)]


def load_repository(gir_file, extra_paths=()):
    """Parse gir_file; returns the gir module (AST classes) and the repository."""
    try:
        repo = gir.load_gir(gir_file, list(extra_paths) + default_gir_dirs(gir_file))
    except (gir.GirError, OSError, ET.ParseError) as e:
        sys.exit("error: %s" % e)
    return gir, repo
