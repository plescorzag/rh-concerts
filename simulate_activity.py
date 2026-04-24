#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, random, statistics, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Dict, List, Tuple

CONCERTS = [
    ("Red Horizon Tour", "Barcelona"),
    ("Teal Pulse Live", "Madrid"),
    ("Golden Echo Nights", "Valencia"),
    ("Purple Circuit Fest", "Seville"),
    ("Open Sound Sessions", "Bilbao"),
]
NETWORK_TEST_ENDPOINTS = [
    "/api/tests/backend-health",
    "/api/tests/db-dns",
    "/api/tests/dns-failure",
    "/api/tests/db-tcp",
    "/api/tests/backend-api",
    "/api/tests/targets",
]

@dataclass
class Result:
    ok: bool
    status: int
    elapsed: float
    endpoint: str
    error: str = ""

print_lock = threading.Lock()

def log(msg: str, verbose: bool = False) -> None:
    if verbose:
        with print_lock:
            print(msg, flush=True)

def normalize_base_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url.rstrip("/")

def build_ticket_payload(i: int) -> bytes:
    concert, city = random.choice(CONCERTS)
    qty = random.randint(1, 6)
    payload = {
        "buyer_name": f"demo-user-{i}",
        "buyer_email": f"demo-user-{i}@example.com",
        "concert_name": concert,
        "city": city,
        "ticket_count": qty,
        "total_price": round(qty * random.choice([29.99, 39.99, 49.99, 59.99]), 2),
        "currency": "EUR",
        "purchase_ts": int(time.time()),
    }
    return json.dumps(payload).encode("utf-8")

def http_request(method: str, url: str, data: bytes | None, timeout: float, headers: Dict[str, str] | None = None) -> Tuple[int, bytes]:
    req = urllib.request.Request(url=url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return int(resp.status), resp.read()

def one_request(base_url: str, idx: int, slow_ratio: float, timeout: float, verbose: bool, test_ratio: float) -> Result:
    roll = random.random()
    endpoint = ""
    start = time.perf_counter()
    try:
        if roll < test_ratio:
            endpoint = random.choice(NETWORK_TEST_ENDPOINTS)
            status, _ = http_request("GET", f"{base_url}{endpoint}", None, timeout)
        else:
            is_slow = random.random() < slow_ratio
            endpoint = "/api/tickets/slow" if is_slow else "/api/tickets"
            status, _ = http_request(
                "POST",
                f"{base_url}{endpoint}",
                build_ticket_payload(idx),
                timeout,
                headers={"Content-Type": "application/json"},
            )
        elapsed = time.perf_counter() - start
        ok = 200 <= status < 300
        log(f"[{idx}] {endpoint} -> {status} in {elapsed:.3f}s", verbose)
        return Result(ok=ok, status=status, elapsed=elapsed, endpoint=endpoint)
    except urllib.error.HTTPError as e:
        elapsed = time.perf_counter() - start
        return Result(ok=False, status=int(e.code), elapsed=elapsed, endpoint=endpoint or "unknown", error=str(e))
    except Exception as e:
        elapsed = time.perf_counter() - start
        return Result(ok=False, status=0, elapsed=elapsed, endpoint=endpoint or "unknown", error=str(e))

def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * p
    f = int(k)
    c = min(f + 1, len(values) - 1)
    if f == c:
        return values[f]
    return values[f] * (c - k) + values[c] * (k - f)

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Simulate activity for the ticketing OCP app")
    p.add_argument("base_url", help="Frontend route URL")
    p.add_argument("-n", "--requests", type=int, default=100)
    p.add_argument("-c", "--concurrency", type=int, default=10)
    p.add_argument("--slow-ratio", type=float, default=0.20)
    p.add_argument("--test-ratio", type=float, default=0.10)
    p.add_argument("--ramp-seconds", type=float, default=0.0)
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--verbose", action="store_true")
    return p.parse_args()

def main() -> int:
    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)
    base_url = normalize_base_url(args.base_url)
    started = time.perf_counter()
    futures, results = [], []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for i in range(args.requests):
            if args.ramp_seconds > 0:
                time.sleep(args.ramp_seconds / args.requests)
            futures.append(pool.submit(one_request, base_url, i, args.slow_ratio, args.timeout, args.verbose, args.test_ratio))
        for fut in as_completed(futures):
            results.append(fut.result())
    total_elapsed = time.perf_counter() - started
    latencies = [r.elapsed for r in results]
    ok = sum(1 for r in results if r.ok)
    fail = len(results) - ok
    by_endpoint: Dict[str, int] = {}
    for r in results:
        by_endpoint[r.endpoint] = by_endpoint.get(r.endpoint, 0) + 1
    print(f"Target: {base_url}")
    print(f"Successful: {ok}")
    print(f"Failed: {fail}")
    print(f"Duration: {total_elapsed:.3f}s")
    if total_elapsed > 0:
        print(f"Throughput: {len(results)/total_elapsed:.2f} req/s")
    if latencies:
        print(f"Latency min/avg/p95/max: {min(latencies):.3f}s / {statistics.mean(latencies):.3f}s / {percentile(latencies, 0.95):.3f}s / {max(latencies):.3f}s")
    print("Requests by endpoint:")
    for endpoint, count in sorted(by_endpoint.items()):
        print(f"  {endpoint}: {count}")
    if fail:
        print("Sample failures:")
        shown = 0
        for r in results:
            if not r.ok:
                print(f"  {r.endpoint}: status={r.status} error={r.error}")
                shown += 1
                if shown >= 10:
                    break
    return 0 if fail == 0 else 1

if __name__ == "__main__":
    raise SystemExit(main())
