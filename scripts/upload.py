#!/usr/bin/env python3
"""storage.to anonymous uploader (parallel multipart).

Usage:
  storage_to_upload.py <file> [display_name] [collection_id] [workers]

Anonymous REST API flow:
  POST /api/upload/init        -> presigned PUT (<=50MB) or multipart parts
  PUT  <presigned part URLs>   -> parallel part uploads, collect ETags
  POST /api/upload/complete-multipart
  POST /api/upload/confirm     -> shareable URL (expiry_days=7 max for free)

Measured on sbplab-2080ti-x2 (2026-12-02): sequential parts ~3.7 MB/s,
8 parallel workers ~26 MB/s. Workers default 16.
"""
import json, mimetypes, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "https://storage.to/api"

def req(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(API + path, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(r, timeout=60) as resp:
        return json.loads(resp.read().decode())

def put_part(args):
    n, url, path, offset, length = args
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read(length)
    last = None
    for attempt in range(3):
        try:
            r = urllib.request.Request(url, data=data, method="PUT")
            r.add_header("Content-Length", str(len(data)))
            with urllib.request.urlopen(r, timeout=300) as resp:
                return n, resp.headers.get("ETag", "").strip('"')
        except Exception as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise last

def upload(path, filename, collection_id=None, workers=16):
    size = os.path.getsize(path)
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    t0 = time.time()
    init = req("POST", "/upload/init", {
        "filename": filename, "content_type": content_type,
        "size": size, "expiry_days": 7,
    })
    if not init.get("success"):
        raise RuntimeError(f"init failed: {init}")
    r2_key = init["r2_key"]
    if init.get("type") == "multipart":
        upload_id, part_size, total_parts = init["upload_id"], init["part_size"], init["total_parts"]
        urls = {int(k): v for k, v in (init.get("initial_urls") or {}).items()}
        missing = [n for n in range(1, total_parts + 1) if n not in urls]
        if missing:
            more = req("POST", "/upload/parts", {"upload_id": upload_id, "part_numbers": missing})
            for k, v in (more.get("urls") or {}).items():
                urls[int(k)] = v
        jobs = [(n, urls[n], path, (n - 1) * part_size,
                 min(part_size, size - (n - 1) * part_size)) for n in range(1, total_parts + 1)]
        parts = {}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for fu in as_completed([ex.submit(put_part, j) for j in jobs]):
                n, etag = fu.result()
                parts[n] = etag
        comp = req("POST", "/upload/complete-multipart", {
            "upload_id": upload_id,
            "parts": [{"partNumber": n, "etag": parts[n]} for n in range(1, total_parts + 1)],
        })
        if not comp.get("success"):
            raise RuntimeError(f"complete-multipart failed: {comp}")
    else:
        with open(path, "rb") as f:
            data = f.read()
        r = urllib.request.Request(init["upload_url"], data=data, method="PUT")
        r.add_header("Content-Length", str(len(data)))
        with urllib.request.urlopen(r, timeout=300) as resp:
            if resp.status != 200:
                raise RuntimeError(f"single PUT status {resp.status}")
    body = {"filename": filename, "size": size, "content_type": content_type,
            "r2_key": r2_key, "expiry_days": 7}
    if collection_id:
        body["collection_id"] = collection_id
    conf = req("POST", "/upload/confirm", body)
    if not conf.get("success"):
        raise RuntimeError(f"confirm failed: {conf}")
    f = conf.get("file") or {}
    if f.get("size") is not None and int(f["size"]) != size:
        raise RuntimeError(f"size mismatch: local={size} remote={f['size']}")
    elapsed = time.time() - t0
    return {"confirm": conf, "file_id": f.get("id"), "url": f.get("url"),
            "expires_at": f.get("expires_at"), "size_verified": True,
            "elapsed_s": round(elapsed, 1),
            "speed_MBps": round(size / elapsed / 1e6, 2), "workers": workers}

if __name__ == "__main__":
    p = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else os.path.basename(p)
    coll = sys.argv[3] if len(sys.argv) > 3 else None
    wk = int(sys.argv[4]) if len(sys.argv) > 4 else 16
    print(json.dumps(upload(p, name, coll, wk), ensure_ascii=False))
