from __future__ import annotations

import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from parser import aggregate_schedules, aggregate_to_excel_bytes, parse_pdf_schedule


ROOT = Path(__file__).resolve().parent.parent
BOUNDARY_PATTERN = re.compile(r'boundary="?([^";]+)"?')
FILENAME_PATTERN = re.compile(r'filename="([^"]*)"')


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, bytes]]:
    boundary_match = BOUNDARY_PATTERN.search(content_type)
    if not boundary_match:
        return []

    boundary = ("--" + boundary_match.group(1)).encode()
    files = []
    for part in body.split(boundary):
        part = part.strip()
        if not part or part == b"--":
            continue
        if part.endswith(b"--"):
            part = part[:-2].strip()
        if b"\r\n\r\n" not in part:
            continue

        raw_headers, content = part.split(b"\r\n\r\n", 1)
        headers = raw_headers.decode("utf-8", errors="ignore")
        filename_match = FILENAME_PATTERN.search(headers)
        if not filename_match:
            continue
        files.append((filename_match.group(1) or "unknown.pdf", content.rstrip(b"\r\n")))

    return files


def parse_files(files: list[tuple[str, bytes]]) -> dict:
    schedules = []
    for filename, content in files:
        schedules.append(parse_pdf_schedule(content, Path(filename).stem))
    return aggregate_schedules(schedules)


class ScheduleHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            self.send_json({"ok": True})
            return
        if path in {"/", "/index.html"}:
            self.send_file(ROOT / "frontend" / "index.html", "text/html; charset=utf-8")
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            files = self.read_files()
            if path == "/upload":
                self.send_json(parse_files(files))
                return
            if path == "/upload-excel":
                result = parse_files(files)
                self.send_bytes(
                    aggregate_to_excel_bytes(result),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    {"Content-Disposition": 'attachment; filename="schedule-summary.xlsx"'},
                )
                return
            self.send_error(HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self.send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    def read_files(self) -> list[tuple[str, bytes]]:
        content_length = int(self.headers.get("Content-Length", "0"))
        content_type = self.headers.get("Content-Type", "")
        body = self.rfile.read(content_length)
        files = parse_multipart(body, content_type)
        if not files:
            raise ValueError("No PDF files uploaded")
        return files

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_bytes(data, "application/json; charset=utf-8", status=status)

    def send_file(self, path: Path, content_type: str) -> None:
        self.send_bytes(path.read_bytes(), content_type)

    def send_bytes(
        self,
        data: bytes,
        content_type: str,
        headers: dict[str, str] | None = None,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer(("127.0.0.1", 8000), ScheduleHandler)
    print("Schedule MVP running at http://127.0.0.1:8000")
    server.serve_forever()


if __name__ == "__main__":
    main()
