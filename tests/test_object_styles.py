"""Object styles' aspects: what a style sets (objectstyles.js, run in Node), and their place in the
document file."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

from mosaic import docfile, model

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _node():
    node = shutil.which("node") or os.path.join(os.path.dirname(sys.executable), "node")
    return node if os.path.isfile(node) else None


def _checks():
    node = _node()
    if not node:
        return None
    # (a file:// address: Node takes a Windows path's drive letter, D:, for an address's scheme)
    module = pathlib.Path(ROOT, "mosaic", "ui", "js", "objectstyles.js").as_uri()
    out = subprocess.run([node, os.path.join(HERE, "object_styles_checks.mjs"), module], capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    return json.loads(out)


def test_aspects_in_node():
    got = _checks()
    if got is None:
        pytest.skip("no Node here")
    failed = {k: v for k, v in got.items() if v is not True}
    assert len(got) >= 20 and not failed, failed


def _doc_with_styles(styles):
    doc = model.new_document("Styles")
    line = {"id": "l1", "type": "line", "points": [[0, 0], [20, 0]], "object_style": "os1",
            "stroke": {"color": "#ff0000", "width": 2, "dash": "solid", "cap": "round", "join": "round", "opacity": 1},
            "arrow_start": None, "arrow_end": None}
    doc["pages"][0]["items"].append(line)
    doc["object_styles"] = styles
    return doc


def test_aspects_saved_and_reopened(tmp_path):
    styles = [{"id": "os1", "name": "Wide", "stroke": {"color": "#ff0000", "width": 2}, "outline": None,
               "arrow_start": None, "arrow_end": None, "aspects": ["line_width", "line_dash"]}]
    path = str(tmp_path / "styles.mff")
    docfile.save(_doc_with_styles(styles), path)
    again = docfile.load(path)
    assert again["object_styles"] == styles
    assert again["pages"][0]["items"][0]["object_style"] == "os1"


def test_old_styles_open_as_they_were(tmp_path):
    # A style from before aspects has none: it sets everything, and the file needs nothing new
    styles = [{"id": "os1", "name": "Old", "stroke": {"color": "#ff0000", "width": 2}, "outline": None,
               "arrow_start": None, "arrow_end": None}]
    path = str(tmp_path / "old.mff")
    docfile.save(_doc_with_styles(styles), path)
    again = docfile.load(path)
    assert again["object_styles"] == styles and "aspects" not in again["object_styles"][0]
    assert again["mosaic"] == model.FORMAT_VERSION == 1   # (no new format version: older mosaics open it)
