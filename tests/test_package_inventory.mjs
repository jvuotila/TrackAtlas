import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { formatBytes, loadInventory } from "../custom_components/trackatlas/frontend/local-map/package-inventory.mjs";

test("inventory sizes are localized, decimal, and do not invent unknown values", () => {
  assert.equal(formatBytes(2100000000, "en"), "2.1 GB");
  assert.equal(formatBytes(3500000, "fi"), "3,5 MB");
  assert.equal(formatBytes(null, "en"), "—");
  assert.equal(formatBytes(-1, "en"), "—");
});

test("an unsupported inventory never renders as six missing packages", async () => {
  const container = { textContent: "" };
  const signal = new AbortController().signal;
  const text = { localMapLoading: "loading", mapPackagesUnavailable: "unavailable" };
  await loadInventory(container, async () => ({ inventory_version: 2, packages: [] }), signal, text, "en");
  assert.equal(container.textContent, "unavailable");
});

test("a late result cannot repopulate a closed or locked inventory", async () => {
  const container = { textContent: "" };
  const controller = new AbortController();
  let finish;
  const text = { localMapLoading: "loading", mapPackagesUnavailable: "unavailable" };
  const pending = loadInventory(container, () => new Promise(resolve => { finish = resolve; }), controller.signal, text, "en");
  controller.abort();
  container.textContent = "";
  finish({ inventory_version: 2 });
  await pending;
  assert.equal(container.textContent, "");
});

test("package action is enabled only with management pairing and sends exact approved versions", async () => {
  const { renderInventory } = await import("../custom_components/trackatlas/frontend/local-map/package-inventory.mjs");
  const originalDocument = globalThis.document;
  const originalWindow = globalThis.window;
  const makeNode = (tag) => ({
    tag, children: [],
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    setAttribute() {},
    addEventListener(event, callback) { this[event] = callback; },
    querySelectorAll(selector) {
      return this.children.flatMap(child => [
        ...(child.tag === selector ? [child] : []), ...child.querySelectorAll(selector),
      ]);
    },
  });
  const commands = [];
  let approved = false;
  globalThis.document = { createElement: makeNode };
  globalThis.window = { confirm: () => approved };
  try {
    const current = "a".repeat(64), candidate = "b".repeat(64);
    const rows = ["base", "digiroad", "overview", "sea", "relief", "terrain"].map(kind => ({
      kind, id: "finland." + kind, state: kind === "sea" ? "installed" : "missing",
      data_version: kind === "sea" ? current : null,
      archive_bytes: kind === "sea" ? 3500000 : null,
      staged: kind === "sea" ? {state: "ready", data_version: candidate} : {state: "missing"},
    }));
    const inventory = {inventory_version: 1, packages: rows};
    const text = new Proxy({softwarePackageSummary: "Installed: {count} · {size}", mapPackageFinland: "Finland"}, {
      get: (target, key) => target[key] ?? key,
    });
    const container = makeNode("div");
    const execute = command => commands.push(command);
    // The updated frontend also supports a companion with the six old rows.
    renderInventory(container, inventory, text, "en", execute);
    assert.equal(container.querySelectorAll("li").filter(node => node.className === "map-package-row").length, 6);
    rows.push({kind: "hillshade", id: "finland.hillshade", state: "missing"});
    renderInventory(container, inventory, text, "en", execute);
    assert.equal(container.querySelectorAll("li").filter(node => node.className === "map-package-row").length, 7);
    assert.equal(container.querySelectorAll("button").length, 0);
    assert.equal(container.querySelectorAll("details").length, 1);
    const paragraphs = container.querySelectorAll("p").map(node => node.textContent);
    assert.ok(paragraphs.includes("mapPackagesNoCatalog"));
    assert.ok(paragraphs.includes("Installed: 1 · 3.5 MB"));
    assert.equal(container.querySelectorAll("h3")[0].textContent, "Finland");
    for (const language of ["en", "fi", "sv"]) {
      const resource = JSON.parse(readFileSync(new URL(
        `../custom_components/trackatlas/frontend/locales/${language}.json`, import.meta.url
      ), "utf8")).panel;
      renderInventory(container, inventory, resource, language, execute);
      const descriptions = container.querySelectorAll("p")
        .filter(node => node.className === "map-package-description")
        .map(node => node.textContent);
      assert.deepEqual(descriptions, ["Base", "Digiroad", "Overview", "Sea", "Relief", "Terrain", "Hillshade"]
        .map(kind => resource[`mapPackage${kind}Description`]));
      assert.ok(descriptions.every(description => description.length > 20));
    }
    text.mapPackageFinland = "Suomi";
    renderInventory(container, inventory, text, "fi", execute);
    assert.equal(container.querySelectorAll("h3")[0].textContent, "Suomi");
    text.mapPackageFinland = "Finland";
    rows.find(row => row.kind === "sea").archive_bytes = null;
    renderInventory(container, inventory, text, "en", execute);
    assert.ok(!container.querySelectorAll("p").some(node => node.textContent.startsWith("Installed:")));
    rows.find(row => row.kind === "sea").archive_bytes = 3500000;
    assert.ok(paragraphs.includes("mapPackageRequiredFiles: terrain.json + contours.pmtiles"));
    assert.ok(paragraphs.includes("mapPackageRequiredFiles: hillshade.json + hillshade.pmtiles"));
    assert.ok(paragraphs.includes("mapPackageRequiredFiles: overview.json + overview.zip"));
    assert.ok(!paragraphs.includes("mapPackageRequiredFiles: sea.json + sea.pmtiles"));
    assert.deepEqual(container.querySelectorAll("pre").map(node => node.textContent), [
      "openssl rand -hex 32",
      'trackatlas_map_management_key: "YOUR_64_CHARACTER_KEY"',
      "trackatlas:\n  map_management_key: !secret trackatlas_map_management_key",
    ]);
    inventory.management_enabled = true;
    inventory.operation = {state: "running"};
    renderInventory(container, inventory, text, "en", execute);
    assert.equal(container.querySelectorAll("button").length, 0);
    assert.equal(container.querySelectorAll("details").length, 0);
    inventory.operation = {state: "idle"};
    renderInventory(container, inventory, text, "en", execute);
    const button = container.querySelectorAll("button").find(item => item.textContent === "mapManualReplacement");
    assert.ok(button);
    button.click();
    assert.equal(commands.length, 0);
    approved = true;
    button.click();
    assert.deepEqual(commands, [{kind: "sea", action: "update", expected_current: current, expected_candidate: candidate}]);
    inventory.update_discovery = "ready";
    rows.find(row => row.kind === "sea").staged.confirmed_update = true;
    renderInventory(container, inventory, text, "en", execute);
    const verified = container.querySelectorAll("button").find(item => item.textContent === "mapOperationUpdate");
    assert.ok(verified);
    verified.click();
    assert.deepEqual(commands.at(-1), {kind: "sea", action: "verified_local_update", expected_current: current, expected_candidate: candidate});
    inventory.catalog_state = "ready";
    inventory.catalog_origin = "https://maps.example.org";
    rows.find(row => row.kind === "sea").catalog = {
      state: "ready", data_version: candidate, archive_bytes: 300, downloaded_bytes: 100,
      required_free_bytes: 500, source_date: "2026-12-30", license: "ODbL", attribution: "Synthetic",
    };
    renderInventory(container, inventory, text, "en", execute);
    assert.ok(!container.querySelectorAll("p").some(node => node.textContent === "mapPackagesNoCatalog"));
    const download = container.querySelectorAll("button").find(item => item.textContent === "mapDownloadInstall");
    assert.ok(download);
    download.click();
    assert.deepEqual(commands.at(-1), {kind: "sea", action: "download", expected_current: current, expected_candidate: candidate});
    const sea = rows.find(row => row.kind === "sea");
    sea.staged = {state: "missing"};
    sea.update_state = "available";
    const relief = rows.find(row => row.kind === "relief");
    relief.catalog = {...sea.catalog};
    renderInventory(container, inventory, text, "en", execute);
    const remoteUpdate = container.querySelectorAll("button").find(item => item.textContent === "mapOperationUpdate");
    assert.ok(remoteUpdate);
    remoteUpdate.click();
    assert.deepEqual(commands.at(-1), {kind: "sea", action: "download", expected_current: current, expected_candidate: candidate});
    const firstInstall = container.querySelectorAll("button").find(item => item.textContent === "mapDownloadInstall");
    assert.ok(firstInstall);
    firstInstall.click();
    assert.deepEqual(commands.at(-1), {kind: "relief", action: "download", expected_current: null, expected_candidate: candidate});
    delete relief.catalog;
    sea.previous = {state: "ready", data_version: candidate, archive_bytes: 300, required_free_bytes: 500};
    sea.downloads = [{data_version: candidate, archive_bytes: 100}];
    renderInventory(container, inventory, text, "en", execute);
    for (const [label, action] of [
      ["mapOperationRollback", "rollback"],
      ["mapOperationDiscardPrevious", "discard_previous"],
      ["mapOperationDiscardDownload", "discard_download"],
    ]) {
      const control = container.querySelectorAll("button").find(item => item.textContent === label);
      assert.ok(control);
      control.click();
      assert.deepEqual(commands.at(-1), {kind: "sea", action, expected_current: current, expected_candidate: candidate});
    }
    inventory.operation = {state: "running", action: "download", phase: "downloading", kind: "sea", data_version: candidate,
      downloaded_bytes: 100, download_bytes: 300};
    renderInventory(container, inventory, text, "en", execute);
    const [progress] = container.querySelectorAll("progress");
    assert.equal(progress.value, 100);
    assert.equal(progress.max, 300);
    const pause = container.querySelectorAll("button").find(item => item.textContent === "mapDownloadPause");
    assert.ok(pause);
    pause.click();
    assert.deepEqual(commands.at(-1), {kind: "sea", action: "cancel", expected_current: null, expected_candidate: candidate});
    inventory.operation.phase = "installing";
    renderInventory(container, inventory, text, "en", execute);
    assert.equal(container.querySelectorAll("button").length, 0);
    sea.state = "invalid";
    sea.data_version = null;
    sea.damage_token = "c".repeat(64);
    inventory.operation = {state: "failed", kind: "sea", failure_code: "checksum"};
    renderInventory(container, inventory, text, "en", execute);
    assert.ok(container.querySelectorAll("p").some(node => node.textContent === "mapFailureChecksum"));
    const quarantine = container.querySelectorAll("button").find(node => node.textContent === "mapPackageQuarantine");
    assert.ok(quarantine);
    quarantine.click();
    assert.deepEqual(commands.at(-1), {kind: "sea", action: "quarantine", expected_current: sea.damage_token, expected_candidate: null});
    inventory.pavement = [{kind: "roads", active: {year: 2026}, years: [
      {year: 2027, state: "missing", attempt: {state: "failed", at: "2027-01-02T00:00:00Z"}},
      {year: 2026, state: "installed", data_version: current, archive_bytes: 500,
        feature_count: 7, retrieved_utc: "2027-01-01T00:00:00Z", previous: {data_version: candidate}},
    ]}];
    renderInventory(container, inventory, text, "en", execute);
    assert.ok(container.querySelectorAll("p").some(node => node.textContent.startsWith("mapPavementFailed")));
    const sourceUpdate = container.querySelectorAll("button").find(node => node.textContent === "mapOperationUpdate" && node !== remoteUpdate);
    // The sea package is invalid; the direct-source update must be the one for 2026.
    assert.ok(sourceUpdate);
    const sourceButtons = container.querySelectorAll("button").filter(node => node.textContent === "mapOperationUpdate");
    sourceButtons.at(-1).click();
    assert.deepEqual(commands.at(-1), {kind: "pavement-roads", action: "source_refresh",
      source_year: 2026, expected_current: current, expected_candidate: null});
    inventory.operation = {state: "running", action: "source_refresh", phase: "downloading",
      kind: "pavement-roads", source_year: 2027};
    renderInventory(container, inventory, text, "en", execute);
    const sourceCancel = container.querySelectorAll("button").find(node => node.textContent === "mapPavementCancel");
    assert.ok(sourceCancel);
    sourceCancel.click();
    assert.deepEqual(commands.at(-1), {kind: "pavement-roads", action: "source_cancel",
      source_year: 2027, expected_current: null, expected_candidate: null});

  } finally {
    globalThis.document = originalDocument;
    globalThis.window = originalWindow;
  }
});
