"""Build the Sunrise 26.3 browser client from its included engine source."""

import argparse
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile

from tools.compile import compile_game
from tools.patch_engine import apply_all as apply_engine_patches
from tools.resources import bundle, digest


PROJECT = Path(__file__).resolve().parent
PAGE = PROJECT / "page"
DIST = PROJECT / "dist"


def unpack_engine(work):
    archive = PROJECT / "engine-src.tar.gz"
    dest = work / ("engine-" + digest(archive))
    if not dest.is_dir():
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            source = Path(tmp) / "engine"
            with tarfile.open(archive) as files:
                files.extractall(source, filter="data")
            # Concurrent builds of identical sources may both finish extraction.
            try:
                source.rename(dest)
            except OSError:
                if not dest.is_dir():
                    raise
    return dest


def publish_page(pkg):
    # Name the glue snippets by content too; the module and workers must load matching JS.
    DIST.mkdir(parents=True, exist_ok=True)
    if pkg.resolve() != (DIST / "pkg").resolve():
        shutil.copytree(pkg, DIST / "pkg", dirs_exist_ok=True)
    glue = DIST / "pkg/horizon-client.js"
    pattern = r'''(\bfrom\s*)(['"])(\./snippets/[^'"?]+\.js)\2'''

    def stamp(match):
        start, quote, path = match.groups()
        return f"{start}{quote}{path}?v={digest(glue.parent / path)}{quote}"

    glue.write_text(re.sub(pattern, stamp, glue.read_text(encoding="utf-8")), encoding="utf-8")
    for name in ("index.html", "main.js", "worker.js", "sw.js", "audio.js", "servers.json"):
        shutil.copyfile(PAGE / name, DIST / name)
    files = ["main.js", "worker.js", "pkg/horizon-client.js", "pkg/horizon-client_bg.wasm",
             "fs/boot.tar.gz", "fs/manifest.txt"]
    for extra in ("fs/resourcepacks.tar.gz", "fs/lang.tar.gz"):
        if (DIST / extra).is_file():
            files.append(extra)
    # The sounds pack's parts, when this build has them.
    files += sorted(p.relative_to(DIST).as_posix() for p in (DIST / "fs").glob("sounds.tar.part*"))
    hashes = {name: digest(DIST / name) for name in files}
    # Publish the manifest last, once all files it names exist.
    temp = DIST / "build.json.tmp"
    temp.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    temp.replace(DIST / "build.json")


def set_resources(resources):
    bundle(resources, DIST / "fs")
    state = PROJECT / ".build/resources.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(str(resources.resolve())) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resources", type=Path, required=True, help="prepared 26.3 resource folder")
    parser.add_argument("--work-dir", type=Path, default=PROJECT / ".build", help="local build cache")
    parser.add_argument("--source", type=Path, help="an unpacked, optionally edited engine source tree")
    parser.add_argument("--resources-only", action="store_true", help="reuse dist/pkg when repacking or moving assets")
    args = parser.parse_args()
    work = args.work_dir.resolve()
    if args.resources_only:
        pkg = DIST / "pkg"
        if not (pkg / "horizon-client_bg.wasm").is_file():
            parser.error("--resources-only requires an existing build in dist/pkg")
    else:
        source = args.source.resolve() if args.source else unpack_engine(work)
        apply_engine_patches(source)
        pkg = work / "pkg"
        compile_game(source, work / "target", pkg)
    set_resources(args.resources.resolve())
    publish_page(pkg)
    print("Built Sunrise. Run python serve.py --open")


if __name__ == "__main__":
    main()
