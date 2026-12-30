import assert from "node:assert/strict";
import { test } from "node:test";
import { mkdtemp, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

test("country inspector refuses a truncated archive", async () => {
  const directory = await mkdtemp(join(tmpdir(), "trackatlas-country-test-"));
  try {
    const file = join(directory, "broken.pmtiles");
    await writeFile(file, Buffer.from("PMTiles"));
    const result = spawnSync(process.execPath, [
      fileURLToPath(new URL("./inspect_country_map.mjs", import.meta.url)), file,
    ], { encoding: "utf8" });
    assert.equal(result.status, 1);
    assert.equal(result.stdout, "");
    assert.match(result.stderr, /Error/);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("preview refuses to start with a missing archive rather than serving 404", async () => {
  const directory = await mkdtemp(join(tmpdir(), "trackatlas-preview-test-"));
  try {
    const file = join(directory, "missing.pmtiles");
    const result = spawnSync(process.execPath, [
      fileURLToPath(new URL("./serve.mjs", import.meta.url)), file,
    ], { encoding: "utf8", timeout: 5000 });
    assert.equal(result.status, 1);
    assert.match(result.stderr, /Cannot open public archive/);
    assert(result.stderr.includes(file));
    assert.doesNotMatch(result.stdout, /RP01 preview/);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
