"""mosaic's tree is public: its documents, examples, test data, fixtures and comments use made-up or
neutral subjects (birch, alder, leaf curl …), never names from the author's own research, the
author's name outside the credit (licence, citation), the folders of the author's computer, or the
older figure names. The colour themes' names (Crops: Pistachio, Walnut, Alfalfa) are the exception.
The shared library's copy (mosaic/_labapp) is checked too, with what it may carry: the journal
files' maintainer (credit), the UC Davis dissertation template (a feature: that university's own
public template) and the old bioRxiv journal id in labapp's table of renamed ids."""
import os
import re
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Names from the author's research, older figure names and the author's own folders
PRIVATE = re.compile(r"pistachio|pistacia|bushy.?top|leaf mass|\bucb|pbts|juglans|walnut|alfalfa|monroe|chromoanagenesis"
                     r"|aneuploid|main_figures|field.and.physiology|split.?reads|chr1_depth|~/Projects|GM-Davis|UC Davis", re.I)
THEME = re.compile(r"theme|Crops|Lab notebook|\"(pistachio|walnut|alfalfa)\": dict", re.I)   # (a colour theme's name)
# The author by name: only as credit (the GitHub account in addresses and the app's id is matthewwdavis)
NAME = re.compile(r"matthew(?!wdavis)|(?<!matthew\w)davis", re.I)
CREDIT_FILES = {"LICENSE", "LICENSE-docs", "CITATION.cff", "mosaic/data/CITATION.cff", ".zenodo.json", "tests/test_citation.py"}
CREDIT = re.compile(r"Davis, M\.|Davis_mosaic|Davis, Matthew")   # (the citation, as the README and Cite mosaic… give it)
SKIP_PREFIX = ()
SKIP = {
    "tests/test_public_words.py",
}
# What the shared library's copy may carry (mosaic/_labapp only): a journal file's maintainer, the
# UC Davis dissertation template (its own file, and the lines naming it), and the old bioRxiv id in
# journallibrary's table of renamed ids
LABAPP = "mosaic/_labapp/"
LABAPP_FILES = {"mosaic/_labapp/builtin_journals/ucdavis_dissertation.json"}
LABAPP_LINE = re.compile(r'^\s*"name": "Matthew Davis",?\s*$|ucdavis_dissertation|"UC Davis Dissertation \(PhD\)"'
                         r'|^\s*"biorxiv_monroe": "biorxiv_house",')


def allowed_in_labapp(rel, line):
    return rel.startswith(LABAPP) and (rel in LABAPP_FILES or bool(LABAPP_LINE.search(line)))


def tracked():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [p for p in out.decode().split("\0") if p and p not in SKIP and not p.startswith(SKIP_PREFIX)]


def lines_of(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            return fh.read().splitlines()
    except (UnicodeDecodeError, OSError):   # (pictures, fonts, compressed files)
        return []


def test_no_private_research_names_in_the_public_tree():
    found = []
    for rel in tracked():
        for n, line in enumerate(lines_of(rel), 1):
            if PRIVATE.search(line) and not THEME.search(line) and not allowed_in_labapp(rel, line):
                found.append(f"{rel}:{n}: {line.strip()[:120]}")
    assert not found, "names from the author's research in public files:\n" + "\n".join(found)


def test_the_authors_name_only_as_credit():
    found = []
    for rel in tracked():
        if rel in CREDIT_FILES:
            continue
        for n, line in enumerate(lines_of(rel), 1):
            if NAME.search(line) and not CREDIT.search(line) and not allowed_in_labapp(rel, line):
                found.append(f"{rel}:{n}: {line.strip()[:120]}")
    assert not found, "the author named outside the credit:\n" + "\n".join(found)


def test_the_checks_catch_what_they_are_for():
    assert PRIVATE.search("main_figures_v4.mff") and PRIVATE.search("Fig_1_field_and_physiology.png")
    assert PRIVATE.search("~/Projects/mosaic") and PRIVATE.search("a bushy top tree")
    assert not PRIVATE.search("birch_figures_v4_01_Fig_1_birch_and_alder.png")
    assert THEME.search('    "walnut": dict(guide="#d85e72")') and not THEME.search("walnut leaves")
    assert NAME.search("Matthew's choice") and NAME.search("on GM-Davis-MBP")
    assert not NAME.search("https://github.com/matthewwdavis/mosaic") and not NAME.search("io.github.matthewwdavis.mosaic")
    assert allowed_in_labapp("mosaic/_labapp/builtin_journals/nature.json", '   "name": "Matthew Davis",')
    assert not allowed_in_labapp("mosaic/_labapp/builtin_journals/nature.json", '"note": "Matthew Davis chose this"')
    assert not allowed_in_labapp("mosaic/canvas.py", '   "name": "Matthew Davis",')
    assert not allowed_in_labapp("mosaic/_labapp/web/workprogress.js", 'work.finish("Added main_figures.mff")')
