# TrackAtlas SQLCipher probe for Home Assistant OS

This disposable integration tests whether Home Assistant can install and run
the pinned `sqlcipher3==0.6.5` wheel inside its Core runtime. It is separate
from TrackAtlas and contains only generated test data and a fixed synthetic
passphrase. It creates temporary encrypted test databases on the HA
configuration volume and removes them on normal completion, including test
failures. An interrupted Core process can leave a hidden directory whose name
starts with `.trackatlas-synthetic-`. Any such directory belongs to the probe.

## Run on a test or existing Home Assistant OS instance

1. Extract the supplied ZIP. Copy the extracted
   `custom_components/trackatlas_sqlcipher_probe` folder into your Home Assistant
   configuration's `custom_components` folder, alongside `trackatlas`.
2. Add the following top-level line to your existing `configuration.yaml`,
   validate the configuration, then restart **Home Assistant Core**.

   ```yaml
   trackatlas_sqlcipher_probe:
   ```

3. Open **Settings → System → Logs**. Look for
   `TrackAtlas synthetic SQLCipher probe PASS`, `probe FAILED`, or a
   `trackatlas_sqlcipher_probe` dependency installation error. Copy only the
   matching line or the dependency error for review. Also note the HA OS and
   Supervisor versions from **Settings → System → Repairs → ⋮ → System information**.
   The probe logs Core, Python, CPU architecture, wheel tags and SQLCipher
   results. It does not read or log your activity data, config values or keys.
4. Remove the YAML line and the `trackatlas_sqlcipher_probe` folder, then
   restart Core to finish cleanup. The dependency installer may retain its
   wheel or package in HA's dependency cache. Leave the existing
   `custom_components/trackatlas` folder in place.

A pass confirms that the wheel installed or was already available, imported,
and could write and reopen an encrypted database on that instance. It checks
wrong-passphrase and ordinary SQLite rejection, rollback, integrity and the
absence of the synthetic marker in the observed DB, WAL, SHM and rollback
journal files. It does not establish that other HA OS versions or architectures
work, that every temporary file is safe, or that vault recovery and locking are
ready. If this version was already installed, record it as a runtime test, not
evidence of a fresh dependency install.

## Build the bundle from source

From the repository root, copy `experiments/haos/trackatlas_sqlcipher_probe`
to a scratch directory under `custom_components/`. Copy
`experiments/sqlcipher_probe.py` into that component directory. Archive the
scratch `custom_components` directory and this README. Do not copy the probe
into the production TrackAtlas package.
