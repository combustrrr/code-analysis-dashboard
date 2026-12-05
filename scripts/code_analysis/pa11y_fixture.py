"""Serve one static loopback document for the Pa11y native benchmark."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from scripts.code_analysis.adapters.frontend_pa11y import audit, output_path, write_audit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    arguments = parser.parse_args()
    output = output_path(arguments.output, 'channel.json')
    target = json.loads(arguments.request.read_text(encoding='utf-8'))['target']
    page = (arguments.source / 'index.html.fixture').read_bytes()

    class FixtureHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != '/':
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, format: str, *_args: object) -> None:
            return

    with ThreadingHTTPServer(('127.0.0.1', 0), FixtureHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            issues = audit(f'http://127.0.0.1:{server.server_port}/', output.with_name('native.json'))
        finally:
            server.shutdown()
            thread.join()
    write_audit(output, target, 'index.html.fixture', issues)


if __name__ == '__main__':
    main()
