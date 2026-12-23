"""Serve just the public GPU Watch snapshot to a local reverse proxy."""
import os
from pathlib import Path
import stat

ADDRESS = "127.0.0.1:8767"
PAGE = Path(__file__).resolve().with_name("latest.public.html")
HEADERS = (
    ("Content-Type", "text/html; charset=utf-8"),
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
     "script-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; "
     "base-uri 'none'; object-src 'none'; form-action 'none'"),
)


def snapshot():
    # Opening the fixed path without following links also works during atomic refreshes.
    fd = os.open(PAGE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not info.st_size:
            raise OSError("Invalid public snapshot")
        with open(fd, "rb", closefd=False) as file:
            return file.read()
    finally:
        os.close(fd)


def application(environ, start_response):
    method = environ["REQUEST_METHOD"]
    headers = list(HEADERS)
    if environ.get("PATH_INFO") not in ("/", "/index.html"):
        status, body = "404 Not Found", b"Not found."
    elif method not in ("GET", "HEAD"):
        headers.append(("Allow", "GET, HEAD"))
        status, body = "405 Method Not Allowed", b"Method not allowed."
    else:
        try:
            status, body = "200 OK", snapshot()
        except OSError:
            status, body = "503 Service Unavailable", b"GPU Watch is waiting for a report."
            headers.append(("Retry-After", "60"))
    headers.append(("Content-Length", str(len(body))))
    start_response(status, headers)
    return [] if method == "HEAD" else [body]


if __name__ == "__main__":
    from waitress import serve

    serve(application, listen=ADDRESS, ident="GPU Watch", channel_timeout=30,
          max_request_body_size=1024, max_request_header_size=16384)
