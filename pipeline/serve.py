"""Local preview with SPA fallback (like Cloudflare Pages): python pipeline/serve.py [port]"""
import http.server, os, sys
from pathlib import Path
SITE = Path(__file__).resolve().parents[1] / "site"

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(SITE), **k)
    def send_head(self):
        p = self.translate_path(self.path.split("?")[0])
        if not os.path.exists(p) and not os.path.exists(p + ".html"):
            self.path = "/index.html"
        return super().send_head()

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
print(f"http://localhost:{port}")
http.server.ThreadingHTTPServer(("", port), H).serve_forever()
