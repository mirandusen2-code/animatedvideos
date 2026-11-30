"""Rebuild a file that the "Video naar Claude" uploader page sent in 19 MB pieces.

Claude's side of the round trip:
  1. ArtifactData list  (collection "uploads")  -> one document per file: name, size, chunks [{n, id, enc, size, sha256}]
  2. Artifact read path=<asset id> for every chunk id (ids joined by "+" are two base64 halves) -> local files
  3. python3 tools/join_upload.py <upload_doc.json> <dir_with_downloaded_assets> <out_file>

Each piece is checked against its SHA-256 and size; the script refuses to write a file with a bad piece.
"""
import base64
import glob
import hashlib
import json
import os
import sys


def find(d, asset_id):
    hits = [p for p in glob.glob(os.path.join(d, "**", asset_id + "*"), recursive=True) if os.path.isfile(p)]
    if not hits:
        raise SystemExit(f"asset {asset_id} not downloaded into {d}")
    return hits[0]


def main():
    doc_path, d, out = sys.argv[1:4]
    doc = json.load(open(doc_path))
    doc = doc.get("data", doc)
    parts = sorted(doc["chunks"], key=lambda c: c["n"])
    with open(out + ".part", "wb") as f:
        for c in parts:
            if c["enc"] == "raw":
                b = open(find(d, c["id"]), "rb").read()
            else:
                b = b"".join(base64.b64decode(open(find(d, i), "rb").read()) for i in c["id"].split("+"))
            sha = hashlib.sha256(b).hexdigest()
            if len(b) != c["size"] or sha != c["sha256"]:
                raise SystemExit(f"piece {c['n']}: size {len(b)}/{c['size']} sha {sha[:12]}/{c['sha256'][:12]} MISMATCH")
            f.write(b)
            print(f"piece {c['n'] + 1}/{len(parts)} ok ({len(b) / 1048576:.1f} MB)")
    if os.path.getsize(out + ".part") != doc["size"]:
        raise SystemExit("total size mismatch")
    os.replace(out + ".part", out)
    print(f"rebuilt {out} ({doc['size'] / 1048576:.1f} MB) = {doc['name']}")


if __name__ == "__main__":
    main()
