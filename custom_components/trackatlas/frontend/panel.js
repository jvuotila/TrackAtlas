/** @typedef {{language: string, fetchWithAuth(path: string, options?: RequestInit): Promise<Response>}} HomeAssistant */
/** @typedef {"loading" | "uninitialized" | "locked" | "unlocked" | "unavailable"} State */
const messages = {
  en: {
    loading: "Connecting to TrackAtlas…",
    uninitialized: "Create an encrypted vault for synthetic testing.",
    locked: "The TrackAtlas vault is locked.",
    unlocked: "The TrackAtlas vault is unlocked.",
    gpxFile: "Synthetic GPX file",
    gpxHelp: "Use synthetic data only. Maximum file size is 4 MiB.",
    importGPX: "Import GPX",
    importingGPX: "Importing GPX…",
    imported: "Synthetic GPX saved to the encrypted vault.",
    duplicate: "This GPX is already in your vault.",
    invalid_gpx: "Choose a supported GPX file with valid track points.",
    import_too_large: "The GPX file exceeds the 4 MiB limit.",
    import_busy: "An import is already running. Try again shortly.",
    import_interrupted: "Import was interrupted. Check the vault and try again.",
    import_failed: "The GPX could not be saved to the vault.",
    unavailable: "TrackAtlas is unavailable. Reopen the panel to try again.",
    forbidden: "Only the configured TrackAtlas vault owner can access it.",
    vault_unavailable: "The vault could not be opened safely.",
    unlock_failed: "Could not unlock the vault. Check the passphrase and try again.",
    try_later: "Wait a few seconds before trying again.",
    vault_locked: "The vault is locked. Unlock it to continue.",
    secure_transport: "Open Home Assistant over HTTPS to enter a vault passphrase.",
    localHttpWarning: "On local HTTP, someone on your network can intercept your vault passphrase, Home Assistant session, or vault data. The database stays encrypted on disk. Enable this only on a trusted local network.",
    allowLocalHttp: "I understand the risk. Allow vault access over local HTTP",
    enableLocalHttp: "Enable local HTTP access",
    disableLocalHttp: "Require HTTPS again",
    invalid_passphrase: "Use at least 8 characters, up to 256 UTF-8 bytes. A longer, unique passphrase is safer.",
    invalid_request: "Check the passphrase confirmation and confirm ownership.",
    passphrase: "Vault passphrase",
    confirmation: "Confirm passphrase",
    passphraseHelp: "Use at least 8 characters. A longer, unique passphrase is safer.",
    ownership: "Make my Home Assistant account the vault owner",
    create: "Create encrypted vault",
    unlock: "Unlock vault",
    lock: "Lock vault",
    idle: "Lock after inactivity",
    never: "Never lock on inactivity",
    idleHelp: "The vault still locks when you lock it manually or Home Assistant restarts.",
    five: "5 minutes",
    fifteen: "15 minutes",
    thirty: "30 minutes",
    day: "1 day",
    week: "1 week",
    month: "1 month (30 days)",
    save: "Save idle policy",
  },
  fi: {
    loading: "Yhdistetään TrackAtlasiin…",
    uninitialized: "Luo salattu holvi synteettistä testausta varten.",
    locked: "TrackAtlasin holvi on lukittu.",
    unlocked: "TrackAtlasin holvi on avattu.",
    gpxFile: "Synteettinen GPX-tiedosto",
    gpxHelp: "Käytä vain synteettistä dataa. Tiedoston enimmäiskoko on 4 Mt.",
    importGPX: "Tuo GPX",
    importingGPX: "Tuodaan GPX-tiedostoa…",
    imported: "Synteettinen GPX-tiedosto tallennettiin salattuun holviin.",
    duplicate: "Tämä GPX-tiedosto on jo holvissasi.",
    invalid_gpx: "Valitse tuettu GPX-tiedosto, jossa on kelvollisia reittipisteitä.",
    import_too_large: "GPX-tiedosto ylittää 4 Mt:n kokorajan.",
    import_busy: "Tuonti on jo käynnissä. Yritä hetken päästä uudelleen.",
    import_interrupted: "Tuonti keskeytyi. Tarkista holvi ja yritä uudelleen.",
    import_failed: "GPX-tiedostoa ei voitu tallentaa holviin.",
    unavailable: "TrackAtlas ei ole käytettävissä. Yritä uudelleen avaamalla paneeli.",
    forbidden: "Vain TrackAtlasin holvin omistaja voi käyttää sitä.",
    vault_unavailable: "Holvia ei voitu avata turvallisesti.",
    unlock_failed: "Holvin lukitusta ei voitu avata. Tarkista tunnuslause ja yritä uudelleen.",
    try_later: "Odota muutama sekunti ennen uutta yritystä.",
    vault_locked: "Holvi on lukittu. Avaa lukitus jatkaaksesi.",
    secure_transport: "Avaa Home Assistant HTTPS-yhteydellä, jotta voit syöttää tunnuslauseen.",
    localHttpWarning: "Paikallisessa HTTP-yhteydessä joku verkossasi voi kaapata holvin tunnuslauseen, Home Assistant -istunnon tai holvin tietoja. Tietokanta säilyy salattuna levyllä. Ota käyttöön vain luotetussa lähiverkossa.",
    allowLocalHttp: "Ymmärrän riskin. Salli holvin käyttö paikallisella HTTP-yhteydellä",
    enableLocalHttp: "Salli paikallinen HTTP-yhteys",
    disableLocalHttp: "Vaadi jälleen HTTPS-yhteys",
    invalid_passphrase: "Käytä vähintään 8 merkkiä ja enintään 256 UTF-8-tavua. Pidempi ja yksilöllinen tunnuslause on turvallisempi.",
    invalid_request: "Tarkista tunnuslauseen vahvistus ja vahvista omistajuus.",
    passphrase: "Holvin tunnuslause",
    confirmation: "Vahvista tunnuslause",
    passphraseHelp: "Käytä vähintään 8 merkkiä. Pidempi ja yksilöllinen tunnuslause on turvallisempi.",
    ownership: "Määritä Home Assistant -tilini holvin omistajaksi",
    create: "Luo salattu holvi",
    unlock: "Avaa holvin lukitus",
    lock: "Lukitse holvi",
    idle: "Lukitse käyttämättömänä",
    never: "Älä lukitse käyttämättömänä",
    idleHelp: "Holvi lukittuu edelleen, kun lukitset sen itse tai Home Assistant käynnistyy uudelleen.",
    five: "5 minuuttia",
    fifteen: "15 minuuttia",
    thirty: "30 minuuttia",
    day: "1 päivä",
    week: "1 viikko",
    month: "1 kuukausi (30 päivää)",
    save: "Tallenna lukitusasetus",
  },
};

class TrackAtlasPanel extends HTMLElement {
  /** @type {HomeAssistant | undefined} */
  #hass;
  /** @type {State} */
  #state = "loading";
  #error = "";
  #idleMinutes = 15;
  #transport = "other_http";
  #localHttpEnabled = false;
  #setupLocalHttp = false;
  #request = 0;
  #pending = false;
  /** @type {"" | "importingGPX" | "imported" | "duplicate"} */
  #importResult = "";
  /** @type {AbortController | undefined} */
  #uploadAbort;
  #timer = 0;
  #message;
  #controls;
  #errorMessage;
  #form;
  #policy;

  constructor() {
    super();
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host {
          display: block;
          color: var(--primary-text-color, CanvasText);
          background: var(--primary-background-color, Canvas);
          min-height: 100%;
        }
        header {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 8px 16px;
          background: var(--app-header-background-color, Canvas);
          color: var(--app-header-text-color, CanvasText);
        }
        h1 { font-size: 1.25rem; margin: 0; }
        main { padding: clamp(16px, 4vw, 48px); }
        main > * { max-inline-size: 52ch; overflow-wrap: anywhere; }
        p { line-height: 1.5; }
        fieldset { display: grid; gap: 12px; min-inline-size: 0; border: 0; padding: 0; }
        label { display: grid; gap: 4px; }
        label.consent { display: flex; align-items: center; min-height: 44px; }
        input:not([type=checkbox]), select, button {
          font: inherit; color: inherit; background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; min-height: 44px; padding: 6px 12px;
          box-sizing: border-box; max-inline-size: 100%; min-inline-size: 0;
        }
        :focus-visible { outline: 2px solid var(--primary-color, Highlight); }
        #transport { border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; margin: 0 0 16px; padding: 12px; }
        #transport p { margin: 0; }
        [hidden] { display: none; }
      </style>
      <header>
        <ha-menu-button></ha-menu-button>
        <h1>TrackAtlas</h1>
      </header>
      <main>
        <p role="status"></p>
        <p role="alert" hidden></p>
        <fieldset id="transport" hidden></fieldset>
        <form hidden><fieldset></fieldset></form>
      </main>`;
    this.#message = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="status"]'));
    this.#errorMessage = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="alert"]'));
    this.#form = /** @type {HTMLFormElement} */ (root.querySelector("form"));
    this.#controls = /** @type {HTMLFieldSetElement} */ (this.#form.querySelector("fieldset"));
    this.#policy = /** @type {HTMLFieldSetElement} */ (root.querySelector("#transport"));
    this.#form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (event.submitter instanceof HTMLButtonElement) {
        this.#submit(event.submitter.value);
      }
    });
    this.#render();
  }

  /** @param {boolean} value */
  set narrow(value) {
    this.shadowRoot?.querySelector("ha-menu-button")?.toggleAttribute("narrow", value);
  }

  /** @param {HomeAssistant} value */
  set hass(value) {
    const first = !this.#hass;
    const languageChanged = value.language !== this.#hass?.language;
    this.#hass = value;
    const menuButton = this.shadowRoot?.querySelector("ha-menu-button");
    if (menuButton) Object.assign(menuButton, { hass: value });
    if (languageChanged) this.#render();
    if (first && this.isConnected) void this.#load();
  }

  connectedCallback() {
    if (this.#hass) void this.#load();
  }

  disconnectedCallback() {
    this.#request++;
    this.#uploadAbort?.abort();
    this.#importResult = "";
    clearTimeout(this.#timer);
    this.#state = "loading";
    this.#setupLocalHttp = false;
    this.#pending = false;
    this.#error = "";
    this.#render();
  }

  /** @param {Record<string, string | boolean | number>} [body] */
  async #load(body) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#pending) return;
    const request = ++this.#request;
    clearTimeout(this.#timer);
    const previousState = this.#state;
    const previousIdle = this.#idleMinutes;
    const previousTransport = this.#transport;
    const previousLocalHttp = this.#localHttpEnabled;
    this.#pending = true;
    if (body) {
      this.#importResult = "";
      this.#controls.disabled = true;
      this.#policy.disabled = true;
    }
    this.#error = "";
    this.#errorMessage.hidden = true;
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/vault", {
        cache: "no-store",
        ...(body && {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
      });
      const result = await response.json();
      if (request !== this.#request) return;
      if (response.ok && ["uninitialized", "locked", "unlocked"].includes(result.state)) {
        this.#state = result.state;
        this.#idleMinutes = result.idle_minutes;
        this.#transport = result.transport;
        this.#localHttpEnabled = result.local_http_enabled === true;
        if (result.state !== "uninitialized") this.#setupLocalHttp = false;
      } else {
        this.#error = result.error || "unavailable";
        if (!body || ["vault_locked", "not_loaded", "forbidden", "vault_unavailable"].includes(this.#error)) {
          this.#state = this.#error === "vault_locked" ? "locked" : "unavailable";
        }
      }
    } catch {
      if (request !== this.#request) return;
      this.#state = "unavailable";
    } finally {
      if (request === this.#request) {
        this.#pending = false;
        this.#render(
          Boolean(body) || this.#state !== previousState || this.#idleMinutes !== previousIdle ||
          this.#transport !== previousTransport || this.#localHttpEnabled !== previousLocalHttp
        );
        if (this.#state === "unlocked") {
          this.#timer = window.setTimeout(() => void this.#load(), 30000);
        }
      }
    }
  }

  /** @param {string} action */
  #submit(action) {
    if (this.#pending) return;
    const form = new FormData(this.#form);
    if (action === "initialize" || action === "unlock") {
      this.#form.reset();
      const passphrase = String(form.get("passphrase") ?? "");
      /** @type {Record<string, string | boolean | number>} */
      const data = action === "initialize"
        ? { action, passphrase, confirm: String(form.get("confirmation") ?? ""),
            own_vault: form.has("ownership"),
            ...(this.#setupLocalHttp && { allow_local_http: true }) }
        : { action, passphrase };
      void this.#load(data);
    } else if (action === "import_gpx") {
      const file = form.get("gpx");
      if (file instanceof File && file.size > 0) {
        this.#form.reset();
        void this.#import(file);
      }
    } else if (action === "set_idle") {
      void this.#load({ action, minutes: Number(form.get("idle")) });
    } else if (action === "lock") {
      void this.#load({ action });
    }
  }

  /** @param {File} file */
  async #import(file) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || this.#pending) return;
    if (file.size > 4 * 1024 * 1024) {
      this.#importResult = "";
      this.#error = "import_too_large";
      this.#render(false);
      return;
    }
    const request = ++this.#request;
    const controller = new AbortController();
    this.#uploadAbort = controller;
    clearTimeout(this.#timer);
    this.#pending = true;
    this.#error = "";
    this.#importResult = "importingGPX";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/import", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/octet-stream",
          "X-TrackAtlas-Filename": encodeURIComponent(file.name),
        },
        body: file,
      });
      const result = await response.json();
      if (request !== this.#request) return;
      if (response.ok && (result.result === "imported" || result.result === "duplicate")) {
        this.#importResult = result.result;
      } else {
        this.#importResult = "";
        this.#error = result.error || "import_failed";
        if (result.error === "vault_locked") this.#state = "locked";
      }
    } catch {
      if (request !== this.#request) return;
      this.#importResult = "";
      this.#error = "import_failed";
    } finally {
      if (request === this.#request) {
        this.#pending = false;
        this.#uploadAbort = undefined;
        this.#render();
        if (this.#state === "unlocked") {
          this.#timer = window.setTimeout(() => void this.#load(), 30000);
        }
      }
    }
  }

  #render(rebuild = true) {
    const language = this.#hass?.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en";
    const text = messages[language];
    this.#message.lang = language;
    if (this.#state !== "unlocked") this.#importResult = "";
    this.#message.textContent = text[this.#importResult || this.#state];
    const error = this.#error;
    this.#errorMessage.lang = language;
    this.#errorMessage.hidden = !error;
    this.#errorMessage.textContent = Object.hasOwn(text, error)
      ? text[/** @type {keyof typeof text} */ (error)]
      : text.unavailable;
    this.#form.lang = language;
    this.#controls.disabled = this.#pending;
    this.#policy.disabled = this.#pending;
    if (!rebuild) return;
    this.#controls.replaceChildren();
    this.#policy.lang = language;
    const available = this.#state !== "loading" && this.#state !== "unavailable";
    this.#renderTransport(text, available);
    const permitted = (this.#transport === "secure" && window.isSecureContext)
      || (this.#transport === "local_http" && (this.#localHttpEnabled || this.#setupLocalHttp));
    this.#form.hidden = !available || !permitted;
    if (this.#form.hidden) {
      if (available && this.#policy.hidden) {
        this.#errorMessage.hidden = false;
        this.#errorMessage.textContent = text.secure_transport;
      }
      return;
    }
    if (this.#state === "unlocked") {
      const label = document.createElement("label");
      label.textContent = text.idle;
      const select = document.createElement("select");
      select.name = "idle";
      const choices = [
        [5, text.five], [15, text.fifteen], [30, text.thirty],
        [1440, text.day], [10080, text.week], [43200, text.month], [0, text.never],
      ];
      for (const [minutes, name] of choices) {
        const selected = minutes === this.#idleMinutes;
        select.add(new Option(String(name), String(minutes), selected, selected));
      }
      const hint = document.createElement("small");
      hint.id = "idle-policy-help";
      hint.textContent = text.idleHelp;
      select.setAttribute("aria-describedby", hint.id);
      label.append(select);
      // The lock button comes first and remains available while editing idle policy.
      this.#controls.append(this.#button("lock", text.lock), label, hint, this.#button("set_idle", text.save));

      const fileLabel = document.createElement("label");
      fileLabel.textContent = text.gpxFile;
      const fileInput = document.createElement("input");
      fileInput.type = "file";
      fileInput.name = "gpx";
      fileInput.accept = ".gpx";
      fileInput.setAttribute("aria-describedby", "gpx-help");
      fileLabel.append(fileInput);
      const fileHelp = document.createElement("small");
      fileHelp.id = "gpx-help";
      fileHelp.textContent = text.gpxHelp;
      const importButton = this.#button("import_gpx", text.importGPX);
      importButton.disabled = true;
      fileInput.addEventListener("change", () => {
        importButton.disabled = !fileInput.files?.[0]?.size;
      });
      this.#controls.append(fileLabel, fileHelp, importButton);
      return;
    }
    const setup = this.#state === "uninitialized";
    this.#controls.append(this.#passphrase("passphrase", text.passphrase, setup));
    if (setup) {
      const consent = document.createElement("label");
      consent.className = "consent";
      const ownership = document.createElement("input");
      ownership.type = "checkbox";
      ownership.name = "ownership";
      ownership.required = true;
      consent.append(ownership, text.ownership);
      const hint = document.createElement("small");
      hint.id = "passphrase-help";
      hint.textContent = text.passphraseHelp;
      this.#controls.querySelector('input[name="passphrase"]')?.setAttribute(
        "aria-describedby", hint.id
      );
      this.#controls.append(hint, this.#passphrase("confirmation", text.confirmation, true), consent);
    }
    this.#controls.append(setup ? this.#button("initialize", text.create) : this.#button("unlock", text.unlock));
  }

  /** @param {typeof messages.en} text @param {boolean} available */
  #renderTransport(text, available) {
    this.#policy.replaceChildren();
    const local = this.#transport === "local_http";
    this.#policy.hidden = !available || (!local && !this.#localHttpEnabled);
    if (this.#policy.hidden) return;

    const warning = document.createElement("p");
    warning.textContent = text.localHttpWarning;
    this.#policy.append(warning);

    if (this.#localHttpEnabled) {
      const disable = this.#button("disable_local_http", text.disableLocalHttp);
      disable.addEventListener("click", () => {
        void this.#load({ action: "set_local_http", allow_local_http: false });
      });
      this.#policy.append(disable);
      return;
    }

    const consent = document.createElement("label");
    consent.className = "consent";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    consent.append(checkbox, text.allowLocalHttp);
    this.#policy.append(consent);

    if (this.#state === "uninitialized") {
      checkbox.checked = this.#setupLocalHttp;
      checkbox.addEventListener("change", () => {
        this.#setupLocalHttp = checkbox.checked;
        this.#render();
        this.#policy.querySelector("input")?.focus();
      });
    } else {
      const enable = this.#button("enable_local_http", text.enableLocalHttp);
      enable.disabled = true;
      checkbox.addEventListener("change", () => { enable.disabled = !checkbox.checked; });
      enable.addEventListener("click", () => {
        if (checkbox.checked) {
          void this.#load({ action: "set_local_http", allow_local_http: true });
        }
      });
      this.#policy.append(enable);
    }
  }

  /** @param {string} name @param {string} text @param {boolean} setup */
  #passphrase(name, text, setup) {
    const label = document.createElement("label");
    label.textContent = text;
    const input = document.createElement("input");
    input.type = "password";
    input.name = name;
    input.autocomplete = setup ? "new-password" : "current-password";
    input.required = true;
    input.minLength = 8;
    input.maxLength = 256;
    label.append(input);
    return label;
  }

  /** @param {string} action @param {string} text */
  #button(action, text) {
    const button = document.createElement("button");
    button.type = "submit";
    button.value = action;
    button.textContent = text;
    return button;
  }
}

if (!customElements.get("trackatlas-panel")) {
  customElements.define("trackatlas-panel", TrackAtlasPanel);
}
