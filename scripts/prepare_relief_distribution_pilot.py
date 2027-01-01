"""Prepare, but never upload, one signed Finland relief pilot release."""

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from runpy import run_path

PUBLIC_MAP = run_path(
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components/trackatlas/valhalla_finland/public_map.py"
    )
)


def prepare(
    source: Path,
    output: Path,
    key: Path,
    sequence: int,
    expires_at: str,
) -> str:
    """Verify the local archive and sign a capability-gated pilot catalog."""
    manifest = PUBLIC_MAP["archive_info"](source, "relief")
    archive = source / "relief.pmtiles"
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != manifest["archive"]["sha256"]:
        raise ValueError("Relief archive checksum mismatch")
    if "distribution" in manifest:
        raise ValueError("Use the original relief import manifest")

    public = subprocess.check_output(
        ["openssl", "pkey", "-in", str(key), "-pubout", "-outform", "DER"]
    )
    public_text = base64.b64encode(public).decode()
    PUBLIC_MAP["catalog_public_key"](public_text)
    path = f"/releases/relief-{digest}.pmtiles"
    catalog = {
        "catalog_version": 2,
        "sequence": sequence,
        "expires_at": expires_at,
        "packages": [
            {
                "id": "finland.relief",
                "release": 1,
                "schema": 1,
                "capabilities": ["map-catalog-v2"],
                "minimum_trackatlas": None,
                "minimum_valhalla": None,
                "path": path,
                "manifest": manifest,
                "source_date": manifest["retrieved"],
                "license": manifest["license"],
                "attribution": (
                    "Maanmittauslaitos – Korkeusmalli 10 m, Paituli 2019 snapshot "
                    f"(retrieved {manifest['retrieved']}), CC BY 4.0, "
                    "aggregated to a 250 m grid and converted to vector tiles. "
                    "https://creativecommons.org/licenses/by/4.0/"
                ),
            }
        ],
    }
    payload = json.dumps(catalog, separators=(",", ":"), ensure_ascii=False).encode()
    signature = subprocess.check_output(
        ["openssl", "dgst", "-sha256", "-sign", str(key)], input=payload
    )
    envelope = json.dumps(
        {
            "payload": base64.b64encode(payload).decode(),
            "signature": base64.b64encode(signature).decode(),
        }
    ).encode()
    verified, _ = PUBLIC_MAP["signed_payload"](envelope, public)
    if PUBLIC_MAP["catalog_expired"](verified):
        raise ValueError("Pilot catalog is already expired")

    # A new directory prevents accidental replacement of a published release.
    output.mkdir()
    try:
        destination = output / path.lstrip("/")
        destination.parent.mkdir()
        shutil.copyfile(archive, destination)
        with destination.open("rb") as stream:
            copied_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if copied_digest != digest:
            raise ValueError("Relief archive changed while copying")
        (output / "catalog.json").write_bytes(envelope)
    except Exception:
        shutil.rmtree(output)
        raise
    return public_text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--sequence", type=int, required=True)
    parser.add_argument("--expires-at", required=True, help="UTC YYYY-MM-DDTHH:MM:SSZ")
    args = parser.parse_args()
    public = prepare(args.source, args.output, args.key, args.sequence, args.expires_at)
    print(f"Prepared locally: {args.output}")
    print(f"map_catalog_public_key: {public}")
    print("No files uploaded. Publish only to the approved private HTTPS pilot host.")


if __name__ == "__main__":
    main()
