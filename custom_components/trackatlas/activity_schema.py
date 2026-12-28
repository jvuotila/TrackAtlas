"""Relational activity schema stored inside each SQLCipher vault."""

from sqlite3 import Connection

ACTIVITY_SCHEMA_VERSION = 13

_STATEMENTS = (
    """
    CREATE TABLE activity (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        notes TEXT,
        rating INTEGER CHECK (rating BETWEEN 1 AND 5),
        favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0, 1)),
        date_override TEXT,
        revision INTEGER NOT NULL DEFAULT 1 CHECK (revision > 0)
    ) STRICT
    """,
    """
    CREATE TABLE activity_source (
        activity_id TEXT PRIMARY KEY NOT NULL
            REFERENCES activity(id) ON DELETE CASCADE,
        format TEXT NOT NULL CHECK (length(format) > 0),
        filename TEXT NOT NULL,
        content BLOB NOT NULL CHECK (length(content) > 0),
        sha256 BLOB NOT NULL UNIQUE CHECK (length(sha256) = 32)
    ) STRICT
    """,
    """
    CREATE TRIGGER activity_source_immutable
    BEFORE UPDATE ON activity_source
    BEGIN
        SELECT RAISE(ABORT, 'The original activity source is immutable');
    END
    """,
    """
    CREATE TABLE activity_track (
        activity_id TEXT NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
        track_index INTEGER NOT NULL CHECK (track_index >= 0),
        PRIMARY KEY (activity_id, track_index)
    ) STRICT
    """,
    """
    CREATE TABLE activity_segment (
        activity_id TEXT NOT NULL,
        track_index INTEGER NOT NULL,
        segment_index INTEGER NOT NULL CHECK (segment_index >= 0),
        PRIMARY KEY (activity_id, track_index, segment_index),
        FOREIGN KEY (activity_id, track_index)
            REFERENCES activity_track(activity_id, track_index) ON DELETE CASCADE
    ) STRICT
    """,
    """
    CREATE TABLE activity_point (
        activity_id TEXT NOT NULL,
        track_index INTEGER NOT NULL,
        segment_index INTEGER NOT NULL,
        point_index INTEGER NOT NULL CHECK (point_index >= 0),
        latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
        longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
        elevation_m REAL,
        recorded_at_us INTEGER,
        PRIMARY KEY (activity_id, track_index, segment_index, point_index),
        FOREIGN KEY (activity_id, track_index, segment_index)
            REFERENCES activity_segment(activity_id, track_index, segment_index)
            ON DELETE CASCADE
    ) STRICT
    """,
    """
    CREATE TABLE activity_metrics (
        activity_id TEXT PRIMARY KEY NOT NULL
            REFERENCES activity(id) ON DELETE CASCADE,
        recorded_start_us INTEGER,
        recorded_end_us INTEGER,
        distance_m REAL CHECK (distance_m >= 0),
        elapsed_us INTEGER CHECK (elapsed_us >= 0),
        algorithm_version INTEGER NOT NULL CHECK (algorithm_version > 0)
    ) STRICT
    """,
    """
    CREATE TABLE category (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        name_key TEXT NOT NULL UNIQUE CHECK (length(name_key) > 0),
        description TEXT,
        icon TEXT,
        color TEXT,
        archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
    ) STRICT
    """,
    """
    CREATE TABLE equipment (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        name_key TEXT NOT NULL UNIQUE CHECK (length(name_key) > 0),
        description TEXT,
        icon TEXT,
        type_label TEXT,
        archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
    ) STRICT
    """,
    """
    CREATE TABLE tag (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        name_key TEXT NOT NULL UNIQUE CHECK (length(name_key) > 0)
    ) STRICT
    """,
    """
    CREATE TABLE activity_category (
        activity_id TEXT NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
        category_id TEXT NOT NULL REFERENCES category(id) ON DELETE RESTRICT,
        PRIMARY KEY (activity_id, category_id)
    ) STRICT
    """,
    """
    CREATE TABLE activity_equipment (
        activity_id TEXT NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
        equipment_id TEXT NOT NULL REFERENCES equipment(id) ON DELETE RESTRICT,
        PRIMARY KEY (activity_id, equipment_id)
    ) STRICT
    """,
    """
    CREATE TABLE activity_tag (
        activity_id TEXT NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
        tag_id TEXT NOT NULL REFERENCES tag(id) ON DELETE RESTRICT,
        PRIMARY KEY (activity_id, tag_id)
    ) STRICT
    """,
)


def create_activity_schema(connection: Connection) -> None:
    """Create the activity schema inside the caller's migration transaction."""
    for statement in _STATEMENTS:
        connection.execute(statement)
    connection.execute("PRAGMA user_version = 2")


def create_gpx_fingerprint_schema(connection: Connection) -> None:
    """Add versioned normalized fingerprints and an index for older imports."""
    connection.execute(
        """
        CREATE TABLE activity_gpx_fingerprint (
            activity_id TEXT NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            version INTEGER NOT NULL CHECK (version > 0),
            digest BLOB CHECK (length(digest) = 32),
            PRIMARY KEY (activity_id, version)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE INDEX activity_gpx_fingerprint_match
        ON activity_gpx_fingerprint(version, digest)
        WHERE digest IS NOT NULL
        """
    )
    connection.execute(
        """
        CREATE INDEX activity_gpx_first_point
        ON activity_point(recorded_at_us, latitude, longitude, activity_id)
        WHERE track_index = 0 AND segment_index = 0 AND point_index = 0
        """
    )
    connection.execute("PRAGMA user_version = 3")


def create_road_matching_schema(connection: Connection) -> None:
    """Store optional derived geometry separately from the immutable GPX."""
    connection.execute(
        """
        CREATE TABLE activity_road_match (
            activity_id TEXT NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            track_index INTEGER NOT NULL,
            segment_index INTEGER NOT NULL,
            profile TEXT NOT NULL,
            geometry TEXT NOT NULL,
            PRIMARY KEY (activity_id, track_index, segment_index)
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 4")


def create_road_attempt_schema(connection: Connection) -> None:
    """Remember rejected matches without storing any substitute geometry."""
    connection.execute(
        """
        CREATE TABLE activity_road_unmatched (
            activity_id TEXT NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            profile TEXT NOT NULL,
            PRIMARY KEY (activity_id, profile)
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 5")


def create_map_cache_schema(connection: Connection) -> None:
    """Add encrypted derived data without changing originals or normalized points."""
    connection.execute(
        """
        CREATE TABLE activity_segment_bounds (
            id INTEGER PRIMARY KEY,
            activity_id TEXT NOT NULL,
            track_index INTEGER NOT NULL,
            segment_index INTEGER NOT NULL,
            min_lat REAL NOT NULL,
            max_lat REAL NOT NULL,
            min_lon REAL NOT NULL,
            max_lon REAL NOT NULL,
            UNIQUE (activity_id, track_index, segment_index),
            FOREIGN KEY (activity_id, track_index, segment_index)
                REFERENCES activity_segment(activity_id, track_index, segment_index)
                ON DELETE CASCADE
        ) STRICT
        """
    )
    connection.execute(
        """
        INSERT INTO activity_segment_bounds
            (activity_id, track_index, segment_index,
             min_lat, max_lat, min_lon, max_lon)
        SELECT activity_id, track_index, segment_index, min(latitude), max(latitude),
               CASE WHEN max(longitude) - min(longitude) >= 180
                    THEN -180 ELSE min(longitude) END,
               CASE WHEN max(longitude) - min(longitude) >= 180
                    THEN 180 ELSE max(longitude) END
        FROM activity_point
        GROUP BY activity_id, track_index, segment_index
        """
    )
    connection.execute(
        """
        CREATE INDEX activity_segment_bounds_lat
        ON activity_segment_bounds (min_lat, max_lat, min_lon, max_lon)
        """
    )
    connection.execute(
        """
        CREATE TABLE activity_overview (
            activity_id TEXT NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            tolerance_m REAL NOT NULL,
            version INTEGER NOT NULL,
            vertex_count INTEGER NOT NULL,
            source_point_count INTEGER NOT NULL,
            input_budget INTEGER NOT NULL,
            output_budget INTEGER NOT NULL,
            geometry BLOB NOT NULL,
            PRIMARY KEY (activity_id, tolerance_m)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TABLE activity_speed_cache (
            activity_id TEXT PRIMARY KEY NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            config_key TEXT NOT NULL,
            result TEXT NOT NULL
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TABLE activity_map_speed_bound (
            activity_id TEXT PRIMARY KEY NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            point_count INTEGER NOT NULL,
            scan_budget INTEGER NOT NULL,
            max_kmh REAL
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 6")


def create_elevation_cache_schema(connection: Connection) -> None:
    """Cache bounded elevation profiles inside the encrypted vault."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_elevation_cache (
            activity_id TEXT PRIMARY KEY NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            algorithm_version INTEGER NOT NULL CHECK (algorithm_version > 0),
            result TEXT NOT NULL
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 7")


def create_poster_style_schema(connection: Connection) -> None:
    """Keep named poster styles inside the encrypted vault."""
    connection.execute(
        """
        CREATE TABLE poster_style (
            name TEXT PRIMARY KEY NOT NULL,
            settings TEXT NOT NULL
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 8")


def create_road_screen_cache_schema(connection: Connection) -> None:
    """Cache source-segment gap screening inside the encrypted vault."""
    connection.execute(
        """
        CREATE TABLE activity_road_screen_cache (
            activity_id TEXT NOT NULL,
            track_index INTEGER NOT NULL,
            segment_index INTEGER NOT NULL,
            version INTEGER NOT NULL CHECK (version > 0),
            has_gaps INTEGER NOT NULL CHECK (has_gaps IN (0, 1)),
            PRIMARY KEY (activity_id, track_index, segment_index),
            FOREIGN KEY (activity_id, track_index, segment_index)
                REFERENCES activity_segment(activity_id, track_index, segment_index)
                ON DELETE CASCADE
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 9")


def create_road_preference_schema(connection: Connection) -> None:
    """Persist explicit matching choices independently of derived geometry."""
    connection.execute(
        """
        CREATE TABLE activity_road_preference (
            activity_id TEXT PRIMARY KEY NOT NULL
                REFERENCES activity(id) ON DELETE CASCADE,
            profile TEXT NOT NULL
                CHECK (profile IN (
                    'pending', 'auto', 'motorcycle', 'bicycle', 'never'
                )),
            revision INTEGER NOT NULL CHECK (revision > 0)
        ) STRICT
        """
    )
    connection.execute("PRAGMA user_version = 10")


def create_tcx_schema(connection: Connection) -> None:
    """Store one immutable original per TCX document and link its activities."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_tcx_document (
            digest BLOB PRIMARY KEY NOT NULL CHECK (length(digest) = 32),
            content BLOB NOT NULL CHECK (length(content) > 0)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_tcx_member (
            activity_id TEXT PRIMARY KEY NOT NULL
                REFERENCES activity_source(activity_id) ON DELETE CASCADE,
            digest BLOB NOT NULL REFERENCES activity_tcx_document(digest),
            ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
            UNIQUE (digest, ordinal)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS activity_tcx_document_immutable
        BEFORE UPDATE ON activity_tcx_document
        BEGIN
            SELECT RAISE(ABORT, 'The original TCX document is immutable');
        END
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS activity_tcx_document_cleanup
        AFTER DELETE ON activity_tcx_member
        BEGIN
            DELETE FROM activity_tcx_document WHERE digest = OLD.digest
                AND NOT EXISTS (
                    SELECT 1 FROM activity_tcx_member WHERE digest = OLD.digest
                );
        END
        """
    )
    connection.execute("PRAGMA user_version = 11")


def create_attached_source_schema(connection: Connection) -> None:
    """Store immutable additional originals without changing primary activities."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_attached_document (
            id TEXT PRIMARY KEY NOT NULL,
            digest BLOB NOT NULL UNIQUE CHECK (length(digest) = 32),
            filename TEXT NOT NULL,
            content BLOB NOT NULL CHECK (length(content) > 0)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_attached_source (
            activity_id TEXT NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
            document_id TEXT NOT NULL REFERENCES activity_attached_document(id),
            format TEXT NOT NULL CHECK (format IN ('gpx', 'tcx', 'fit')),
            ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
            PRIMARY KEY (activity_id, format),
            UNIQUE (document_id, ordinal)
        ) STRICT
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS activity_attached_document_immutable
        BEFORE UPDATE ON activity_attached_document
        BEGIN
            SELECT RAISE(ABORT, 'The attached activity source is immutable');
        END
        """
    )
    connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS activity_attached_document_cleanup
        AFTER DELETE ON activity_attached_source
        BEGIN
            DELETE FROM activity_attached_document WHERE id = OLD.document_id
                AND NOT EXISTS (
                    SELECT 1 FROM activity_attached_source
                    WHERE document_id = OLD.document_id
                );
        END
        """
    )
    connection.execute("PRAGMA user_version = 12")


def correct_tcx_elapsed_durations(connection: Connection) -> None:
    """Include the known recording span in existing TCX elapsed durations."""
    connection.execute(
        """
        UPDATE activity_metrics
        SET elapsed_us = recorded_end_us - recorded_start_us
        WHERE activity_id IN (
            SELECT activity_id FROM activity_source WHERE format = 'tcx'
        )
            AND recorded_end_us - recorded_start_us > coalesce(elapsed_us, 0)
        """
    )
    connection.execute("PRAGMA user_version = 13")
