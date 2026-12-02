#!/usr/bin/env python3
"""Download storage.to files by file id (works from datacenter IPs).

Flow (reverse-engineered from the site's own JS, 2026-12-02):
1. GET https://storage.to/{id} with a Chrome-impersonating client
   (curl_cffi) to pass the Cloudflare managed challenge; extract
   "mint_proof" from the page data.
2. GET https://storage.to/{id}/download with Accept: application/json
   and x-mint-proof -> {"url": "https://cdn.storagetobox.com/...&sig=..."}
3. Stream the signed CDN URL to disk (DoH + curl --resolve when local
   DNS cannot resolve the CDN host).

Usage:
  download.py <file_id> <output_path>
  download.py --collection <collection_id> <outdir>
"""
import re
import sys
import time

from curl_cffi import requests

IMP = "chrome131"


def get_download_url(s: requests.Session, fid: str) -> str:
    html = s.get(f"https://storage.to/{fid}", impersonate=IMP, timeout=30).text
    if re.search(r'mint_challenge_required\\",true', html):
        raise RuntimeError(
            "mint_challenge_required=true: this file needs a Turnstile "
            "challenge; scripted download is blocked, use a browser"
        )
    m = re.search(r'mint_proof\\",\\"([^"\\]+)', html) or re.search(
        r'mint_proof[^0-9]{0,10}(\d{9,}\.[0-9a-f]{32,})', html
    )
    if not m:
        raise RuntimeError("mint_proof not found on file page")
    r = s.get(
        f"https://storage.to/{fid}/download",
        impersonate=IMP,
        timeout=30,
        headers={"Accept": "application/json", "x-mint-proof": m.group(1)},
        allow_redirects=False,
    )
    r.raise_for_status()
    return r.json()["url"]


def doh_resolve(host: str) -> str:
    """Resolve via Google DoH (x2's system DNS times out on this domain)."""
    import json
    import urllib.request

    with urllib.request.urlopen(
        f"https://dns.google/resolve?name={host}&type=A", timeout=15
    ) as r:
        data = json.load(r)
    for ans in data.get("Answer", []):
        if ans.get("type") == 1:
            return ans["data"]
    raise RuntimeError(f"DoH could not resolve {host}")


def download_one(s: requests.Session, fid: str, out: str) -> None:
    url = get_download_url(s, fid)
    host = re.match(r"https://([^/]+)/", url).group(1)
    ip = doh_resolve(host)
    import subprocess

    t0 = time.time()
    r = subprocess.run(
        [
            "curl", "-sS", "--fail", "--resolve", f"{host}:443:{ip}",
            "-o", out, url,
        ],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"curl failed: {r.stderr.strip()}")
    import os

    n = os.path.getsize(out)
    dt = time.time() - t0
    print(f"OK {fid} -> {out} {n} bytes in {dt:.1f}s = {n/dt/1e6:.2f} MB/s")


def download_collection(s: requests.Session, cid: str, outdir: str) -> None:
    import os

    r = s.get(f"https://storage.to/c/{cid}.json", impersonate=IMP, timeout=30)
    r.raise_for_status()
    manifest = r.json()
    os.makedirs(outdir, exist_ok=True)
    for f in manifest.get("files", []):
        download_one(s, f["id"], os.path.join(outdir, f["filename"]))


def main() -> None:
    s = requests.Session()
    if len(sys.argv) >= 2 and sys.argv[1] == "--collection":
        if len(sys.argv) != 4:
            print("usage: download.py --collection <collection_id> <outdir>", file=sys.stderr)
            raise SystemExit(2)
        download_collection(s, sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3:
        download_one(s, sys.argv[1], sys.argv[2])
    else:
        print("usage: download.py <file_id> <output_path> | --collection <id> <outdir>", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
