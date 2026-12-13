import gzip
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from alife.server import WEB, Handler, LocalHTTPServer


def test_parallel_compressed_webgl_assets():
    with LocalHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            path = "vendor/build/three.module.min.js"
            url = f"http://127.0.0.1:{server.server_port}/{path}"
            expected = (WEB / path).read_bytes()

            def read(accepted):
                with urlopen(Request(url, headers={"Accept-Encoding": accepted}), timeout=8) as response:
                    body = response.read()
                    assert response.headers["Vary"] == "Accept-Encoding"
                    if "gzip" == accepted:
                        assert len(body) < len(expected)
                        body = gzip.decompress(body)
                    return body

            with ThreadPoolExecutor(8) as clients:
                assert all(body == expected for body in clients.map(read, ["gzip", "identity"] * 4))
        finally:
            server.shutdown()
            worker.join()
