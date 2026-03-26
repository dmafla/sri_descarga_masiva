import sqlite3
from contextlib import contextmanager

from backend.app.config import settings


def initialize_database() -> None:
    settings.storage_root.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.database_path) as connection:
        connection.execute("PRAGMA journal_mode=WAL;")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                source_filename TEXT NOT NULL,
                source_snapshot_path TEXT NOT NULL,
                source_encoding TEXT NOT NULL,
                dominant_month INTEGER,
                dominant_year INTEGER,
                total_rows INTEGER NOT NULL,
                total_valid_keys INTEGER NOT NULL,
                total_unique_keys INTEGER NOT NULL,
                queued INTEGER NOT NULL DEFAULT 0,
                attempted INTEGER NOT NULL DEFAULT 0,
                authorized INTEGER NOT NULL DEFAULT 0,
                xml_saved INTEGER NOT NULL DEFAULT 0,
                transport_errors INTEGER NOT NULL DEFAULT 0,
                business_errors INTEGER NOT NULL DEFAULT 0,
                postprocess_errors INTEGER NOT NULL DEFAULT 0,
                warnings_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                workers INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                finished_at TEXT,
                zip_path TEXT,
                report_path TEXT
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                clave_acceso TEXT NOT NULL,
                fecha_emision TEXT NOT NULL,
                source_row_number INTEGER NOT NULL,
                status TEXT NOT NULL,
                sri_ws_used TEXT,
                http_status INTEGER,
                http_elapsed_ms INTEGER,
                soap_status TEXT,
                soap_fault_code TEXT,
                soap_fault_string TEXT,
                sri_identifier TEXT,
                sri_message_type TEXT,
                sri_additional_info TEXT,
                estado_sri TEXT,
                classification_final TEXT,
                download_status TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                last_attempt_at TEXT,
                xml_extracted_ok INTEGER NOT NULL DEFAULT 0,
                xml_saved_ok INTEGER NOT NULL DEFAULT 0,
                xsd_valid INTEGER,
                ride_generated INTEGER,
                file_write_error TEXT,
                raw_response_path TEXT,
                xml_path TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(run_id, clave_acceso)
            );

            CREATE TABLE IF NOT EXISTS document_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                clave_acceso TEXT,
                level TEXT NOT NULL,
                stage TEXT NOT NULL,
                message TEXT NOT NULL,
                payload_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS key_history (
                clave_acceso TEXT PRIMARY KEY,
                last_run_id TEXT NOT NULL,
                last_status TEXT NOT NULL,
                xml_path TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )


@contextmanager
def get_connection():
    connection = sqlite3.connect(settings.database_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()
