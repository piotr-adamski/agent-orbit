# Third-party notices and artwork

## Project artwork

All icons bundled under `src/agent_orbit/assets/` (`orbit.svg`, `codex.svg`,
`claude.svg`, and `antigravity.svg`) are original geometric vector artwork
created for Orbit and licensed under the Apache License, Version 2.0. No
proprietary or stock vendor logos are bundled in this repository. Users may
optionally place local icon overrides under
`${XDG_CONFIG_HOME:-~/.config}/agent-orbit/icons/`.

Apache-2.0 does not grant any rights to third-party trademarks or branding.

## Runtime dependencies

Runtime dependencies are installed separately from system packages and retain
their upstream licenses. Orbit does not relicense or bundle them.

| Component | Upstream source |
| --- | --- |
| PyGObject | [GNOME PyGObject](https://gitlab.gnome.org/GNOME/pygobject) |
| GTK 3 | [GNOME GTK](https://gitlab.gnome.org/GNOME/gtk) |
| Cairo / PyCairo | [Cairo](https://www.cairographics.org/), [PyCairo](https://github.com/pygobject/pycairo) |
| libdbusmenu | [libdbusmenu](https://launchpad.net/libdbusmenu) |
| librsvg | [GNOME librsvg](https://gitlab.gnome.org/GNOME/librsvg) |
| tmux (optional, for Claude Code `/usage`) | [tmux](https://github.com/tmux/tmux) |
| systemd (user service manager) | [systemd](https://systemd.io/) |

## External CLIs and trademarks

Orbit queries locally installed, user-authenticated CLIs (`codex`, `claude`,
`agy`) subject to each provider's own terms of service. Open-source licensing
does not include API access, subscriptions, or permission to use third-party
marks. OpenAI, Codex, Anthropic, Claude, Google, Antigravity, and GNOME belong
to their respective owners.
