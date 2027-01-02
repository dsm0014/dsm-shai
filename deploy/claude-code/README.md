# deploy/claude-code

The memory plugin for Claude Code on the PC (spec 24). Nothing here is applied to the cluster.

`marketplace/.claude-plugin/marketplace.json` pins the official OpenViking plugin to one reviewed commit, and it does not update itself. `.claude/settings.json` turns the plugin on for this repository only. `scripts/install-claude-memory.sh` installs it and writes the key for the relay to `~/.config/dsm-shai/claude-memory.json`.

To upgrade: read the new source, change the commit, and run the script again. The plugin of the live Hermes comes from the same commit (`deploy/hermes/image/Dockerfile`), so change both.
