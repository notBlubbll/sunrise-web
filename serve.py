"""Serve the built game on loopback with the isolation needed by Wasm threads."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen
import webbrowser


class GameHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".wasm": "application/wasm",
        ".js": "text/javascript",
    }

    def __init__(self, *args, resources, lazy, **kwargs):
        self.resources = resources
        self.lazy = lazy
        super().__init__(*args, **kwargs)

    def translate_path(self, path):
        url = unquote(urlsplit(path).path)
        if url.startswith("/fs/res/"):
            name = url.removeprefix("/fs/res/")
            if name in self.lazy:
                candidate = (self.resources / name).resolve()
                if candidate.is_relative_to(self.resources):
                    return str(candidate)
            return str(Path(self.directory) / "__unknown_resource__")
        return super().translate_path(path)

    def end_headers(self):
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "require-corp")
        # Versioned files (?v=, their content digests) never change, so they
        # are cached for good like the online build serves them; anything else
        # revalidates, so a new build.json is picked up at once.
        if "v=" in self.path:
            self.send_header("Cache-Control", "max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8263)
    parser.add_argument("--open", action="store_true", help="open the default browser")
    args = parser.parse_args()
    project = Path(__file__).resolve().parent
    root = project / "dist"
    if not (root / "build.json").is_file():
        parser.exit(1, "Game not built yet. See README.md for the build command.\n")
    resource_state = project / ".build/resources.json"
    if not resource_state.is_file():
        parser.exit(1, "Local resources have not been configured. Run build.py --resources-only --resources PATH.\n")
    resources = Path(json.loads(resource_state.read_text(encoding="utf-8"))).resolve()
    if not (resources / "horizon-resources.json").is_file():
        parser.exit(1, f"Prepared resources moved: {resources}. Run build.py --resources with the new path.\n")
    names = (line.split("\t")[0] for line in (root / "fs/manifest.txt").read_text(encoding="utf-8").splitlines())
    lazy = {name for name in names if not PurePosixPath(name).is_absolute()
            and ".." not in PurePosixPath(name).parts and not any(c in name for c in ":\\")}
    handler = partial(GameHandler, directory=str(root), resources=resources, lazy=lazy)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError as error:
        if args.open:
            try:
                with urlopen(f"http://127.0.0.1:{args.port}/build.json", timeout=2) as response:
                    same_build = response.read(16384) == (root / "build.json").read_bytes()
            except OSError:
                same_build = False
            if same_build:
                webbrowser.open(f"http://localhost:{args.port}/")
                return
        parser.exit(1, f"Could not listen on port {args.port}: {error}. Use --port to choose another.\n")
    with server:
        url = f"http://localhost:{server.server_port}/"
        print(f"Sunrise browser build: {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
