"""C type formatting and callable signatures."""

from .gir import GirError



class Context:
    def __init__(self, ast, repo, ns):
        self.ast = ast
        self.repo = repo
        self.ns = ns

    def c_type(self, t, fallback="void"):
        if t is None:
            return fallback
        ct = getattr(t, "ctype", None)
        if ct:
            return ct
        if isinstance(t, self.ast.VarArgs):
            return "..."
        if isinstance(t, self.ast.ArrayType):
            return self.c_type(t.value_type) + "*"
        name = getattr(t, "name", None)
        if not name:
            return fallback
        node = self.resolve(t)
        if node is not None and node.ctype:
            star = type(node).__name__ in ("Class", "Interface", "Record", "Union")
            return node.ctype + ("*" if star else "")
        return {"utf8": "gchar*", "filename": "gchar*", "none": "void"}.get(name, name.split(".")[-1])

    def resolve(self, t):
        ns_name, name = getattr(t, "namespace", None), t.name
        if "." in name:
            ns_name, name = name.split(".", 1)
        try:
            ns = self.repo.get(ns_name)
        except GirError:
            return None
        return ns.find_type(name)

    def ctype_of(self, ref):
        """C type name of a Type reference to a (possibly external) namespace type."""
        ns = self.repo.namespaces.get(ref.namespace)
        node = ns.find_type(ref.name) if ns is not None else None
        return (node.ctype if node is not None else None) or ref.name

    def c_signature(self, callable_, symbol, instance=True):
        params = []
        ip = getattr(callable_, "instance_param", None)
        if instance and ip is not None:
            params.append("%s %s" % (self.c_type(ip.target), ip.name or "self"))
        for p in callable_.parameters:
            if isinstance(p.target, self.ast.VarArgs):
                params.append("...")
            else:
                params.append("%s %s" % (self.c_type(p.target), p.name or "arg"))
        if callable_.throws:
            params.append("GError **error")
        rv = callable_.return_value
        ret = self.c_type(rv.target) if rv is not None else "void"
        return "%s %s(%s)" % (ret, symbol, ", ".join(params) or "void")
