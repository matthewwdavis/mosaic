"""The person's own key for the built-in assistant, kept only in the system's credential store (the
Mac's Keychain, Windows' Credential Manager; elsewhere a file only this account can read), never in
settings, a library, a document, a synced repository, a log or a problem report.

The app hands in how it makes a store for a name (labapp.updates.Keystore after the app has
configured it, or a test double):

    keeper = KeyKeeper(lambda service: Keystore(service, "archive"), "archive", "anthropic")
    keeper.set("sk-ant-...")      kept
    keeper.has(); keeper.hint()   True, "…a1b2" (the last four characters, for the screen)
    keeper.get()                  the key, only when a request is about to be sent
    keeper.forget()
"""
from __future__ import annotations

from ..i18n import _


class KeyKeeper:
    def __init__(self, make_store, app: str, provider: str):
        self.service = f"{app} assistant key ({provider})"   # i18n-ignore (the credential's name: found by it)
        self._make = make_store

    @property
    def store(self):
        return self._make(self.service)

    def get(self) -> str | None:
        try:
            key = self.store.get()
        except Exception:   # noqa: BLE001 (no credential store to ask: no key)
            return None
        key = (key or "").strip()
        return key or None

    def has(self) -> bool:
        return bool(self.get())

    def hint(self) -> str | None:
        key = self.get()
        return f"…{key[-4:]}" if key and len(key) > 8 else (_("kept", ctx="key hint") if key else None)

    def set(self, key: str) -> None:
        key = "".join(str(key or "").split())
        if len(key) < 8:
            raise ValueError(_("That doesn't look like a key: paste the whole key"))
        self.store.set(key)

    def forget(self) -> None:
        try:
            self.store.delete()
        except Exception:   # noqa: BLE001 (nothing kept)
            pass


class MemoryStore:
    """A credential store for tests: secrets in a dict, never the system's."""
    kept: dict = {}

    def __init__(self, service: str):
        self.service = service

    def get(self):
        return MemoryStore.kept.get(self.service)

    def set(self, value: str) -> None:
        MemoryStore.kept[self.service] = value

    def delete(self) -> None:
        MemoryStore.kept.pop(self.service, None)
