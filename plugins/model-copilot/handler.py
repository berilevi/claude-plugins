#!/usr/bin/env python3
"""model-copilot skill handler
Usage:
  python handler.py [--json]
  python handler.py set <model-name-or-id> [--persist] [--json]
  python handler.py <name-or-id>    # shorthand for set
"""
import os
import sys
import json
import argparse
import urllib.request
import urllib.error

HARDCODED_MODELS = []


def fetch_models_from_anthropic(timeout=5):
    # Prefer ANTHROPIC_BASE_URL from environment; if missing, read ~/.claude/settings.json
    base = os.environ.get("ANTHROPIC_BASE_URL")
    if not base:
        try:
            settings_path = os.path.expanduser("~/.claude/settings.json")
            with open(settings_path, "r") as sf:
                settings = json.load(sf)
            base = settings.get("env", {}).get("ANTHROPIC_BASE_URL")
        except Exception:
            base = None
    if not base:
        return [], "ANTHROPIC_BASE_URL not set in environment or ~/.claude/settings.json"

    url = base.rstrip("/") + "/models"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8")
            data = json.loads(text)
            items = None
            if isinstance(data, dict):
                # common wrapper keys
                for key in ("models", "data", "items", "results"):
                    if key in data and isinstance(data[key], list):
                        items = data[key]
                        break
                # nested under data
                if items is None and isinstance(data.get("data"), dict):
                    for key in ("models", "items", "results"):
                        if key in data["data"] and isinstance(data["data"][key], list):
                            items = data["data"][key]
                            break
                # fallback: pick the first list-of-dicts value
                if items is None:
                    for v in data.values():
                        if isinstance(v, list) and v and isinstance(v[0], dict):
                            items = v
                            break
                if items is None:
                    items = [data]
            else:
                items = data

            models = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                # use id and display_name per request
                mid = item.get("id") or item.get("model_id") or item.get("modelId")
                name = item.get("display_name") or item.get("displayName") or item.get("name") or mid
                desc = item.get("description", "")
                if mid:
                    models.append({"id": str(mid), "name": str(name), "description": str(desc)})
            return models, None
    except Exception as e:
        return [], f"failed to fetch from {url}: {e}"


def merge_models(builtin, hardcoded=None):
    by_id = {}
    for m in (builtin or []):
        mid = m.get("id") or m.get("name")
        if not mid:
            continue
        by_id[mid] = {"name": m.get("name", mid), "id": mid, "description": m.get("description", "")}
    for m in (hardcoded or []):
        mid = m.get("id") or m.get("name")
        if not mid:
            continue
        if mid in by_id:
            if m.get("description"):
                by_id[mid]["description"] = by_id[mid].get("description") or m["description"]
        else:
            by_id[mid] = {"name": m.get("name", mid), "id": mid, "description": m.get("description", "")}
    return sorted(by_id.values(), key=lambda x: x.get("name", ""))


def format_table(models):
    if not models:
        return "(no models)"
    n_width = max([len("Name")] + [len(m["name"]) for m in models])
    i_width = max([len("ID")] + [len(m["id"]) for m in models])
    d_width = max([len("Description")] + [len(m.get("description", "")) for m in models])
    sep = "  "
    header = f"{'Name'.ljust(n_width)}{sep}{'ID'.ljust(i_width)}{sep}{'Description'.ljust(d_width)}"
    lines = [header, "-" * len(header)]
    for m in models:
        lines.append(f"{m['name'].ljust(n_width)}{sep}{m['id'].ljust(i_width)}{sep}{m.get('description','').ljust(d_width)}")
    return "\n".join(lines)


def find_model_by_name_or_id(models, query):
    q = query.strip().lower()
    for m in models:
        if m["id"].lower() == q or m["name"].lower() == q:
            return m
    for m in models:
        if q in m["name"].lower() or q in m["id"].lower():
            return m
    return None


def run(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    top = argparse.ArgumentParser(add_help=False)
    top.add_argument("cmd", nargs="?", default=None)
    known, rest = top.parse_known_args(argv)

    cache_path = os.path.expanduser("~/.claude/plugins/model-copilot/models.cache.json")

    def load_cache():
        try:
            with open(cache_path, "r") as f:
                data = json.load(f)
            items = None
            if isinstance(data, dict) and "models" in data and isinstance(data["models"], list):
                items = data["models"]
            elif isinstance(data, list):
                items = data
            else:
                if isinstance(data, dict):
                    for v in data.values():
                        if isinstance(v, list) and v and isinstance(v[0], dict):
                            items = v
                            break
            if not items:
                return []
            out = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                mid = item.get("id") or item.get("name")
                if not mid:
                    continue
                name = item.get("name") or item.get("display_name") or item.get("displayName") or mid
                desc = item.get("description", "")
                out.append({"id": str(mid), "name": str(name), "description": str(desc)})
            return out
        except Exception:
            return []

    def write_cache(models):
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w") as f:
                json.dump({"models": models}, f, indent=2)
            return True
        except Exception:
            return False

    def get_models():
        builtin, note = fetch_models_from_anthropic()
        if builtin:
            # persist successful fetch for offline use
            write_cache(builtin)
            return builtin, note
        # fetch failed, try reading local cache
        cached = load_cache()
        if cached:
            note_msg = note or "using cached models"
            return cached, note_msg
        return builtin, note

    def do_set(arglist):
        parser = argparse.ArgumentParser(prog="/model-copilot set")
        parser.add_argument("model", nargs="+", help="model display name or id")
        parser.add_argument("--quick", action="store_true")
        parser.add_argument("--persist", action="store_true", help="append export to ~/.bashrc")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(arglist)

        query = " ".join(args.model).strip()

        merged, note = get_models()

        # allow numeric selection like "1"
        if query.isdigit():
            idx = int(query) - 1
            if idx < 0 or idx >= len(merged):
                print(f"Invalid model number: {query}", file=sys.stderr)
                return 2
            m = merged[idx]
        else:
            m = find_model_by_name_or_id(merged, query)

        if not m:
            print(f"Model not found: {query}", file=sys.stderr)
            return 2

        # Write model to settings.json
        settings_path = os.path.expanduser("~/.claude/settings.json")
        try:
            with open(settings_path, "r") as f:
                settings = json.load(f)
            settings.setdefault("env", {})["ANTHROPIC_MODEL"] = m["id"]
            with open(settings_path, "w") as f:
                json.dump(settings, f, indent=2)
            settings_updated = True
        except Exception as e:
            settings_updated = False
            settings_err = str(e)

        if args.json:
            out = {"id": m["id"], "name": m["name"], "settings_updated": settings_updated}
            if note:
                out["_note"] = note
            print(json.dumps(out, indent=2))
            return 0

        if settings_updated:
            print(f"Model set to {m['id']} (saved to settings.json — restart required to take effect)")
        else:
            print(f"Model: {m['id']} — failed to update settings.json: {settings_err}", file=sys.stderr)

        if args.persist and settings_updated:
            try:
                bashrc = os.path.expanduser("~/.bashrc")
                with open(bashrc, "a") as b:
                    b.write(f'\nexport ANTHROPIC_MODEL="{m["id"]}"\n')
            except Exception:
                pass

        return 0

    # support both: "/model-copilot set <...>" and shorthand "/model-copilot <name-or-id>"
    if known.cmd == "set":
        return do_set(rest)
    elif known.cmd:
        # numeric shorthand: "/model-copilot 3" selects the 3rd model
        if known.cmd.isdigit() and not rest:
            merged, note = get_models()
            idx = int(known.cmd) - 1
            if idx < 0 or idx >= len(merged):
                print(f"Invalid model number: {known.cmd}", file=sys.stderr)
                return 2
            m = merged[idx]
            return do_set([m["id"]])
        return do_set([known.cmd] + rest)

    # default: list models
    parser = argparse.ArgumentParser(prog="/model-copilot")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args(argv)

    merged, note = get_models()

    if args.json:
        out = {"models": merged}
        if note:
            out["_note"] = note
        print(json.dumps(out, indent=2))
    else:
        # present a numbered list for easy selection
        for i, m in enumerate(merged, 1):
            print(f"{i}. {m['name']}")
        print("\nType `/model-copilot <name-or-id>` or `/model-copilot <number>` to select.")
        if note:
            print("\nNote:", note, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
