from __future__ import annotations
class S3Storage:
    def save(self, path: str, content_path):
        raise NotImplementedError("Configura boto3 y credenciales para usar S3Storage")
