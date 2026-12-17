"""Markdown content files merged into the generated pages."""

import glob
import os


class Doc:
    def __init__(self, content):
        self.content = content


class ContentFile:
    """Standalone markdown file, passed through verbatim."""

    def __init__(self, path):
        self.name = os.path.splitext(os.path.basename(path))[0]
        with open(path, encoding="utf-8") as fh:
            self.doc = Doc(fh.read())
        self.heading = _leading_heading(self.doc.content)
        self.has_heading = self.heading is not None


def _leading_heading(text):
    """Title of a leading `# Heading`, skipping blank and `Key: value` metadata lines."""
    for line in text.splitlines():
        key, sep, _ = line.partition(": ")
        if not line.strip() or (sep and key.replace("-", "").isalnum()):
            continue
        return line[2:].strip() if line.startswith("# ") else None
    return None


def load_content_dir(path):
    return [ContentFile(p) for p in sorted(glob.glob(os.path.join(path, "*.md")))]
