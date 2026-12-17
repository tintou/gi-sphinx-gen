# gi-sphinx-gen

Generates [MyST](https://myst-parser.readthedocs.io/) markdown for Sphinx from a
GObject-Introspection `.gir` file. Output uses Sphinx domain directives
for the [GObject domain](https://github.com/tintou/sphinx-gobject-domain) (`gobject:class`, `gobject:method`, `gobject:signal`, ...). Doc comments are passed through unchanged.

## Requirements

- Python 3
- To build the generated docs: Sphinx, `myst-parser` and
  [`sphinx-gobject-domain`](https://github.com/tintou/sphinx-gobject-domain)
- No third-party parser: GIR files are read with a built-in `xml.etree` parser.
- The `.gir` files of dependencies (e.g. GLib) must be findable, to resolve class
  hierarchies: the input file's directory, `$GI_GIR_PATH`, `$XDG_DATA_DIRS/gir-1.0`
  and `/usr/lib/*/gir-1.0` are searched.

## Installation

```sh
pip install .          # or: pipx install .
```

This installs a `gi-sphinx-gen` command. The script can also be run directly from a checkout.

## Usage

```sh
gi-sphinx-gen /usr/share/gir-1.0/Gio-2.0.gir -o docs/gio
```

| Option | Description |
| --- | --- |
| `-o, --output DIR` | Output directory (default `gir-docs`) |
| `--title TITLE` | Title of `index.md` |
| `--gir-path DIR` | Extra directory searched for included `.gir` files (repeatable) |

Included namespaces are looked up next to the input file, in `$GI_GIR_PATH`
and in `$XDG_DATA_DIRS/gir-1.0`; they are used to resolve class hierarchies.

## Page layout

Pages follow hotdoc's heuristics. Symbols are grouped by the header they are declared
in (`gio/gapplication.h` -> `gapplication.md`), so a page holds the class, its class
structure, related enums/flags, callbacks, functions, constants and macros.
Symbols without a source position are attached to the page with the same name
(`GBytesIcon` -> `gbytesicon`), else to the page whose members use them most,
else to the page of the longest matching name prefix.
Each page contains: title, optional intro, main type with hierarchy, members,
constructors, methods, functions, virtual methods, properties, signals, class
structure, then the other types. `index.md` holds a toctree of all pages.

`<docsection>` elements (gtk-doc section docs) become the introduction of the page
whose key, type name or symbol prefix matches the section name. Sections with no
matching page are written as standalone pages.

### Markdown content files

`--content-dir DIR` (repeatable) merges every `DIR/*.md` file the same way, like
gi-docgen's `content_files`. A file is matched by its stem (`boxed.md` ->
`GBoxed` page, with or without the namespace prefix) and replaces the GIR docsection
of that page; unmatched files become standalone pages. File contents, including
metadata lines such as `Title:` and gi-docgen links, are passed through unchanged.
If the file has a top-level `# Heading`, it is used as the page title instead of the
generated one.

## Sphinx configuration

```python
extensions = ["myst_parser", "sphinx_gobject_domain"]
myst_enable_extensions = ["fieldlist"]
```

## Use as a Meson subproject

```meson
subproject('gi-sphinx-gen')
gen = find_program('gi-sphinx-gen')

custom_target('gio-docs',
  input: gio_gir,
  output: 'gio-docs',
  command: [gen, '@INPUT@', '-o', '@OUTPUT@'],
  build_by_default: true)
```

The subproject also overrides the `gi-sphinx-gen` dependency, exposing the script
path as its `program` variable. A wrap file with
`[provide] program_names = gi-sphinx-gen` lets `find_program` pick it up without
the explicit `subproject()` call. When built standalone, `meson install` installs
the script to `bindir` and the package to `datadir/gi-sphinx-gen`.

## Layout

- `gi-sphinx-gen`: executable entry point
- `gi_sphinx_gen/loader.py`: GIR search paths and loading
- `gi_sphinx_gen/gir.py`: built-in GIR parser (AST)
- `gi_sphinx_gen/context.py`: C signature formatting
- `gi_sphinx_gen/pages.py`: grouping symbols into pages
- `gi_sphinx_gen/markdown.py`: directive/field helpers
- `gi_sphinx_gen/render.py`: page rendering
- `gi_sphinx_gen/cli.py`: command line
