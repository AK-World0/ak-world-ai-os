"""Read selected staging documents and copy verified bytes into new local storage only."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile

MAX_TOTAL = 1024**3
MAX_FILE = 64 * 1024**2

def target_path(root, key, tenant):
    if not isinstance(key, str) or not key or key.startswith("/") or "\\" in key or "\x00" in key:
        raise ValueError("Invalid document storage key")
    parts = key.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Noncanonical document storage key")
    if parts[:2] != ["tenants", str(tenant)]:
        raise ValueError("Document storage key outside selected tenant")
    root = Path(root).resolve(strict=True)
    path = root.joinpath(*PurePosixPath(key).parts)
    # This volume is new and exclusively mounted by this one copy process.
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError("Symlink in isolated storage")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Document storage path escaped isolated root")
    return path

def copy_document(client, bucket, document, root, tenant):
    key = document["storage_path"]
    destination = target_path(root, key, tenant)
    expected = document["checksum"]
    size = document["byte_size"]
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError("Document SHA256 unavailable")
    if type(size) is not int or not 0 <= size <= MAX_FILE:
        raise ValueError("Document size exceeds bounded copy")
    if destination.exists():
        raise ValueError("Destination object already exists")
    response = client.get_object(Bucket=bucket, Key=key)
    body = response["Body"]
    temp = None
    try:
        if response.get("ContentLength") != size:
            raise ValueError("Source object size mismatch")
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        digest, copied = hashlib.sha256(), 0
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".copy-", delete=False) as handle:
            temp = Path(handle.name)
            while True:
                block = body.read(1024 * 1024)
                if not block:
                    break
                copied += len(block)
                if copied > size:
                    raise ValueError("Source object exceeded declared size")
                digest.update(block)
                handle.write(block)
            handle.flush()
            os.fsync(handle.fileno())
        if copied != size or digest.hexdigest().lower() != expected.lower():
            raise ValueError("Source document integrity mismatch")
        # Refuse overwriting even when a destination appears concurrently.
        os.link(temp, destination)
        return copied
    finally:
        body.close()
        if temp is not None:
            temp.unlink(missing_ok=True)

def main():
    os.umask(0o077)
    from sqlalchemy import create_engine, text
    from app.services.brain_storage import get_brain_storage
    tenant = json.loads(Path("/run/ak-scope.json").read_text())["selected_scope"]["tenant_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", str(tenant)):
        raise ValueError("Invalid selected tenant")
    source = get_brain_storage()
    if source.name != "s3":
        raise ValueError("Expected existing S3 source storage")
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            if connection.execute(text("SHOW transaction_read_only")).scalar_one() != "on":
                raise ValueError("Database read-only transaction unavailable")
            documents = connection.execute(text(
                "SELECT storage_path,checksum,byte_size FROM knowledge_documents WHERE tenant_id=:tenant ORDER BY id"
            ), {"tenant": tenant}).mappings().all()
            total = sum(row["byte_size"] for row in documents)
            if total > MAX_TOTAL or any(row["byte_size"] < 0 for row in documents):
                raise ValueError("Selected document copy exceeds byte budget")
            seen = set()
            copied = 0
            for row in documents:
                if row["storage_path"] in seen:
                    raise ValueError("Duplicate document storage key")
                seen.add(row["storage_path"])
                copied += copy_document(source.client, source.bucket, row,
                                        Path("/var/lib/ak-companion-brain"), tenant)
    print(json.dumps({"documents_copied": len(documents), "bytes_copied": copied,
                      "source_storage_write": False, "source_database_write": False,
                      "all_document_checksums_verified": True}))

if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Provider errors may contain object names or credentials; never print their strings.
        print("STOP=" + type(error).__name__)
        raise SystemExit(1)
