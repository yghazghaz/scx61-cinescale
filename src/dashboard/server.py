"""Serve the CineScale controls on the host's loopback interface."""

import argparse
import csv
import json
import os
import secrets
import subprocess
import sys
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median
from threading import Lock, Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).parent
RATINGS = {
    "100k": "data/raw/100k/u.data",
    "1m": "data/raw/1m/ratings.dat",
    "2m": "data/raw/2m/ratings.dat",
    "10m": "data/raw/10m/ratings.dat",
}
WORKERS = tuple(f"node{i}" for i in range(1, 6))


def recorded_results():
    with (ROOT / "benchmarks/worker_comparison_2m.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    with (ROOT / "benchmarks/same-host-results.csv").open(newline="", encoding="utf-8") as file:
        scaling = list(csv.DictReader(file))
    with (ROOT / "benchmarks/locality_experiment.csv").open(newline="", encoding="utf-8") as file:
        followup = list(csv.DictReader(file))
    return {
        "crossover": [
            {"dataset": f"{workers}W", **{
                mode: median(float(row["fit_seconds"]) for row in rows
                             if row["mode"] == mode and (mode == "local" or int(row["workers"]) == workers))
                for mode in ("local", "cluster")
            }} for workers in (3, 5)
        ],
        "scaling": [
            {"workers": count, "seconds": median(
                float(row["fit_seconds"]) for row in scaling
                if row["dataset"] == "100k" and row["mode"] == "cluster" and int(row["workers"]) == count
            )} for count in (1, 2, 4)
        ],
        "followup": [median(float(row["fit_seconds"]) for row in followup
                            if row["mode"] == mode and row["locality_wait"] == wait)
                     for mode, wait in (("local", "default"), ("cluster", "default"), ("cluster", "0s"))],
    }


class Dashboard:
    def __init__(self, project, spark_port):
        self.compose = ["docker", "compose", "--project-name", project]
        self.inside = [*self.compose, "exec", "-T", "node0", "python3", "-u"]
        self.env = {**os.environ, "CINESCALE_UI_PORT": str(spark_port)}
        self.spark_url = f"http://127.0.0.1:{spark_port}"
        self.token = secrets.token_urlsafe(32)
        self.lock = Lock()
        self.job = {"action": None, "state": "idle", "exit_code": None}
        self.log = deque(maxlen=500)
        self.measurement = None

    def start(self, action, dataset, mode, workers, repeats, zero_locality_wait):
        if action not in ("start", "stop", "demo", "correctness", "crossover"):
            raise ValueError("Unknown action.")
        if mode not in ("local", "cluster", "compare") or dataset not in RATINGS:
            raise ValueError("Choose a supported mode and dataset.")
        if type(workers) is not int or not 1 <= workers <= len(WORKERS):
            raise ValueError("Choose one to five workers.")
        if type(repeats) is not int or repeats not in (1, 3):
            raise ValueError("Choose one or three fits per mode.")
        if type(zero_locality_wait) is not bool or (zero_locality_wait and mode == "local"):
            raise ValueError("Locality tuning requires cluster mode or a comparison.")
        with self.lock:
            if self.job["state"] == "running":
                return False
            self.log.clear()
            self.job = {"action": action, "state": "running", "exit_code": None}
            if action == "crossover":
                self.measurement = None
        Thread(target=self.run, args=(action, dataset, mode, workers, repeats, zero_locality_wait), daemon=True).start()
        return True

    def write_log(self, message):
        with self.lock:
            self.log.append(message)

    def command(self, command):
        self.write_log("$ " + subprocess.list2cmdline(command))
        with subprocess.Popen(command, cwd=ROOT, env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding="utf-8", errors="replace") as process:
            for line in process.stdout:
                self.write_log(line.rstrip()[-2000:])
            code = process.wait()
        if code:
            raise subprocess.CalledProcessError(code, command)

    def configure_workers(self, count):
        self.command([*self.compose, "up", "-d", "--build", "--wait", "--wait-timeout", "120",
                      "node0", *WORKERS[:count]])
        if count < len(WORKERS):
            self.command([*self.compose, "stop", *WORKERS[count:]])
        deadline = monotonic() + 90
        while monotonic() < deadline:
            master, workers = self.cluster_status()
            if master == "ALIVE" and workers == list(WORKERS[:count]):
                self.write_log(f"Spark master confirms {count} active workers.")
                return
            sleep(2)
        raise RuntimeError(f"Spark did not register exactly {count} selected workers.")

    def benchmark(self, dataset, mode, workers, repeats, zero_locality_wait):
        modes = ("cluster", "local") if mode == "compare" else (mode,)
        self.command([sys.executable, "data/download.py", dataset])
        if "cluster" in modes:
            self.configure_workers(workers)
        else:
            self.command([*self.compose, "up", "-d", "--build", "--wait", "--wait-timeout", "120", "node0"])
        path = f"benchmarks/dashboard_runs/{uuid4().hex}.csv"
        for execution in modes:
            tuning = ["--zero-locality-wait"] if execution == "cluster" and zero_locality_wait else []
            self.command([*self.inside, "benchmarks/run_benchmarks.py", "--dataset", dataset,
                          "--ratings", RATINGS[dataset], "--mode", execution, "--workers",
                          str(workers if execution == "cluster" else 1), "--local-cores", "1",
                          "--repeats", str(repeats), "--results", path, *tuning])
        with (ROOT / path).open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        results = []
        for execution in modes:
            runs = [row for row in rows if row["mode"] == execution]
            results.append({"mode": execution, "workers": workers if execution == "cluster" else 0,
                            "runs": len(runs), "seconds": median(float(row["fit_seconds"]) for row in runs),
                            "rmse": median(float(row["test_rmse"]) for row in runs),
                            "scored": int(runs[0]["test_scored"])})
        with self.lock:
            self.measurement = {"dataset": dataset, "results": results, "zero_locality_wait": zero_locality_wait}

    def run(self, action, dataset, mode, workers, repeats, zero_locality_wait):
        code = 0
        try:
            if action == "start":
                self.configure_workers(workers)
            elif action == "stop":
                self.command([*self.compose, "stop"])
            elif action == "demo":
                self.command([*self.inside, "src/serial/train.py"])
                self.command([*self.inside, "src/distributed/train_spark.py", "--mode", "cluster"])
            elif action == "correctness":
                self.command([sys.executable, "data/download.py", "100k"])
                self.command([*self.inside, "tests/test_correctness.py", "--mode", "cluster",
                              "--dataset", "100k", "--ratings", RATINGS["100k"]])
            else:
                self.benchmark(dataset, mode, workers, repeats, zero_locality_wait)
        except subprocess.CalledProcessError as error:
            code = error.returncode
            self.write_log(f"Command exited with code {code}.")
        except (OSError, RuntimeError, ValueError, KeyError, IndexError) as error:
            code = 1
            self.write_log(str(error))
        finally:
            with self.lock:
                self.job.update(state="failed" if code else "finished", exit_code=code)

    def cluster_status(self):
        try:
            with urlopen(f"{self.spark_url}/json/", timeout=1.5) as response:
                spark = json.load(response)
            workers = sorted(worker["host"] for worker in spark["workers"] if worker["state"] == "ALIVE")
            master = spark["status"]
        except (URLError, OSError, ValueError, KeyError):
            workers, master = [], "UNREACHABLE"
        return master, workers

    def status(self):
        master, workers = self.cluster_status()
        with self.lock:
            return {"workers": workers, "master": master, "job": self.job.copy(),
                    "log": list(self.log), "measurement": self.measurement}


class Handler(BaseHTTPRequestHandler):
    def send_content(self, status, content, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def send_json(self, status, payload):
        self.send_content(status, json.dumps(payload).encode(), "application/json")

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_json(403, {"error": "Open the dashboard using its loopback address."})
        if self.path == "/api/config":
            return self.send_json(200, {"token": self.server.dashboard.token, "spark_url": self.server.dashboard.spark_url,
                                        "results": self.server.results})
        if self.path == "/api/status":
            return self.send_json(200, self.server.dashboard.status())
        assets = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
                  "/styles.css": ("styles.css", "text/css")}
        if self.path not in assets:
            return self.send_json(404, {"error": "Page not found."})
        path, content_type = assets[self.path]
        return self.send_content(200, (ASSETS / path).read_bytes(), f"{content_type}; charset=utf-8")

    def do_POST(self):
        dashboard = self.server.dashboard
        if (self.headers.get("Host") != self.server.host
                or not secrets.compare_digest(self.headers.get("X-CineScale-Token", ""), dashboard.token)
                or self.headers.get("Origin") not in (None, f"http://{self.server.host}")):
            return self.send_json(403, {"error": "This action must come from the local dashboard."})
        if self.path != "/api/jobs":
            return self.send_json(404, {"error": "Unknown endpoint."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("Invalid request size.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or not isinstance(body.get("action"), str):
                raise ValueError("Expected an action.")
            dataset = body.get("dataset", "2m")
            mode = body.get("mode", "compare")
            if not isinstance(dataset, str) or not isinstance(mode, str):
                raise ValueError("Invalid dataset or mode.")
            started = dashboard.start(body["action"], dataset, mode, body.get("workers", 5),
                                      body.get("repeats", 3), body.get("zero_locality_wait", False))
        except ValueError as error:
            return self.send_json(400, {"error": str(error)})
        if not started:
            return self.send_json(409, {"error": "An action is already running."})
        return self.send_json(202, {"state": "running"})

    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--project", default=os.environ.get("COMPOSE_PROJECT_NAME", "cinescale"))
    parser.add_argument("--spark-port", type=int, default=os.environ.get("CINESCALE_UI_PORT", "18080"))
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.dashboard = Dashboard(args.project, args.spark_port)
        server.results = recorded_results()
        print(f"CineScale dashboard: http://{server.host}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
