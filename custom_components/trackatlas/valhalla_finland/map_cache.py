"""Move reproducible public graph files out of the app backup scope."""

from itertools import combinations
from pathlib import Path

COUNTRIES = ("estonia", "finland", "norway", "sweden")


def migrate_map_cache(data_directory: Path) -> None:
    """Preserve all known country selections without copying or overwriting."""
    cache = data_directory / "map_cache"
    if cache.is_symlink() or (cache.exists() and not cache.is_dir()):
        raise ValueError(f"Expected a directory at {cache}")

    moves = []
    # Check every selection before moving anything, including inactive graphs.
    for count in range(1, len(COUNTRIES) + 1):
        for selection in combinations(COUNTRIES, count):
            name = "-".join(selection)
            source = data_directory / name
            destination = cache / name
            for path in (source, destination):
                if path.is_symlink() or (path.exists() and not path.is_dir()):
                    raise ValueError(f"Expected a directory at {path}")
            if source.exists():
                if destination.exists():
                    raise ValueError(
                        f"Both {source} and {destination} exist. "
                        "Resolve the conflict before restarting the app."
                    )
                moves.append((source, destination))

    cache.mkdir(exist_ok=True)
    for source, destination in moves:
        # A same-filesystem rename avoids doubling the required storage.
        # If interrupted, the next startup will migrate the remaining graphs.
        source.rename(destination)


if __name__ == "__main__":
    try:
        migrate_map_cache(Path("/data"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Public map cache migration failed: {error}") from None
