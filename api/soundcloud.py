# api/soundcloud.py
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from scripts.soundcloud_svg import generate_svg  # you create this

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)

        user = (qs.get("user", [""])[0] or "").strip()
        pool = int((qs.get("pool", ["20"])[0] or "20"))

        if not user:
            self.send_response(400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Missing ?user=...")
            return

        try:
            svg = generate_svg(user=user, pool=pool)
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"Error: {e}".encode("utf-8"))
            return

        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml; charset=utf-8")

        # caching: Vercel CDN can cache; GitHub will re-request sometimes
        # tune as you like
        self.send_header("Cache-Control", "no-store, no-cache, max-age=0, must-revalidate")
    
        self.end_headers()
        self.wfile.write(svg.encode("utf-8"))
