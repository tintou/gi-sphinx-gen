"""Minimal, dependency-free GIR parser (xml.etree based).

Nodes expose the attributes consumed by pages.py, context.py and render.py.
"""

import glob
import os
import xml.etree.ElementTree as ET

CORE = "{http://www.gtk.org/introspection/core/1.0}"
C = "{http://www.gtk.org/introspection/c/1.0}"
GLIB = "{http://www.gtk.org/introspection/glib/1.0}"

FUNDAMENTALS = frozenset([
    "GType", "any", "char", "double", "filename", "float", "gboolean", "gchar",
    "gconstpointer", "gdouble", "gfloat", "gint", "gint16", "gint32", "gint64", "gint8",
    "gintptr", "glong", "goffset", "gpid", "gpointer", "gshort", "gsize", "gssize",
    "guchar", "guint", "guint16", "guint32", "guint64", "guint8", "guintptr", "gulong",
    "gunichar", "gushort", "int", "long", "long double", "none", "pid_t", "short",
    "size_t", "ssize_t", "time_t", "uchar", "uid_t", "uint", "ulong", "ushort", "utf8",
    "va_list",
])

LIST_TYPES = {"GLib.List", "GLib.SList", "GLib.Array", "GLib.PtrArray", "GLib.ByteArray"}
MAP_TYPES = {"GLib.HashTable"}


class GirError(Exception):
    pass


# -- types -------------------------------------------------------------------

class Type:
    def __init__(self, name=None, namespace=None, is_fundamental=False, ctype=None):
        self.name = name
        self.namespace = namespace
        self.is_fundamental = is_fundamental
        self.ctype = ctype

    @property
    def fqtn(self):
        return "%s.%s" % (self.namespace, self.name) if self.namespace else self.name


class VoidType(Type):
    pass


class VarArgs(Type):
    pass


class ArrayType(Type):
    def __init__(self, value_type, length=None, ctype=None, zero_terminated=None,
                 fixed_size=None):
        super().__init__(ctype=ctype)
        self.value_type = value_type
        self.length = length
        self.zero_terminated = zero_terminated
        self.fixed_size = fixed_size


class ListType(Type):
    def __init__(self, value_type, ctype=None):
        super().__init__(ctype=ctype)
        self.value_type = value_type


class MapType(Type):
    def __init__(self, key_type, value_type, ctype=None):
        super().__init__(ctype=ctype)
        self.key_type = key_type
        self.value_type = value_type


# -- nodes -------------------------------------------------------------------

class Doc:
    def __init__(self, content, filename=None, line=None):
        self.content = content
        self.filename = filename
        self.line = line


class Node:
    """Common documentation / availability information."""

    def __init__(self, el, ns):
        self.name = el.get("name")
        self.doc = _doc(el)
        self.introspectable = el.get("introspectable") != "0"
        self.available_since = el.get("version")
        self.stability = el.get("stability")
        self.deprecated = el.get("deprecated") == "1"
        self.deprecated_since = None
        if self.deprecated:
            dd = el.find(CORE + "doc-deprecated")
            self.deprecated_since = (el.get("deprecated-version") or "",
                                     (dd.text or "").strip() if dd is not None else "")
        sp = el.find(CORE + "source-position")
        self.source_position = (sp.get("filename"), sp.get("line")) if sp is not None else None
        self.ctype = el.get(C + "type")
        self.identifier = el.get(C + "identifier")
        self.attrs = dict(el.attrib)


class Parameter(Node):
    def __init__(self, el, ns, index_hint=None):
        super().__init__(el, ns)
        self.direction = el.get("direction", "in")
        self.nullable = el.get("nullable") == "1" or el.get("allow-none") == "1"
        self.optional = el.get("optional") == "1"
        self.closure = _int(el.get("closure"))
        self.destroy = _int(el.get("destroy"))
        self.transfer = el.get("transfer-ownership")
        self.scope = el.get("scope")
        self.caller_allocates = el.get("caller-allocates") == "1"
        self.skip = el.get("skip") == "1"
        self.target = _target(el, ns)


class Callable(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.throws = el.get("throws") == "1"
        self.instance_param = None
        self.parameters = []
        params = el.find(CORE + "parameters")
        if params is not None:
            for p in params:
                if p.tag == CORE + "instance-parameter":
                    self.instance_param = Parameter(p, ns)
                elif p.tag == CORE + "parameter":
                    self.parameters.append(Parameter(p, ns))
        rv = el.find(CORE + "return-value")
        self.return_value = Parameter(rv, ns) if rv is not None else None


class Function(Callable):
    pass


class Callback(Callable):
    pass


class Signal(Callable):
    pass


class FunctionMacro(Callable):
    pass


class DocSection(Node):
    pass


class Field(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.private = el.get("private") == "1"
        cb = el.find(CORE + "callback")
        self.target = Callback(cb, ns) if cb is not None else _target(el, ns)


class Property(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.readable = el.get("readable", "1") == "1"
        self.writable = el.get("writable") == "1"
        self.construct = el.get("construct") == "1"
        self.construct_only = el.get("construct-only") == "1"
        self.target = _target(el, ns)


class Constant(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.value = el.get("value")
        self.target = _target(el, ns)


class Alias(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.target = _target(el, ns)


class Member(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.value = el.get("value")
        self.identifier = el.get(C + "identifier")


class Enumeration(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.members = [Member(m, ns) for m in el.findall(CORE + "member")]
        self.functions = [Function(f, ns) for f in el.findall(CORE + "function")]


class BitField(Enumeration):
    pass


class ErrorDomain(Enumeration):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.domain = el.get(GLIB + "error-domain")


class Compound(Node):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.symbol_prefix = el.get(C + "symbol-prefix")
        self.gtype_name = el.get(GLIB + "type-name")
        self.get_type = el.get(GLIB + "get-type")
        self.fields = [Field(f, ns) for f in el.findall(CORE + "field")]
        self.constructors = [Function(f, ns) for f in el.findall(CORE + "constructor")]
        self.methods = [Function(f, ns) for f in el.findall(CORE + "method")]
        self.functions = [Function(f, ns) for f in el.findall(CORE + "function")]
        self.virtual_methods = [Function(f, ns) for f in el.findall(CORE + "virtual-method")]
        self.properties = {p.name: p for p in map(lambda e: Property(e, ns), el.findall(CORE + "property"))}
        self.signals = {s.name: s for s in map(lambda e: Signal(e, ns), el.findall(GLIB + "signal"))}


class Record(Compound):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.struct_for = el.get(GLIB + "is-gtype-struct-for")
        self.disguised = el.get("disguised") == "1"


class Union(Compound):
    pass


class Class(Compound):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.abstract = el.get("abstract") == "1"
        self.final = el.get("final") == "1"
        self.type_struct = el.get(GLIB + "type-struct")
        self.parent = el.get("parent")
        self.implements = [_ref(i.get("name"), ns) for i in el.findall(CORE + "implements")]
        self.ancestors = []


class Interface(Compound):
    def __init__(self, el, ns):
        super().__init__(el, ns)
        self.type_struct = el.get(GLIB + "type-struct")
        pre = el.find(CORE + "prerequisite")
        self.prerequisite = _ref(pre.get("name"), ns) if pre is not None else None


# -- helpers -----------------------------------------------------------------

def _int(v):
    return int(v) if v is not None else None


def _doc(el):
    d = el.find(CORE + "doc")
    return Doc(d.text, d.get("filename"), d.get("line")) if d is not None and d.text else None


def _ref(name, ns):
    if name is None:
        return None
    if "." in name:
        nsname, local = name.split(".", 1)
        return Type(local, nsname)
    return Type(name, ns.name)


def _parse_type(el, ns):
    tag = el.tag
    if tag == CORE + "varargs":
        return VarArgs()
    ctype = el.get(C + "type")
    if tag == CORE + "array":
        inner = [c for c in el if c.tag in (CORE + "type", CORE + "array")]
        value = _parse_type(inner[0], ns) if inner else Type("gpointer", is_fundamental=True)
        zt = el.get("zero-terminated")
        return ArrayType(value, _int(el.get("length")), ctype,
                         None if zt is None else zt == "1", _int(el.get("fixed-size")))
    name = el.get("name")
    inner = [_parse_type(c, ns) for c in el if c.tag in (CORE + "type", CORE + "array")]
    if name == "none":
        return VoidType("none", is_fundamental=True, ctype=ctype)
    if name in LIST_TYPES:
        return ListType(inner[0] if inner else Type("gpointer", is_fundamental=True), ctype)
    if name in MAP_TYPES:
        gp = Type("gpointer", is_fundamental=True)
        return MapType(inner[0] if inner else gp, inner[1] if len(inner) > 1 else gp, ctype)
    if name is None:
        return Type(ctype=ctype, is_fundamental=True)
    if "." not in name and name in FUNDAMENTALS:
        return Type(name, is_fundamental=True, ctype=ctype)
    t = _ref(name, ns)
    t.ctype = ctype
    return t


def _target(el, ns):
    for child in el:
        if child.tag in (CORE + "type", CORE + "array", CORE + "varargs"):
            return _parse_type(child, ns)
    return None


# -- namespace / repository ----------------------------------------------------

class Namespace:
    def __init__(self, el, repo):
        self.repo = repo
        self.name = el.get("name")
        self.version = el.get("version")
        prefixes = el.get(C + "identifier-prefixes") or el.get(C + "prefix") or ""
        self.identifier_prefix = [p for p in prefixes.split(",") if p]
        self.nodes = {k: [] for k in (
            "class", "interface", "record", "union", "enumeration", "bitfield", "callback",
            "alias", "function", "function-macro", "constant", "docsection")}
        kinds = {
            "class": Class, "interface": Interface, "record": Record, "union": Union,
            "callback": Callback, "alias": Alias, "function": Function,
            "function-macro": FunctionMacro, "constant": Constant, "docsection": DocSection,
            "bitfield": BitField,
        }
        self.error_domains = []
        for child in el:
            kind = child.tag.replace(CORE, "")
            if kind == "enumeration":
                if child.get(GLIB + "error-domain"):
                    self.error_domains.append(ErrorDomain(child, self))
                else:
                    self.nodes[kind].append(Enumeration(child, self))
            elif kind in kinds and child.tag.startswith(CORE):
                self.nodes[kind].append(kinds[kind](child, self))
        self._index = {n.name: n for k in ("class", "interface", "record") for n in self.nodes[k]}
        self._types = dict(self._index)
        for k in ("enumeration", "bitfield", "error-domain", "callback", "alias", "union"):
            for n in self.nodes.get(k, ()):
                self._types.setdefault(n.name, n)

    def get_classes(self):
        return self.nodes["class"]

    def get_interfaces(self):
        return self.nodes["interface"]

    def get_records(self):
        return self.nodes["record"]

    def get_unions(self):
        return self.nodes["union"]

    def get_boxeds(self):
        return []

    def get_enumerations(self):
        return self.nodes["enumeration"]

    def get_error_domains(self):
        return self.error_domains

    def get_bitfields(self):
        return self.nodes["bitfield"]

    def get_callbacks(self):
        return self.nodes["callback"]

    def get_aliases(self):
        return self.nodes["alias"]

    def get_functions(self):
        return self.nodes["function"]

    def get_effective_function_macros(self):
        return self.nodes["function-macro"]

    def get_docsections(self):
        return self.nodes["docsection"]

    def get_constants(self):
        return self.nodes["constant"]

    def find_record(self, name):
        n = self._index.get(name)
        return n if isinstance(n, Record) else None

    def find_type(self, name):
        return self._types.get(name)


class Repository:
    def __init__(self, search_paths):
        self.search_paths = list(search_paths)
        self.namespaces = {}
        self.namespace = None

    def _find_file(self, name, version):
        pattern = "%s-%s.gir" % (name, version) if version else "%s-*.gir" % name
        for d in self.search_paths:
            hits = sorted(glob.glob(os.path.join(d, pattern)))
            if hits:
                return hits[-1]
        raise GirError("could not find GIR dependency %s%s" % (name, "-" + version if version else ""))

    def load(self, path):
        root = ET.parse(path).getroot()
        el = root.find(CORE + "namespace")
        if el is None:
            raise GirError("%s: no <namespace> element" % path)
        ns = Namespace(el, self)
        ns.includes = [(i.get("name"), i.get("version")) for i in root.findall(CORE + "include")]
        self.namespaces[ns.name] = ns
        return ns

    def get(self, name, version=None):
        if name not in self.namespaces:
            self.load(self._find_file(name, version))
        return self.namespaces[name]

    def resolve_ancestors(self, ns):
        """Fill Class.ancestors (nearest first) using dependency GIRs."""
        versions = dict(getattr(ns, "includes", []))
        for cls in ns.get_classes():
            chain, seen = [], set()
            cur_ns, cur = ns, cls
            while cur is not None and cur.parent:
                parent = _ref(cur.parent, cur_ns)
                key = parent.fqtn
                if key in seen:
                    break
                seen.add(key)
                chain.append(parent)
                try:
                    cur_ns = ns if parent.namespace == ns.name else self.get(
                        parent.namespace, versions.get(parent.namespace))
                except GirError:
                    break
                cur = cur_ns.find_type(parent.name)
                if not isinstance(cur, Class):
                    break
            cls.ancestors = chain


def load_gir(path, search_paths=()):
    repo = Repository(search_paths)
    ns = repo.load(path)
    repo.namespace = ns
    repo.resolve_ancestors(ns)
    return repo
