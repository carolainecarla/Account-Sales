"""Armazenamento dos recibos: sistema de arquivos local ou S3/MinIO.

Chave: ``{cnpj}/{obrigacao}/{periodo}/{sha256[:12]}_{arquivo}`` — organizada por cliente
e período, e endereçada por conteúdo (o mesmo arquivo baixado duas vezes não duplica).
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .config import Settings

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = _SAFE.sub("_", base).strip("._") or "arquivo"
    return cleaned[:150]


def build_key(cnpj: str, obligation: str, period: str, filename: str, sha256: str) -> str:
    return f"{cnpj}/{obligation}/{period}/{sha256[:12]}_{safe_filename(filename)}"


class ReceiptStorage(ABC):
    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str) -> None: ...

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        """Grava a partir de um arquivo em disco (implementações fazem streaming)."""
        self.put(key, path.read_bytes(), content_type)

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def delete(self, key: str) -> None:
        """Remove o objeto; não falha se ele já não existir (descarte é idempotente)."""


class LocalStorage(ReceiptStorage):
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise ValueError(f"chave fora do diretório de armazenamento: {key}")
        return p

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o640)
            os.replace(tmp, path)  # gravação atômica
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as out, path.open("rb") as src:
                shutil.copyfileobj(src, out, 1024 * 1024)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(tmp, 0o640)
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def delete(self, key: str) -> None:
        path = self._path(key)
        path.unlink(missing_ok=True)
        # remove pastas vazias ({cnpj}/{obrigacao}/{periodo}) sem sair da raiz
        parent = path.parent
        while parent != self.root and parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent


class S3Storage(ReceiptStorage):
    def __init__(
        self,
        bucket: str,
        prefix: str = "",
        endpoint_url: str | None = None,
        region: str | None = None,
        sse: str | None = "AES256",
        kms_key_id: str | None = None,
        client: Any = None,
    ) -> None:
        if client is None:
            import boto3  # dependência opcional: pip install .[s3]

            client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region)
        self._s3 = client
        self._bucket = bucket
        self._prefix = prefix.strip("/")
        self._sse = sse
        self._kms = kms_key_id

    def _k(self, key: str) -> str:
        return f"{self._prefix}/{key}" if self._prefix else key

    def put(self, key: str, data: bytes, content_type: str) -> None:
        extra: dict[str, Any] = {"ContentType": content_type}
        if self._sse:
            extra["ServerSideEncryption"] = self._sse
            if self._sse == "aws:kms" and self._kms:
                extra["SSEKMSKeyId"] = self._kms
        self._s3.put_object(Bucket=self._bucket, Key=self._k(key), Body=data, **extra)

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        extra: dict[str, Any] = {"ContentType": content_type}
        if self._sse:
            extra["ServerSideEncryption"] = self._sse
            if self._sse == "aws:kms" and self._kms:
                extra["SSEKMSKeyId"] = self._kms
        self._s3.upload_file(str(path), self._bucket, self._k(key), ExtraArgs=extra)  # multipart automático

    def get(self, key: str) -> bytes:
        return self._s3.get_object(Bucket=self._bucket, Key=self._k(key))["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            self._s3.head_object(Bucket=self._bucket, Key=self._k(key))
            return True
        except Exception:  # noqa: BLE001 - botocore ClientError 404
            return False

    def delete(self, key: str) -> None:
        # Em bucket com versionamento isto cria um "delete marker": configure no bucket
        # NoncurrentVersionExpiration para as versões antigas sumirem de fato.
        self._s3.delete_object(Bucket=self._bucket, Key=self._k(key))


def build_storage(settings: Settings) -> ReceiptStorage:
    if settings.storage_backend == "s3":
        if not settings.s3_bucket:
            raise ValueError("FRA_S3_BUCKET é obrigatório para storage s3")
        return S3Storage(
            settings.s3_bucket, settings.s3_prefix, settings.s3_endpoint_url,
            settings.s3_region, settings.s3_sse, settings.s3_kms_key_id,
        )
    return LocalStorage(settings.storage_root)
