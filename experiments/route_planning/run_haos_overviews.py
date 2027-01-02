"""Prepare the optional HAOS overview package from existing verified archives."""

import argparse
import gzip
import hashlib
import json
import sqlite3
import subprocess
import tempfile
import zipfile
from contextlib import closing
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


def build_condition_references(sequence: Path, work: Path) -> int:
    """Group only eligible condition observations in bounded ZIP members."""
    module = PUBLIC_MAP["condition_estimate"]
    count = 0
    with closing(sqlite3.connect(work / "references.sqlite")) as db:
        db.execute("CREATE TABLE refs (member TEXT, feature TEXT)")
        with gzip.open(sequence, "rt", encoding="utf-8") as source:
            for raw in source:
                feature = module.reference_feature(json.loads(raw))
                if feature is not None:
                    db.execute(
                        "INSERT INTO refs VALUES (?, ?)",
                        (
                            module.reference_member(feature["road"]),
                            json.dumps(feature, separators=(",", ":")),
                        ),
                    )
                    count += 1
        db.execute("CREATE INDEX member_index ON refs(member)")
        for (member,) in db.execute("SELECT DISTINCT member FROM refs ORDER BY member"):
            with (work / member).open("w") as stream:
                stream.write("[")
                first = True
                for (feature,) in db.execute(
                    "SELECT feature FROM refs WHERE member=?", (member,)
                ):
                    if not first:
                        stream.write(",")
                    first = False
                    stream.write(feature)
                stream.write("]")
            if (work / member).stat().st_size > PUBLIC_MAP["MAX_RANGE"]:
                raise ValueError(f"Oversized condition reference member: {member}")
    if not count:
        raise ValueError("No eligible condition references")
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--digiroad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--condition-sequence",
        type=Path,
        help="Verified schema 2 Digiroad road sequence",
    )
    args = parser.parse_args()
    base = PUBLIC_MAP["archive_info"](args.base)
    digiroad = PUBLIC_MAP["archive_info"](args.digiroad, "digiroad")
    PUBLIC_MAP["check_osm_source"](digiroad, base)
    base_path = args.base / "finland.pmtiles"
    digiroad_path = args.digiroad / "digiroad.pmtiles"
    for path, manifest in ((base_path, base), (digiroad_path, digiroad)):
        if digest(path) != manifest["archive"]["sha256"]:
            raise ValueError(f"Checksum mismatch: {path.name}")
    schema = 1
    if args.condition_sequence:
        expected = digiroad.get("condition_sequence")
        if (
            digiroad["schema"] != 2
            or not expected
            or args.condition_sequence.stat().st_size != expected["bytes"]
            or digest(args.condition_sequence) != expected["sha256"]
        ):
            raise ValueError("Condition sequence does not match the Digiroad archive")
        schema = 2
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
        if args.condition_sequence:
            count = build_condition_references(args.condition_sequence, work)
            print(f"{count:,} eligible condition reference fragments", flush=True)
        archive = work / "overview.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as package:
            for path in sorted(work.iterdir()):
                if path.suffix in (".mvt", ".geojson") or PUBLIC_MAP[
                    "condition_estimate"
                ].is_reference_member(path.name):
                    package.write(path, path.name)
        PUBLIC_MAP["validate_overview"](archive, schema)
        manifest = {
            "region": "Finland",
            "schema": schema,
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
