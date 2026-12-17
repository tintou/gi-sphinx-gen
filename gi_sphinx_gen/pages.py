"""Hotdoc-style grouping of GIR symbols into pages."""

import os
import re
from collections import OrderedDict

TYPE_ORDER = ["Class", "Interface", "Record", "Union", "Boxed", "Pointer",
              "Enumeration", "ErrorDomain", "BitField", "Callback", "Alias"]


class Page:
    def __init__(self, key):
        self.key = key
        self.types = []
        self.functions = []
        self.constants = []
        self.macros = []
        self.main = None
        self.section = None
        self.prefixes = [""]

    @property
    def title(self):
        if self.main:
            return self.main.name
        if self.section:
            return getattr(self.section, "heading", None) or self.section.name
        return self.key

    def finalize(self):
        self.types.sort(key=lambda n: (TYPE_ORDER.index(type(n).__name__)
                                       if type(n).__name__ in TYPE_ORDER else 99, n.name))
        main = None
        for n in self.types:
            if self.key in type_keys(n, self.prefixes):
                main = n
                break
        if main is None:
            for kinds in (("Class", "Interface"), ("Record", "Union", "Boxed")):
                for n in self.types:
                    if type(n).__name__ in kinds:
                        main = n
                        break
                if main:
                    break
        self.main = main
        if main:
            self.types.remove(main)
            self.types.insert(0, main)


def type_keys(node, prefixes):
    keys = {clean_key(p + node.name) for p in prefixes}
    sp = getattr(node, "symbol_prefix", None)
    if sp:
        keys.add(clean_key(sp.replace("_", "")))
    return keys


def position_key(node):
    pos = getattr(node, "source_position", None)
    filename = pos[0] if pos else getattr(node.doc, "filename", None)
    if not filename:
        return None
    return clean_key(os.path.splitext(os.path.basename(filename))[0])


def clean_key(s):
    return re.sub(r"[^a-z0-9_.-]+", "-", s.lower()).strip("-")


def struct_owner(node):
    owner = getattr(node, "struct_for", None)
    return owner.split(".")[-1] if owner else None


def is_private_type(node):
    return node.name.endswith("Private") or (
        type(node).__name__ == "Record" and node.disguised and node.doc is None)


def collect_types(ns):
    nodes = OrderedDict()
    for getter in (ns.get_classes, ns.get_interfaces, ns.get_records, ns.get_unions,
                   ns.get_boxeds, ns.get_enumerations, ns.get_error_domains,
                   ns.get_bitfields, ns.get_callbacks, ns.get_aliases):
        for n in getter():
            nodes.setdefault(n.name, n)
    return nodes


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def attach_docsections(ns, pages, content=()):
    """Use docsections and content files as page introductions.

    Unmatched ones become standalone pages; a content file replaces a docsection.
    """
    for sections, replace in ((ns.get_docsections(), False), (content, True)):
        attach_sections(sections, pages, replace, [p.lower() for p in ns.identifier_prefix])


def attach_sections(sections, pages, replace, prefixes):
    names = {}
    for key, pg in pages.items():
        names.setdefault(norm(key), key)
        for t in pg.types:
            for n in (t.name, getattr(t, "ctype", None), getattr(t, "symbol_prefix", None)):
                if n:
                    names.setdefault(norm(n), key)
    for ds in sections:
        if not ds.name or ds.doc is None:
            continue
        key = names.get(norm(ds.name))
        for p in prefixes:
            if key is None:
                key = names.get(norm(p + ds.name))
        if key is None or (pages[key].section is not None and not replace):
            key = clean_key(ds.name)
            pg = pages.setdefault(key, Page(key))
            pg.prefixes = [""]
        else:
            pg = pages[key]
        pg.section = ds


def build_pages(ns, content=()):
    ast_names = collect_types(ns)
    owners = {}  # struct name -> owner name (class structures)
    for node in ast_names.values():
        owner = struct_owner(node)
        if owner:
            owners[node.name] = owner

    types = list(ast_names.values())
    functions = list(ns.get_functions())
    macros = list(ns.get_effective_function_macros())
    constants = list(ns.get_constants())
    positioned = {}
    for n in types:
        if n.name in owners:
            continue
        k = position_key(n)
        if k:
            positioned[n.name] = k

    prefixes = [""] + [p.lower() for p in ns.identifier_prefix]
    known_keys = set(positioned.values())
    for n in functions + macros + constants:
        k = position_key(n)
        if k:
            known_keys.add(k)

    def by_identity(n):
        for k in sorted(type_keys(n, prefixes)):
            if k in known_keys:
                return k
        return None

    for n in types:
        if n.name not in owners and n.name not in positioned:
            k = by_identity(n)
            if k:
                positioned[n.name] = k

    # longest-name-prefix heuristic for symbols lacking a source position
    by_len = sorted(positioned, key=len, reverse=True)

    def by_prefix(name):
        for cand in by_len:
            if name != cand and name.startswith(cand):
                return positioned[cand]
        return None

    usage = {}  # unpositioned type name -> {page key: count}

    def note_type(t, key):
        if t is None:
            return
        for attr in ("value_type", "key_type"):
            note_type(getattr(t, attr, None), key)
        name = getattr(t, "name", None)
        if name and not getattr(t, "is_fundamental", True) and t.namespace in (None, ns.name):
            counts = usage.setdefault(name.split(".")[-1], {})
            counts[key] = counts.get(key, 0) + 1

    def note_callable(fn, key):
        if fn.return_value is not None:
            note_type(fn.return_value.target, key)
        for p in fn.parameters:
            note_type(p.target, key)

    def note_members(n, key):
        for attr in ("constructors", "methods", "functions", "virtual_methods"):
            for fn in getattr(n, attr, []):
                note_callable(fn, key)
        for sig in getattr(n, "signals", {}).values():
            note_callable(sig, key)
        for p in getattr(n, "properties", {}).values():
            note_type(p.target, key)
        for f in getattr(n, "fields", []):
            if not f.private:
                note_type(f.target, key)

    for n in types:
        k = positioned.get(n.name)
        if k and n.name not in owners:
            note_members(n, k)
    for n in functions:
        k = position_key(n)
        if k:
            note_callable(n, k)

    def by_usage(name):
        counts = usage.get(name)
        if not counts:
            return None
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]

    def type_page(n):
        if n.name in owners:
            owner = ast_names.get(owners[n.name])
            return type_page(owner) if owner else clean_key(n.name)
        return (positioned.get(n.name) or by_identity(n) or by_usage(n.name) or by_prefix(n.name)
                or clean_key(n.name))

    pages = OrderedDict()

    def page(key):
        return pages.setdefault(key, Page(key))

    for n in types:
        if n.name in owners or is_private_type(n):
            continue
        page(type_page(n)).types.append(n)

    prefix_to_page = {}
    for key, pg in list(pages.items()):
        for t in pg.types:
            sp = getattr(t, "symbol_prefix", None)
            if sp:
                prefix_to_page[sp] = key

    def symbol_page(symbol):
        best = None
        for sp, key in prefix_to_page.items():
            if (symbol == sp or symbol.startswith(sp + "_")) and (best is None or len(sp) > len(best[0])):
                best = (sp, key)
        return best[1] if best else None

    def upper_prefix_page(name):
        best = None
        for pg_key, pg in pages.items():
            for t in pg.types:
                up = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", t.name).upper()
                if name.startswith(up + "_") and (best is None or len(up) > best[0]):
                    best = (len(up), pg_key)
        return best[1] if best else None

    member_symbols = set()
    for n in types:
        for attr in ("constructors", "methods", "functions"):
            member_symbols.update(f.identifier for f in getattr(n, attr, []))

    for n in functions:
        if n.identifier in member_symbols:
            continue
        key = position_key(n) or symbol_page(n.identifier) or "functions"
        page(key).functions.append(n)
    for n in macros:
        key = position_key(n) or upper_prefix_page(n.name) or "macros"
        page(key).macros.append(n)
    for n in constants:
        key = position_key(n) or upper_prefix_page(n.name) or "constants"
        page(key).constants.append(n)

    attach_docsections(ns, pages, content)

    for key in list(pages):
        pg = pages[key]
        if not (pg.types or pg.functions or pg.constants or pg.macros or pg.section):
            del pages[key]
        else:
            pg.prefixes = prefixes
            pg.finalize()
    return pages, owners
