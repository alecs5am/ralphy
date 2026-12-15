"""Browse the panel's formats, series and assets. Changes update only the shared project index."""

from __future__ import annotations

import argparse
import json
import sys

from .. import model, paths
from ..errors import RalphyError
from ..panel import projects, series
from . import Output

EXAMPLES = """Examples:
  ralphy series list --account studio --json
  ralphy series show studio KEY --json
  echo '{"action":"create-format","account":"studio","name":"Campaigns"}' | ralphy series change --json
  echo '{"action":"create","account":"studio","name":"Winter","format_id":"FORMAT_ID"}' | ralphy series change --json
  echo '{"action":"add","id":"SERIES_ID","items":[{"path":"winter/lookbook.html"}]}' | ralphy series change --json
"""


def run_list(args) -> Output:
    home = paths.home()
    account = model.get_account(args.account, home).slug if args.account else None
    formats = [f for f in projects.list_formats(home) if account is None or f["account"] == account]
    groups = series.catalog(home, account)
    assigned = {(group["account"], folder) for group in groups for folder in group["videos"]}
    root = home.resolve()
    unassigned = [item.id for item in model.list_content(account, home)
                  if (item.account, item.folder) not in assigned and item.notes_path.resolve().is_relative_to(root)
                  and not item.notes()[0].get("panel_archived")]
    data = {"home": home, "formats": formats, "series": groups, "unassigned": unassigned}
    lines = [f"Format  {f['account']}  {f['id']}  {f['name']}" for f in formats]
    lines.extend(f"Series  {g['account']}  {g['key']}  {g['name']}  (videos: {len(g['videos'])})" for g in groups)
    lines.extend(f"Unassigned  {item}" for item in unassigned)
    return Output(data, "\n".join(lines) or "No formats, series or videos yet.")


def run_show(args) -> Output:
    home = paths.home()
    account = model.get_account(args.account, home).slug
    group = next((g for g in series.catalog(home, account) if args.key in (g["key"], g["id"])), None)
    key = group["key"] if group else args.key
    result = series.assets(home, account, key, token="")
    for asset in result["assets"]:
        asset.pop("preview", None)  # Only the panel can issue URLs for a live preview session.
    lines = [group["name"] if group else key]
    lines.extend(f"video  {account}/{folder}" for folder in (group or {}).get("videos", []))
    lines.extend(f"{asset['kind']}  {asset['path']}" for asset in result["assets"])
    if result["truncated"]:
        lines.append("Scan limit reached. Some files are omitted.")
    parent = next((f for f in projects.list_formats(home) if f["id"] == (group or {}).get("format_id")), None)
    return Output({"home": home, "format": parent, "series": group, **result}, "\n".join(lines))


def run_change(args) -> Output:
    try:
        payload = json.load(getattr(sys.stdin, "buffer", sys.stdin))
    except (OSError, ValueError, RecursionError):
        raise RalphyError("E_BAD_REQUEST", "Pass a single JSON object on stdin.",
                          "Run `ralphy series change --help` for examples.") from None
    if not isinstance(payload, dict):
        raise RalphyError("E_BAD_REQUEST", "Expected an object with an action on stdin.")
    project = projects.change(paths.home(), payload)
    text = f"Saved {project['id']}  {project['name']}" if project else f"Removed {payload['id']} from the index."
    return Output({"project": project}, text)


def register(subparsers) -> None:
    parser = subparsers.add_parser("series", help="list formats, inspect series assets or edit a selection",
                                   description=__doc__, epilog=EXAMPLES,
                                   formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="series_command", metavar="<command>")
    listing = sub.add_parser("list", help="formats, series and unassigned video IDs")
    listing.add_argument("--account", help="limit results to an account slug or inbox")
    listing.set_defaults(handler=run_list)
    show = sub.add_parser("show", help="series details and linked or discovered assets")
    show.add_argument("account", help="account slug or inbox")
    show.add_argument("key", help="series key or saved ID from `ralphy series list --json`")
    show.set_defaults(handler=run_show)
    change = sub.add_parser("change", help="apply one JSON edit from stdin",
                            description="Supply one JSON object with an action and its fields on stdin.",
                            epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    change.set_defaults(handler=run_change)
