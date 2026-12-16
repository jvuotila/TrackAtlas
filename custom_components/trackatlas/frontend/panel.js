/** @typedef {{language: string, callWS(message: {type: string}): Promise<unknown>}} HomeAssistant */
/** @typedef {"ready" | "loading" | "unavailable"} Status */

const messages = {
  en: {
    loading: "Connecting to TrackAtlas…",
    ready: "The TrackAtlas preview is ready. Activity import and storage are unavailable.",
    unavailable: "TrackAtlas is unavailable. Check your access and reopen the panel.",
  },
  fi: {
    loading: "Yhdistetään TrackAtlasiin…",
    ready: "TrackAtlasin esikatselu on valmis. Aktiviteettien tuonti ja tallennus eivät ole käytettävissä.",
    unavailable: "TrackAtlas ei ole käytettävissä. Tarkista käyttöoikeutesi ja avaa paneeli uudelleen.",
  },
};

class TrackAtlasPanel extends HTMLElement {
  /** @type {HomeAssistant | undefined} */
  #hass;
  /** @type {Status} */
  #status = "loading";
  #request = 0;
  #message;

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
        p { line-height: 1.5; max-inline-size: 60ch; overflow-wrap: anywhere; }
      </style>
      <header>
        <ha-menu-button></ha-menu-button>
        <h1>TrackAtlas</h1>
      </header>
      <main>
        <p role="status"></p>
      </main>`;
    this.#message = /** @type {HTMLParagraphElement} */ (root.querySelector("p"));
    this.#render();
  }

  /** @param {boolean} value */
  set narrow(value) {
    this.shadowRoot?.querySelector("ha-menu-button")?.toggleAttribute("narrow", value);
  }

  /** @param {HomeAssistant} value */
  set hass(value) {
    const firstAssignment = this.#hass === undefined;
    this.#hass = value;
    const menuButton = this.shadowRoot?.querySelector("ha-menu-button");
    if (menuButton) {
      Object.assign(menuButton, { hass: value });
    }
    this.#render();
    if (firstAssignment && this.isConnected) {
      void this.#checkStatus();
    }
  }

  connectedCallback() {
    if (this.#hass) {
      void this.#checkStatus();
    }
  }

  disconnectedCallback() {
    this.#request++;
  }

  async #checkStatus() {
    const request = ++this.#request;
    this.#status = "loading";
    this.#render();
    try {
      await this.#hass?.callWS({ type: "trackatlas/foundation_status" });
      if (request === this.#request) {
        this.#status = "ready";
      }
    } catch {
      if (request === this.#request) {
        this.#status = "unavailable";
      }
    }
    this.#render();
  }

  #render() {
    const language = this.#hass?.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en";
    this.#message.lang = language;
    this.#message.textContent = messages[language][this.#status];
  }
}

if (!customElements.get("trackatlas-panel")) {
  customElements.define("trackatlas-panel", TrackAtlasPanel);
}
