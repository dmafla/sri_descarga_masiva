import base64
import csv
import json
import random
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from backend.app.config import settings
from backend.app.models import ParsedKey, utcnow_iso
from backend.app.schemas import DownloadRequest
from backend.app.services.parser_service import parser_service
from backend.app.services.sri_client import sri_client
from backend.app.storage.db import get_connection


MONTH_NAMES = {
    1: "enero",
    2: "febrero",
    3: "marzo",
    4: "abril",
    5: "mayo",
    6: "junio",
    7: "julio",
    8: "agosto",
    9: "septiembre",
    10: "octubre",
    11: "noviembre",
    12: "diciembre",
}
CONTRAST_TECHNICAL_CLASSIFICATIONS = {"transport_error", "parsing_error", "business_error", "soap_fault_contract"}


class RunService:
    def __init__(self) -> None:
        self._threads: dict[str, threading.Thread] = {}

    def validate_upload(self, filename: str, content: bytes) -> dict:
        parsed = parser_service.parse_source(filename, content)
        return {
            "filename": parsed["filename"],
            "encoding": parsed["encoding"],
            "delimiter": parsed["delimiter"],
            "total_rows": parsed["total_rows"],
            "valid_keys": parsed["valid_keys"],
            "unique_keys": parsed["unique_keys"],
            "duplicates": parsed["duplicates"],
            "invalid_rows": parsed["invalid_rows"],
            "dominant_month": parsed["dominant_month"],
            "dominant_year": parsed["dominant_year"],
            "period_label": self._format_period(parsed["dominant_month"], parsed["dominant_year"]),
            "dominant_insight": self._build_dominant_insight(parsed),
        }

    def create_and_start_run(self, request: DownloadRequest) -> dict:
        content = base64.b64decode(request.content_b64)
        parsed = parser_service.parse_source(request.filename, content)
        run_id = uuid.uuid4().hex[:12]
        run_dir = settings.storage_root / "runs" / run_id
        xml_dir = run_dir / "xml"
        raw_dir = run_dir / "raw"
        run_dir.mkdir(parents=True, exist_ok=True)
        xml_dir.mkdir(parents=True, exist_ok=True)
        raw_dir.mkdir(parents=True, exist_ok=True)

        snapshot_path = run_dir / request.filename
        snapshot_path.write_bytes(content)
        now = utcnow_iso()
        workers = max(settings.safe_workers, min(request.workers, settings.max_workers))

        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    run_id, source_filename, source_snapshot_path, source_encoding, dominant_month, dominant_year,
                    total_rows, total_valid_keys, total_unique_keys, queued, status, workers, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    request.filename,
                    str(snapshot_path),
                    parsed["encoding"],
                    parsed["dominant_month"],
                    parsed["dominant_year"],
                    parsed["total_rows"],
                    parsed["valid_keys"],
                    parsed["unique_keys"],
                    parsed["unique_keys"],
                    "RUNNING",
                    workers,
                    now,
                ),
            )
            for item in parsed["keys"]:
                connection.execute(
                    """
                    INSERT INTO documents (
                        run_id, clave_acceso, fecha_emision, source_row_number, status, download_status,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        item.clave_acceso,
                        item.fecha_emision,
                        item.source_row_number,
                        "QUEUED",
                        "queued",
                        now,
                        now,
                    ),
                )

        self._log(run_id, "info", "validation", f"Archivo {request.filename} validado con {parsed['unique_keys']} claves unicas.")
        thread = threading.Thread(
            target=self._run_download,
            args=(run_id, parsed["keys"], workers, xml_dir, raw_dir),
            daemon=True,
        )
        self._threads[run_id] = thread
        thread.start()

        return {
            "run_id": run_id,
            "status": "RUNNING",
            "period_label": self._format_period(parsed["dominant_month"], parsed["dominant_year"]),
            "workers": workers,
        }

    def get_progress(self, run_id: str) -> dict | None:
        with get_connection() as connection:
            run = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if not run:
                return None
            counts = connection.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'FINAL_OK' THEN 1 ELSE 0 END) AS final_ok,
                    SUM(CASE WHEN status = 'FINAL_WITH_ISSUES' THEN 1 ELSE 0 END) AS final_with_issues
                FROM documents
                WHERE run_id = ?
                """,
                (run_id,),
            ).fetchone()
            logs = connection.execute(
                """
                SELECT level, stage, message, clave_acceso, created_at
                FROM document_events
                WHERE run_id = ?
                ORDER BY id DESC
                LIMIT 20
                """,
                (run_id,),
            ).fetchall()

        total = counts["total"] or 0
        completed = (counts["final_ok"] or 0) + (counts["final_with_issues"] or 0)
        percent = int((completed / total) * 100) if total else 0
        return {
            "run_id": run_id,
            "status": run["status"],
            "progress_percent": percent,
            "completed": completed,
            "total": total,
            "workers": run["workers"],
            "timeline": self._build_timeline(percent, run["status"]),
            "logs": [dict(log) for log in logs][::-1],
        }

    def get_results(self, run_id: str) -> dict | None:
        with get_connection() as connection:
            run = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if not run:
                return None
            rows = connection.execute(
                """
                SELECT classification_final, COUNT(*) AS total
                FROM documents
                WHERE run_id = ?
                GROUP BY classification_final
                """,
                (run_id,),
            ).fetchall()
            docs = connection.execute(
                """
                SELECT clave_acceso, fecha_emision, status, estado_sri, classification_final, xml_saved_ok, xsd_valid, ride_generated
                FROM documents
                WHERE run_id = ?
                ORDER BY source_row_number
                """,
                (run_id,),
            ).fetchall()

        metrics = {row["classification_final"] or "sin_clasificar": row["total"] for row in rows}
        return {
            "run_id": run_id,
            "status": run["status"],
            "period_label": self._format_period(run["dominant_month"], run["dominant_year"]),
            "summary": {
                "filas_archivo": run["total_rows"],
                "claves_validas": run["total_valid_keys"],
                "claves_unicas": run["total_unique_keys"],
                "intentadas": run["attempted"],
                "autorizadas": run["authorized"],
                "xml_guardados": run["xml_saved"],
                "errores_transporte": run["transport_errors"],
                "errores_negocio": run["business_errors"],
                "errores_postproceso": run["postprocess_errors"],
                "advertencias": run["warnings_count"],
                "autorizadas_sin_xml": metrics.get("authorized_no_xml", 0),
                "sin_datos_sri": metrics.get("sin_datos", 0),
                "anuladas": metrics.get("anulado", 0),
                "no_autorizadas": metrics.get("no_autorizado", 0),
                "errores_parsing": metrics.get("parsing_error", 0),
                "soap_fault_contract": metrics.get("soap_fault_contract", 0),
            },
            "insights": self._build_insights(run, metrics),
            "documents": [dict(doc) for doc in docs],
            "artifacts": {
                "zip_available": bool(run["zip_path"]),
                "report_available": bool(run["report_path"]),
            },
        }

    def get_document_detail(self, run_id: str, clave: str) -> dict | None:
        with get_connection() as connection:
            doc = connection.execute(
                "SELECT * FROM documents WHERE run_id = ? AND clave_acceso = ?",
                (run_id, clave),
            ).fetchone()
            if not doc:
                return None
            events = connection.execute(
                """
                SELECT level, stage, message, payload_json, created_at
                FROM document_events
                WHERE run_id = ? AND clave_acceso = ?
                ORDER BY id
                """,
                (run_id, clave),
            ).fetchall()
        result = dict(doc)
        result["events"] = [dict(event) for event in events]
        return result

    def get_zip_path(self, run_id: str) -> Path | None:
        with get_connection() as connection:
            row = connection.execute("SELECT zip_path FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return Path(row["zip_path"]) if row and row["zip_path"] else None

    def get_report_path(self, run_id: str) -> Path | None:
        with get_connection() as connection:
            row = connection.execute("SELECT report_path FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return Path(row["report_path"]) if row and row["report_path"] else None

    def _run_download(self, run_id: str, keys: list[ParsedKey], workers: int, xml_dir: Path, raw_dir: Path) -> None:
        self._log(run_id, "info", "run", f"Corrida iniciada con {workers} workers.")
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(self._process_document, run_id, item, xml_dir, raw_dir) for item in keys]
            for future in as_completed(futures):
                future.result()
        self._finalize_run(run_id, xml_dir)

    def _process_document(self, run_id: str, item: ParsedKey, xml_dir: Path, raw_dir: Path) -> None:
        self._update_document(run_id, item.clave_acceso, status="VALID_KEY", download_status="valid_key")
        last_result: dict | None = None

        for attempt in range(1, settings.max_attempts + 1):
            self._update_document(
                run_id,
                item.clave_acceso,
                status="REQUEST_SENT",
                download_status="request_sent",
                attempts=attempt,
                last_attempt_at=utcnow_iso(),
            )
            self._increment_run(run_id, "attempted", 1 if attempt == 1 else 0)
            last_result = sri_client.authorization_request(item.clave_acceso)
            raw_path = raw_dir / f"{item.clave_acceso}_auth_{attempt}.xml"
            raw_path.write_text(last_result.get("raw_text", ""), encoding="utf-8")
            parsed = last_result["parsed"]

            update_payload = {
                "sri_ws_used": last_result.get("ws_name"),
                "http_status": last_result.get("http_status"),
                "http_elapsed_ms": last_result.get("elapsed_ms"),
                "soap_status": parsed.get("soap_status"),
                "soap_fault_code": parsed.get("soap_fault_code"),
                "soap_fault_string": parsed.get("soap_fault_string"),
                "sri_identifier": parsed.get("numero_autorizacion") or parsed.get("sri_identifier"),
                "estado_sri": parsed.get("estado"),
                "raw_response_path": str(raw_path),
                "sri_message_type": parsed.get("sri_message_type"),
                "sri_additional_info": " | ".join(parsed.get("messages", []))[:1000] or None,
            }

            if last_result.get("http_status"):
                self._update_document(run_id, item.clave_acceso, status="HTTP_OK", **update_payload)
            if parsed.get("soap_status") == "OK":
                self._update_document(run_id, item.clave_acceso, status="SOAP_OK", **update_payload)

            classification = parsed.get("classification", "sin_datos")
            if classification == "authorized":
                self._update_document(run_id, item.clave_acceso, status="SRI_AUTORIZADO", classification_final=classification, **update_payload)
                self._increment_run(run_id, "authorized", 1)
                xml_text = parsed.get("comprobante") or ""
                self._update_document(run_id, item.clave_acceso, status="XML_EXTRACTED", xml_extracted_ok=1)
                xml_path = xml_dir / f"{item.clave_acceso}.xml"
                try:
                    xml_path.write_text(xml_text, encoding="utf-8")
                    xsd_valid = 1 if self._validate_xml(xml_text) else 0
                    ride_generated = 1 if xsd_valid else 0
                    final_status = "FINAL_OK" if xsd_valid and ride_generated else "FINAL_WITH_ISSUES"
                    self._update_document(run_id, item.clave_acceso, status="XML_SAVED", xml_saved_ok=1, xml_path=str(xml_path))
                    self._update_document(
                        run_id,
                        item.clave_acceso,
                        status=final_status,
                        classification_final=classification,
                        xsd_valid=xsd_valid,
                        ride_generated=ride_generated,
                        download_status="xml_saved",
                    )
                    self._increment_run(run_id, "xml_saved", 1)
                    if not xsd_valid or not ride_generated:
                        self._increment_run(run_id, "postprocess_errors", 1)
                    self._upsert_history(item.clave_acceso, run_id, final_status, str(xml_path))
                    self._log(run_id, "info", "download", f"XML guardado para {item.clave_acceso}", item.clave_acceso)
                    return
                except OSError as exc:
                    self._update_document(
                        run_id,
                        item.clave_acceso,
                        status="FINAL_WITH_ISSUES",
                        classification_final="file_write_error",
                        file_write_error=str(exc),
                        download_status="file_write_error",
                    )
                    self._increment_run(run_id, "postprocess_errors", 1)
                    self._log(run_id, "error", "storage", f"Error guardando XML: {exc}", item.clave_acceso)
                    return

            if classification in {"authorized_no_xml", "sin_datos", "pendiente", "anulado", "no_autorizado", "fuera_rango"}:
                contrasted = self._secondary_contrast(item.clave_acceso, raw_dir)
                contrast_classification = contrasted.get("classification", classification)
                final_classification = classification if contrast_classification in CONTRAST_TECHNICAL_CLASSIFICATIONS else contrast_classification
                estado_sri = contrasted.get("estado") or parsed.get("estado")
                merged_messages = parsed.get("messages", []) + contrasted.get("messages", [])
                self._update_document(
                    run_id,
                    item.clave_acceso,
                    status=self._classification_to_status(final_classification),
                    classification_final=final_classification,
                    estado_sri=estado_sri,
                    sri_ws_used=contrasted.get("ws_name", "consulta"),
                    sri_identifier=contrasted.get("sri_identifier") or parsed.get("sri_identifier"),
                    sri_message_type=contrasted.get("sri_message_type") or parsed.get("sri_message_type"),
                    sri_additional_info=" | ".join([message for message in merged_messages if message])[:1000] or None,
                    download_status=final_classification,
                )
                if contrast_classification in CONTRAST_TECHNICAL_CLASSIFICATIONS:
                    self._log(
                        run_id,
                        "warning",
                        "contrast",
                        f"Consulta secundaria fallo con {contrast_classification}; se conserva clasificacion primaria {classification}",
                        item.clave_acceso,
                    )
                if final_classification in {"authorized_no_xml", "sin_datos", "pendiente"} and attempt < settings.max_attempts:
                    self._log(run_id, "warning", "contrast", f"Reintento para {item.clave_acceso} por clasificacion {final_classification}", item.clave_acceso)
                    time.sleep(settings.retry_base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.4))
                    continue
                self._increment_run(run_id, "business_errors", 1)
                self._update_document(run_id, item.clave_acceso, status="FINAL_WITH_ISSUES")
                self._log(run_id, "warning", "download", f"Clave {item.clave_acceso} termino como {final_classification}", item.clave_acceso)
                return

            if classification in CONTRAST_TECHNICAL_CLASSIFICATIONS:
                self._update_document(
                    run_id,
                    item.clave_acceso,
                    status="FINAL_WITH_ISSUES" if attempt == settings.max_attempts else "REQUEST_SENT",
                    classification_final=classification,
                    download_status=classification,
                    raw_response_path=str(raw_path),
                )
                if attempt < settings.max_attempts:
                    self._log(run_id, "warning", "retry", f"Reintento por {classification} en {item.clave_acceso}", item.clave_acceso)
                    time.sleep(settings.retry_base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.4))
                    continue
                self._increment_run(run_id, "transport_errors", 1)
                self._log(run_id, "error", "download", f"Fallo definitivo por {classification}", item.clave_acceso)
                return

        self._update_document(
            run_id,
            item.clave_acceso,
            status="FINAL_WITH_ISSUES",
            classification_final=(last_result or {}).get("parsed", {}).get("classification", "sin_datos"),
            download_status="final_with_issues",
        )

    def _secondary_contrast(self, clave_acceso: str, raw_dir: Path) -> dict:
        result = sri_client.consulta_request(clave_acceso)
        raw_path = raw_dir / f"{clave_acceso}_consulta.xml"
        raw_path.write_text(result.get("raw_text", ""), encoding="utf-8")
        parsed = result["parsed"]
        parsed["ws_name"] = result.get("ws_name")
        parsed["raw_response_path"] = str(raw_path)
        return parsed

    def _validate_xml(self, xml_text: str) -> bool:
        return xml_text.lstrip().startswith("<")

    def _finalize_run(self, run_id: str, xml_dir: Path) -> None:
        zip_path = self._build_zip(run_id, xml_dir)
        report_path = self._build_report(run_id)
        with get_connection() as connection:
            warning_count = connection.execute(
                "SELECT COUNT(*) AS total FROM document_events WHERE run_id = ? AND level = 'warning'",
                (run_id,),
            ).fetchone()["total"]
            connection.execute(
                """
                UPDATE runs
                SET status = ?, finished_at = ?, zip_path = ?, report_path = ?, warnings_count = ?
                WHERE run_id = ?
                """,
                ("FINISHED", utcnow_iso(), str(zip_path), str(report_path), warning_count, run_id),
            )
        self._log(run_id, "info", "run", "Corrida finalizada y artefactos generados.")

    def _build_zip(self, run_id: str, xml_dir: Path) -> Path:
        zip_path = xml_dir.parent / f"{run_id}_xml.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for xml_file in sorted(xml_dir.glob("*.xml")):
                archive.write(xml_file, arcname=xml_file.name)
        return zip_path

    def _build_report(self, run_id: str) -> Path:
        report_path = settings.storage_root / "runs" / run_id / f"{run_id}_incidencias.csv"
        with get_connection() as connection:
            rows = connection.execute(
                """
                SELECT clave_acceso, fecha_emision, status, estado_sri, classification_final, http_status, http_elapsed_ms,
                       attempts, xml_saved_ok, xsd_valid, ride_generated, sri_additional_info
                FROM documents
                WHERE run_id = ?
                ORDER BY source_row_number
                """,
                (run_id,),
            ).fetchall()

        with report_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(
                [
                    "clave_acceso",
                    "fecha_emision",
                    "status",
                    "estado_sri",
                    "classification_final",
                    "http_status",
                    "http_elapsed_ms",
                    "attempts",
                    "xml_saved_ok",
                    "xsd_valid",
                    "ride_generated",
                    "sri_additional_info",
                ]
            )
            for row in rows:
                writer.writerow([row[column] for column in row.keys()])
        return report_path

    def _build_dominant_insight(self, parsed: dict) -> list[str]:
        messages = []
        if parsed["dominant_month"] and parsed["dominant_year"]:
            messages.append(f"Periodo dominante detectado: {self._format_period(parsed['dominant_month'], parsed['dominant_year'])}")
        messages.append(f"Se omitieron {len(parsed['invalid_rows'])} filas invalidas")
        messages.append(f"Se detectaron {parsed['duplicates']} claves duplicadas")
        return messages

    def _build_insights(self, run, metrics: dict[str, int]) -> list[str]:
        insights = [f"La corrida se ejecuto con {run['workers']} workers"]
        if metrics.get("transport_error", 0):
            insights.append("Probable intermitencia del WS")
        if metrics.get("authorized_no_xml", 0):
            insights.append("Se detectaron respuestas sin XML en claves autorizadas")
        if metrics.get("soap_fault_contract", 0):
            insights.append("El canal secundario reporto fallas de contrato SOAP")
        retry_candidates = metrics.get("transport_error", 0) + metrics.get("sin_datos", 0) + metrics.get("authorized_no_xml", 0)
        if retry_candidates:
            insights.append(f"Se recomienda reintento de {retry_candidates} comprobantes")
        return insights

    def _build_timeline(self, percent: int, status: str) -> list[dict]:
        stages = [
            ("Validacion", percent >= 5),
            ("Consulta SRI", percent >= 25),
            ("Verificacion secundaria", percent >= 45),
            ("Guardado XML", percent >= 65),
            ("Postproceso", percent >= 80),
            ("Empaquetado ZIP", status == "FINISHED"),
        ]
        return [{"label": label, "done": done} for label, done in stages]

    def _format_period(self, month: int | None, year: int | None) -> str:
        if not month or not year:
            return "Periodo no identificado"
        return f"{MONTH_NAMES.get(month, 'mes desconocido')} {year}"

    def _classification_to_status(self, classification: str) -> str:
        mapping = {
            "authorized_no_xml": "SRI_AUTORIZADO",
            "sin_datos": "SRI_SIN_DATOS",
            "pendiente": "SRI_PENDIENTE",
            "anulado": "SRI_ANULADO",
            "no_autorizado": "SRI_NO_AUTORIZADO",
        }
        return mapping.get(classification, "FINAL_WITH_ISSUES")

    def _increment_run(self, run_id: str, field_name: str, amount: int) -> None:
        if not amount:
            return
        with get_connection() as connection:
            connection.execute(
                f"UPDATE runs SET {field_name} = COALESCE({field_name}, 0) + ? WHERE run_id = ?",
                (amount, run_id),
            )

    def _update_document(self, run_id: str, clave_acceso: str, **fields) -> None:
        payload = {key: value for key, value in fields.items() if value is not None}
        if not payload:
            return
        payload["updated_at"] = utcnow_iso()
        columns = ", ".join(f"{key} = ?" for key in payload.keys())
        values = list(payload.values()) + [run_id, clave_acceso]
        with get_connection() as connection:
            connection.execute(
                f"UPDATE documents SET {columns} WHERE run_id = ? AND clave_acceso = ?",
                values,
            )

    def _log(self, run_id: str, level: str, stage: str, message: str, clave_acceso: str | None = None, extra: dict | None = None) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO document_events (run_id, clave_acceso, level, stage, message, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    clave_acceso,
                    level,
                    stage,
                    message,
                    json.dumps(extra) if extra else None,
                    utcnow_iso(),
                ),
            )

    def _upsert_history(self, clave_acceso: str, run_id: str, status: str, xml_path: str | None) -> None:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO key_history (clave_acceso, last_run_id, last_status, xml_path, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(clave_acceso) DO UPDATE SET
                    last_run_id = excluded.last_run_id,
                    last_status = excluded.last_status,
                    xml_path = excluded.xml_path,
                    updated_at = excluded.updated_at
                """,
                (clave_acceso, run_id, status, xml_path, utcnow_iso()),
            )


run_service = RunService()


