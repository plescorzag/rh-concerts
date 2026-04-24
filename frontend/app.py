import os
import socket
import time
from datetime import datetime, timezone

import requests
from flask import Flask, jsonify, request, Response

app = Flask(__name__, static_folder="static", static_url_path="")

BACKEND_URL = os.getenv("BACKEND_URL", "http://ticketing-backend:8080")
DB_HOST = os.getenv("DB_HOST", "ticketing-postgres")
DB_PORT = int(os.getenv("DB_PORT", "5432"))


def api_result(name, ok, details=None, status=200):
    return jsonify({
        "test": name,
        "ok": ok,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "details": details or {},
    }), status


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/<path:path>", methods=["GET", "POST"])
def proxy_api(path):
    url = f"{BACKEND_URL}/api/{path}"
    try:
        resp = requests.request(
            method=request.method,
            url=url,
            json=request.get_json(silent=True),
            params=request.args,
            timeout=35,
        )
        excluded = {"content-encoding", "content-length", "transfer-encoding", "connection"}
        headers = [(k, v) for k, v in resp.headers.items() if k.lower() not in excluded]
        return Response(resp.content, resp.status_code, headers)
    except Exception as exc:
        return api_result("frontend-proxy", False, {"error": str(exc), "backend_url": url}, 502)


@app.route("/frontend-tests/backend-health")
def test_backend_health():
    start = time.perf_counter()
    try:
        r = requests.get(f"{BACKEND_URL}/api/health", timeout=5)
        return api_result("frontend-to-backend-health", r.ok, {
            "url": f"{BACKEND_URL}/api/health",
            "status_code": r.status_code,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
            "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text[:200],
        }, r.status_code if not r.ok else 200)
    except Exception as exc:
        return api_result("frontend-to-backend-health", False, {"error": str(exc), "backend_url": BACKEND_URL}, 500)


@app.route("/frontend-tests/db-tcp-direct")
def test_db_tcp_direct():
    start = time.perf_counter()
    try:
        with socket.create_connection((DB_HOST, DB_PORT), timeout=3):
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            return api_result("frontend-direct-db-tcp", True, {
                "host": DB_HOST,
                "port": DB_PORT,
                "elapsed_ms": elapsed,
                "note": "If this succeeds, the frontend is allowed to reach the DB directly. In the default demo network policy this is expected to be blocked.",
            })
    except Exception as exc:
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        return api_result("frontend-direct-db-tcp", False, {
            "host": DB_HOST,
            "port": DB_PORT,
            "elapsed_ms": elapsed,
            "error": str(exc),
            "expected_with_default_policy": True,
        }, 200)


@app.route("/frontend-tests/targets")
def targets():
    return api_result("network-targets", True, {
        "frontend_namespace": os.getenv("POD_NAMESPACE", "unknown"),
        "backend_url": BACKEND_URL,
        "db_host": DB_HOST,
        "db_port": DB_PORT,
        "manual_tools_sidecar": "oc -n <app-ns> rsh -c nettools deploy/ticketing-frontend",
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
