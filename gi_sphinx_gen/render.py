"""Rendering of pages as MyST using the Sphinx GObject domain."""

from .markdown import directive, field

GLIB_NS = "{http://www.gtk.org/introspection/glib/1.0}"


def split_doc(text):
    """Split a description at its first heading (ignoring fenced code)."""
    fenced = False
    offset = 0
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("#"):
            return text[:offset].strip(), text[offset:].strip()
        offset += len(line)
    return text.strip(), ""


def doc_text(doc):
    return doc.content.strip() if doc is not None and doc.content else ""


class Renderer:
    def __init__(self, ctx, owners):
        self.ctx = ctx
        self.ns = ctx.ns
        self.owners = owners
        self.lead_node = None  # main type of the page: its doc sections follow its directive
        self.lead_rest = ""

    # -- generic ----------------------------------------------------------

    def info_options(self, node, cname=None, extra=()):
        """Common directive options: C name, availability, deprecation."""
        opts = list(extra)
        ann = self.object_annotations(node)
        if ann:
            opts.append(("annotations", " ".join(ann)))
        if cname:
            opts.insert(0, ("c-name", cname))
        elif cname == "":
            opts.insert(0, ("no-c-name", ""))
        if node.available_since:
            opts.append(("since", node.available_since))
        if node.deprecated:
            opts.append(("deprecated", node.deprecated_since[0]))
        return opts

    def body(self, node, *extra, placeholder=False):
        doc = split_doc(doc_text(node.doc))[0] if node is self.lead_node else doc_text(node.doc)
        if not doc and placeholder:
            doc = "_No description available_"
        parts = [doc]
        if node.deprecated and node.deprecated_since[1]:
            parts.append("**Deprecated:** %s" % node.deprecated_since[1])
        if node.stability:
            parts.append("**Stability:** %s" % node.stability)
        parts.extend(extra)
        return "\n\n".join(p for p in parts if p)

    def section(self, title, content, level=3):
        if not content.strip():
            return ""
        return "%s %s\n\n%s\n" % ("#" * level, title, content)

    def qualified(self, ref):
        return ref.fqtn

    # -- annotations -------------------------------------------------------

    def type_annotations(self, fn, t):
        ast = self.ctx.ast
        out = []
        if isinstance(t, ast.ArrayType):
            args = []
            if t.length is not None and 0 <= t.length < len(fn.parameters):
                args.append("length=%s" % fn.parameters[t.length].name)
            if t.fixed_size is not None:
                args.append("fixed-size=%d" % t.fixed_size)
            if t.zero_terminated is False and t.length is None and t.fixed_size is None:
                args.append("zero-terminated=0")
            if args:
                out.append("(array %s)" % " ".join(args))
        elif isinstance(t, ast.ListType):
            out.append("(element-type %s)" % self.type_name(t.value_type))
        elif isinstance(t, ast.MapType):
            out.append("(element-type %s %s)" % (self.type_name(t.key_type),
                                                  self.type_name(t.value_type)))
        return out

    def type_name(self, t):
        ast = self.ctx.ast
        if isinstance(t, (ast.ArrayType, ast.ListType, ast.MapType)):
            return self.ctx.c_type(t)
        if t is None:
            return "gpointer"
        return t.fqtn if t.namespace and not t.is_fundamental else (t.name or self.ctx.c_type(t))

    def param_annotations(self, fn, p, is_return=False):
        """GI annotations of a parameter or return value, as gtk-doc writes them."""
        out = []
        if p.skip:
            out.append("(skip)")
        if p.direction == "inout":
            out.append("(inout)")
        elif p.direction == "out":
            out.append("(out caller-allocates)" if p.caller_allocates else "(out)")
        if p.transfer and (p.transfer != "none" or "*" in (self.ctx.c_type(p.target))):
            out.append("(transfer %s)" % p.transfer)
        if p.nullable:
            out.append("(nullable)")
        if p.optional:
            out.append("(optional)")
        if p.scope:
            out.append("(scope %s)" % p.scope)
        params = fn.parameters
        for attr, name in (("closure", "closure"), ("destroy", "destroy")):
            idx = getattr(p, attr)
            if idx is not None and 0 <= idx < len(params) and not is_return:
                out.append("(%s %s)" % (name, params[idx].name))
        out.extend(self.type_annotations(fn, p.target))
        return out

    def object_annotations(self, node):
        a = node.attrs
        out = []
        for attr, name in (("glib:async-func", "async-func"), ("glib:sync-func", "sync-func"),
                           ("glib:finish-func", "finish-func"), ("setter", "setter"),
                           ("getter", "getter"), ("glib:ref-func", "ref-func"),
                           ("glib:unref-func", "unref-func"),
                           ("glib:get-value-func", "get-value-func"),
                           ("glib:set-value-func", "set-value-func"),
                           ("copy-function", "copy-func"), ("free-function", "free-func")):
            key = GLIB_NS + attr[5:] if attr.startswith("glib:") else attr
            if name in ("getter", "setter") and type(node).__name__ == "Property":
                continue  # emitted as :getter:/:setter: options
            if a.get(key):
                out.append("(%s %s)" % (name, a[key]))
        if a.get("foreign") == "1":
            out.append("(foreign)")
        return out

    # -- callables --------------------------------------------------------

    def c_fields(self, fn):
        lines = []
        for p in fn.parameters:
            if not p.name:
                continue
            text = doc_text(p.doc)
            ann = " ".join(self.param_annotations(fn, p))
            if ann:
                text = "%s: %s" % (ann, text) if text else ann
            if text:
                lines.append(field("param %s" % p.name, text))
        rv = fn.return_value
        if rv is not None:
            text = doc_text(rv.doc)
            ann = " ".join(self.param_annotations(fn, rv, True)) if not isinstance(
                rv.target, self.ctx.ast.VoidType) else ""
            if ann:
                text = "%s: %s" % (ann, text) if text else ann
            if text:
                lines.append(field("returns", text))
        return "\n".join(lines)

    def render_callable(self, role, fn, name, instance=True, c_name=None):
        sig = self.ctx.c_signature(fn, name, instance)
        opts = self.info_options(fn, c_name if c_name is not None else fn.identifier)
        return directive("gobject:" + role, sig, opts, self.body(fn, self.c_fields(fn)))

    def render_signal(self, signal, owner):
        sig = self.ctx.c_signature(signal, "%s::%s" % (owner, signal.name), False)
        return directive("gobject:signal", sig, self.info_options(signal),
                         self.body(signal, self.c_fields(signal)))

    def render_property(self, prop, owner):
        flags = [n for n, v in (("readable", prop.readable), ("writable", prop.writable),
                                ("construct", prop.construct),
                                ("construct-only", prop.construct_only)) if v]
        opts = [("type", self.ctx.c_type(prop.target)), ("flags", ", ".join(flags))]
        base = prop.name.replace("-", "_")
        usual = {"getter": ("get_" + base, "is_" + base), "setter": ("set_" + base,)}
        opts += [(o, prop.attrs[o]) for o in ("getter", "setter")
                 if prop.attrs.get(o) and prop.attrs[o] not in usual[o]]
        return directive("gobject:property", "%s:%s" % (owner, prop.name),
                         self.info_options(prop, extra=opts), self.body(prop))

    # -- types ------------------------------------------------------------

    def render_fields(self, node):
        """Struct fields, nested in the struct so that they are scoped to it."""
        ctx = self.ctx
        out = []
        for f in node.fields:
            if f.private or not f.name:
                continue
            if isinstance(f.target, ctx.ast.Callback):
                sig, opts = ctx.c_signature(f.target, "(*%s)" % f.name, False), []
            else:
                sig, opts = f.name, [("type", ctx.c_type(f.target))]
            out.append(directive("gobject:field", sig, self.info_options(f, extra=opts),
                                 self.body(f, placeholder=True)))
        return "".join(out)

    def container_role(self, node):
        kind = type(node).__name__
        if kind == "Class":
            return "class"
        if kind == "Interface":
            return "interface"
        if kind == "BitField":
            return "flags"
        if kind == "ErrorDomain":
            return "error"
        if kind == "Enumeration":
            return "enum"
        if kind == "Record" and node.get_type:
            return "boxed"
        return "struct"

    def container_options(self, node):
        extra = []
        parents = [a for a in getattr(node, "ancestors", [])[:1]]
        prereq = getattr(node, "prerequisite", None)
        if parents:
            extra.append(("parent", self.qualified(parents[0])))
        elif prereq:
            extra.append(("parent", self.qualified(prereq)))
        if getattr(node, "final", False):
            extra.append(("final", ""))
        ifaces = getattr(node, "implements", [])
        if ifaces:
            extra.append(("implements", ", ".join(self.qualified(i) for i in ifaces)))
        struct = getattr(node, "type_struct", None)
        if struct:
            extra.append(("class-struct", struct))
        owner = self.owners.get(node.name)
        if owner:
            extra.append(("instance-struct", owner))
        return self.info_options(node, node.ctype, extra)

    def render_type(self, node, level=2):
        kind = type(node).__name__
        name = node.name
        out = ["%s %s\n" % ("#" * level, node.ctype or name)]
        sub = level + 1
        if node is self.lead_node:
            out = []
            sub = level

        if kind == "Callback":
            sig = self.ctx.c_signature(node, name, False)
            out.append(directive("gobject:callback", sig,
                                 self.info_options(node, node.ctype),
                                 self.body(node, self.c_fields(node))))
            return "\n".join(out)
        if kind == "Alias":
            out.append(directive("gobject:struct", name, self.info_options(node, node.ctype),
                                 self.body(node, "Alias of `%s`." % self.ctx.c_type(node.target))))
            return "\n".join(out)

        role = self.container_role(node)
        if role in ("enum", "flags", "error"):
            return "\n".join(out) + "\n" + self.render_enum(node, role, sub)

        fields = self.render_fields(node)
        out.append(directive("gobject:" + role, name, self.container_options(node),
                             "\n\n".join(b for b in (self.body(node), fields) if b)))
        if node is self.lead_node and self.lead_rest:
            out.append(self.lead_rest + "\n")
        out.append(self.render_members(node, name, sub))
        struct = self.ns.find_record(node.type_struct) if getattr(node, "type_struct", None) else None
        if struct is not None:
            out.append(self.render_class_struct(struct, sub))
        return "\n".join(o for o in out if o)

    def render_members(self, node, owner, level):
        def calls(role, funcs, instance):
            return "\n".join(self.render_callable(role, f, "%s.%s" % (owner, f.name), instance)
                             for f in funcs)

        out = [
            self.section("Constructors", calls("constructor", node.constructors, False), level),
            self.section("Methods", calls("method", node.methods, True), level),
            self.section("Functions", calls("classmethod" if type(node).__name__ == "Class"
                                            else "function", node.functions, False), level),
            self.section("Virtual methods", "\n".join(
                self.render_callable("virtualmethod", f, "%s.%s" % (owner, f.name), True, "")
                for f in node.virtual_methods), level),
            self.section("Properties", "".join(
                self.render_property(p, owner) for p in node.properties.values()), level),
            self.section("Signals", "\n".join(
                self.render_signal(s, owner) for s in node.signals.values()), level),
        ]
        return "".join(out)

    def render_class_struct(self, struct, level):
        opts = self.info_options(struct, struct.ctype)
        body = "\n\n".join(b for b in (self.body(struct), self.render_fields(struct)) if b)
        return "%s Class structure\n\n%s" % (
            "#" * level, directive("gobject:struct", struct.name, opts, body))

    def render_enum(self, node, role, level):
        opts = self.info_options(node, node.ctype)
        funcs = list(node.functions)
        if role == "error":
            quark = next((f for f in funcs if f.name == "quark" and f.identifier), None)
            if quark is not None:
                funcs.remove(quark)
                opts.append(("quark", quark.identifier))
            opts.append(("domain", node.domain))
        members = "".join(
            directive("gobject:member", "%s = %s" % (m.name.upper(), m.value),
                      self.info_options(m, m.identifier), self.body(m, placeholder=True))
            for m in node.members)
        out = [directive("gobject:" + role, node.name, opts,
                         "\n\n".join(b for b in (self.body(node), members) if b))]
        text = "\n".join(self.render_callable("function", f, "%s.%s" % (node.name, f.name), False)
                         for f in funcs)
        out.append(self.section("Functions", text, level))
        return "\n".join(o for o in out if o)

    # -- free symbols ------------------------------------------------------

    def render_functions(self, funcs):
        return "\n".join(self.render_callable("function", f, f.name, False) for f in funcs)

    def render_constants(self, consts):
        return "".join(
            directive("gobject:constant",
                      "%s = %s" % (c.name, c.value) if c.value is not None else c.name,
                      self.info_options(c, c.identifier or c.name,
                                        [("type", self.ctx.c_type(c.target))]),
                      self.body(c))
            for c in consts)

    def render_macros(self, macros):
        out = []
        for m in macros:
            ident = m.identifier or m.name
            args = ", ".join(p.name for p in m.parameters if p.name)
            sig = "%s(%s)" % (ident, args) if m.parameters else ident
            fields = "\n".join(field("param %s" % p.name, doc_text(p.doc))
                               for p in m.parameters if doc_text(p.doc) and p.name)
            out.append(directive("gobject:constant", sig, self.info_options(m, ident),
                                 self.body(m, fields)))
        return "\n".join(out)

    # -- page --------------------------------------------------------------

    def render_page(self, pg):
        parts = [directive("gobject:namespace", self.ns.name)]
        if not getattr(pg.section, "has_heading", False):
            parts.append("# %s\n" % (pg.main.ctype if pg.main and pg.main.ctype else pg.title))
        main = pg.main
        if pg.section is not None and doc_text(pg.section.doc):
            parts.append(doc_text(pg.section.doc) + "\n")
        self.lead_node = main if main and self.container_role(main) not in (
            "enum", "flags", "error") else None
        self.lead_rest = split_doc(doc_text(main.doc))[1] if self.lead_node else ""
        enums = [t for t in pg.types if t is not main and self.container_role(t) in
                 ("enum", "flags", "error") and type(t).__name__ != "Callback"]
        for t in pg.types:
            if t not in enums:
                parts.append(self.render_type(t, 2))
        if enums:
            parts.append("## Enumerations\n")
            parts.extend(self.render_type(t, 3) for t in enums)
        if pg.functions:
            parts.append(self.section("Functions", self.render_functions(pg.functions), 2))
        if pg.constants:
            parts.append(self.section("Constants", self.render_constants(pg.constants), 2))
        if pg.macros:
            parts.append(self.section("Macros", self.render_macros(pg.macros), 2))
        return "\n".join(parts).rstrip("\n") + "\n"
