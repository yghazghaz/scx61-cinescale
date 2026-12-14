"""Check Spark master readiness and worker registration via its JSON endpoint."""

import argparse
import json
import socket
from urllib.request import urlopen


def registered_workers():
    with urlopen("http://node0:8080/json/", timeout=2) as response:
        status = json.load(response)
    if status["status"] != "ALIVE":
        raise SystemExit(f"Spark master status is {status['status']}")
    return sorted(worker["host"] for worker in status["workers"] if worker["state"] == "ALIVE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--master", action="store_true")
    mode.add_argument("--worker", action="store_true")
    mode.add_argument("--expect-workers", type=int, default=5)
    args = parser.parse_args()

    active_workers = registered_workers()
    if args.worker and socket.gethostname() not in active_workers:
        raise SystemExit("This worker has not registered with the Spark master")
    if not (args.master or args.worker):
        if len(active_workers) != args.expect_workers:
            raise SystemExit(f"Expected {args.expect_workers} workers. Registered workers: {active_workers}")
        print(f"Spark master ALIVE. Registered workers: {', '.join(active_workers)}")


if __name__ == "__main__":
    main()
