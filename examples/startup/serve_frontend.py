# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/startup/serve_frontend.py
import os
from pathlib import Path
import http.server
import socketserver

PORT = 8000
ROOT = Path(__file__).resolve().parents[2] / "frontend"

if __name__ == "__main__":
    os.chdir(str(ROOT))
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", PORT), handler) as httpd:
        print(f"Serving frontend at http://localhost:{PORT}/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped")
