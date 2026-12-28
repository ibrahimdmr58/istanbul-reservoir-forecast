"""Every text on the page exists in Turkish and in English."""
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

DEMO = Path(__file__).parents[1] / "demo"


class FixedTexts(HTMLParser):
    """Collects the texts and labels that have no English version."""

    VOID = {"meta", "link", "base", "input", "br", "path", "circle"}

    def __init__(self):
        super().__init__()
        self.open, self.missing, self.translated = [], [], 0

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if "aria-label" in attributes and not attributes.get("data-label-en"):
            self.missing.append(attributes["aria-label"])
        if tag not in self.VOID:
            self.open.append((tag, attributes))

    def handle_startendtag(self, tag, attributes):
        pass

    def handle_endtag(self, tag):
        assert self.open.pop()[0] == tag

    def handle_data(self, data):
        if not re.search(r"[^\W\d_]{2}", data) or any(tag in ("script", "title") for tag, _ in self.open):
            return
        tag, attributes = self.open[-1]
        if attributes.get("data-en"):
            self.translated += 1
        elif tag != "a" and attributes.get("id") != "language" and data.strip() != "(CC BY 4.0).":
            self.missing.append(data.strip())


def test_fixed_texts_have_an_english_version():
    page = FixedTexts()
    page.feed((DEMO / "index.html").read_text("utf-8"))
    assert page.missing == [] and page.translated > 40


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_written_texts_match_in_both_languages():
    script = Path(__file__).with_name("page_texts.js")
    run = subprocess.run(["node", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    shapes = json.loads(run.stdout)
    assert shapes["tr"] == shapes["en"] and len(shapes["tr"]) > 40


def test_app_uses_only_texts_that_exist():
    app = (DEMO / "app.js").read_text("utf-8")
    texts = (DEMO / "texts.js").read_text("utf-8")
    used = set(re.findall(r"\btext\.(\w+)", app))
    assert used and not [name for name in used if len(re.findall(rf"\b{name}:", texts)) < 2]
