import os
from pathlib import Path


class Settings:
    app_name = "DESCARGA MASIVA FACTURAS SRI"
    storage_root = Path(os.getenv("SRI_STORAGE_ROOT", "workspace_data")).resolve()
    database_path = storage_root / "app.db"
    authorization_url = os.getenv(
        "SRI_AUTHORIZATION_URL",
        "https://cel.sri.gob.ec/comprobantes-electronicos-ws/AutorizacionComprobantesOffline",
    )
    consulta_url = os.getenv(
        "SRI_CONSULTA_URL",
        "https://cel.sri.gob.ec/comprobantes-electronicos-ws/ConsultaComprobante",
    )
    request_timeout = float(os.getenv("SRI_REQUEST_TIMEOUT", "25"))
    default_workers = int(os.getenv("SRI_DEFAULT_WORKERS", "2"))
    safe_workers = 1
    max_workers = 3
    max_keys_per_run = 100
    max_attempts = 3
    retry_base_delay = 1.0
    inter_request_delay = 0.35


settings = Settings()
