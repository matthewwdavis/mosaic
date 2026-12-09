"""The AI agents tab's chat with an agent program the person already has (optional, off by default).

The person's own installed command-line agent (Claude Code, Codex, Gemini CLI, or any command they
name in Settings) is run in the background, in the open document's folder, with their own sign-in;
its replies are shown as a chat. The app stores no key for this and sends nothing itself: the
agent program does its own talking.

    find        where each program is: an override from Settings, the PATH, the login shell's PATH
                (an app opened from the Dock or Finder has almost none), then the usual folders
    levels      the four permission levels in plain words, and each provider's own flags per level
                (with what a provider can't do in the app, said plainly)
    providers   claude, codex, gemini, custom: the command line for a turn, its output read into
                the panel's events, and an answer to a permission question where the program asks
    session     one conversation: a turn's program in the background, its events for polling,
                questions waiting for Allow/Deny, Stop (the whole process group)
    service     ChatService.handle(action, payload), the RPC surface the app's page calls

Nothing imports this package until the person has switched agent features on: an app reaches it
only through labapp.agentchat.Gate, which imports it on the first call made while the switch is on.
"""
