import os
import socket
import time
from datetime import datetime, timezone

import pg8000.dbapi
from flask import Flask, jsonify, request

app = Flask(__name__)

DB_HOST = os.getenv("DB_HOST", "ticketing-postgres.ticketing-db.svc")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "ticketing")
DB_USER = os.getenv("DB_USER", "ticketing")
DB_PASSWORD = os.getenv("DB_PASSWORD", "ticketing")


def conn():
    return pg8000.dbapi.connect(host=DB_HOST, port=DB_PORT, database=DB_NAME, user=DB_USER, password=DB_PASSWORD, timeout=5)


def ensure_schema():
    try:
        c = conn()
        cur = c.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
              id SERIAL PRIMARY KEY,
              buyer_name TEXT NOT NULL,
              concert_name TEXT NOT NULL,
              city TEXT NOT NULL,
              ticket_count INTEGER NOT NULL,
              total_price NUMERIC(10,2) NOT NULL,
              currency TEXT NOT NULL,
              created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        c.commit(); cur.close(); c.close()
    except Exception as exc:
        app.logger.warning("schema initialization failed: %s", exc)


def result(name, ok, details=None, status=200):
    return jsonify({"test": name, "ok": ok, "timestamp": datetime.now(timezone.utc).isoformat(), "details": details or {}}), status


@app.before_request
def init_once():
    if not getattr(app, "_schema_ready", False):
        ensure_schema()
        app._schema_ready = True


@app.route("/api/health")
def health():
    return result("backend-health", True, {"pod_namespace": os.getenv("POD_NAMESPACE", "unknown")})


@app.route("/api/tickets", methods=["POST"])
def tickets():
    body = request.get_json(silent=True) or {}
    buyer_name = body.get("buyer_name", "Anonymous")
    concert_name = body.get("concert_name", "Red Horizon Tour")
    city = body.get("city", "Barcelona")
    ticket_count = int(body.get("ticket_count", 1))
    total_price = float(body.get("total_price", ticket_count * 49.99))
    currency = body.get("currency", "EUR")
    c = conn(); cur = c.cursor()
    cur.execute(
        "INSERT INTO tickets (buyer_name, concert_name, city, ticket_count, total_price, currency) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (buyer_name, concert_name, city, ticket_count, total_price, currency),
    )
    row = cur.fetchone(); c.commit(); cur.close(); c.close()
    return jsonify({"ok": True, "ticket_sale_id": row[0], "slow": False})


@app.route("/api/tickets/slow", methods=["POST"])
def tickets_slow():
    time.sleep(float(os.getenv("SLOW_REQUEST_SECONDS", "8")))
    return tickets()


@app.route("/api/tests/db-dns")
def db_dns():
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(DB_HOST, DB_PORT, proto=socket.IPPROTO_TCP)
        return result("backend-db-dns", True, {"host": DB_HOST, "addresses": sorted({x[4][0] for x in infos}), "elapsed_ms": round((time.perf_counter()-start)*1000,2)})
    except Exception as exc:
        return result("backend-db-dns", False, {"host": DB_HOST, "error": str(exc)}, 500)


@app.route("/api/tests/dns-failure")
def dns_failure():
    bad = f"missing-{int(time.time())}.invalid.ticketing.local"
    start = time.perf_counter()
    try:
        socket.getaddrinfo(bad, 5432)
        return result("backend-dns-failure", False, {"unexpected": "resolution succeeded", "name": bad}, 500)
    except Exception as exc:
        return result("backend-dns-failure", True, {"name": bad, "error": str(exc), "elapsed_ms": round((time.perf_counter()-start)*1000,2), "note": "Expected failure generated for DNS failure metrics/flows"})


@app.route("/api/tests/db-tcp")
def db_tcp():
    start = time.perf_counter()
    try:
        with socket.create_connection((DB_HOST, DB_PORT), timeout=5):
            return result("backend-db-tcp", True, {"host": DB_HOST, "port": DB_PORT, "elapsed_ms": round((time.perf_counter()-start)*1000,2)})
    except Exception as exc:
        return result("backend-db-tcp", False, {"host": DB_HOST, "port": DB_PORT, "error": str(exc), "elapsed_ms": round((time.perf_counter()-start)*1000,2)}, 500)


@app.route("/api/tests/backend-api")
def backend_api():
    start = time.perf_counter()
    c = conn(); cur = c.cursor()
    cur.execute("SELECT COUNT(*) FROM tickets")
    count = cur.fetchone()[0]
    cur.close(); c.close()
    return result("backend-api-db-read", True, {"ticket_rows": count, "elapsed_ms": round((time.perf_counter()-start)*1000,2)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
