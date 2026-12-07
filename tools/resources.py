"""Package the player's prepared 26.3 data. The output is private game data."""

from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile


PACKS = {"biome-parameters", "worldgen"}

# GitHub refuses files over 100 MB; the sounds pack goes out in parts below.
PART_LIMIT = 80 * 1024 * 1024


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()[:16]


def pack(output, files):
    with output.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            for name, path in files:
                entry = tarfile.TarInfo(name)
                entry.size = path.stat().st_size
                with path.open("rb") as source:
                    tar.addfile(entry, source)


def sounds_parts(dest, files):
    """Writes `files` as one tar in parts under PART_LIMIT. Each part is a
    complete tar of its share, so the client installs them one by one."""
    if not files:
        return []
    names, stream, tar, written = [], None, None, 0

    def new_part(index):
        nonlocal stream, tar, written
        stream = (dest / f"sounds.tar.part{index}").open("wb")
        tar = tarfile.open(fileobj=stream, mode="w|", format=tarfile.GNU_FORMAT)
        written = 0

    new_part(0)
    names.append(stream.name)
    for name, path in files:
        entry = tarfile.TarInfo(name)
        entry.size = path.stat().st_size
        with path.open("rb") as source:
            tar.addfile(entry, source)
        written += 512 + entry.size
        if written >= PART_LIMIT:
            tar.close()
            stream.close()
            new_part(len(names))
            names.append(stream.name)
    tar.close()
    stream.close()
    # A part opened after the last file holds no entries; drop it.
    last = dest / names[-1]
    if last.stat().st_size <= tarfile.RECORDSIZE:
        last.unlink()
        names.pop()
    return names


def bundle(resources, dest):
    marker = resources / "horizon-resources.json"
    if not marker.is_file() or json.loads(marker.read_bytes()).get("minecraft") != "26.3":
        raise ValueError(f"Expected prepared 26.3 resources in {resources}")
    dest.mkdir(parents=True, exist_ok=True)
    boot, lazy, groups = [], [], defaultdict(list)
    for path in sorted(resources.rglob("*")):
        name = path.relative_to(resources)
        if not path.is_file():
            continue
        head = name.parts[0]
        # Java exporter classes, logs and preparation bookkeeping are not game inputs.
        if head not in {"assets", "data", *PACKS} and not (
            len(name.parts) == 1 and path.suffix in {".nbt", ".json", ".cache", ".png"}
            and head != "horizon-prepare.json"
        ):
            continue
        item = (name.as_posix(), path)
        if head in PACKS:
            groups[head].append(item)
        elif (name.parts[:3] == ("assets", "minecraft", "lang")
              and name.name not in {"en_us.json", "deprecated.json"}):
            # One locales pack: the game reads every locale at startup, and
            # one request replaces ~140 per-file fetches.
            groups["lang"].append(item)
        elif name.parts[:3] == ("assets", "minecraft", "sounds") or head == "horizon-sprites.cache":
            lazy.append(item)
        else:
            boot.append(item)
    pack(dest / "boot.tar.gz", boot)
    # The sound files also go out as one tar in parts: the client fetches the
    # parts once, keeps them in the browser's storage and installs them whole,
    # so its reads don't fetch each sound file from the network. The manifest
    # still lists them one by one, which covers a pack that never arrived.
    sounds = [item for item in lazy if item[0].startswith("assets/minecraft/sounds/")]
    parts = sounds_parts(dest, sounds)
    manifest = []
    for group, files in groups.items():
        archive = dest / f"{group}.tar.gz"
        pack(archive, files)
        url = f"../{archive.name}?v={digest(archive)}"
        manifest.extend(f"{name}\t{path.stat().st_size}\t{url}" for name, path in files)
    # serve.py maps only these manifest entries into the local installation.
    # In particular it does not publish the launcher directory or the player's saves.
    manifest.extend(f"{name}\t{path.stat().st_size}" for name, path in lazy)
    (dest / "manifest.txt").write_text("\n".join(sorted(manifest)) + "\n", encoding="utf-8")
    print(f"Packed {len(boot)} startup files; indexed {len(manifest)} on-demand files; "
          f"the sounds pack is {len(parts)} part(s).")


if __name__ == "__main__":
    bundle(*(Path(arg) for arg in sys.argv[1:]))
