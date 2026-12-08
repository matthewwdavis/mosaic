"""The Mac's own spelling checker (the one behind every Mac app's red underlines), as the apps ask
it: whether words are misspelled, its guesses for one, and the words the person taught it.

Moved here from prose's prose/app/macspell.py (the same answers, so prose can use this copy as it is):
check(), spelling() and learn() are prose's, with unlearn() and has_learned() beside them for an
app's Forget. AppKit wants the main thread: in an app's window everything goes there (on_main);
with no app running (a browser-mode server, a test) the call is made where it is, which the shared
spell checker allows for these questions."""
from __future__ import annotations


def _run(fn, timeout: float = 5.0):
    """fn on the main thread while the app runs, else here."""
    import AppKit
    app = AppKit.NSApp()   # (None until something makes the application object; never made here)
    if app is None or not app.isRunning():
        return fn()
    from . import on_main
    return on_main(fn, timeout)


def mac_language(language: str | None, available) -> str | None:
    """The Mac's name for a language: "en-US" -> "en_US" when the Mac lists it, else its base
    language ("en": the Mac lists its US English as plain "en"), else None (the Mac's own guess,
    which takes "Teh" for a word of some other language)."""
    lang = (language or "").replace("-", "_")
    if not lang:
        return None
    have = {str(x) for x in (available or [])}
    if lang in have:
        return lang
    base = lang.split("_")[0]
    return base if base in have else None


def spelling(word: str, language: str | None = None) -> dict:
    """{"misspelled": bool, "guesses": [...]} for one word, in the document's English (language as
    check() takes it)."""
    import AppKit

    def check_word():
        sc = AppKit.NSSpellChecker.sharedSpellChecker()
        lang = mac_language(language, sc.availableLanguages())
        got = sc.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(word, 0, lang, False, 0, None)
        rng = got[0] if isinstance(got, tuple) else got
        if rng.length == 0:
            return {"misspelled": False, "guesses": []}
        guesses = sc.guessesForWordRange_inString_language_inSpellDocumentWithTag_(
            AppKit.NSMakeRange(0, len(word.encode("utf-16-le")) // 2), word, lang, 0) or []
        return {"misspelled": True, "guesses": [str(g) for g in guesses][:6]}
    return _run(check_word)


def check(texts: list[str], language: str | None = None) -> list[list[list[int]]]:
    """The misspelled words in each text, as the Mac's checker sees them (its dictionary, and the
    words you've taught your Mac): [[start, end], ...] for each text, in UTF-16 code units, as the
    editor counts a paragraph's characters. language: "en-US", "en-GB"... (its base language when
    the Mac hasn't that dictionary by name; the Mac's own guess only when it hasn't that either)."""
    import AppKit

    def run():
        sc = AppKit.NSSpellChecker.sharedSpellChecker()
        lang = mac_language(language, sc.availableLanguages())
        out = []
        for text in texts:
            found, start = [], 0
            size = len(text.encode("utf-16-le")) // 2
            while start < size:
                got = sc.checkSpellingOfString_startingAt_language_wrap_inSpellDocumentWithTag_wordCount_(text, start, lang, False, 0, None)
                rng = got[0] if isinstance(got, tuple) else got
                if rng.length == 0 or rng.location < start:
                    break
                found.append([int(rng.location), int(rng.location + rng.length)])
                start = rng.location + rng.length
            out.append(found)
        return out
    return _run(run, timeout=30.0)


def learn(word: str) -> bool:
    """Add a word to the user's dictionary (for every app, as Learn Spelling does in Mac apps)."""
    import AppKit
    return bool(_run(lambda: AppKit.NSSpellChecker.sharedSpellChecker().learnWord_(word) or True))


def unlearn(word: str) -> bool:
    """Take a word the person taught back out of the user's dictionary (if it's there)."""
    import AppKit

    def run():
        sc = AppKit.NSSpellChecker.sharedSpellChecker()
        if sc.hasLearnedWord_(word):
            sc.unlearnWord_(word)
            return True
        return False
    return bool(_run(run))


def has_learned(word: str) -> bool:
    import AppKit
    return bool(_run(lambda: AppKit.NSSpellChecker.sharedSpellChecker().hasLearnedWord_(word)))
