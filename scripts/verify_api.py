"""End-to-end verification of upload, query, and delete APIs."""

import json
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000"
SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def upload(path: Path) -> str:
    with path.open("rb") as fh:
        resp = httpx.post(
            f"{BASE}/documents",
            files={"file": (path.name, fh, "application/octet-stream")},
            timeout=120.0,
        )
    resp.raise_for_status()
    data = resp.json()
    print(f"Uploaded {path.name} -> {data['document_id']} ({data['status']})")
    return data["document_id"]


def query(text: str, top_k: int = 3) -> None:
    resp = httpx.post(
        f"{BASE}/query",
        json={"query": text, "top_k": top_k},
        timeout=120.0,
    )
    resp.raise_for_status()
    data = resp.json()
    print(f"\nQuery: {text}")
    for item in data["results"]:
        preview = item["chunk"][:120].replace("\n", " ")
        print(f"  score={item['score']} file={item['metadata']['filename']}: {preview}...")


def main() -> None:
    httpx.get(f"{BASE}/health", timeout=10.0).raise_for_status()

    py_id = upload(SAMPLES / "proxy_manager.py")
    md_id = upload(SAMPLES / "api_design_guide.md")

    print("Waiting for background indexing...")
    time.sleep(8)

    query("What happens when a proxy fails repeatedly?")
    query("How does the upload API authenticate requests?")

    delete = httpx.delete(f"{BASE}/documents/{py_id}", timeout=30.0)
    delete.raise_for_status()
    print(f"\nDelete response: {delete.json()}")

    query("What happens when a proxy fails repeatedly?")


if __name__ == "__main__":
    main()
