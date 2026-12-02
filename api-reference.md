# storage.to API reference

Source: https://storage.to/docs/api. Guide: [SKILL.md](./SKILL.md).

Base: `https://storage.to/api`. All responses JSON:

```json
{ "success": true, ... }
```

or `{ "success": false, "error": "…" }`. Branch on `success`.

## Auth

Anonymous uploads need no auth (50 files/24 h per device/IP, 100 GB/24 h
upload bandwidth, files expire in 3 days by default). A free account token
(`Authorization: Bearer <token>`) removes the daily cap and bandwidth quota.
Ownership for mutations (delete, password, expiry) is proven by the
`owner_token` returned at confirm, or by matching visitor token / source IP.

## Upload

### POST /upload/init — 60/min

Body: `filename` (string, required, ≤255 chars), `content_type` (string,
required), `size` (integer bytes, required, ≥1), `expiry_days` (1–7, optional).

- ≤50 MB → `{ success, type: "single", upload_url, headers, r2_key }`
- >50 MB → `{ success, type: "multipart", upload_id, r2_key, part_size,
  total_parts, initial_urls: { "1": url, ... } }` (part_size observed 32 MB)

Presigned URLs expire after 1800 s.

### PUT {upload_url}

Send raw bytes directly to the presigned R2 URL. Collect the `ETag` response
header per part (strip quotes).

### POST /upload/parts — owner only, 120/min

Body: `upload_id`, `part_numbers` (array<int>). Returns `{ success, urls: { "n": url } }`.
Use when init returned fewer URLs than parts, or URLs expired.

### POST /upload/complete-multipart — owner only, 500/min

Body: `upload_id`, `parts: [{ partNumber, etag }]`. Returns `{ success, r2_key }`.

### POST /upload/abort — owner only, 60/min

Body: `upload_id`. Cancels a multipart upload and cleans partial data.

### POST /upload/confirm — 60/min

Body: `filename`, `size`, `content_type`, `r2_key` (all required);
`collection_id` (optional), `crc32` (optional), `file_id` (optional, fulfil a
reserved id), `expiry_days` (1–7; set here for the 7-day free maximum).

Returns `{ success, file: { id, url, filename, size, human_size, expires_at }, owner_token }`.

### POST /file/reserve — 60/min

Reserve a file id + shareable URL before bytes exist. Body: `filename?`,
`content_type?`. Finish later via init + confirm with `file_id`.

## Collections

### POST /collection — 30/min

Body: `expected_file_count` (optional hint). Returns
`{ success, collection: { id, url: "https://storage.to/c/{id}", expires_at }, owner_token }`.
Attach files by passing `collection_id` on `/upload/confirm`.

### POST /collection/{id}/password — owner only, 30/min

Body: `password` (4–100 chars).

### POST /collection/{id}/verify-password — 10/min

Body: `password`. 200 on success, 401 on wrong password.

### POST /collection/{id}/expiry — owner only, 30/min

Body: `days` (1–7 from now, never later than 7 days after upload; omit/null =
permanent, premium only).

### POST /collection/{id}/max-downloads — owner only, 30/min

Body: `max_downloads` (1–1000, must exceed current count; null removes).

## Files

### POST /file/{id}/thumbnail — owner only, 120/min

Multipart image upload, ≤2 MB (video/image download-page thumbnail).

### POST /file/{id}/expiry — owner only, 30/min

Body: `days` (same rules as collection expiry).

## Download (not under /api)

| Route | Use |
|-------|-----|
| `GET https://storage.to/r/{file_id}` | Raw direct download (redirects to file); `curl -LO` |
| `GET https://storage.to/c/{collection_id}.json` | Collection manifest JSON |
| `GET https://storage.to/{file_id}` | Human download page |
| `GET https://storage.to/c/{collection_id}` | Human collection page |

Plain curl receives a Cloudflare "Just a moment" managed challenge (403) on
these routes — from datacenter IPs and even from a residential IP (observed
2026-12-02); the `/api/` routes are unaffected. A Chrome-impersonating
client (curl_cffi) passes the challenge.

### GET /{file_id}/download (site-internal, reverse-engineered 2026-12-02)

Headers: `Accept: application/json`, `x-mint-proof: <proof>`, where `proof`
is the `mint_proof` value embedded in the file page's data
(`"<unix_ts>.<sha256hex>"`). Returns
`{ "url": "https://cdn.storagetobox.com/<uuid>?expires=…&filename=…&id=…&sig=…", "downloads": n }`.
The CDN URL serves the raw file. See `scripts/download.py` for a working
implementation (includes a Google-DoH fallback when local DNS cannot
resolve the CDN host).

## Errors

| HTTP | Meaning |
|------|---------|
| 400 | Bad request |
| 401 | Password required or incorrect |
| 403 | Not authorized (not the owner) |
| 404 | Not found or expired |
| 422 | Validation failed, or plan/quota restriction |
| 429 | Rate limit or upload quota hit |
| 500 | Server error (see status.storage.to) |
