"""Generate a clean Home Assistant app repository from the canonical sources."""

import argparse
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "custom_components/trackatlas/valhalla_finland"
IMAGE = "ghcr.io/jvuotila/trackatlas-valhalla"
REPOSITORY = {
    "name": "TrackAtlas Apps",
    "url": "https://github.com/jvuotila/TrackAtlas-Apps",
    "maintainer": "Juho Vuotila",
}
FILES = (
    "Dockerfile",
    "run.sh",
    "map_cache.py",
    "graph_lifecycle.py",
    "public_map.py",
    "pavement_source.py",
    "condition_estimate.py",
    "CHANGELOG.md",
)


def package(destination: Path) -> None:
    """Build into a new directory; never overwrite existing release files."""
    config = yaml.safe_load((APP / "config.yaml").read_text(encoding="utf-8"))
    if config["slug"] != "valhalla_finland" or "image" in config:
        raise ValueError("Unexpected canonical app configuration")
    destination.mkdir()
    app = destination / config["slug"]
    app.mkdir()
    config["image"] = IMAGE
    (destination / "repository.yaml").write_text(
        yaml.safe_dump(REPOSITORY, sort_keys=False), encoding="utf-8"
    )
    (app / "config.yaml").write_text(
        yaml.safe_dump(config, sort_keys=False), encoding="utf-8"
    )
    for name in FILES:
        shutil.copyfile(APP / name, app / name)
    license_name = "PolyForm-Noncommercial-1.0.0.md"
    for folder in (destination, app):
        (folder / "docs").mkdir()
        shutil.copyfile(ROOT / "LICENSE", folder / "LICENSE")
        shutil.copyfile(ROOT / "docs" / license_name, folder / "docs" / license_name)
        shutil.copytree(
            ROOT / "docs/valhalla-distribution", folder / "docs/valhalla-distribution"
        )
    # Include the software notices in the distributable image, too.
    with (app / "Dockerfile").open("a", encoding="utf-8") as dockerfile:
        dockerfile.write(
            "\nCOPY LICENSE /usr/share/doc/trackatlas/LICENSE\n"
            "COPY docs/PolyForm-Noncommercial-1.0.0.md "
            "/usr/share/doc/trackatlas/docs/PolyForm-Noncommercial-1.0.0.md\n"
            "COPY docs/valhalla-distribution /usr/share/doc/trackatlas/distribution/\n"
        )
    (destination / "README.md").write_text(
        "# TrackAtlas Apps\n\n"
        "Distribution repository for "
        "[TrackAtlas](https://github.com/jvuotila/TrackAtlas). "
        "Do not edit generated app files here; changes originate in TrackAtlas.\n\n"
        "The repository contains software, not map or routing datasets.\n\n"
        "See [third-party software notices and exact sources]"
        "(docs/valhalla-distribution/README.md).\n",
        encoding="utf-8",
    )
    (app / "README.md").write_text(
        "# Valhalla for TrackAtlas\n\n"
        "Local routing and Finland map service for TrackAtlas. "
        "Software updates and map data updates are independent.\n\n"
        "See the [setup guide](https://github.com/jvuotila/TrackAtlas/blob/main/"
        "docs/VALHALLA_SETUP.md). Do not uninstall a local development app "
        "to migrate without a verified cache migration.\n",
        encoding="utf-8",
    )
    print(f"Prepared {config['slug']} {config['version']} at {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New output directory")
    package(parser.parse_args().destination)
