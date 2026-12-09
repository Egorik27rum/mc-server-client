import os
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from mc_client import neoforge


class MetadataHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"<metadata><versioning><versions><version>21.1.268</version>"
                         b"</versions></versioning></metadata>")

    def log_message(self, *_):
        pass


@unittest.skipUnless(shutil.which("openssl"), "requires openssl")
class NeoForgeTrustTest(unittest.TestCase):
    def test_metadata_uses_linux_ca_bundle_and_checks_hostname(self):
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "ca-bundle.crt"
            key = Path(directory) / "key.pem"
            subprocess.run(
                ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                 "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                 "-keyout", str(key), "-out", str(cert)],
                check=True, capture_output=True,
            )
            with ThreadingHTTPServer(("127.0.0.1", 0), MetadataHandler) as server:
                tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                tls.load_cert_chain(cert, key)
                server.socket = tls.wrap_socket(server.socket, server_side=True)
                worker = threading.Thread(target=server.serve_forever)
                worker.start()
                try:
                    port = server.server_port
                    with (patch.dict("os.environ", {"NO_PROXY": "localhost,127.0.0.1"}),
                          patch("sys.platform", "linux"),
                          patch.object(neoforge, "LINUX_CA_BUNDLES", (cert,))):
                        os.environ.pop("SSL_CERT_FILE", None)
                        os.environ.pop("SSL_CERT_DIR", None)
                        with patch.object(neoforge, "MAVEN", f"https://localhost:{port}"):
                            self.assertEqual(neoforge.versions(), ["21.1.268"])
                        with patch.object(neoforge, "MAVEN", f"https://127.0.0.1:{port}"):
                            with self.assertRaisesRegex(RuntimeError, "IP address mismatch"):
                                neoforge.versions()
                finally:
                    server.shutdown()
                    worker.join()
