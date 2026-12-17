"""MyST markdown building helpers."""

import re

def fence_for(body):
    longest = 2
    for m in re.finditer(r"^\s*(`{3,})", body, re.M):
        longest = max(longest, len(m.group(1)))
    return "`" * (longest + 1)


def directive(name, arg="", options=None, body=""):
    body = (body or "").strip("\n")
    fence = fence_for(body)
    head = "%s{%s}" % (fence, name)
    if arg:
        head += " " + arg
    lines = [head]
    for k, v in (options or []):
        lines.append(":%s: %s" % (k, v) if v else ":%s:" % k)
    if body:
        if options or body.lstrip().startswith(":"):
            lines.append("")
        lines.append(body)
    lines.append(fence)
    return "\n".join(lines) + "\n"


def indent(text, prefix="  "):
    return "\n".join(prefix + l if l.strip() else l for l in text.strip("\n").split("\n"))


def field(name, text):
    text = (text or "").strip()
    if not text:
        return ":%s:" % name
    first, _, rest = text.partition("\n")
    out = ":%s: %s" % (name, first)
    if rest:
        out += "\n" + indent(rest, "  ")
    return out
