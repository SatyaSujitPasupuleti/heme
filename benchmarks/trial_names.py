"""Display historical trials under the current name without rewriting evidence."""

import json


def _current_name(row):
    if row.get("tool") == "Foldglass":
        row["tool"] = "Heme"
    return row


def load_trials(raw):
    return json.loads(raw, object_hook=_current_name)
