# Flow.Launcher.Plugin.Beeper

Open a [Beeper Desktop](https://www.beeper.com) chat from [Flow Launcher](https://www.flowlauncher.com).

- `beeper sylva` lists the chats whose title (group or person) or a participant name matches.
- Enter opens the chat in Beeper. Tab autocompletes the chat title.
- Most recent chats first; unread counts and group members in the subtitle.

## Setup

1. Beeper > Settings > Developers: enable the Beeper Desktop API and create a token.
2. Flow settings > Plugins > Beeper: paste the token, or set it in the `BEEPER_API_TOKEN` user environment variable and restart Flow.

Python 3 standard library only. Self-check: `python main.py --selftest`.

## Update

Run `git pull` in the plugin folder, then restart Flow Launcher: Flow keeps the plugin running and loads new code only at startup.
Do not use Flow's "Reload Plugin Data": in Flow 2.1.4 it stops the plugins of this type until the next restart.

## License

[GPL-3.0-or-later](LICENSE).
