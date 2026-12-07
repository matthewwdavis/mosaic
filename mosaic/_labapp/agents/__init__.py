"""Optional agent support for the suite's apps (archive first; prose and mosaic later).

Everything here is optional. An app that uses it keeps one switch (its settings' "agents", off by
default) and, while it is off, shows nothing agent-related, listens for nothing, sends nothing and
imports none of the optional packages (anthropic). Nothing in this package imports them at module
level either: `assistant` imports the provider's package only when a request is sent.

    permissions   the person's choices: the switch, what agents may change (off / propose / apply with
                  Undo), what they may read (details / also notes and labels / also PDF text), and the
                  stricter rules for shared libraries and unpublished work (Policy, Refused)
    proposals     proposals: named sets of suggested changes kept on this computer beside the
                  document or library (not in its repository); waiting / applied / dismissed; ticks,
                  renames, what Apply should do
    activity      the activity list: what an agent read (counts and fields, never content) and changed
    keys          the person's own key for the built-in assistant, kept only in the system's
                  credential store (the app hands in its Keystore)
    assistant     the built-in assistant's provider-neutral client: providers, their models, a JSON
                  answer to a request with a schema, errors in plain words (Anthropic first)
    jobs          sending work in batches: progress, Stop, a failed batch said and the rest carried on
    mcpserver     the connection for an outside agent: a Model Context Protocol server over stdio,
                  for both protocol eras (per-request 2026-07-28 and the initialize handshake)
    connect       the lines a person pastes to connect Claude Code or Claude Desktop
    cli           the AI agents tab: a chat with the agent program on the person's computer (Claude Code,
                  Codex, Gemini CLI, a custom command), reached only through labapp.agentchat.Gate

How an app adopts it (archive is the worked example: archive/agent/, archive/app/api_agents.py,
ui-src/agents/):

1. Its settings get permissions.DEFAULTS (the switch off).
2. A command (`<app> agent-connection`) runs mcpserver.Server with the app's tools; each tool
   checks permissions.policy(...) and raises permissions.Refused with a plain reason. While the
   app runs, the command forwards each call over the app link (labapp.applink) so changes go
   through the app's own undo; while it doesn't, it reads the files itself, read-only.
3. The built-in assistant: keys.KeyKeeper for the key, assistant.make(...).ask_json(...) per
   batch inside jobs.Run, the answers turned into a proposals.Proposals entry.
4. Applying a proposal is one change in the app's own history (one Undo), its message saying which
   agent made it; activity.Activity records reads and changes.
"""
