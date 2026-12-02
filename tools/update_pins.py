"""Check each native port for a newer release and print the pin to review.

    python tools/update_pins.py            # show ports whose latest release differs from the pin
    python tools/update_pins.py --all      # show every port

Nothing is changed automatically: read the new release (and its code changes) first,
then copy the printed line into PORT_PINS in coinblock/catalog.py.
Set GITHUB_TOKEN to avoid GitHub's 60-requests-an-hour limit.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coinblock import catalog  # noqa: E402


def _get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "CoinBlockLauncher-update-pins", "Accept": "application/vnd.github+json"})
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    return urllib.request.urlopen(req, timeout=60)


def _sha_of(url: str) -> str:
    h = hashlib.sha256()
    with _get(url) as r:
        for chunk in iter(lambda: r.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    show_all = "--all" in sys.argv
    for gid, lst in catalog.PORTS.items():
        for p in lst:
            ins = p["install"]
            if not ins:
                continue
            rx = re.compile(ins["asset"], re.I)
            with _get(f"https://api.github.com/repos/{p['repo']}/releases?per_page=5") as r:
                rels = json.load(r)
            hit = next(((rel["tag_name"], a) for rel in rels if not rel.get("draft")
                        for a in rel.get("assets", []) if rx.search(a["name"])), None)
            if not hit:
                print(f"{gid:16} {p['repo']}: no matching Windows asset in the latest releases")
                continue
            tag, a = hit
            if tag == ins.get("tag") and not show_all:
                continue
            digest = a.get("digest") or ""
            sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else _sha_of(a["browser_download_url"])
            mark = "" if tag == ins.get("tag") else f"   (pinned: {ins.get('tag')})"
            print(f'    "{p["repo"]}": ("{tag}", "{a["name"]}",\n        "{sha}"),{mark}')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
