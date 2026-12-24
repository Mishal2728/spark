"""USB-only HTTPS endpoint for Spark's existing loopback development server."""
import http.client
import socket
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUBLIC = "https://localhost:18443"
LOCAL = "http://127.0.0.1:8000"
HOP = {"connection", "proxy-connection", "keep-alive", "transfer-encoding", "upgrade", "te", "trailer"}


class Bridge(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        if self.headers.get("Host") != "localhost:18443" or not self.path.startswith("/") or self.path.startswith("//"):
            return self.send_error(400)
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length', [])) > 1:
            return self.send_error(400)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.send_error(400)
        if not 0 <= length <= 64 * 1024 * 1024:
            return self.send_error(413)
        headers = {k:v for k,v in self.headers.items() if k.lower() not in HOP | {'host','content-length'}}
        for key, value in list(headers.items()):
            if key.lower() in ('origin', 'referer') and (value == PUBLIC or value.startswith(PUBLIC + "/")):
                headers[key] = LOCAL + value[len(PUBLIC):]
        upstream = http.client.HTTPConnection("127.0.0.1", 8000, timeout=60)
        try:
            upstream.request(self.command, self.path, self.rfile.read(length) if length else None, headers)
            response = upstream.getresponse()
            self.send_response_only(response.status)
            for name,value in response.getheaders():
                if name.lower() in HOP:
                    continue
                if name.lower() == "location" and value.startswith(LOCAL + "/"):
                    value = PUBLIC + value[len(LOCAL):]
                if name.lower() == "set-cookie" and "; secure" not in value.lower():
                    value += "; Secure"
                self.send_header(name,value)
            self.end_headers()
            while chunk := response.read(65536):
                self.wfile.write(chunk)
        except (ConnectionRefusedError, http.client.RemoteDisconnected):
            self.send_error(502)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass
        finally:
            upstream.close()

    do_GET = do_HEAD = do_POST = do_OPTIONS = forward


if __name__ == "__main__":
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(ROOT / 'res/raw/spark_local.pem', ROOT / 'private/localhost.key')
    with ThreadingHTTPServer(("127.0.0.1", 18443), Bridge) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        print("Spark USB bridge ready", flush=True)
        server.serve_forever()
