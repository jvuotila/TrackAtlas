"""Prepare the optional HAOS overview package from existing verified archives."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path
from runpy import run_path

# The preparation tool must not initialise Home Assistant or the private vault.
PUBLIC_MAP = run_path(
    str(
        Path(__file__).parents[2]
        / "custom_components/trackatlas/valhalla_finland/public_map.py"
    )
)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--digiroad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = PUBLIC_MAP["archive_info"](args.base)
    digiroad = PUBLIC_MAP["archive_info"](args.digiroad, "digiroad")
    PUBLIC_MAP["check_osm_source"](digiroad, base)
    base_path = args.base / "finland.pmtiles"
    digiroad_path = args.digiroad / "digiroad.pmtiles"
    for path, manifest in ((base_path, base), (digiroad_path, digiroad)):
        if digest(path) != manifest["archive"]["sha256"]:
            raise ValueError(f"Checksum mismatch: {path.name}")
    args.output.mkdir(parents=True, exist_ok=True)
    if any((args.output / name).exists() for name in ("overview.zip", "overview.json")):
        raise ValueError("Choose a new output directory to avoid replacing a package")
    with tempfile.TemporaryDirectory(dir=args.output) as directory:
        work = Path(directory)
        subprocess.run(
            [
                "node",
                str(Path(__file__).with_name("build_haos_overviews.mjs")),
                str(base_path),
                str(digiroad_path),
                str(work),
            ],
            check=True,
        )
        archive = work / "overview.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
            for path in sorted(work.iterdir()):
                if path.suffix in (".mvt", ".geojson"):
                    package.write(path, path.name)
        PUBLIC_MAP["validate_overview"](archive)
        manifest = {
            "region": "Finland",
            "schema": 1,
            "format": "zip",
            "base_sha256": base["archive"]["sha256"],
            "digiroad_sha256": digiroad["archive"]["sha256"],
            "archive": {"bytes": archive.stat().st_size, "sha256": digest(archive)},
        }
        (work / "overview.json").write_text(json.dumps(manifest, indent=2))
        archive.rename(args.output / "overview.zip")
        (work / "overview.json").rename(args.output / "overview.json")
    print(f"Overview ready: {args.output} ({manifest['archive']['bytes']:,} bytes)")


if __name__ == "__main__":
    main()
