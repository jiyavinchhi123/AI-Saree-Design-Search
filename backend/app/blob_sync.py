"""
Azure Blob Storage sync helper for persistent data/storage and data/indexes
across stateless/scale-to-zero container restarts.
No-op when AZURE_STORAGE_CONNECTION_STRING is not configured.
"""

import os
from pathlib import Path

_client = None


def _get_container_client():
    global _client
    if _client is not None:
        return _client

    conn_str = (os.getenv("AZURE_STORAGE_CONNECTION_STRING") or "").strip()
    if not conn_str:
        return None

    container_name = (os.getenv("AZURE_STORAGE_CONTAINER") or "saree-data").strip()
    try:
        from azure.storage.blob import BlobServiceClient
        service_client = BlobServiceClient.from_connection_string(conn_str)
        container_client = service_client.get_container_client(container_name)
        if not container_client.exists():
            container_client.create_container()
        _client = container_client
        return _client
    except Exception as e:
        print(f"[BlobSync] Initialization warning: {e}", flush=True)
        return None


def _to_blob_name(local_path: str) -> str:
    """Converts a local path like 'data/storage/foo.jpg' to blob name 'storage/foo.jpg'."""
    rel = os.path.relpath(os.path.abspath(local_path), os.path.abspath("data"))
    return rel.replace("\\", "/")


def upload_file(local_path: str) -> None:
    """Uploads a local file under data/ to Azure Blob Storage."""
    container = _get_container_client()
    if container is None or not os.path.exists(local_path):
        return
    try:
        blob_name = _to_blob_name(local_path)
        with open(local_path, "rb") as f:
            container.upload_blob(name=blob_name, data=f, overwrite=True)
    except Exception as e:
        print(f"[BlobSync] Upload failed for {local_path}: {e}", flush=True)


def download_all_data() -> None:
    """Downloads all persisted blobs into local data/ on container startup."""
    container = _get_container_client()
    if container is None:
        return
    try:
        count = 0
        for blob in container.list_blobs():
            local_path = os.path.join("data", blob.name.replace("/", os.sep))
            if os.path.exists(local_path):
                continue
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            with open(local_path, "wb") as f:
                f.write(container.download_blob(blob.name).readall())
            count += 1
        print(f"[BlobSync] Restored {count} files from Azure Blob Storage.", flush=True)
    except Exception as e:
        print(f"[BlobSync] Startup restore warning: {e}", flush=True)
