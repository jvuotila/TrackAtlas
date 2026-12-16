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

## Automatic installation through TrackAtlas

The separate YAML probe above is historical deployment evidence. The M02
candidate declares `sqlcipher3==0.6.5` in TrackAtlas's own manifest. Users set
up only TrackAtlas, under **Settings → Devices & services → Add integration**.
Home Assistant's requirements installer handles the wheel. The production
integration has no synthetic probe in its startup path.

To verify a clean HA OS install, use a disposable HA OS instance with an empty
configuration and no restored backup. Install the candidate TrackAtlas
package as a custom integration. Verify in the Core Python runtime that
`importlib.metadata.distribution("sqlcipher3")` raises
`PackageNotFoundError` before opening the TrackAtlas config flow. Add
TrackAtlas in the UI and confirm the sidebar is ready. Collect the Core
installation log and verify that the same Core Python runtime now reports
distribution version 0.6.5 and a matching wheel tag. Run
`experiments/sqlcipher_probe.py` in that runtime with synthetic data only.
Capture HA OS, Supervisor, Core, Python, CPU architecture and the result.
Inspection of Core's runtime is part of the deployment test; the TrackAtlas
setup itself requires no YAML.

To exercise the same manifest and config-flow path in a local Core harness:

```sh
test_env="$(mktemp -d)"
UV_PROJECT_ENVIRONMENT="$test_env/venv" uv sync --locked
"$test_env/venv/bin/python" -m pytest -q -s \
  experiments/haos/test_trackatlas_ui_install.py::test_ui_config_flow_installs_sqlcipher
```

To test loading an existing TrackAtlas entry after an update, repeat with a
new virtual environment and select
`test_existing_entry_installs_sqlcipher_after_update` instead. Each check
starts with SQLCipher absent.

This opt-in check uses network access to let Core install the missing wheel
through its normal installer, and does not run with the default test suite.
It requires a fresh virtual environment without the `spike` group. A pass in
the local harness is separate from the clean HA OS result.
