from pydantic import BaseModel, Field, field_validator


class DownloadRequest(BaseModel):
    filename: str
    content_b64: str
    workers: int = Field(default=2, ge=1, le=3)

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El nombre de archivo es requerido")
        return cleaned
