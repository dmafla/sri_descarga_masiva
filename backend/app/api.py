from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from backend.app.schemas import DownloadRequest
from backend.app.services.run_service import run_service


router = APIRouter()


@router.get("/health")
def healthcheck() -> dict:
    return {"status": "ok"}


@router.post("/validate")
async def validate_source(file: UploadFile = File(...)) -> dict:
    content = await file.read()
    return run_service.validate_upload(filename=file.filename or "archivo.txt", content=content)


@router.post("/download")
async def start_download(request: DownloadRequest) -> dict:
    try:
        return run_service.create_and_start_run(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/progress/{run_id}")
def get_progress(run_id: str) -> dict:
    data = run_service.get_progress(run_id)
    if not data:
        raise HTTPException(status_code=404, detail="Corrida no encontrada")
    return data


@router.get("/results/{run_id}")
def get_results(run_id: str) -> dict:
    data = run_service.get_results(run_id)
    if not data:
        raise HTTPException(status_code=404, detail="Corrida no encontrada")
    return data


@router.get("/download-zip/{run_id}")
def download_zip(run_id: str) -> FileResponse:
    zip_path = run_service.get_zip_path(run_id)
    if not zip_path:
        raise HTTPException(status_code=404, detail="ZIP no disponible")
    return FileResponse(zip_path, media_type="application/zip", filename=zip_path.name)


@router.get("/download-report/{run_id}")
def download_report(run_id: str) -> FileResponse:
    report_path = run_service.get_report_path(run_id)
    if not report_path:
        raise HTTPException(status_code=404, detail="Reporte no disponible")
    return FileResponse(report_path, media_type="text/csv", filename=report_path.name)


@router.get("/document/{run_id}/{clave}")
def get_document(run_id: str, clave: str) -> dict:
    data = run_service.get_document_detail(run_id, clave)
    if not data:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return data
