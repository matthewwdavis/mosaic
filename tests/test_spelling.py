"""Spelling: mosaic's side of labapp's shared checker (_labapp/spelling.py; the page's side is the
self-test's spelling part, selftest_spelling.js)."""
import os

import pytest

from mosaic.app.api import Api


@pytest.fixture
def words_only(monkeypatch, tmp_path):
    """The word list (as on Windows and Linux), a learned-words file of the test's own"""
    monkeypatch.setenv("MOSAIC_HOME", str(tmp_path))
    monkeypatch.setenv("MOSAIC_SPELLING", "words")
    return tmp_path


def test_settings_default_on_in_us_english():
    prefs = Api().prefs_get()
    assert prefs["spelling"] is True
    assert prefs["spelling_language"] == "en-US"


def test_the_page_asks_through_one_method(words_only):
    api = Api()
    info = api.spellcheck("info")
    assert info["backend"] == "words"
    assert info["store"] == os.path.join(str(words_only), "spelling", "learned-words.txt")
    assert api.spellcheck("check", {"texts": ["We recieve teh colour"], "language": "en-US"}) == [[[3, 10], [11, 14], [15, 21]]]
    assert api.spellcheck("check", {"texts": ["We recieve teh colour"], "language": "en-GB"}) == [[[3, 10], [11, 14]]]
    assert "receive" in api.spellcheck("suggest", {"word": "recieve", "language": "en-US"})["guesses"]
    with pytest.raises(ValueError):
        api.spellcheck("delete everything")


def test_learned_words_kept_in_the_shared_file(words_only):
    api = Api()
    assert api.spellcheck("learn", {"word": "Zorbleflux"}) == ["Zorbleflux"]
    path = words_only / "spelling" / "learned-words.txt"
    assert path.read_text(encoding="utf-8").split() == ["Zorbleflux"]
    # (another window, or prose, reading the same file)
    assert Api().spellcheck("check", {"texts": ["Zorbleflux"], "language": "en-US"}) == [[]]
    assert api.spellcheck("forget", {"word": "Zorbleflux"}) == []
    assert Api().spellcheck("check", {"texts": ["Zorbleflux"], "language": "en-US"}) == [[[0, 10]]]


def test_tests_never_teach_the_macs_own_dictionary(words_only):
    # Under MOSAIC_HOME (tests, the self-test) learned words stay in its own file
    assert Api()._spelling_options()["teach_system"] is False


def test_the_options_hook_is_not_callable_from_the_page():
    # (pywebview and the server expose public methods only)
    assert not hasattr(Api, "spelling_options")
    assert hasattr(Api, "_spelling_options")


def test_the_word_list_and_its_notice_are_packaged():
    import mosaic
    here = os.path.join(os.path.dirname(mosaic.__file__), "_labapp", "dictionaries")
    assert os.path.getsize(os.path.join(here, "en.txt.gz")) > 100_000
    assert "Kevin Atkinson" in open(os.path.join(here, "SCOWL-LICENSE.txt"), encoding="utf-8").read()
