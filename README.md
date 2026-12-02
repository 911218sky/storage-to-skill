# storage-to-skill

storage.to agent skill: anonymous parallel uploads, collections, downloads,
free-tier notes, full REST reference.

Author: [911218sky](https://github.com/911218sky) (Chiu Chun-Hsien)

```text
├── SKILL.md
├── api-reference.md
├── LICENSE
└── scripts/
    ├── upload.py
    ├── upload.sh
    ├── collection.sh
    ├── download.py
    └── download.sh
```

```bash
chmod +x scripts/*.sh scripts/upload.py
python3 scripts/upload.py ./file.bin
./scripts/upload.sh ./a.mp3 ./b.mp3     # one collection link, concurrent
./scripts/download.sh <file_id> ./out.bin
```

MIT. Not affiliated with storage.to.
