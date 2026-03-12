"""本地预览前端：在项目根目录运行此脚本以提供 `frontend/` 目录。"""

import http.server
import socketserver
import os

PORT = 8000
ROOT = os.path.join(os.path.dirname(__file__), "..", "frontend")

if __name__ == "__main__":
    os.chdir(ROOT)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", PORT), handler) as httpd:
        print(f"Serving frontend at http://localhost:{PORT}/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped")
