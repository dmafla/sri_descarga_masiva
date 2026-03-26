from dataclasses import dataclass
from datetime import datetime


DOCUMENT_STATES = [
    "VALID_KEY",
    "QUEUED",
    "REQUEST_SENT",
    "HTTP_OK",
    "SOAP_OK",
    "SRI_AUTORIZADO",
    "SRI_NO_AUTORIZADO",
    "SRI_PENDIENTE",
    "SRI_ANULADO",
    "SRI_SIN_DATOS",
    "XML_EXTRACTED",
    "XML_SAVED",
    "XSD_OK",
    "XSD_ERROR",
    "RIDE_OK",
    "RIDE_ERROR",
    "FINAL_OK",
    "FINAL_WITH_ISSUES",
]


@dataclass
class ParsedKey:
    clave_acceso: str
    fecha_emision: str
    source_row_number: int


def utcnow_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"
