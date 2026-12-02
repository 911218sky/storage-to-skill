---
name: storage-to
description: >-
  storage.to anonymous uploads, collections, free-tier limits, parallel
  multipart speed tuning, and downloads via raw links. Use when the user
  mentions storage.to, or needs a no-account large-file share link with an API.
---

# storage-to

Ship files with storage.to's anonymous REST API. No account, no API key.
Always operate through the API (`https://storage.to/api`) — never drive the
web UI for uploads.

| Path | Role |
|------|------|
| [api-reference.md](./api-reference.md) | Endpoints, params, response shapes |
| [scripts/upload.py](./scripts/upload.py) | Parallel multipart upload (fast, CJK names OK) |
| [scripts/upload.sh](./scripts/upload.sh) | Upload several files into one collection, concurrently |
| [scripts/collection.sh](./scripts/collection.sh) | Create a collection → id + link |
| [scripts/download.py](./scripts/download.py) | Download by file id (works from datacenter IPs) |
| [scripts/download.sh](./scripts/download.sh) | Download via raw link `/r/{id}` (normal networks) |

Docs: https://storage.to/docs/api

## Workflow

```bash
chmod +x scripts/*.sh scripts/upload.py

# One file
python3 scripts/upload.py /path/to/file

# Several files under ONE link (create collection first, upload concurrently)
./scripts/collection.sh 2
python3 scripts/upload.py file1.mp3 "file1.mp3" <collection_id> 32 &
python3 scripts/upload.py file2.mp3 "file2.mp3" <collection_id> 16 &
wait
```

Always report: file `url` (or collection `url`), `id`, `filename`, `size`,
`expires_at`, and measured upload speed.

## Upload flow (3 steps)

```http
POST https://storage.to/api/upload/init
{ "filename": "...", "content_type": "audio/mpeg", "size": 123, "expiry_days": 7 }
```

- `size` ≤ 50 MB → `type: "single"`, one presigned `upload_url` (PUT bytes, 1800 s expiry).
- `size` > 50 MB → `type: "multipart"`: `upload_id`, `part_size` (32 MB),
  `total_parts`, `initial_urls` (map partNumber → presigned URL).
  Missing part URLs: `POST /upload/parts {upload_id, part_numbers}` → `urls`.
- After all parts: `POST /upload/complete-multipart {upload_id, parts: [{partNumber, etag}]}`.
- Finish: `POST /upload/confirm {filename, size, content_type, r2_key, expiry_days: 7, collection_id?}`
  → `{ file: {id, url, filename, size, expires_at}, owner_token }`.
  Keep `owner_token` if you may need to change expiry/password later.

### Speed (measured 2026-12-02, sbplab-2080ti-x2 → R2 edge)

| Method | Speed |
|--------|-------|
| Sequential parts (1 connection) | 3.65 MB/s |
| 8 parallel (447 MB file) | 15.8 MB/s |
| 16 parallel (1.07 GB file) | 31.4 MB/s |
| 32 parallel (1.07 GB file) | 33.1 MB/s |
| Two files concurrently (32+16) | ~44–49 MB/s aggregate |

Rules: parallelise parts (16–32 workers); upload multiple files concurrently
(one process each) — aggregate beats single-file ceiling. Never upload parts
sequentially. Small files (<50 MB) are single-PUT, no tuning needed.

### Filenames

UTF-8 / CJK names are preserved (verified). Pass the display name explicitly
as `filename`; the bytes never go through the API host, only to presigned R2 URLs.

## Collections (one link for many files)

```http
POST https://storage.to/api/collection
{ "expected_file_count": 2 }
```

Returns `{ collection: {id, url: "https://storage.to/c/{id}", expires_at}, owner_token }`.
Pass `collection_id` on each file's `/upload/confirm`. One book/set = one collection link.

## Download

**Scripted download that works even from datacenter IPs** (verified 2026-12-02,
446 MB in 6.8 s ≈ 65.6 MB/s, MD5 matched):

```bash
pip install curl_cffi
python3 scripts/download.py <file_id> <output_path>
python3 scripts/download.py --collection <collection_id> <outdir>   # whole set
```

How it works (reverse-engineered from the site's own JS; pure HTTP, no browser):

1. `GET https://storage.to/{id}` with a Chrome-impersonating client
   (`curl_cffi`, `impersonate="chrome131"`). Plain curl gets a Cloudflare
   "Just a moment" managed challenge (403) even from residential IPs;
   the impersonated fingerprint passes. Extract `mint_proof` from the page
   data (Remix-serialised array: `"mint_proof","<ts>.<sha256>"`).
2. `GET https://storage.to/{id}/download` with `Accept: application/json`
   and `x-mint-proof: <proof>` → JSON `{"url": "https://cdn.storagetobox.com/<uuid>?expires=…&sig=…"}`.
3. Stream that signed CDN URL. If the host's DNS can't resolve
   `cdn.storagetobox.com`, resolve via Google DoH
   (`https://dns.google/resolve?name=…&type=A`) and use `curl --resolve`.

Other routes (normal connections; datacenter IPs get 403 without impersonation):

- Raw direct link: `https://storage.to/r/{file_id}` — `curl -LO`.
- Collection manifest: `https://storage.to/c/{collection_id}.json`
  (also works with the impersonated client; lists each file's id/name/size).
- Human page: `https://storage.to/{file_id}`.

## Free tier (observed)

| Limit | Value |
|-------|-------|
| File size | 25 GB |
| Files / day (anonymous) | 50 per rolling 24 h per device/IP |
| Upload bandwidth (anonymous) | 100 GB / 24 h (500 GB per IP) |
| Expiry | 3 days default, up to 7 via `expiry_days` (set it on confirm) |
| Downloads | Unlimited, no throttling, no wait timers |

Free account token (`Authorization: Bearer <token>`) removes the daily file cap
and bandwidth quota; files still expire (permanent is paid).

## Auth & errors

Anonymous works with no header. Errors: `{ "success": false, "error": "…" }`.
Branch on `success`, not HTTP alone. Common: 422 (validation/quota),
429 (rate limit — init/confirm 60/min, parts 120/min, complete 500/min),
401 (password), 404 (expired).

## Troubleshooting (all observed 2026-12-02)

- **Download 403 "Just a moment…"** — Cloudflare managed challenge; plain
  curl hits it from datacenter *and* residential IPs. Use the
  Chrome-impersonating client (`curl_cffi`), as `scripts/download.py` does.
- **`mint_challenge_required=true`** in the file page data — that file
  additionally needs a Turnstile solve; scripted download is blocked
  (download.py reports this clearly). Use a browser for those.
- **CDN host won't resolve** (`cdn.storagetobox.com`) — some hosts' DNS
  times out on it. Resolve via Google DoH and `curl --resolve`
  (download.py does this automatically).
- **Signed CDN URL expiry** — the `expires` in the download URL is ~2 h
  ahead; re-run the mint flow instead of caching the URL.
- **Upload slow** — never upload parts sequentially; 16–32 workers,
  and run multiple files concurrently (see Speed table).

## Full API

See [api-reference.md](./api-reference.md).

## License

MIT — Chiu Chun-Hsien (911218sky).
