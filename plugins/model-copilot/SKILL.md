---
name: model-copilot
description: >
  List and select models fetched from $ANTHROPIC_BASE_URL/models. Primary command: /model-copilot.
  Use "set" to select a model (prints export for ANTHROPIC_MODEL). Use --json for machine output.
---

Usage:
- /model-copilot
- /model-copilot --json
- /model-copilot set <name-or-id>        # prints: export ANTHROPIC_MODEL="<id>"
- /model-copilot set <name-or-id> --persist  # append export to ~/.bashrc
