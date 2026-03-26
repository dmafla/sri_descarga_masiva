import csv
import io
from collections import Counter
from datetime import datetime

from backend.app.config import settings
from backend.app.models import ParsedKey


REQUIRED_COLUMNS = {"CLAVE_ACCESO", "FECHA_EMISION"}


class ParserService:
    def decode_content(self, content: bytes) -> tuple[str, str]:
        try:
            return content.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            return content.decode("latin-1"), "latin-1"

    def parse_source(self, filename: str, content: bytes) -> dict:
        text, encoding = self.decode_content(content)
        lines = text.splitlines()
        if not lines:
            raise ValueError("El archivo esta vacio")

        delimiter = "\t" if "\t" in lines[0] else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        if not reader.fieldnames:
            raise ValueError("No se detecto cabecera en el archivo")

        headers = {header.strip().upper() for header in reader.fieldnames if header}
        missing = REQUIRED_COLUMNS - headers
        if missing:
            raise ValueError(f"Faltan columnas requeridas: {', '.join(sorted(missing))}")

        rows: list[ParsedKey] = []
        invalid_rows: list[dict] = []
        seen: set[str] = set()
        duplicates = 0
        valid_keys = 0
        periods: list[tuple[int, int]] = []

        for idx, row in enumerate(reader, start=2):
            normalized = {str(k).strip().upper(): (v or "").strip() for k, v in row.items()}
            clave = normalized.get("CLAVE_ACCESO", "")
            fecha = normalized.get("FECHA_EMISION", "")

            if not self.is_valid_key(clave):
                invalid_rows.append({"row": idx, "reason": "CLAVE_ACCESO invalida"})
                continue

            parsed_date = self.parse_date(fecha)
            if not parsed_date:
                invalid_rows.append({"row": idx, "reason": "FECHA_EMISION invalida"})
                continue

            valid_keys += 1
            if clave in seen:
                duplicates += 1
                continue

            seen.add(clave)
            periods.append((parsed_date.month, parsed_date.year))
            rows.append(
                ParsedKey(
                    clave_acceso=clave,
                    fecha_emision=parsed_date.date().isoformat(),
                    source_row_number=idx,
                )
            )

        if len(rows) > settings.max_keys_per_run:
            raise ValueError(
                f"El archivo contiene {len(rows)} claves unicas validas y el maximo por corrida es {settings.max_keys_per_run}"
            )

        dominant_month = None
        dominant_year = None
        if periods:
            (dominant_month, dominant_year), _ = Counter(periods).most_common(1)[0]

        return {
            "filename": filename,
            "encoding": encoding,
            "delimiter": "TSV" if delimiter == "\t" else "CSV/TXT",
            "total_rows": max(len(lines) - 1, 0),
            "valid_keys": valid_keys,
            "unique_keys": len(rows),
            "duplicates": duplicates,
            "invalid_rows": invalid_rows,
            "dominant_month": dominant_month,
            "dominant_year": dominant_year,
            "keys": rows,
        }

    @staticmethod
    def is_valid_key(value: str) -> bool:
        return value.isdigit() and len(value) == 49

    @staticmethod
    def parse_date(value: str) -> datetime | None:
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None


parser_service = ParserService()
