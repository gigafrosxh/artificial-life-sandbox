"""Loopback-only dashboard and simulation worker."""

import argparse
import gzip
import json
import logging
import mimetypes
import os
import sys
import threading
import time
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pyarrow.parquet as pq

from . import __version__
from .connectome import load, prepare
from .native import tick_native
from .physics import DT, Physics
from .world import World

WEB = Path(__file__).with_name("web")


@lru_cache(maxsize=32)
def static_asset(path, compressed):
    body = path.read_bytes()
    return gzip.compress(body, compresslevel=5, mtime=0) if compressed else body


class LocalHTTPServer(ThreadingHTTPServer):
    request_queue_size = 32


def default_data():
    if sys.platform == "win32":
        parent = Path(os.getenv("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        parent = Path.home() / "Library" / "Application Support"
    else:
        parent = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return parent / "ArtificialLifeSandbox"


class Station:
    def __init__(self, directory):
        self.directory = directory
        self.checkpoint = directory / "checkpoint.json.gz"
        self.lock = threading.Lock()
        self.closed = threading.Event()
        self.world = None
        self.loading = False
        self.message = "FlyWire v783 ist bereit zur Einrichtung."
        self.throughput = 0.
        self.revision = 0
        threading.Thread(target=self.worker, daemon=True).start()

    def setup(self, download):
        self.loading = True
        self.message = "FlyWire v783 wird geöffnet …"

        def progress(message):
            with self.lock:
                self.message = message

        def task():
            try:
                if download:
                    prepare(self.directory, progress)
                progress("FlyWire-Verbindungen werden geladen …")
                graph = load(self.directory)
                world = World(graph)
                world.spawn("fly")
                with self.lock:
                    self.world = world
                    self.loading = False
            except Exception as error:
                logging.exception("FlyWire setup failed")
                with self.lock:
                    self.loading = False
                    self.message = str(error)

        threading.Thread(target=task, daemon=True).start()

    def worker(self):
        last_sample = time.monotonic()
        frames = 0
        while not self.closed.is_set():
            start = time.monotonic()
            interval = .025
            with self.lock:
                world = self.world
                if world is not None and world.running:
                    try:
                        world.advance()
                    except Exception as error:
                        logging.exception("Simulation paused after an error")
                        world.running = False
                        self.message = f"Simulation pausiert: {error}"
                    frames += 1
                    interval = DT / world.speed
                if start - last_sample >= .5:
                    self.throughput = round(DT * frames / (start - last_sample), 2)
                    last_sample, frames = start, 0
            remaining = interval - (time.monotonic() - start)
            if remaining > 0:
                self.closed.wait(remaining)
            else:
                time.sleep(0)

    def state(self):
        with self.lock:
            if self.world is None:
                return {"ready": False, "loading": self.loading, "message": self.message,
                        "directory": str(self.directory), "version": __version__}
            result = self.world.snapshot()
            return dict(result, throughput=self.throughput, checkpoint=self.checkpoint.exists(),
                        revision=f"{self.revision}/{self.world.steps}", version=__version__,
                        message=self.message if self.message.startswith("Simulation pausiert:") else "")

    def command(self, data):
        with self.lock:
            action = data["action"]
            if action == "setup":
                if self.world is None and not self.loading:
                    self.setup(download=True)
                return {}
            if self.world is None:
                raise ValueError("FlyWire v783 has to be opened first.")
            if action == "save":
                self.world.save(self.checkpoint)
                return {"message": f"Gespeichert unter {self.checkpoint}"}
            if action == "load":
                self.world = World.restore(self.world.graph, self.checkpoint)
                self.revision += 1
                self.message = ""
                return {"message": "Spielstand geladen. Die Simulation ist pausiert."}
            slot = self.world.action(data)
            self.revision += 1
            return {"slot": slot} if slot is not None else {}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 15
    def local(self):
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in allowed and (origin is None or origin == f"http://{host}")

    def reply(self, body, content_type, status=200, download=None, compressed=False, vendor=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=3600" if vendor else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        if vendor:
            self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        try:
            for position in range(0, len(body), 16_384):
                self.wfile.write(body[position:position + 16_384])
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def json(self, data, status=200):
        self.reply(json.dumps(data, allow_nan=False).encode(), "application/json", status)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        route = urlsplit(self.path).path
        if route == "/api/state":
            return self.json(self.server.station.state())
        if route in {"/api/export", "/api/learning"}:
            learning = route == "/api/learning"
            station = self.server.station
            with station.lock:
                if station.world is None:
                    return self.send_error(409)
                export = station.world.export_learning() if learning else station.world.export()
                body = export.encode()
            return self.reply(body, "text/csv; charset=utf-8",
                              download="flywire-learning.csv" if learning else "flywire-experiment.csv")
        path = (WEB / (route.lstrip("/") or "index.html")).resolve()
        if not path.is_relative_to(WEB.resolve()) or not path.is_file():
            return self.send_error(404)
        vendor = route.startswith("/vendor/")
        encodings = (entry.replace(" ", "").partition(";") for entry in
                     self.headers.get("Accept-Encoding", "").split(","))
        compressed = vendor and any(name == "gzip" and quality not in {"q=0", "q=0.0"}
                                    for name, _, quality in encodings)
        body = static_asset(path, compressed) if vendor else path.read_bytes()
        return self.reply(body, mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                          compressed=compressed, vendor=vendor)

    def do_POST(self):
        if not self.local() or self.headers.get("X-Alife-Action") != "1":
            return self.send_error(403)
        if self.path != "/api/action":
            return self.send_error(404)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                return self.send_error(413)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Invalid command.")
            return self.json(self.server.station.command(data))
        except (KeyError, OverflowError, TypeError, ValueError, OSError) as error:
            return self.json({"error": str(error)}, 400)

    def log_message(self, fmt, *args):
        if len(args) > 1 and str(args[1]) not in {"200", "304"}:
            super().log_message(fmt, *args)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Artificial Life Sandbox")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--data-dir", type=Path, default=default_data())
    parser.add_argument("--fetch-data", action="store_true", help="Download and verify the experimental data.")
    parser.add_argument("--port", type=int, default=0, help="Local port (0 selects an available port).")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--self-test", action="store_true", help="Verify packaged dependencies and browser assets.")
    parser.add_argument("--check-data", action="store_true", help="Open the installed graph and run a simulation step.")
    args = parser.parse_args(argv)
    if args.self_test:
        physics = Physics()
        for name in ("fly-0", "humanoid-1"):
            physics.activate(name, 0, 0)
        physics.advance()
        assert physics.model.ngeom and pq is not None
        assert (WEB / "index.html").is_file() and (WEB / "vendor/build/three.module.min.js").is_file()
        print(f"Artificial Life Sandbox {__version__} package OK ({'Rust' if tick_native else 'NumPy'})")
        return
    directory = args.data_dir.expanduser().resolve()
    if args.fetch_data:
        prepare(directory)
        return
    if args.check_data:
        world = World(load(directory))
        world.spawn("fly")
        world.spawn("humanoid", 3., 3.)
        world.advance()
        print(f"FlyWire v783 loaded: {len(world.graph.roots):,} neurons, {len(world.graph.targets):,} edges.")
        return
    station = Station(directory)
    if all((directory / name).is_file() for name in ("Completeness_783.csv", "Connectivity_783.parquet", "annotations.tsv")):
        with station.lock:
            station.setup(download=False)
    with LocalHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.station = station
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Artificial Life Sandbox {__version__}\n{url}\nCtrl+C to exit.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            station.closed.set()
