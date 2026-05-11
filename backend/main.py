from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import uvicorn
from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

try:
    from .parser import aggregate_schedules, aggregate_to_excel_bytes, parse_pdf_schedule
except ImportError:
    from parser import aggregate_schedules, aggregate_to_excel_bytes, parse_pdf_schedule


app = FastAPI(title="Schedule MVP", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/")
def frontend() -> FileResponse:
    index_path = Path(__file__).resolve().parent.parent / "frontend" / "index.html"
    return FileResponse(index_path)


async def parse_uploads(files: list[UploadFile]) -> dict:
    schedules = []
    for file in files:
        content = await file.read()
        person_name = Path(file.filename or "unknown").stem
        schedules.append(parse_pdf_schedule(content, person_name))
    return aggregate_schedules(schedules)


@app.post("/upload")
async def upload(files: list[UploadFile] = File(...)) -> dict:
    return await parse_uploads(files)


@app.post("/upload-excel")
async def upload_excel(files: list[UploadFile] = File(...)) -> StreamingResponse:
    result = await parse_uploads(files)
    excel_bytes = aggregate_to_excel_bytes(result)
    return StreamingResponse(
        iter([excel_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="schedule-summary.xlsx"'},
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
