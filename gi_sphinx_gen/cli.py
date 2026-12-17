"""Command line interface."""

import argparse
import os

from .content import load_content_dir
from .context import Context
from .loader import load_repository
from .markdown import directive
from .pages import build_pages
from .render import Renderer


def render_index(ns, pages, title):
    lines = ["# %s\n" % (title or "%s %s" % (ns.name, ns.version))]
    lines.append(directive("toctree", options=[("maxdepth", "1")],
                           body="\n".join(sorted(pages))))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Generate MyST markdown (Sphinx GObject domain) from a .gir file",
        epilog="Sphinx conf.py needs: extensions = ['myst_parser', 'sphinx_gobject_domain'] and "
               "myst_enable_extensions = ['fieldlist'].")
    ap.add_argument("gir", help="input .gir file")
    ap.add_argument("-o", "--output", default="gir-docs", help="output directory (default: %(default)s)")
    ap.add_argument("--title", help="title of index.md")
    ap.add_argument("--gir-path", action="append", default=[],
                    help="extra directory with .gir files for included namespaces")
    ap.add_argument("--content-dir", action="append", default=[],
                    help="directory of markdown files merged as page introductions "
                         "(or standalone pages); may be repeated")
    args = ap.parse_args(argv)

    ast, repo = load_repository(args.gir, args.gir_path)
    ns = repo.namespace
    ctx = Context(ast, repo, ns)
    pages, owners = build_pages(ns, [c for d in args.content_dir for c in load_content_dir(d)])
    renderer = Renderer(ctx, owners)

    os.makedirs(args.output, exist_ok=True)
    for key, pg in pages.items():
        with open(os.path.join(args.output, key + ".md"), "w", encoding="utf-8") as fh:
            fh.write(renderer.render_page(pg))
    with open(os.path.join(args.output, "index.md"), "w", encoding="utf-8") as fh:
        fh.write(render_index(ns, pages, args.title))
    print("Wrote %d pages to %s" % (len(pages) + 1, args.output))
