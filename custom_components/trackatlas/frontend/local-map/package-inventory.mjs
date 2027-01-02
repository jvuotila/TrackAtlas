// Render a host-independent public package inventory and optional command controls.
const names = {
  base: "mapPackageBase", digiroad: "mapPackageDigiroad",
  overview: "mapPackageOverview", sea: "mapPackageSea",
  relief: "mapPackageRelief", hillshade: "mapPackageHillshade", terrain: "localMapTerrain",
};
const descriptions = {
  base: "mapPackageBaseDescription", digiroad: "mapPackageDigiroadDescription",
  overview: "mapPackageOverviewDescription", sea: "mapPackageSeaDescription",
  relief: "mapPackageReliefDescription", hillshade: "mapPackageHillshadeDescription", terrain: "mapPackageTerrainDescription",
};
const localFiles = {
  base: "map.json + finland.pmtiles", digiroad: "digiroad.json + digiroad.pmtiles",
  overview: "overview.json + overview.zip", sea: "sea.json + sea.pmtiles",
  relief: "relief.json + relief.pmtiles", hillshade: "hillshade.json + hillshade.pmtiles", terrain: "terrain.json + contours.pmtiles",
};
const pavementNames = {
  roads: "mapPavementRoads", cycling: "mapPavementCycling", gravel: "mapPavementGravel",
};
const versionValid = value => /^[a-f0-9]{64}$/.test(value);
const states = {
  installed: "mapPackageInstalled", missing: "mapPackageMissing",
  invalid: "mapPackageInvalid", incompatible: "mapPackageIncompatible",
  same: "mapPackageSame", ready: "mapPackageReady", insufficient_space: "mapPackageSpace",
};

export function formatBytes(bytes, language) {
  if (!Number.isSafeInteger(bytes) || bytes < 0) return "—";
  const gb = bytes >= 1e9;
  return `${new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(bytes / (gb ? 1e9 : 1e6))} ${gb ? "GB" : "MB"}`;
}

export function renderInventory(container, inventory, text, language, onChange) {
  if (inventory?.inventory_version !== 1 || !Array.isArray(inventory.packages) ||
      !Object.keys(names).filter(kind => kind !== "hillshade").every(kind => inventory.packages.some(row => row?.kind === kind)) ||
      new Set(inventory.packages.map(row => row?.kind)).size !== inventory.packages.length ||
      !inventory.packages.every(row => Object.hasOwn(names, row?.kind) &&
        Object.hasOwn(states, row.state) && row.id === `finland.${row.kind}`)) {
    throw new Error("Unsupported package inventory");
  }
  const element = (tag, value, className = "") => {
    const node = document.createElement(tag);
    node.textContent = value;
    node.className = className;
    return node;
  };
  const list = element("ul", "", "map-package-list");
  const management = inventory.management_enabled === true && typeof onChange === "function";
  const running = inventory.operation?.state === "running";
  const baseHasDependents = inventory.packages.some(row =>
    ["digiroad", "overview"].includes(row.kind) && row.state !== "missing");
  const operationText = {
    running: text.mapOperationRunning, succeeded: text.mapOperationSucceeded,
    failed: text.mapOperationFailed, paused: text.mapDownloadPaused,
  };
  for (const row of inventory.packages) {
    const item = element("li", "", "map-package-row");
    const title = element("div", "", "map-package-title");
    const status = element("span", text[states[row.state]], "map-package-state");
    status.setAttribute("data-state", row.state);
    title.append(element("strong", text[names[row.kind]]), status);
    item.append(title, element("p", text[descriptions[row.kind]], "map-package-description"));
    if (Number.isSafeInteger(row.archive_bytes)) {
      const version = /^[a-f0-9]{64}$/.test(row.data_version) ? ` · ${text.mapPackageVersion}: ${row.data_version.slice(0, 12)}` : "";
      item.append(element("p", formatBytes(row.archive_bytes, language) + version));
    }
    if (row.dependencies?.includes("finland.base")) {
      item.append(element("p", `${text.mapPackageDependency}: ${text.mapPackageBase}`));
    }
    if (row.kind === "overview" && row.barriers_available && !row.condition_available) {
      item.append(element("p", text.mapPackageConditionUnavailable));
    }
    if (Number.isInteger(row.source_snapshot_year)) item.append(element("p", `${text.mapPackageSourceYear}: ${row.source_snapshot_year}`));
    if (row.kind === "digiroad" && typeof row.condition_retrieved === "string") {
      const date = new Date(row.condition_retrieved);
      if (!Number.isNaN(date.getTime())) item.append(element("p", text.localMapConditionRetrieved.replace("{date}", date.toLocaleDateString(language))));
    }
    if (row.provenance) {
      const { source_date, retrieved, delivered, license, attribution } = row.provenance;
      const details = [source_date, license, attribution].filter(Boolean);
      if (delivered) details.push(`${text.mapPackageDelivered}: ${delivered}`);
      if (retrieved) details.push(`${text.mapPackageRetrieved}: ${retrieved}`);
      if (details.length) item.append(element("p", details.join(" · ")));
    }
    const updateStates = {available: text.mapUpdateAvailable, blocked: text.mapUpdateBlocked,
      unknown_order: text.mapUpdateUnknownOrder};
    if (Object.hasOwn(updateStates, row.update_state)) {
      item.append(element("p", updateStates[row.update_state]));
    }
    const remote = inventory.catalog_state === "ready" ? row.catalog : undefined;
    if (remote && Object.hasOwn(states, remote.state)) {
      const info = element("div", "", "map-package-staged");
      info.append(element("strong", text.mapCatalog + ": " + text[states[remote.state]]));
      if (Number.isSafeInteger(remote.archive_bytes) && /^[a-f0-9]{64}$/.test(remote.data_version)) {
        info.append(element("p", formatBytes(remote.archive_bytes, language) + " · " + text.mapPackageVersion + ": " + remote.data_version.slice(0, 12)));
        info.append(element("p", text.mapDownloadRemaining + ": " + formatBytes(remote.archive_bytes - remote.downloaded_bytes, language)));
        info.append(element("p", text.mapPackageRequired + ": " + formatBytes(remote.required_free_bytes, language)));
        info.append(element("p", [remote.source_date, remote.license, remote.attribution].join(" · ")));
      }
      if (remote.affected_packages?.length) {
        info.append(element("p", text.mapPackageIncompatible + ": " + remote.affected_packages.map(id => text[names[id.replace(/^finland\./, "")]]).join(", ")));
      }
      if (row.kind === "overview" && remote.condition_available === false) info.append(element("p", text.mapPackageConditionUnavailable));
      item.append(info);
    }
    const staged = row.staged;
    if (staged && staged.state !== "missing" && Object.hasOwn(states, staged.state)) {
      const info = element("div", "", "map-package-staged");
      info.append(element("strong", `${text.mapPackageStaged}: ${text[states[staged.state]]}`));
      if (Number.isSafeInteger(staged.archive_bytes)) {
        const version = /^[a-f0-9]{64}$/.test(staged.data_version) ? ` · ${text.mapPackageVersion}: ${staged.data_version.slice(0, 12)}` : "";
        info.append(element("p", formatBytes(staged.archive_bytes, language) + version));
      }
      if (Number.isSafeInteger(staged.required_free_bytes) && staged.state !== "same") {
        info.append(element("p", `${text.mapPackageRequired}: ${formatBytes(staged.required_free_bytes, language)}`));
      }
      if (Array.isArray(staged.affected_packages)) {
        const affected = staged.affected_packages.map(id => typeof id === "string" ? id.replace(/^finland\./, "") : "")
          .filter(kind => Object.hasOwn(names, kind)).map(kind => text[names[kind]]);
        if (affected.length) info.append(element("p", `${text.mapPackageIncompatible}: ${affected.join(", ")}`));
      }
      if (row.kind === "overview" && staged.condition_available === false) {
        info.append(element("p", text.mapPackageConditionUnavailable));
      }
      item.append(info);
    }
    if (row.state === "missing" && (!staged || staged.state === "missing") && (!remote || remote.state === "missing")) {
      item.append(element("p", `${text.mapPackageRequiredFiles}: ${localFiles[row.kind]}`));
    }
    const previous = row.previous;
    if (previous && previous.state !== "missing" && Object.hasOwn(states, previous.state)) {
      item.append(element("p", text.mapPreviousVersion + ": " + formatBytes(previous.archive_bytes, language) +
        " · " + (previous.data_version?.slice(0, 12) ?? "—") + " · " + text[states[previous.state]]));
      if (previous.state === "ready") item.append(element("p", text.mapPackageRequired + ": " + formatBytes(previous.required_free_bytes, language)));
    }
    if (row.restore_required) item.append(element("p", text.mapRestoreRequired + " " + row.desired_version?.slice(0, 12)));
    if (row.removed_selection_mismatch) item.append(element("p", text.mapRemovedSelectionMismatch));
    if (row.selection_invalid) item.append(element("p", text.mapPackageInvalid));
    for (const download of row.downloads ?? []) {
      item.append(element("p", text.mapRetainedDownload + ": " + formatBytes(download.archive_bytes, language) +
        " · " + download.data_version.slice(0, 12)));
    }
    if (management && !running) {
      const currentVersion = /^[a-f0-9]{64}$/.test(row.data_version) ? row.data_version : null;
      const candidateVersion = /^[a-f0-9]{64}$/.test(staged?.data_version) ? staged.data_version : null;
      const actions = element("div", "", "map-package-actions");
      const addAction = (action, label, expectedCurrent, expectedCandidate) => {
        const button = element("button", label);
        button.setAttribute("data-action", action);
        button.type = "button";
        button.setAttribute("data-package-focus", `${row.kind}:${action}:${expectedCandidate ?? expectedCurrent}`);
        button.addEventListener("click", () => {
          const versions = [expectedCurrent?.slice(0, 12), expectedCandidate?.slice(0, 12)].filter(Boolean).join(" → ");
          const warning = row.kind === "digiroad" && action !== "install" ? "\n" + text.mapOperationConditionWarning : "";
          const downloadNotice = action === "download" ? "\n" + text.mapDownloadNotice + "\n" + (inventory.catalog_origin ?? "") + "\n" +
            text.mapDownloadRemaining + ": " + formatBytes(remote.archive_bytes - remote.downloaded_bytes, language) +
            "\n" + text.mapPackageRequired + ": " + formatBytes(remote.required_free_bytes, language) : "";
          if (window.confirm(label + ": " + text[names[row.kind]] + "\n" + versions + warning + downloadNotice)) {
            for (const control of list.querySelectorAll("button")) control.disabled = true;
            void onChange({kind: row.kind, action, expected_current: expectedCurrent, expected_candidate: expectedCandidate});
          }
        });
        actions.append(button);
      };
      if (row.state === "invalid" && /^[a-f0-9]{64}$/.test(row.damage_token) && !(row.kind === "base" && baseHasDependents)) {
        item.append(element("p", text.mapPackageQuarantineNote));
        addAction("quarantine", text.mapPackageQuarantine, row.damage_token, null);
      }
      if (staged?.state === "ready" && candidateVersion && !staged.affected_packages?.length) {
        if (row.state === "missing") addAction("install", text.mapOperationInstall, null, candidateVersion);
        if (row.state === "installed" && currentVersion) {
          const confirmed = staged.confirmed_update === true && inventory.update_discovery === "ready";
          addAction(confirmed ? "verified_local_update" : "update",
            confirmed ? text.mapOperationUpdate : text.mapManualReplacement,
            currentVersion, candidateVersion);
        }
      }
      if (remote?.state === "ready" && !remote.affected_packages?.length &&
          /^[a-f0-9]{64}$/.test(remote.data_version) && ["missing", "installed"].includes(row.state)) {
        const downloadLabel = row.state === "installed" && row.update_state === "available"
          ? text.mapOperationUpdate : text.mapDownloadInstall;
        addAction("download", downloadLabel, currentVersion, remote.data_version);
      }
      if (/^[a-f0-9]{64}$/.test(previous?.data_version)) {
        if (previous.state === "ready" && !previous.affected_packages?.length && ["installed", "missing"].includes(row.state)) {
          addAction("rollback", text.mapOperationRollback, currentVersion, previous.data_version);
        }
        addAction("discard_previous", text.mapOperationDiscardPrevious, currentVersion, previous.data_version);
      }
      for (const download of row.downloads ?? []) {
        if (/^[a-f0-9]{64}$/.test(download.data_version))
          addAction("discard_download", text.mapOperationDiscardDownload, currentVersion, download.data_version);
      }
      if (currentVersion && ["installed", "incompatible"].includes(row.state) && !(row.kind === "base" && baseHasDependents)) {
        addAction("remove", text.mapOperationRemove, currentVersion, null);
      } else if (row.kind === "base" && baseHasDependents) {
        item.append(element("p", text.mapOperationBaseDependency));
      }
      item.append(actions);
    }
    list.append(item);
  }
  // Direct-source snapshots have independent years and never use the signed catalog.
  const pavement = Array.isArray(inventory.pavement) ? inventory.pavement.filter(row =>
    Object.hasOwn(pavementNames, row?.kind) && Array.isArray(row.years) &&
    row.years.every(entry => Number.isInteger(entry.year) && entry.year >= 2024 &&
      entry.year <= 2099 && ["missing", "installed", "invalid"].includes(entry.state))) : [];
  const pavementList = element("ul", "", "map-package-list");
  for (const family of pavement) {
    const item = element("li", "", "map-package-row");
    item.append(element("strong", text[pavementNames[family.kind]]),
      element("p", text.mapPavementSource));
    for (const year of family.years) {
      const row = element("div", "", "map-package-staged");
      const title = element("div", "", "map-package-title");
      const selected = family.active?.year === year.year && year.state === "installed";
      title.append(element("strong", String(year.year)),
        element("span", selected ? text.mapPavementActive : text[states[year.state]], "map-package-state"));
      row.append(title);
      if (year.state === "installed") {
        row.append(element("p", formatBytes(year.archive_bytes, language) +
          " · " + text.mapPavementFeatureCount.replace("{count}", String(year.feature_count))));
        const date = new Date(year.retrieved_utc);
        if (!Number.isNaN(date.getTime())) row.append(element("p", text.mapPackageRetrieved + ": " + date.toLocaleString(language)));
      }
      const attempt = year.attempt?.state;
      if (attempt === "failed" || attempt === "cancelled" ||
          (attempt === "running" && !(running && inventory.operation.kind === "pavement-" + family.kind &&
            inventory.operation.source_year === year.year))) {
        const label = attempt === "failed" ? text.mapPavementFailed :
          attempt === "cancelled" ? text.mapPavementCancelled : text.mapPavementInterrupted;
        const date = new Date(year.attempt.at);
        row.append(element("p", label + (Number.isNaN(date.getTime()) ? "" : " · " + date.toLocaleString(language))));
      }
      if (management && !running && year.state !== "invalid") {
        const actions = element("div", "", "map-package-actions");
        const current = versionValid(year.data_version) ? year.data_version : null;
        const addSourceAction = (action, label, candidate = null) => {
          const button = element("button", label);
          button.type = "button";
          button.setAttribute("data-action", action);
          button.setAttribute("data-package-focus", `pavement:${family.kind}:${year.year}:${action}`);
          button.addEventListener("click", () => {
            const notice = action === "source_refresh" ? "\n" + text.mapPavementDownloadNotice : "";
            if (!window.confirm(label + ": " + text[pavementNames[family.kind]] + " " + year.year + notice)) return;
            for (const control of container.querySelectorAll("button")) control.disabled = true;
            void onChange({kind: "pavement-" + family.kind, action, source_year: year.year,
              expected_current: current, expected_candidate: candidate});
          });
          actions.append(button);
        };
        addSourceAction("source_refresh", current ? text.mapOperationUpdate : text.mapDownloadInstall);
        if (current && versionValid(year.previous?.data_version)) {
          addSourceAction("source_restore", text.mapOperationRollback, year.previous.data_version);
        }
        if (current) addSourceAction("source_remove", text.mapOperationRemove);
        row.append(actions);
      }
      item.append(row);
    }
    pavementList.append(item);
  }
  const summary = element("div", "", "map-package-summary");
  summary.append(element("p", `${text.mapPackagesFree}: ${formatBytes(inventory.free_bytes, language)}`));
  const installed = [...inventory.packages, ...pavement.flatMap(row => row.years)].filter(row => row.state === "installed");
  const totalBytes = installed.reduce((sum, row) => sum + row.archive_bytes, 0);
  if (installed.every(row => Number.isSafeInteger(row.archive_bytes) && row.archive_bytes >= 0) &&
      Number.isSafeInteger(totalBytes)) {
    summary.append(element("p", text.softwarePackageSummary
      .replace("{count}", String(installed.length)).replace("{size}", formatBytes(totalBytes, language))));
  }
  container.replaceChildren(summary);
  const guidance = element("div", "", "map-package-guidance");
  guidance.append(element("p", `${text.mapPackagesLocalNote} ${text.mapPackagesLocalInstructions}`));
  if (inventory.catalog_state !== "ready" && inventory.packages.some(row => row.state === "missing" && (!row.staged || row.staged.state === "missing"))) {
    guidance.append(element("p", text.mapPackagesNoCatalog));
  }
  const discoveryStates = {
    disabled: text.mapUpdateDiscoveryDisabled, checking: text.mapUpdateDiscoveryChecking,
    unavailable: text.mapUpdateDiscoveryUnavailable, invalid: text.mapUpdateDiscoveryInvalid,
    expired: text.mapUpdateDiscoveryExpired, unsupported: text.mapUpdateDiscoveryUnsupported,
  };
  if (management && inventory.update_discovery !== "ready") {
    const state = inventory.update_discovery ?? "unsupported";
    if (Object.hasOwn(discoveryStates, state)) guidance.append(element("p", discoveryStates[state]));
  }
  container.append(guidance);
  if (!management) {
    const setup = element("details", "", "map-management-setup");
    const summary = element("summary", text.mapManagementSetup);
    summary.setAttribute("data-package-focus", "setup");
    setup.append(summary,
      element("p", text.mapManagementIntro));
    const steps = element("ol", "", "map-management-steps");
    for (const [instruction, example] of [
      [text.mapManagementGenerate, "openssl rand -hex 32"],
      [text.mapManagementSecrets, 'trackatlas_map_management_key: "YOUR_64_CHARACTER_KEY"'],
      [text.mapManagementConfig, "trackatlas:\n  map_management_key: !secret trackatlas_map_management_key"],
      [text.mapManagementApp],
      [text.mapManagementRestart],
    ]) {
      const step = element("li", instruction);
      if (example) step.append(element("pre", example));
      steps.append(step);
    }
    setup.append(steps, element("p", text.mapManagementKeepPrivate, "map-management-private"));
    container.append(setup);
  } else {
    container.append(element("p", text.mapManagementEnabled, "map-management-enabled"));
  }
  if (management && inventory.catalog_state === "invalid") container.append(element("p", text.mapCatalogInvalid));
  if (management && inventory.catalog_state === "ready" && typeof inventory.catalog_origin === "string")
    container.append(element("p", text.mapCatalog + ": " + inventory.catalog_origin));
  if (management && Object.hasOwn(operationText, inventory.operation?.state)) {
    const kind = inventory.operation.kind;
    const pavementKind = typeof kind === "string" ? kind.replace(/^pavement-/, "") : "";
    const isPavement = kind === "pavement-" + pavementKind && Object.hasOwn(pavementNames, pavementKind);
    const label = Object.hasOwn(names, kind) ? text[names[kind]] + ": " :
      isPavement ? text[pavementNames[pavementKind]] + " " + inventory.operation.source_year + ": " : "";
    const operationCard = element("div", "", "map-package-operation");
    operationCard.setAttribute("data-state", inventory.operation.state);
    const status = element("p", label + operationText[inventory.operation.state]);
    status.setAttribute("role", "status");
    operationCard.append(status);
    if (inventory.operation.state === "failed") {
      const failures = {checksum: text.mapFailureChecksum, space: text.mapFailureSpace, dependency: text.mapFailureDependency,
        transfer: text.mapFailureTransfer, stale: text.mapFailureStale, storage: text.mapFailureStorage,
        recovery: text.mapFailureRecovery, invalid: text.mapFailureInvalid};
      if (Object.hasOwn(failures, inventory.operation.failure_code)) operationCard.append(element("p", failures[inventory.operation.failure_code]));
    }
    if (running && inventory.operation.action === "download") {
      const operation = inventory.operation;
      if (Number.isSafeInteger(operation.downloaded_bytes) && Number.isSafeInteger(operation.download_bytes)) {
        operationCard.append(element("p", formatBytes(operation.downloaded_bytes, language) + " / " + formatBytes(operation.download_bytes, language)));
        if (operation.download_bytes > 0 && operation.downloaded_bytes >= 0 &&
            operation.downloaded_bytes <= operation.download_bytes) {
          const progress = element("progress", "");
          progress.max = operation.download_bytes;
          progress.value = operation.downloaded_bytes;
          progress.setAttribute("aria-label", label + operationText.running);
          operationCard.append(progress);
        }
      }
      if (operation.phase === "downloading" && Object.hasOwn(names, operation.kind) && /^[a-f0-9]{64}$/.test(operation.data_version)) {
        const cancel = element("button", text.mapDownloadPause);
        cancel.type = "button";
        cancel.setAttribute("data-package-focus", `pause:${operation.kind}:${operation.data_version}`);
        cancel.addEventListener("click", () => {
          cancel.disabled = true;
          void onChange({kind: operation.kind, action: "cancel", expected_current: null, expected_candidate: operation.data_version});
        });
        operationCard.append(cancel);
      }
    }
    if (running && isPavement && inventory.operation.action === "source_refresh" &&
        inventory.operation.phase === "downloading" && Number.isInteger(inventory.operation.source_year)) {
      const cancel = element("button", text.mapPavementCancel);
      cancel.type = "button";
      cancel.setAttribute("data-package-focus", "pavement-cancel");
      cancel.addEventListener("click", () => {
        cancel.disabled = true;
        void onChange({kind, action: "source_cancel", source_year: inventory.operation.source_year,
          expected_current: null, expected_candidate: null});
      });
      operationCard.append(cancel);
    }
    container.append(operationCard);
  }
  container.append(element("h3", text.mapPackageFinland, "map-package-country"), list);
  if (pavement.length) container.append(element("h3", text.mapPavementHeading, "map-package-country"), pavementList);
}

export async function loadInventory(container, load, signal, text, language, onChange, onResult) {
  if (!container.childElementCount) container.textContent = text.localMapLoading;
  try {
    const inventory = await load(signal);
    if (!signal.aborted) {
      if (!container.childElementCount) {
        renderInventory(container, inventory, text, language, onChange);
        onResult?.(inventory);
        return inventory?.operation?.state === "running";
      }
      // A polling refresh must not reset scroll or remove keyboard focus.
      const dialog = container.closest("dialog");
      const scrollTop = dialog?.scrollTop;
      const active = container.getRootNode().activeElement;
      const focusKey = container.contains(active) ? active?.getAttribute("data-package-focus") : null;
      const setupOpen = container.querySelector("details.map-management-setup")?.open;
      renderInventory(container, inventory, text, language, onChange);
      onResult?.(inventory);
      const setup = container.querySelector("details.map-management-setup");
      if (setup && setupOpen) setup.open = true;
      if (focusKey) {
        const replacement = [...container.querySelectorAll("[data-package-focus]")]
          .find(node => node.getAttribute("data-package-focus") === focusKey);
        (replacement ?? dialog?.querySelector(".map-packages-close"))?.focus({preventScroll: true});
      }
      if (dialog && scrollTop !== undefined) dialog.scrollTop = scrollTop;
    }
    return inventory?.operation?.state === "running";
  } catch {
    if (!signal.aborted) {
      container.textContent = text.mapPackagesUnavailable;
      onResult?.(null);
    }
    return false;
  }
}
