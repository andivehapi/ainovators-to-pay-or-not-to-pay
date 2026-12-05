"""Serve the local invoice review panel and read-only invoice data API."""

import argparse
import csv
import io
import json
import re
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse, urlsplit

from . import auth, config

ROOT = config.ROOT
PANEL_DIST = ROOT / "panel" / "dist"
VALID_ID = re.compile(r"^[a-zA-Z0-9_-]+$")
_DATASET_CACHE: dict[str, tuple[int, list[dict], str]] = {}


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _invoice_pdf(split: str, invoice_id: str) -> Path | None:
    if split not in {"train", "test"} or not VALID_ID.fullmatch(invoice_id):
        return None
    data_root = config.DATA.resolve()
    return next(
        (
            path
            for path in data_root.glob(f"**/{split}/{invoice_id}.pdf")
            if path.resolve().is_relative_to(data_root)
        ),
        None,
    )


def export_csv(invoices: list[dict]) -> str:
    """The submission CSV of saved rows, byte for byte what `elsinore.run` writes for them."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", "extraction", "disposition"])
    for invoice in sorted(invoices, key=lambda row: row.get("id", "")):
        writer.writerow(
            [
                invoice.get("id", ""),
                json.dumps(invoice.get("extraction", {}), ensure_ascii=False),
                invoice.get("disposition", ""),
            ]
        )
    return output.getvalue()


def load_invoices(split: str) -> tuple[list[dict], str]:
    """Load the saved pipeline results of a split, exactly as the pipeline wrote them."""
    if split not in {"train", "test"}:
        raise ValueError("split must be 'train' or 'test'")
    result_path = config.CACHE / "results" / f"{split}.jsonl"
    source = str(result_path.relative_to(ROOT))
    signature = result_path.stat().st_mtime_ns if result_path.is_file() else 0
    cached = _DATASET_CACHE.get(split)
    if cached and cached[0] == signature:
        return cached[1], cached[2]

    rows = _read_jsonl(result_path)
    # Processing failures and refusals rise to the top of the work queue.
    rows.sort(
        key=lambda row: (
            0 if row.get("error") else 1 if row.get("disposition") == "not_pay" else 2,
            row.get("id", ""),
        )
    )
    _DATASET_CACHE[split] = (signature, rows, source)
    return rows, source


class PanelHandler(SimpleHTTPRequestHandler):
    """Expose invoice records and their local PDFs without allowing file traversal."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PANEL_DIST), **kwargs)

    def _send_json(
        self, payload: object, status: int = 200, headers: dict[str, str] | None = None
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _session_token(self) -> str | None:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        morsel = cookie.get(auth.SESSION_COOKIE)
        return morsel.value if morsel else None

    def _auth_context(self) -> tuple[dict, dict] | None:
        context = getattr(self, "_cached_auth_context", None)
        if context is False:
            return None
        if context is not None:
            return context
        context = auth.get_session(self._session_token())
        self._cached_auth_context = context if context is not None else False
        return context

    def _require_session(self) -> tuple[dict, dict] | None:
        context = self._auth_context()
        if context is None:
            self._send_json({"error": "Authentication required."}, 401)
        return context

    def _cookie_header(self, token: str | None) -> str:
        parts = [f"{auth.SESSION_COOKIE}={token or ''}", "Path=/", "HttpOnly", "SameSite=Lax"]
        if token:
            parts.append(f"Max-Age={auth.SESSION_MAX_AGE}")
        else:
            parts.append("Max-Age=0")
        if auth.COOKIE_SECURE:
            parts.append("Secure")
        return "; ".join(parts)

    def _origin_is_same_site(self) -> bool:
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if not origin or not host:
            return False
        try:
            parsed = urlsplit(origin)
        except ValueError:
            return False
        return parsed.scheme in {"http", "https"} and parsed.netloc.lower() == host.lower()

    def _json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise auth.AuthError("Invalid request body.") from exc
        if length <= 0 or length > 16_384:
            raise auth.AuthError("Invalid request body.")
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise auth.AuthError("Invalid request body.") from exc
        if not isinstance(payload, dict):
            raise auth.AuthError("Invalid request body.")
        return payload

    def _auth_post(self, path: str) -> bool:
        if not path.startswith("/api/auth/"):
            return False
        if not self._origin_is_same_site():
            self._send_json({"error": "Request origin could not be verified."}, 403)
            return True
        try:
            payload = self._json_body()
            if path == "/api/auth/register":
                user = auth.register(
                    str(payload.get("name", "")),
                    str(payload.get("email", "")),
                    str(payload.get("password", "")),
                )
                token, session_id = auth.create_session(
                    user["id"], self.headers.get("User-Agent", "")
                )
                self._send_json(
                    {"user": user, "session_id": session_id},
                    headers={"Set-Cookie": self._cookie_header(token)},
                )
                return True
            if path == "/api/auth/login":
                user = auth.authenticate(
                    str(payload.get("email", "")), str(payload.get("password", ""))
                )
                if user is None:
                    self._send_json({"error": "Email or password is incorrect."}, 401)
                    return True
                token, session_id = auth.create_session(
                    user["id"], self.headers.get("User-Agent", "")
                )
                self._send_json(
                    {"user": user, "session_id": session_id},
                    headers={"Set-Cookie": self._cookie_header(token)},
                )
                return True
            if path == "/api/auth/logout":
                auth.revoke_token(self._session_token())
                self._send_json({"ok": True}, headers={"Set-Cookie": self._cookie_header(None)})
                return True
            if path == "/api/auth/sessions/revoke-others":
                context = self._require_session()
                if context is None:
                    return True
                user, session = context
                removed = auth.revoke_other_sessions(user["id"], session["id"])
                self._send_json({"revoked": removed})
                return True
            match = re.fullmatch(r"/api/auth/sessions/(\d+)/revoke", path)
            if match:
                context = self._require_session()
                if context is None:
                    return True
                user, _ = context
                removed = auth.revoke_session(user["id"], int(match.group(1)))
                self._send_json({"ok": removed}, 200 if removed else 404)
                return True
            self._send_json({"error": "Not found."}, 404)
        except auth.AuthError as exc:
            self._send_json({"error": str(exc)}, 400)
        return True

    def do_POST(self) -> None:
        if self._auth_post(urlparse(self.path).path):
            return
        self._send_json({"error": "Not found."}, 404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/auth/session":
            context = self._auth_context()
            if context is None:
                headers = (
                    {"Set-Cookie": self._cookie_header(None)} if self._session_token() else None
                )
                self._send_json({"user": None, "session": None}, headers=headers)
            else:
                user, session = context
                self._send_json({"user": user, "session": session})
            return
        if parsed.path == "/api/auth/sessions":
            context = self._require_session()
            if context is None:
                return
            user, session = context
            self._send_json({"sessions": auth.list_sessions(user["id"], session["id"])})
            return
        if parsed.path.startswith("/api/") and not self._require_session():
            return
        if parsed.path == "/api/invoices":
            split = parse_qs(parsed.query).get("split", ["test"])[0]
            if split not in {"train", "test"}:
                self._send_json({"error": "split must be 'train' or 'test'"}, 400)
                return
            invoices, source = load_invoices(split)
            self._send_json({"split": split, "source": source, "invoices": invoices})
            return
        if parsed.path == "/api/export":
            split = parse_qs(parsed.query).get("split", ["test"])[0]
            if split not in {"train", "test"}:
                self._send_json({"error": "split must be 'train' or 'test'"}, 400)
                return
            invoices, _ = load_invoices(split)
            body = export_csv(invoices).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{split}_invoices.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path.startswith("/api/document/"):
            parts = [unquote(part) for part in parsed.path.split("/")]
            if len(parts) != 5 or parts[2] != "document":
                self.send_error(404)
                return
            # The route is /api/document/{split}/{invoice-id}; trailing slashes are rejected.
            split, invoice_id = parts[3], parts[4]
            if not VALID_ID.fullmatch(invoice_id) or split not in {"train", "test"}:
                self.send_error(404)
                return
            self._serve_pdf(split, invoice_id)
            return
        if parsed.path == "/" and not (PANEL_DIST / "index.html").is_file():
            self._send_json(
                {
                    "message": "The invoice panel has not been built yet.",
                    "next": "cd panel && npm install && npm run build",
                },
                503,
            )
            return
        super().do_GET()

    def _serve_pdf(self, split: str, invoice_id: str) -> None:
        pdf = _invoice_pdf(split, invoice_id)
        if pdf is None:
            self.send_error(404, "Source PDF is not available")
            return
        body = pdf.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'inline; filename="{invoice_id}.pdf"')
        self.send_header("Cache-Control", "private, max-age=300")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Elsinore invoice review panel.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    auth.initialize()
    server = ThreadingHTTPServer((args.host, args.port), PanelHandler)
    print(f"Invoice panel listening at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping invoice panel.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
