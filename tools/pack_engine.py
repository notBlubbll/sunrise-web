"""Repack engine-src.tar.gz from an editable checkout of the engine source.

Use this after editing the unpacked engine source (see README.md's Rebuild
section) so the change is captured in the archive build.py reads by default.

Usage: python tools/pack_engine.py SOURCE_DIR
"""

import gzip
from pathlib import Path
import sys
import tarfile

PROJECT = Path(__file__).resolve().parent.parent
INCLUDE = [
    "Cargo.toml", "Cargo.lock", ".cargo", "crates", "third_party", "xtask",
    "native-hooks.json", "tools", "mods", "research-lock.json", "packaging",
    "docs/modpacks", "LICENSE", "THIRD_PARTY_NOTICES.md",
]
EXCLUDE_NAMES = {"__pycache__"}


def pack(source: Path, dest: Path) -> None:
    with dest.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=5) as zipped:
        with tarfile.open(fileobj=zipped, mode="w|", format=tarfile.GNU_FORMAT) as archive:
            for entry in INCLUDE:
                path = source / entry
                files = sorted(path.rglob("*")) if path.is_dir() else [path]
                for file in files:
                    if not file.is_file() or EXCLUDE_NAMES & set(file.parts):
                        continue
                    info = tarfile.TarInfo(file.relative_to(source).as_posix())
                    info.size = file.stat().st_size
                    info.mode = 0o755 if file.suffix in {".sh", ".py"} else 0o644
                    with file.open("rb") as stream:
                        archive.addfile(info, stream)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1]).resolve()
    if not (source / "crates/horizon-client/Cargo.toml").is_file():
        sys.exit(f"{source} doesn't look like the engine source (no crates/horizon-client/Cargo.toml)")
    dest = PROJECT / "engine-src.tar.gz"
    staged = dest.with_suffix(".tar.gz.tmp")
    pack(source, staged)
    staged.replace(dest)
    print(f"Repacked {dest} ({dest.stat().st_size / 1e6:.1f} MB) from {source}")


if __name__ == "__main__":
    main()
