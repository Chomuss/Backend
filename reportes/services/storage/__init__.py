from .local import LocalStorage
try:
    from .s3 import S3Storage  # noqa
except Exception:  # pragma: no cover
    S3Storage = None  # type: ignore
