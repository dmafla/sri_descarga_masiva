# Descarga Masiva Facturas SRI

Aplicacion web para validar archivos TXT/TSV del SRI y ejecutar corridas auditables de descarga masiva de comprobantes electronicos recibidos.

## Stack

- Backend: FastAPI
- Frontend: HTML/CSS/JS servido como estatico por FastAPI
- Persistencia: SQLite

## Requisitos

- Python 3.11 o superior
- `pip`

No se requiere Node.js ni una base de datos externa.

## Instalacion local

Desde la raiz del proyecto:

```bash
python -m venv .venv
```

Activa el entorno virtual:

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Instala dependencias:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Ejecucion local

Con el entorno virtual activo:

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8008 --reload
```

Luego abre:

- App: `http://127.0.0.1:8008`
- Health check: `http://127.0.0.1:8008/health`

## Uso en GitHub Codespaces

Este repositorio incluye configuracion para Codespaces en `.devcontainer/devcontainer.json`.

Al abrir el proyecto en un Codespace:

1. Espera a que termine la instalacion automatica de dependencias
2. Ejecuta:

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8008 --reload
```

3. Abre el puerto `8008` desde la pestana `Ports` si no se publica automaticamente

## Variables opcionales

- `SRI_AUTHORIZATION_URL`
- `SRI_CONSULTA_URL`
- `SRI_REQUEST_TIMEOUT`
- `SRI_DEFAULT_WORKERS`
- `SRI_STORAGE_ROOT`

## Estructura relevante

- `backend/main.py`: entrada de FastAPI
- `backend/app/api.py`: endpoints
- `backend/app/services/`: integracion SRI y logica de corrida
- `backend/app/storage/db.py`: inicializacion SQLite
- `backend/static/`: interfaz web servida por FastAPI
- `workspace_data/`: base SQLite y resultados locales de corridas
- `chrome_extension/`: extension alternativa para automatizacion del portal autenticado

## Notas

- La app aplica el limite de 100 claves por corrida
- La base SQLite se crea automaticamente dentro de `workspace_data/`
- La descarga XML es independiente del postproceso XSD/RIDE
- El contraste secundario queda implementado como canal separado y configurable
- Para subir el proyecto a GitHub, no conviene incluir `.venv`, `__pycache__`, `workspace_data/` ni artefactos de corrida
