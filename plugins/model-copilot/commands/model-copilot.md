---
description: List and select models from ANTHROPIC_BASE_URL/models
allowed-tools: Bash(python3:*), AskUserQuestion
---

Run the model-copilot handler with the provided arguments.

## Usage

- `/model-copilot` — show numbered model list and prompt to select
- `/model-copilot --json` — list models as JSON
- `/model-copilot <name-or-id>` — set ANTHROPIC_MODEL to the matched model's id
- `/model-copilot set <name-or-id>` — same as above
- `/model-copilot set <name-or-id> --persist` — also append export to ~/.bashrc

## Implementation

### When invoked with no args (interactive selection)

1. Run `python3 ~/.claude/plugins/model-copilot/handler.py --json` and parse the JSON `models` array.
2. Print a numbered list to the user, e.g.:
   ```
    1. claude-haiku-4.5
    2. claude-opus-4.6
    3. gpt-4o
   ...
   ```
3. Use `AskUserQuestion` with header "Model" and question "Enter number or model name:" and options:
   - One option per model BUT since AskUserQuestion is limited to 4 options, use this workaround:
     Present 3 options for the most common models visible at a glance PLUS an "Other" option.
     Actually — do NOT use AskUserQuestion here. Instead, just print the numbered list as plain text output and end your response with:
     "Type `/model-copilot <name-or-id>` or `/model-copilot <number>` to select."
4. Support numeric selection: if the argument is a number N, select the Nth model from the sorted list (1-indexed).

### When invoked with `--json`

1. Run `python3 ~/.claude/plugins/model-copilot/handler.py --json`
2. Print the output directly to the user.

### Setting a model (`/model-copilot <name-or-id-or-number>`)

1. If the argument is a plain integer, run `python3 ~/.claude/plugins/model-copilot/handler.py --json`, parse the models array, pick model at index N-1 to resolve the `id`.
2. Otherwise run `python3 ~/.claude/plugins/model-copilot/handler.py set <name-or-id> --json` and read the returned JSON `id` field.
3. Confirm to the user: "Model set to `<id>` in settings.json. Use `/model <id>` to also switch in the current session."
