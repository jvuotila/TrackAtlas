/** @typedef {{language: string, user?: {id: string}, fetchWithAuth(path: string, options?: RequestInit): Promise<Response>}} HomeAssistant */
/** @typedef {"loading" | "uninitialized" | "locked" | "unlocked" | "unavailable"} State */
const MAX_GPX_BYTES = 16 * 1024 * 1024;
const MAX_BATCH_FILES = 20;
/** @typedef {{id: string, filename: string, name?: string, revision: number, metrics_ready: boolean,
 * distance_m: number | null, elapsed_us: number | null, gpx_date?: string | null, effective_date?: string | null,
 * rating?: number | null, favorite?: boolean, labels?: Record<ClassificationKind, string[]>}} GPXFile */
/** @typedef {{name: string | null, tracks: number, segments: number, points: number,
 * distance_m: number | null, elapsed_us: number | null}} GPXPreview */

/** @typedef {{name: string, notes: string | null, rating: number | null,
 * favorite: boolean, date_override: string | null, revision: number,
 * associations?: Record<ClassificationKind, string[]>}} ActivityMetadata */
/** @typedef {"category" | "equipment" | "tag"} ClassificationKind */
/** @typedef {{kind: ClassificationKind, id: string | null, name: string,
 * archived: boolean, description: string | null, icon: string | null,
 * color: string | null, type_label: string | null}} Classification */
/** @typedef {"add" | "remove" | "replace"} BulkOperation */
/** @typedef {{activities: Record<string, number>, kind: ClassificationKind,
 * operation: BulkOperation, labels: string[], confirm: boolean}} BulkEdit */
const classificationKinds = /** @type {const} */ (["category", "equipment", "tag"]);
const addClassificationLabel = /** @type {const} */ ({
  category: "addCategory", equipment: "addEquipment", tag: "addTag",
});

/** @typedef {{search: string, period: string, anchor: string | null,
 * start: string | null, end: string | null, rating: number | "unrated" | null,
 * favorite: boolean, groups: Record<ClassificationKind, string[]>,
 * missing: ClassificationKind[]}} ActivityFilters */
/** @typedef {{anchor: string | null, start: string | null, end: string | null,
 * previous: string | null, next: string | null}} ActivityCalendar */

const messages = {
  en: {
    loading: "Connecting to TrackAtlas…",
    uninitialized: "Create an encrypted vault for synthetic testing.",
    locked: "The TrackAtlas vault is locked.",
    unlocked: "The TrackAtlas vault is unlocked.",
    gpxFile: "Synthetic GPX files",
    gpxHelp: "Use synthetic data only. Select up to 20 files, each up to 16 MiB and 150,000 points.",
    previewGPX: "Preview GPX files",
    confirmImport: "Import previewed files",
    previewingGPX: "Checking GPX files…",
    previewComplete: "Review the previews before importing.",
    previewResults: "GPX preview results",
    previewReady: "Ready to import",
    previewFailed: "Could not preview this GPX.",
    tracks: "Tracks",
    segments: "Segments",
    points: "Points",
    importingGPX: "Importing GPX files…",
    importComplete: "GPX import finished. Review the result for each file.",
    importResults: "GPX import results",
    savedFiles: "Imported GPX files",
    filterActivities: "Filter activities",
    clearFilters: "Clear filters",
    applyFilters: "Apply filters",
    searchActivities: "Search names and notes",
    activityPeriod: "Activity date",
    allTime: "All time",
    periodDay: "Day",
    periodWeek: "ISO week",
    periodMonth: "Month",
    periodYear: "Year",
    customPeriod: "Custom range",
    undated: "Undated",
    periodAnchor: "Date in this period",
    periodStart: "From date",
    periodEnd: "Through date",
    previousPeriod: "Previous period",
    nextPeriod: "Next period",
    anyRating: "Any rating",
    minimumRating: "Minimum rating",
    favoritesOnly: "Favorites only",
    noCategory: "Uncategorized",
    noEquipment: "No equipment",
    noTag: "Untagged",
    filteredEmpty: "No activities match your filters.",
    filters_invalid: "Check the dates and filter selections.",
    filtersLoading: "Loading filter choices…",
    editMetadata: "Edit activity",
    activityName: "Activity name",
    notes: "Notes",
    rating: "Rating",
    unrated: "Unrated",
    favorite: "Favorite",
    dateOverride: "Activity date override",
    saveMetadata: "Save activity",
    cancelMetadata: "Cancel",
    metadata_loading: "Loading activity…",
    manageClassifications: "Manage classifications",
    addCategory: "Add category",
    addEquipment: "Add equipment",
    addTag: "Add tag",
    editClassification: "Edit classification",
    assignClassifications: "Assign categories, equipment, and tags",
    searchLabels: "Find in this group",
    selectedLabels: "selected",
    noMatchingLabels: "No labels match.",
    noAssignableLabels: "Create labels in Manage classifications before assigning them to this activity.",
    gpxDate: "Date from GPX",
    noGpxDate: "No start date in the GPX",
    overrideHelp: "Leave blank to use the date from GPX.",
    bulkEdit: "Bulk edit classifications",
    bulkActivities: "Activities on this page",
    bulkLabels: "Classifications",
    bulkOperation: "Change",
    add: "Add selected labels",
    remove: "Remove selected labels",
    replace: "Replace existing labels",
    bulkReplaceHelp: "Replace removes other labels in this collection. Leave the label selection empty to clear this collection.",
    bulkConfirm: "Confirm removing or replacing links on the selected activities",
    bulkApply: "Apply to selected activities",
    bulk_saving: "Saving classification changes…",
    bulk_saved: "Classification changes saved.",
    bulk_unchanged: "The selected activities already match this change.",
    bulk_invalid: "Select activities and check the requested change.",
    bulk_stale: "An activity changed or was removed. Cancel to refresh the list and try again.",
    bulk_failed: "Could not apply the classification changes.",
    association_limit: "An activity can have up to 50 labels in each collection.",
    category: "Categories",
    equipment: "Equipment",
    tag: "Tags",
    labelKind: "Collection",
    labelSelection: "Classification",
    newLabel: "New classification",
    labelName: "Name",
    labelDescription: "Description",
    labelIcon: "Icon (mdi:name)",
    labelColor: "Color (#RRGGBB)",
    equipmentType: "Equipment type",
    archived: "Archived",
    saveClassification: "Save classification",
    deleteClassification: "Delete classification",
    confirmClassificationDelete: "Permanently delete this classification?",
    closeClassifications: "Close classifications",
    associationLimit: "Choose up to 50 per collection.",
    classification_loading: "Loading classifications…",
    classification_saved: "Classification saved.",
    classification_deleted: "Classification deleted.",
    classification_failed: "Could not load or change classifications.",
    classification_invalid: "Check the name and optional fields.",
    classification_duplicate: "A classification with that name already exists in this collection.",
    classification_in_use: "Remove this classification from its activities before deleting it. Categories and equipment can be archived.",
    classification_missing: "This classification is no longer available.",
    classification_limit: "This collection already has 200 classifications.",
    classification_unavailable: "An association is no longer available. Cancel and reopen the editor to refresh the choices.",
    metadata_saving: "Saving activity…",
    metadata_saved: "Activity saved.",
    metadata_failed: "Could not read or save this activity.",
    metadata_invalid: "Enter a name and check the notes, rating, and date.",
    metadata_stale: "This activity changed elsewhere. Cancel and reopen it to see the latest values.",
    exportOriginal: "Download original",
    deleteActivity: "Delete activity",
    deleteExplanation: "This removes the activity and its original GPX from the vault. Existing backups and downloaded copies are unaffected. Forensic erasure from the storage device is not guaranteed.",
    confirmActivityDelete: "I confirm that I want to delete this activity",
    deletePermanently: "Delete permanently",
    deleting_activity: "Deleting activity…",
    activity_deleted: "Activity deleted.",
    delete_failed: "Could not delete the activity. Refresh the list before trying again.",
    delete_stale: "The activity changed. Cancel to refresh the list, then review it again.",
    delete_invalid: "The deletion could not be confirmed. Refresh the list and review the activity again.",
    exportWarning: "GPX downloads are plaintext. Export synthetic files only.",
    exporting: "Preparing original GPX…",
    export_failed: "Could not download the original GPX.",
    file_not_found: "This GPX is no longer available.",
    export_busy: "Too many downloads are in progress. Try again shortly.",
    calculateMetrics: "Calculate metrics",
    calculating_metrics: "Calculating distance and elapsed duration…",
    metrics_failed: "Could not calculate the activity metrics.",
    distance: "Distance",
    elapsedDuration: "Elapsed duration",
    unknown: "Unknown",
    filesLoading: "Loading imported files…",
    filesEmpty: "No GPX files imported yet.",
    list_failed: "Could not load imported files. Reopen TrackAtlas to try again.",
    previousFiles: "Newer files",
    nextFiles: "Older files",
    importWaiting: "Waiting to import",
    importSkipped: "Not attempted",
    import_batch_too_large: "Select no more than 20 GPX files at a time.",
    imported: "Synthetic GPX saved to the encrypted vault.",
    duplicate: "This GPX is already in your vault.",
    normalized_duplicate: "The same recorded track is already in your vault. The original import was kept.",
    duplicate_check_pending: "Checking older imports. Retry this file to continue the check.",
    invalid_gpx: "Choose a supported GPX file with valid track points.",
    import_too_large: "The GPX file exceeds the 16 MiB limit.",
    gpx_limits: "The GPX exceeds the processing limits, including 150,000 points and 4,096 segments.",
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
    gpxFile: "Synteettiset GPX-tiedostot",
    gpxHelp: "Käytä vain synteettistä dataa. Valitse enintään 20 tiedostoa, joissa on kussakin enintään 16 MiB ja 150 000 pistettä.",
    previewGPX: "Esikatsele GPX-tiedostot",
    confirmImport: "Tuo esikatsellut tiedostot",
    previewingGPX: "Tarkistetaan GPX-tiedostoja…",
    previewComplete: "Tarkista esikatselut ennen tuontia.",
    previewResults: "GPX-esikatselun tulokset",
    previewReady: "Valmis tuotavaksi",
    previewFailed: "GPX-tiedostoa ei voitu esikatsella.",
    tracks: "Reitit",
    segments: "Reittiosuudet",
    points: "Pisteet",
    importingGPX: "Tuodaan GPX-tiedostoja…",
    importComplete: "GPX-tuonti on päättynyt. Tarkista kunkin tiedoston tulos.",
    importResults: "GPX-tuonnin tulokset",
    savedFiles: "Tuodut GPX-tiedostot",
    filterActivities: "Suodata aktiviteetteja",
    clearFilters: "Tyhjennä suodattimet",
    applyFilters: "Käytä suodattimia",
    searchActivities: "Hae nimistä ja muistiinpanoista",
    activityPeriod: "Aktiviteetin päivämäärä",
    allTime: "Kaikki ajat",
    periodDay: "Päivä",
    periodWeek: "ISO-viikko",
    periodMonth: "Kuukausi",
    periodYear: "Vuosi",
    customPeriod: "Oma aikaväli",
    undated: "Päiväämätön",
    periodAnchor: "Aikavälille kuuluva päivämäärä",
    periodStart: "Alkupäivä",
    periodEnd: "Loppupäivä",
    previousPeriod: "Edellinen aikaväli",
    nextPeriod: "Seuraava aikaväli",
    anyRating: "Kaikki arvosanat",
    minimumRating: "Vähimmäisarvosana",
    favoritesOnly: "Vain suosikit",
    noCategory: "Ei kategoriaa",
    noEquipment: "Ei varusteita",
    noTag: "Ei tunnisteita",
    filteredEmpty: "Suodattimia vastaavia aktiviteetteja ei ole.",
    filters_invalid: "Tarkista päivämäärät ja suodatinvalinnat.",
    filtersLoading: "Ladataan suodatinvalintoja…",
    editMetadata: "Muokkaa aktiviteettia",
    activityName: "Aktiviteetin nimi",
    notes: "Muistiinpanot",
    rating: "Arvosana",
    unrated: "Ei arvosanaa",
    favorite: "Suosikki",
    dateOverride: "Aktiviteetin päivämäärän ohitus",
    saveMetadata: "Tallenna aktiviteetti",
    cancelMetadata: "Peruuta",
    metadata_loading: "Ladataan aktiviteettia…",
    manageClassifications: "Hallitse luokituksia",
    addCategory: "Lisää kategoria",
    addEquipment: "Lisää varuste",
    addTag: "Lisää tunniste",
    editClassification: "Muokkaa luokitusta",
    assignClassifications: "Valitse kategoriat, varusteet ja tunnisteet",
    searchLabels: "Hae tästä ryhmästä",
    selectedLabels: "valittu",
    noMatchingLabels: "Hakua vastaavia luokituksia ei löytynyt.",
    noAssignableLabels: "Luo luokituksia luokitusten hallinnassa ennen niiden liittämistä aktiviteettiin.",
    gpxDate: "Päivämäärä GPX-tiedostosta",
    noGpxDate: "GPX-tiedostossa ei ole alkupäivää",
    overrideHelp: "Jätä tyhjäksi, jos haluat käyttää GPX-tiedoston päivämäärää.",
    bulkEdit: "Muokkaa usean aktiviteetin luokituksia",
    bulkActivities: "Tämän sivun aktiviteetit",
    bulkLabels: "Luokitukset",
    bulkOperation: "Muutos",
    add: "Lisää valitut luokitukset",
    remove: "Poista valitut luokitukset",
    replace: "Korvaa nykyiset luokitukset",
    bulkReplaceHelp: "Korvaaminen poistaa ryhmän muut luokitukset. Tyhjennä ryhmä jättämällä kaikki luokitukset valitsematta.",
    bulkConfirm: "Vahvista valittujen aktiviteettien liitosten poistaminen tai korvaaminen",
    bulkApply: "Tee muutos valituille aktiviteeteille",
    bulk_saving: "Tallennetaan luokitusmuutoksia…",
    bulk_saved: "Luokitusmuutokset tallennettu.",
    bulk_unchanged: "Valittujen aktiviteettien luokitukset vastaavat jo muutosta.",
    bulk_invalid: "Valitse aktiviteetit ja tarkista muutos.",
    bulk_stale: "Aktiviteetti muuttui tai poistettiin. Päivitä lista peruuttamalla ja yritä uudelleen.",
    bulk_failed: "Luokitusmuutoksia ei voitu tehdä.",
    association_limit: "Aktiviteetilla voi olla enintään 50 luokitusta kussakin ryhmässä.",
    category: "Kategoriat",
    equipment: "Varusteet",
    tag: "Tunnisteet",
    labelKind: "Luokitustyyppi",
    labelSelection: "Luokitus",
    newLabel: "Uusi luokitus",
    labelName: "Nimi",
    labelDescription: "Kuvaus",
    labelIcon: "Kuvake (mdi:nimi)",
    labelColor: "Väri (#RRGGBB)",
    equipmentType: "Varustetyyppi",
    archived: "Arkistoitu",
    saveClassification: "Tallenna luokitus",
    deleteClassification: "Poista luokitus",
    confirmClassificationDelete: "Poistetaanko tämä luokitus pysyvästi?",
    closeClassifications: "Sulje luokitukset",
    associationLimit: "Valitse kustakin ryhmästä enintään 50.",
    classification_loading: "Ladataan luokituksia…",
    classification_saved: "Luokitus tallennettu.",
    classification_deleted: "Luokitus poistettu.",
    classification_failed: "Luokituksia ei voitu ladata tai muuttaa.",
    classification_invalid: "Tarkista nimi ja valinnaiset kentät.",
    classification_duplicate: "Samanniminen luokitus on jo tässä ryhmässä.",
    classification_in_use: "Poista luokitus sen aktiviteeteista ennen poistamista. Kategoriat ja varusteet voi arkistoida.",
    classification_missing: "Luokitus ei ole enää käytettävissä.",
    classification_limit: "Ryhmässä on jo 200 luokitusta.",
    classification_unavailable: "Liitos ei ole enää käytettävissä. Päivitä valinnat peruuttamalla ja avaamalla muokkaus uudelleen.",
    metadata_saving: "Tallennetaan aktiviteettia…",
    metadata_saved: "Aktiviteetti tallennettu.",
    metadata_failed: "Aktiviteettia ei voitu lukea tai tallentaa.",
    metadata_invalid: "Anna nimi ja tarkista muistiinpanot, arvosana ja päivämäärä.",
    metadata_stale: "Aktiviteettia muutettiin muualla. Peruuta ja avaa se uudelleen nähdäksesi uusimmat tiedot.",
    exportOriginal: "Lataa alkuperäinen",
    deleteActivity: "Poista aktiviteetti",
    deleteExplanation: "Tämä poistaa aktiviteetin ja sen alkuperäisen GPX-tiedoston holvista. Aiemmat varmuuskopiot ja ladatut kopiot säilyvät. Tietojen lopullista häviämistä tallennuslaitteelta ei voida taata.",
    confirmActivityDelete: "Vahvistan, että haluan poistaa tämän aktiviteetin",
    deletePermanently: "Poista pysyvästi",
    deleting_activity: "Poistetaan aktiviteettia…",
    activity_deleted: "Aktiviteetti poistettu.",
    delete_failed: "Aktiviteettia ei voitu poistaa. Päivitä lista ennen uutta yritystä.",
    delete_stale: "Aktiviteettia muutettiin. Päivitä lista peruuttamalla ja tarkista aktiviteetti uudelleen.",
    delete_invalid: "Poistoa ei voitu vahvistaa. Päivitä lista ja tarkista aktiviteetti uudelleen.",
    exportWarning: "Ladattuja GPX-tiedostoja ei salata. Vie vain synteettisiä tiedostoja.",
    exporting: "Valmistellaan alkuperäistä GPX-tiedostoa…",
    export_failed: "Alkuperäistä GPX-tiedostoa ei voitu ladata.",
    file_not_found: "Tämä GPX-tiedosto ei ole enää käytettävissä.",
    export_busy: "Liian monta latausta on käynnissä. Yritä hetken päästä uudelleen.",
    calculateMetrics: "Laske tunnusluvut",
    calculating_metrics: "Lasketaan matkaa ja kokonaiskestoa…",
    metrics_failed: "Aktiviteetin tunnuslukuja ei voitu laskea.",
    distance: "Matka",
    elapsedDuration: "Kokonaiskesto",
    unknown: "Tuntematon",
    filesLoading: "Ladataan tuotuja tiedostoja…",
    filesEmpty: "GPX-tiedostoja ei ole vielä tuotu.",
    list_failed: "Tuotuja tiedostoja ei voitu ladata. Avaa TrackAtlas uudelleen.",
    previousFiles: "Uudemmat tiedostot",
    nextFiles: "Vanhemmat tiedostot",
    importWaiting: "Odottaa tuontia",
    importSkipped: "Tuontia ei yritetty",
    import_batch_too_large: "Valitse kerralla enintään 20 GPX-tiedostoa.",
    imported: "Synteettinen GPX-tiedosto tallennettiin salattuun holviin.",
    duplicate: "Tämä GPX-tiedosto on jo holvissasi.",
    normalized_duplicate: "Sama tallennettu reitti on jo holvissasi. Alkuperäinen tuonti säilytettiin.",
    duplicate_check_pending: "Tarkistetaan aiempia tuonteja. Jatka tarkistusta yrittämällä tuoda tiedosto uudelleen.",
    invalid_gpx: "Valitse tuettu GPX-tiedosto, jossa on kelvollisia reittipisteitä.",
    import_too_large: "GPX-tiedosto ylittää 16 MiB:n kokorajan.",
    gpx_limits: "GPX-tiedosto ylittää käsittelyrajat, kuten 150 000 pistettä ja 4 096 reittiosuutta.",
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

/** @param {number} microseconds */
function formatDuration(microseconds) {
  const seconds = Math.floor(microseconds / 1e6);
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map((part) => String(part).padStart(2, "0")).join(":");
}

/** @param {{distance_m: number | null, elapsed_us: number | null}} values
 * @param {typeof messages.en} text @param {string} language */
function formatMetrics(values, text, language) {
  const distance = values.distance_m === null
    ? text.unknown
    : new Intl.NumberFormat(language, {
        style: "unit",
        unit: values.distance_m >= 1000 ? "kilometer" : "meter",
        maximumFractionDigits: 2,
      }).format(values.distance_m >= 1000 ? values.distance_m / 1000 : values.distance_m);
  const duration = values.elapsed_us === null ? text.unknown : formatDuration(values.elapsed_us);
  return `${text.distance}: ${distance} · ${text.elapsedDuration}: ${duration}`;
}

/** @param {HTMLElement} parent @param {string} title
 * @param {HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement} control */
function addField(parent, title, control) {
  const label = document.createElement("label");
  if (control instanceof HTMLInputElement && control.type === "checkbox") {
    label.className = "consent";
  }
  const caption = document.createElement("span");
  caption.textContent = title;
  label.append(caption, control);
  parent.append(label);
}

/** @param {Classification} item @param {typeof messages.en} text */
function classificationName(item, text) {
  return item.archived ? item.name + " (" + text.archived + ")" : item.name;
}

/** @returns {ActivityFilters} */
function emptyFilters() {
  return {
    search: "", period: "all", anchor: null, start: null, end: null, rating: null,
    favorite: false, groups: {category: [], equipment: [], tag: []}, missing: [],
  };
}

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
  /** @type {{name: string, outcome: keyof typeof messages.en, preview?: GPXPreview}[]} */
  #importResults = [];
  /** @type {"preview" | "import" | undefined} */
  #batchMode;
  /** @type {File[]} */
  #previewFiles = [];
  #importList;
  #confirmImport;
  #filesSection;
  #filesHeading;
  #filesMessage;
  #fileList;
  #exportWarning;
  #fileActionMessage;
  #deleteForm;
  #filterButton;
  #clearFilterButton;
  #filterForm;
  #calendarControls;
  #calendarLabel;
  #previousCalendar;
  #nextCalendar;
  #filters = emptyFilters();
  /** @type {ActivityCalendar | undefined} */
  #calendar;
  /** @type {AbortController | undefined} */
  #filterAbort;
  #metadataForm;
  #manageLabels;
  #addCategoryButton;
  /** @type {HTMLButtonElement | undefined} */
  #classificationOpener;
  #bulkButton;
  #bulkForm;
  /** @type {AbortController | undefined} */
  #bulkAbort;
  #labelForm;
  /** @type {AbortController | undefined} */
  #labelAbort;
  /** @type {AbortController | undefined} */
  #metadataAbort;
  /** @type {AbortController | undefined} */
  #fileActionAbort;
  /** @type {"" | keyof typeof messages.en} */
  #fileActionStatus = "";
  #previousFiles;
  #nextFiles;
  /** @type {GPXFile[]} */
  #files = [];
  /** @type {(string | null)[]} */
  #fileCursors = [null];
  /** @type {string | null} */
  #nextFileCursor = null;
  /** @type {"" | "filesLoading" | "filesEmpty" | "filteredEmpty" | "list_failed" | "filters_invalid"} */
  #filesStatus = "";
  /** @type {AbortController | undefined} */
  #filesAbort;
  #refreshFilesPending = false;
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
        input:not([type=checkbox]), textarea, select, button {
          font: inherit; color: inherit; background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; min-height: 44px; padding: 6px 12px;
          box-sizing: border-box; max-inline-size: 100%; min-inline-size: 0;
        }
        :focus-visible { outline: 2px solid var(--primary-color, Highlight); }
        #transport { border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; margin: 0 0 16px; padding: 12px; }
        #transport p { margin: 0; }
        #activity-editor, #classification-editor, #bulk-editor, #delete-editor, #filter-editor { margin-block: 16px; }
        .association-options { max-block-size: 15rem; overflow: auto; }
        .activity-toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-block: 12px; }
        .activity-primary {
          background: var(--primary-color, ButtonFace);
          color: var(--text-primary-color, ButtonText);
        }
        .activity-primary:disabled { opacity: 0.6; }
        .assignment-group, .activity-dates {
          min-inline-size: 0; border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 6px; padding: 8px 12px;
        }
        .assignment-group legend { padding-inline: 4px; }
        .assignment-options { display: grid; gap: 2px; padding: 2px 6px 2px 2px; }
        .assignment-options label { gap: 8px; }
        .assignment-options [hidden] { display: none; }
        .activity-dates p, #activity-editor .assignment-heading { margin: 0; }
        .activity-dates p strong { display: block; }
        #activity-editor .editor-actions { display: flex; flex-wrap: wrap; gap: 8px; }
        #activity-editor legend, #classification-editor legend, #bulk-editor legend, #delete-editor legend { font-weight: bold; margin-bottom: 8px; }
        .activity-name { display: block; }
        #saved-files li > button { margin: 4px 0 4px 8px; }
        #saved-files li > small, #import-results li > small { display: block; }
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
        <ul id="import-results" hidden></ul>
        <button id="confirm-import" type="button" hidden></button>
        <section id="saved-files" aria-labelledby="saved-files-heading" hidden>
          <h2 id="saved-files-heading"></h2>
          <p aria-live="polite"></p>
          <p class="export-warning" id="gpx-export-warning" hidden></p>
          <p class="file-action-message" aria-live="polite" hidden></p>
          <button type="button" class="filter-activities"></button>
          <button type="button" class="clear-filters" hidden></button>
          <form id="filter-editor" autocomplete="off" hidden></form>
          <div class="calendar-controls" hidden>
            <p class="calendar-label"></p>
            <button type="button" class="previous-period"></button>
            <button type="button" class="next-period"></button>
          </div>
          <div class="activity-toolbar">
            <button type="button" class="add-category activity-primary"></button>
            <button type="button" class="manage-classifications"></button>
            <button type="button" class="bulk-classifications"></button>
          </div>
          <form id="bulk-editor" autocomplete="off" hidden></form>
          <form id="classification-editor" autocomplete="off" hidden></form>
          <form id="activity-editor" autocomplete="off" hidden></form>
          <form id="delete-editor" autocomplete="off" hidden></form>
          <ul aria-labelledby="saved-files-heading"></ul>
          <button type="button" class="previous"></button>
          <button type="button" class="next"></button>
        </section>
      </main>`;
    this.#message = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="status"]'));
    this.#errorMessage = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="alert"]'));
    this.#form = /** @type {HTMLFormElement} */ (root.querySelector("form"));
    this.#controls = /** @type {HTMLFieldSetElement} */ (this.#form.querySelector("fieldset"));
    this.#policy = /** @type {HTMLFieldSetElement} */ (root.querySelector("#transport"));
    this.#importList = /** @type {HTMLUListElement} */ (root.querySelector("#import-results"));
    this.#confirmImport = /** @type {HTMLButtonElement} */ (root.querySelector("#confirm-import"));
    this.#confirmImport.addEventListener("click", () => {
      if (!this.#pending && this.#batchMode === "preview" && this.#previewFiles.length) {
        void this.#processGPX(this.#previewFiles, "import");
      }
    });
    this.#filesSection = /** @type {HTMLElement} */ (root.querySelector("#saved-files"));
    this.#filesHeading = /** @type {HTMLHeadingElement} */ (this.#filesSection.querySelector("h2"));
    this.#filesMessage = /** @type {HTMLParagraphElement} */ (this.#filesSection.querySelector("p[aria-live]"));
    this.#bulkButton = /** @type {HTMLButtonElement} */ (root.querySelector(".bulk-classifications"));
    this.#bulkForm = /** @type {HTMLFormElement} */ (root.querySelector("#bulk-editor"));
    this.#bulkButton.addEventListener("click", () => void this.#bulkEdit());
    this.#filterButton = /** @type {HTMLButtonElement} */ (root.querySelector(".filter-activities"));
    this.#clearFilterButton = /** @type {HTMLButtonElement} */ (root.querySelector(".clear-filters"));
    this.#filterForm = /** @type {HTMLFormElement} */ (root.querySelector("#filter-editor"));
    this.#calendarControls = /** @type {HTMLElement} */ (root.querySelector(".calendar-controls"));
    this.#calendarLabel = /** @type {HTMLElement} */ (root.querySelector(".calendar-label"));
    this.#previousCalendar = /** @type {HTMLButtonElement} */ (root.querySelector(".previous-period"));
    this.#nextCalendar = /** @type {HTMLButtonElement} */ (root.querySelector(".next-period"));
    this.#previousCalendar.addEventListener("click", () => this.#movePeriod(this.#calendar?.previous));
    this.#nextCalendar.addEventListener("click", () => this.#movePeriod(this.#calendar?.next));
    this.#filterButton.addEventListener("click", () => void this.#openFilters());
    this.#clearFilterButton.addEventListener("click", () => {
      this.#filters = emptyFilters();
      void this.#loadFiles();
    });
    this.#manageLabels = /** @type {HTMLButtonElement} */ (root.querySelector(".manage-classifications"));
    this.#labelForm = /** @type {HTMLFormElement} */ (root.querySelector("#classification-editor"));
    this.#addCategoryButton = /** @type {HTMLButtonElement} */ (root.querySelector(".add-category"));
    this.#manageLabels.addEventListener("click", () => {
      this.#classificationOpener = this.#manageLabels;
      void this.#manageClassifications();
    });
    this.#addCategoryButton.addEventListener("click", () => {
      this.#classificationOpener = this.#addCategoryButton;
      void this.#manageClassifications("category");
    });
    this.#metadataForm = /** @type {HTMLFormElement} */ (root.querySelector("#activity-editor"));
    this.#deleteForm = /** @type {HTMLFormElement} */ (root.querySelector("#delete-editor"));
    this.#fileList = /** @type {HTMLUListElement} */ (this.#filesSection.querySelector("ul"));
    this.#exportWarning = /** @type {HTMLParagraphElement} */ (this.#filesSection.querySelector(".export-warning"));
    this.#fileActionMessage = /** @type {HTMLParagraphElement} */ (this.#filesSection.querySelector(".file-action-message"));
    this.#previousFiles = /** @type {HTMLButtonElement} */ (this.#filesSection.querySelector(".previous"));
    this.#nextFiles = /** @type {HTMLButtonElement} */ (this.#filesSection.querySelector(".next"));
    this.#previousFiles.addEventListener("click", () => {
      if (this.#fileCursors.length > 1) void this.#loadFiles(this.#fileCursors.slice(0, -1));
    });
    this.#nextFiles.addEventListener("click", () => {
      if (this.#nextFileCursor) void this.#loadFiles([...this.#fileCursors, this.#nextFileCursor]);
    });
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
    const accountChanged = !first && value.user?.id !== this.#hass?.user?.id;
    const languageChanged = value.language !== this.#hass?.language;
    this.#hass = value;
    const menuButton = this.shadowRoot?.querySelector("ha-menu-button");
    if (menuButton) Object.assign(menuButton, { hass: value });
    if (accountChanged) this.#resetSession();
    else if (languageChanged) this.#render();
    if ((first || accountChanged) && this.isConnected) void this.#load();
  }

  connectedCallback() {
    if (this.#hass) void this.#load();
  }

  disconnectedCallback() {
    this.#resetSession();
  }

  #resetSession() {
    this.#filters = emptyFilters();
    this.#request++;
    this.#clearImports();
    this.#clearFiles();
    this.#refreshFilesPending = false;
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
      if (body.action === "lock" || body.action === "set_local_http") {
        this.#filters = emptyFilters();
        this.#refreshFilesPending = false;
        this.#clearImports();
        this.#clearFiles();
        this.#render(false);
      }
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
          if (this.#refreshFilesPending || previousState !== "unlocked" ||
              body?.action === "lock" || body?.action === "set_local_http" ||
              previousTransport !== this.#transport ||
              previousLocalHttp !== this.#localHttpEnabled) {
            this.#refreshFilesPending = false;
            void this.#loadFiles();
          }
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
    } else if (action === "preview_gpx") {
      const files = form.getAll("gpx")
        .filter((file) => file instanceof File)
        .filter((file) => file.name !== "");
      if (files.length > MAX_BATCH_FILES) {
        this.#error = "import_batch_too_large";
        this.#render(false);
      } else if (files.length) {
        void this.#processGPX(files, "preview");
      }
    } else if (action === "set_idle") {
      void this.#load({ action, minutes: Number(form.get("idle")) });
    } else if (action === "lock") {
      void this.#load({ action });
    }
  }

  #clearImports() {
    this.#uploadAbort?.abort();
    this.#uploadAbort = undefined;
    this.#importResults = [];
    this.#batchMode = undefined;
    this.#previewFiles = [];
  }

  /** @param {File[]} files @param {"preview" | "import"} mode */
  async #processGPX(files, mode) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || this.#uploadAbort) return;
    const controller = new AbortController();
    this.#uploadAbort = controller;
    this.#batchMode = mode;
    this.#previewFiles = [];
    const previewing = mode === "preview";
    const failure = previewing ? "previewFailed" : "import_failed";
    this.#error = "";
    this.#importResults = files.map((file) => ({name: file.name, outcome: "importWaiting"}));
    this.#render();

    for (const [index, file] of files.entries()) {
      if (controller.signal.aborted) return;
      const row = this.#importResults[index];
      if (!file.size || file.size > MAX_GPX_BYTES) {
        row.outcome = file.size ? "import_too_large" : "invalid_gpx";
        this.#render(false);
        continue;
      }

      let stop = false;
      try {
        const response = await hass.fetchWithAuth(`/api/trackatlas/${mode}`, {
          method: "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": encodeURIComponent(file.name),
          },
          body: file,
        });
        const result = await response.json().catch(() => undefined);
        if (controller.signal.aborted) return;
        const outcomeCode = result?.result;
        if (response.ok && previewing && result?.preview) {
          row.outcome = "previewReady";
          row.preview = result.preview;
          this.#previewFiles.push(file);
        } else if (response.ok && !previewing && (outcomeCode === "imported" || outcomeCode === "duplicate" ||
            outcomeCode === "normalized_duplicate" || outcomeCode === "duplicate_check_pending")) {
          row.outcome = outcomeCode;
        } else {
          const outcome = result?.error;
          row.outcome = typeof outcome === "string" && Object.hasOwn(messages.en, outcome)
            ? /** @type {keyof typeof messages.en} */ (outcome)
            : failure;
          stop = [401, 403, 409].includes(response.status)
            || ["secure_transport", "not_loaded", "vault_unavailable"].includes(row.outcome);
        }
      } catch {
        if (controller.signal.aborted) return;
        row.outcome = failure;
        stop = true;
      }
      this.#render(false);
      if (stop) break;
    }

    if (controller.signal.aborted) return;
    this.#uploadAbort = undefined;
    for (const result of this.#importResults) {
      if (result.outcome === "importWaiting") result.outcome = "importSkipped";
    }
    this.#render();
    this.#refreshFilesPending = !previewing;
    void this.#load();
  }

  #transportPermitted() {
    return (this.#transport === "secure" && window.isSecureContext)
      || (this.#transport === "local_http" && (this.#localHttpEnabled || this.#setupLocalHttp));
  }

  #clearFiles() {
    this.#closeFilterForm();
    this.#calendar = undefined;
    this.#clearDeleteForm();
    this.#clearBulkEdit();
    this.#clearMetadata();
    this.#closeClassifications();
    this.#fileActionAbort?.abort();
    this.#fileActionAbort = undefined;
    this.#fileActionStatus = "";
    this.#filesAbort?.abort();
    this.#filesAbort = undefined;
    this.#files = [];
    this.#fileCursors = [null];
    this.#nextFileCursor = null;
    this.#filesStatus = "";
  }

  /** @param {(string | null)[]} cursors @param {"" | "activity_deleted" | "metadata_saved" | "bulk_saved" | "bulk_unchanged"} actionStatus */
  async #loadFiles(cursors = [null], actionStatus = "") {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    this.#clearFiles();
    const controller = new AbortController();
    this.#filesAbort = controller;
    this.#filesStatus = "filesLoading";
    this.#render(false);
    const before = cursors.at(-1);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/activity-list", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({filters: this.#filters, before}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (response.ok && Array.isArray(result?.files)) {
        if (!result.files.length && cursors.length > 1) {
          await this.#loadFiles(cursors.slice(0, -1), actionStatus);
          return;
        }
        this.#fileActionStatus = actionStatus;
        this.#files = result.files;
        this.#fileCursors = cursors;
        this.#nextFileCursor = result.next_cursor;
        this.#calendar = result.calendar;
        this.#filters.anchor ??= this.#calendar?.anchor ?? null;
        this.#filesStatus = this.#files.length ? ""
          : this.#hasFilters() ? "filteredEmpty" : "filesEmpty";
      } else if (result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
      } else {
        this.#filesStatus = result?.error === "filters_invalid" ? "filters_invalid" : "list_failed";
      }
    } catch {
      if (!controller.signal.aborted) this.#filesStatus = "list_failed";
    } finally {
      if (!controller.signal.aborted) {
        this.#filesAbort = undefined;
        this.#render(this.#state !== "unlocked");
      }
    }
  }

  /** @param {GPXFile} file @param {"export" | "metrics"} action */
  async #runFileAction(file, action) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#fileActionAbort) return;

    const controller = new AbortController();
    this.#fileActionAbort = controller;
    const calculate = action === "metrics";
    const failure = calculate ? "metrics_failed" : "export_failed";
    this.#fileActionStatus = calculate ? "calculating_metrics" : "exporting";
    this.#render(false);
    try {
      const path = calculate ? "/api/trackatlas/files" : "/api/trackatlas/export";
      const response = await hass.fetchWithAuth(path, {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id}),
      });
      if (controller.signal.aborted) return;
      if (response.status === 409) {
        this.#resetSession();
        void this.#load();
      } else if (!response.ok) {
        this.#fileActionStatus = response.status === 404 ? "file_not_found"
          : !calculate && response.status === 429 ? "export_busy" : failure;
      } else if (calculate) {
        this.#fileActionAbort = undefined;
        await this.#loadFiles(this.#fileCursors);
      } else {
        const original = await response.blob();
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(original);
        const link = document.createElement("a");
        link.href = url;
        link.download = file.filename;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
        this.#fileActionStatus = "";
      }
    } catch {
      if (!controller.signal.aborted) this.#fileActionStatus = failure;
    } finally {
      if (!controller.signal.aborted) {
        this.#fileActionAbort = undefined;
        this.#render(false);
      }
    }
  }

  #closeFilterForm() {
    this.#filterAbort?.abort();
    this.#filterAbort = undefined;
    this.#filterForm.onsubmit = null;
    this.#filterForm.replaceChildren();
    this.#filterForm.hidden = true;
  }

  #hasFilters() {
    return Boolean(this.#filters.search || this.#filters.period !== "all" ||
      this.#filters.rating || this.#filters.favorite || this.#filters.missing.length ||
      Object.values(this.#filters.groups).some((ids) => ids.length));
  }

  /** @param {string | null | undefined} anchor */
  #movePeriod(anchor) {
    if (!anchor) return;
    this.#filters.anchor = anchor;
    void this.#loadFiles();
  }

  async #openFilters() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#filterAbort) return;
    const controller = new AbortController();
    this.#filterAbort = controller;
    const text = messages[hass.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en"];
    this.#fileActionStatus = "filtersLoading";
    this.#render(false);
    try {
      const items = await this.#loadClassificationItems(hass, controller.signal);
      if (controller.signal.aborted) return;
      this.#fileActionStatus = "";
      this.#showFilters(text, items);
    } catch (error) {
      this.#showClassificationError(error, controller.signal);
    } finally {
      if (!controller.signal.aborted) {
        this.#filterAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {typeof messages.en} text @param {Classification[]} items */
  #showFilters(text, items) {
    const filters = this.#filters;
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.filterActivities;
    fields.append(legend);

    const search = document.createElement("input");
    search.type = "search";
    search.maxLength = 255;
    search.value = filters.search;
    addField(fields, text.searchActivities, search);

    const period = document.createElement("select");
    for (const [value, label] of [
      ["all", text.allTime], ["day", text.periodDay], ["week", text.periodWeek],
      ["month", text.periodMonth], ["year", text.periodYear], ["custom", text.customPeriod],
      ["undated", text.undated],
    ]) period.add(new Option(label, value));
    period.value = filters.period;
    addField(fields, text.activityPeriod, period);

    /** @param {HTMLElement} parent @param {string} title @param {string | null} value */
    const dateField = (parent, title, value) => {
      const input = document.createElement("input");
      input.type = "date";
      input.min = "0001-01-01";
      input.max = "9999-12-31";
      input.value = value ?? "";
      addField(parent, title, input);
      return input;
    };
    const anchorSection = document.createElement("div");
    const anchor = dateField(anchorSection, text.periodAnchor, filters.anchor ?? this.#calendar?.anchor ?? null);
    const range = document.createElement("fieldset");
    const start = dateField(range, text.periodStart, filters.start);
    const end = dateField(range, text.periodEnd, filters.end);
    const showPeriodInputs = () => {
      anchorSection.hidden = ["all", "undated", "custom"].includes(period.value);
      range.hidden = period.value !== "custom";
      range.disabled = range.hidden;
      start.required = !range.hidden;
      end.required = !range.hidden;
    };
    period.addEventListener("change", showPeriodInputs);
    showPeriodInputs();
    fields.append(anchorSection, range);

    const rating = document.createElement("select");
    rating.add(new Option(text.anyRating, ""));
    rating.add(new Option(text.unrated, "unrated"));
    for (const score of [1, 2, 3, 4, 5]) rating.add(new Option(String(score), String(score)));
    rating.value = String(filters.rating ?? "");
    addField(fields, text.minimumRating, rating);

    const favorite = document.createElement("input");
    favorite.type = "checkbox";
    favorite.checked = filters.favorite;
    addField(fields, text.favoritesOnly, favorite);

    const missingLabels = {category: text.noCategory, equipment: text.noEquipment, tag: text.noTag};
    /** @type {Map<ClassificationKind, HTMLInputElement[]>} */
    const groups = new Map();
    /** @type {Map<ClassificationKind, HTMLInputElement>} */
    const missing = new Map();
    for (const kind of classificationKinds) {
      const group = document.createElement("fieldset");
      group.className = "association-options";
      const title = document.createElement("legend");
      title.textContent = text[kind];
      group.append(title);
      const unlinked = document.createElement("input");
      unlinked.type = "checkbox";
      unlinked.checked = filters.missing.includes(kind);
      addField(group, missingLabels[kind], unlinked);
      missing.set(kind, unlinked);
      const boxes = [];
      for (const item of items) {
        if (item.kind !== kind || !item.id) continue;
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = item.id;
        checkbox.checked = filters.groups[kind].includes(item.id);
        addField(group, classificationName(item, text), checkbox);
        boxes.push(checkbox);
      }
      groups.set(kind, boxes);
      fields.append(group);
    }

    const apply = this.#button("apply", text.applyFilters);
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      this.#closeFilterForm();
      this.#fileActionStatus = "";
      this.#render(false);
      this.#filterButton.focus();
    });
    fields.append(apply, cancel);
    this.#filterForm.replaceChildren(fields);
    this.#filterForm.hidden = false;
    this.#filterForm.onsubmit = (event) => {
      event.preventDefault();
      const selected = (/** @type {ClassificationKind} */ kind) =>
        (groups.get(kind) ?? []).filter((box) => box.checked).map((box) => box.value);
      const selectedGroups = {
        category: selected("category"), equipment: selected("equipment"), tag: selected("tag"),
      };
      if (Object.values(selectedGroups).some((ids) => ids.length > 50) ||
          (period.value === "custom" && start.value > end.value)) {
        this.#fileActionStatus = "filters_invalid";
        this.#render(false);
        return;
      }
      this.#filters = {
        search: search.value.trim(),
        period: period.value,
        anchor: anchorSection.hidden ? null : anchor.value || null,
        start: range.hidden ? null : start.value,
        end: range.hidden ? null : end.value,
        rating: rating.value === "unrated" ? "unrated" : Number(rating.value) || null,
        favorite: favorite.checked,
        groups: selectedGroups,
        missing: classificationKinds.filter((kind) => missing.get(kind)?.checked),
      };
      void this.#loadFiles();
    };
    search.focus();
  }

  #clearDeleteForm() {
    this.#deleteForm.onsubmit = null;
    this.#deleteForm.replaceChildren();
    this.#deleteForm.hidden = true;
  }

  /** @param {GPXFile} file @param {typeof messages.en} text */
  #confirmActivityDelete(file, text) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.deleteActivity;
    const target = document.createElement("strong");
    target.textContent = file.name && file.name !== file.filename
      ? file.name + " (" + file.filename + ")" : file.filename;
    const help = document.createElement("p");
    help.textContent = text.deleteExplanation;
    fields.append(legend, target, help);

    const confirm = document.createElement("input");
    confirm.type = "checkbox";
    addField(fields, text.confirmActivityDelete, confirm);
    const remove = this.#button("delete", text.deletePermanently);
    remove.disabled = true;
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    confirm.addEventListener("change", () => { remove.disabled = !confirm.checked; });
    cancel.addEventListener("click", () => {
      const refresh = ["delete_stale", "file_not_found", "delete_invalid", "delete_failed"]
        .includes(this.#fileActionStatus);
      this.#clearDeleteForm();
      this.#fileActionStatus = "";
      if (refresh) void this.#loadFiles(this.#fileCursors);
      else {
        this.#render(false);
        const button = this.#fileList.querySelector('[data-delete-id="' + CSS.escape(file.id) + '"]');
        if (button instanceof HTMLButtonElement) button.focus();
      }
    });
    fields.append(remove, cancel);
    this.#deleteForm.replaceChildren(fields);
    this.#deleteForm.hidden = false;
    this.#deleteForm.onsubmit = (event) => {
      event.preventDefault();
      if (confirm.checked && !remove.disabled) void this.#deleteActivity(file, fields, confirm);
    };
    this.#render(false);
    cancel.focus();
  }

  /** @param {GPXFile} file @param {HTMLFieldSetElement} fields
   * @param {HTMLInputElement} confirmation */
  async #deleteActivity(file, fields, confirmation) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#fileActionAbort) return;

    const controller = new AbortController();
    this.#fileActionAbort = controller;
    fields.disabled = true;
    this.#fileActionStatus = "deleting_activity";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/files", {
        method: "DELETE", cache: "no-store", signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id, revision: file.revision, confirm: true}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (response.ok && result?.result === "deleted") {
        this.#fileActionAbort = undefined;
        await this.#loadFiles(this.#fileCursors, "activity_deleted");
      } else if ([401, 403].includes(response.status) ||
        ["vault_locked", "secure_transport", "not_loaded", "vault_unavailable"].includes(result?.error)) {
        this.#resetSession();
        void this.#load();
      } else {
        this.#fileActionStatus = result?.error === "delete_stale" ? "delete_stale"
          : result?.error === "delete_invalid" ? "delete_invalid"
          : response.status === 404 ? "file_not_found" : "delete_failed";
      }
    } catch {
      if (!controller.signal.aborted) this.#fileActionStatus = "delete_failed";
    } finally {
      if (!controller.signal.aborted && this.#fileActionAbort === controller) {
        this.#fileActionAbort = undefined;
        confirmation.checked = false;
        confirmation.disabled = true;
        const remove = fields.querySelector('button[type="submit"]');
        if (remove instanceof HTMLButtonElement) remove.disabled = true;
        fields.disabled = false;
        this.#render(false);
      }
    }
  }

  #clearBulkEdit() {
    this.#bulkAbort?.abort();
    this.#bulkAbort = undefined;
    this.#bulkForm.onsubmit = null;
    this.#bulkForm.replaceChildren();
    this.#bulkForm.hidden = true;
  }

  /** @param {BulkEdit} [update] */
  async #bulkEdit(update) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#bulkAbort ||
        !this.#metadataForm.hidden || !this.#labelForm.hidden) return;
    const controller = new AbortController();
    this.#bulkAbort = controller;
    const fields = this.#bulkForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    const text = messages[hass.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en"];
    this.#fileActionStatus = update ? "bulk_saving" : "classification_loading";
    this.#render(false);
    try {
      if (update) {
        const response = await hass.fetchWithAuth("/api/trackatlas/bulk-classifications", {
          method: "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(update),
        });
        const result = await response.json();
        if (controller.signal.aborted) return;
        this.#requireClassificationResponse(response, result);
        this.#bulkAbort = undefined;
        await this.#loadFiles(
          this.#fileCursors, result.changed.length ? "bulk_saved" : "bulk_unchanged"
        );
      } else {
        const items = await this.#loadClassificationItems(hass, controller.signal);
        if (controller.signal.aborted) return;
        this.#fileActionStatus = "";
        this.#showBulkForm(text, items);
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      const code = error instanceof Error ? error.message : "";
      if (["bulk_stale", "bulk_invalid", "bulk_failed", "association_limit"].includes(code)) {
        this.#fileActionStatus = /** @type {keyof typeof messages.en} */ (code);
      } else {
        this.#showClassificationError(error, controller.signal);
      }
    } finally {
      if (!controller.signal.aborted) {
        this.#bulkAbort = undefined;
        if (fields) fields.disabled = false;
        this.#render(false);
        if (update && this.#bulkForm.hidden) this.#bulkButton.focus();
      }
    }
  }

  /** @param {typeof messages.en} text @param {Classification[]} items */
  #showBulkForm(text, items) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.bulkEdit;
    fields.append(legend);

    const targets = document.createElement("fieldset");
    targets.className = "association-options";
    const targetLegend = document.createElement("legend");
    targetLegend.textContent = text.bulkActivities;
    targets.append(targetLegend);
    const activities = this.#files.map((file) => {
      const box = document.createElement("input");
      box.type = "checkbox";
      const title = file.name && file.name !== file.filename
        ? file.name + " (" + file.filename + ")" : file.filename;
      addField(targets, title, box);
      return {id: file.id, revision: file.revision, box};
    });
    fields.append(targets);
    const kind = document.createElement("select");
    for (const value of classificationKinds) kind.add(new Option(text[value], value));
    addField(fields, text.labelKind, kind);
    const operation = document.createElement("select");
    for (const value of /** @type {const} */ (["add", "remove", "replace"])) {
      operation.add(new Option(text[value], value));
    }
    addField(fields, text.bulkOperation, operation);

    const labels = document.createElement("fieldset");
    labels.className = "association-options";
    const labelLegend = document.createElement("legend");
    labelLegend.textContent = text.bulkLabels;
    const replaceHelp = document.createElement("p");
    replaceHelp.textContent = text.bulkReplaceHelp;
    const confirm = document.createElement("input");
    confirm.type = "checkbox";
    const confirmation = document.createElement("div");
    addField(confirmation, text.bulkConfirm, confirm);
    const apply = this.#button("apply", text.bulkApply);
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    fields.append(labels, replaceHelp, confirmation, apply, cancel);

    const chosenLabels = () => [...labels.querySelectorAll("input:checked")]
      .filter((box) => box instanceof HTMLInputElement).map((box) => box.value);
    const refreshApply = () => {
      apply.disabled = !activities.some(({box}) => box.checked) ||
        (operation.value !== "replace" && !chosenLabels().length) ||
        (operation.value !== "add" && !confirm.checked);
    };
    const refreshLabels = () => {
      labels.replaceChildren(labelLegend);
      for (const item of items) {
        if (item.kind !== kind.value || !item.id || (item.archived && operation.value !== "remove")) continue;
        const box = document.createElement("input");
        box.type = "checkbox";
        box.value = item.id;
        addField(labels, classificationName(item, text), box);
      }
      replaceHelp.hidden = operation.value !== "replace";
      confirmation.hidden = operation.value === "add";
    };
    fields.addEventListener("change", (event) => {
      if (event.target !== confirm) confirm.checked = false;
      if (event.target === kind || event.target === operation) refreshLabels();
      refreshApply();
    });
    cancel.addEventListener("click", () => {
      const refresh = this.#fileActionStatus === "bulk_stale" ||
        this.#fileActionStatus === "classification_unavailable";
      this.#clearBulkEdit();
      this.#fileActionStatus = "";
      if (refresh) void this.#loadFiles(this.#fileCursors);
      else this.#render(false);
      this.#bulkButton.focus();
    });
    this.#bulkForm.replaceChildren(fields);
    this.#bulkForm.hidden = false;
    this.#bulkForm.onsubmit = (event) => {
      event.preventDefault();
      if (apply.disabled) return;
      void this.#bulkEdit({
        activities: Object.fromEntries(activities.filter(({box}) => box.checked)
          .map(({id, revision}) => [id, revision])),
        kind: /** @type {ClassificationKind} */ (kind.value),
        operation: /** @type {BulkOperation} */ (operation.value),
        labels: chosenLabels(),
        confirm: confirm.checked,
      });
    };
    refreshLabels();
    refreshApply();
    activities[0]?.box.focus();
  }

  #closeClassifications() {
    this.#classificationOpener = undefined;
    this.#labelAbort?.abort();
    this.#labelAbort = undefined;
    this.#labelForm.onsubmit = null;
    this.#labelForm.replaceChildren();
    this.#labelForm.hidden = true;
  }

  /** @param {ClassificationKind} [kind] @param {string} selected
   * @param {Classification | {kind: ClassificationKind, id: string}} [change]
   * @param {boolean} [remove] */
  async #manageClassifications(kind = "category", selected = "", change, remove = false) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#labelAbort || this.#metadataAbort || !this.#metadataForm.hidden) return;
    const controller = new AbortController();
    this.#labelAbort = controller;
    const fields = this.#labelForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    const text = messages[hass.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en"];
    this.#fileActionStatus = "classification_loading";
    this.#render(false);
    try {
      if (change) {
        const response = await hass.fetchWithAuth("/api/trackatlas/classifications", {
          method: remove ? "DELETE" : "POST",
          cache: "no-store",
          signal: controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(change),
        });
        const result = await response.json();
        if (controller.signal.aborted) return;
        this.#requireClassificationResponse(response, result);
        selected = remove || change.id === null ? "" : result.id;
      }
      const items = await this.#loadClassificationItems(hass, controller.signal);
      if (controller.signal.aborted) return;
      this.#fileActionStatus = change
        ? (remove ? "classification_deleted" : "classification_saved") : "";
      this.#showClassifications(items, text, kind, selected);
    } catch (error) {
      this.#showClassificationError(error, controller.signal);
    } finally {
      if (!controller.signal.aborted) {
        if (fields) fields.disabled = false;
        this.#labelAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {HomeAssistant} hass @param {AbortSignal} signal @returns {Promise<Classification[]>} */
  async #loadClassificationItems(hass, signal) {
    const response = await hass.fetchWithAuth("/api/trackatlas/classifications", {
      cache: "no-store", signal,
    });
    const data = await response.json();
    this.#requireClassificationResponse(response, data);
    return data.items;
  }

  /** @param {Response} response @param {{error?: string}} data */
  #requireClassificationResponse(response, data) {
    if (response.ok) return;
    if ([401, 403].includes(response.status)) throw new Error("vault_locked");
    throw new Error(data?.error);
  }

  /** @param {unknown} error @param {AbortSignal} signal */
  #showClassificationError(error, signal) {
    if (signal.aborted) return;
    const code = error instanceof Error ? error.message : "";
    if (["vault_locked", "secure_transport", "not_loaded", "vault_unavailable"].includes(code)) {
      this.#resetSession();
      void this.#load();
    } else {
      this.#fileActionStatus = code.startsWith("classification_") && Object.hasOwn(messages.en, code)
        ? /** @type {keyof typeof messages.en} */ (code) : "classification_failed";
    }
  }

  /** @param {Classification[]} items @param {typeof messages.en} text
   * @param {ClassificationKind} kind @param {string} selected */
  #showClassifications(items, text, kind, selected) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    const current = items.find((item) => item.kind === kind && item.id === selected);
    legend.textContent = current ? text.editClassification : text[addClassificationLabel[kind]];
    fields.append(legend);

    const kinds = document.createElement("select");
    for (const value of classificationKinds) kinds.add(new Option(text[value], value));
    kinds.value = kind;
    addField(fields, text.labelKind, kinds);
    const selection = document.createElement("select");
    selection.add(new Option(text.newLabel, ""));
    for (const item of items.filter((row) => row.kind === kind)) {
      selection.add(new Option(classificationName(item, text), item.id ?? ""));
    }
    selection.value = current?.id ?? "";
    addField(fields, text.labelSelection, selection);
    const show = () => {
      this.#fileActionStatus = "";
      this.#showClassifications(items, text,
        /** @type {ClassificationKind} */ (kinds.value),
        kinds.value === kind ? selection.value : "");
      this.#render(false);
    };
    kinds.addEventListener("change", show);
    selection.addEventListener("change", show);
    if (current) {
      const add = this.#button("add", text[addClassificationLabel[kind]]);
      add.type = "button";
      add.addEventListener("click", () => {
        selection.value = "";
        show();
      });
      fields.append(add);
    }

    const name = document.createElement("input");
    name.required = true;
    name.maxLength = 100;
    name.value = current?.name ?? "";
    addField(fields, text.labelName, name);
    const description = document.createElement("textarea");
    description.maxLength = 1000;
    description.rows = 2;
    description.value = current?.description ?? "";
    const icon = document.createElement("input");
    icon.pattern = "mdi:[a-z0-9\\-]{1,60}";
    icon.value = current?.icon ?? "";
    const extra = document.createElement("input");
    extra.maxLength = kind === "category" ? 7 : 100;
    if (kind === "category") extra.pattern = "#[a-fA-F0-9]{6}";
    extra.value = (kind === "category" ? current?.color : current?.type_label) ?? "";
    const archived = document.createElement("input");
    archived.type = "checkbox";
    archived.checked = current?.archived ?? false;
    if (kind !== "tag") {
      addField(fields, text.labelDescription, description);
      addField(fields, text.labelIcon, icon);
      addField(fields, kind === "category" ? text.labelColor : text.equipmentType, extra);
      addField(fields, text.archived, archived);
    }
    fields.append(this.#button("save", text.saveClassification));
    if (current?.id) {
      const itemId = current.id;
      const confirm = document.createElement("input");
      confirm.type = "checkbox";
      addField(fields, text.confirmClassificationDelete, confirm);
      const remove = this.#button("delete", text.deleteClassification);
      remove.type = "button";
      remove.disabled = true;
      confirm.addEventListener("change", () => { remove.disabled = !confirm.checked; });
      remove.addEventListener("click", () => {
        if (confirm.checked) void this.#manageClassifications(kind, itemId, {kind, id: itemId}, true);
      });
      fields.append(remove);
    }
    const close = this.#button("close", text.closeClassifications);
    close.type = "button";
    close.addEventListener("click", () => {
      const opener = this.#classificationOpener ?? this.#manageLabels;
      this.#closeClassifications();
      this.#fileActionStatus = "";
      this.#render(false);
      opener.focus();
    });
    fields.append(close);
    this.#labelForm.replaceChildren(fields);
    this.#labelForm.hidden = false;
    this.#labelForm.onsubmit = (event) => {
      event.preventDefault();
      void this.#manageClassifications(kind, selection.value, {
        kind, id: current?.id ?? null,
        name: name.value,
        description: description.value || null,
        icon: icon.value || null,
        color: kind === "category" ? extra.value || null : null,
        type_label: kind === "equipment" ? extra.value || null : null,
        archived: archived.checked,
      });
    };
    name.focus();
  }

  #clearMetadata() {
    this.#metadataAbort?.abort();
    this.#metadataAbort = undefined;
    this.#metadataForm.onsubmit = null;
    this.#metadataForm.replaceChildren();
    this.#metadataForm.hidden = true;
  }

  /** @param {GPXFile} file @param {typeof messages.en} text
   * @param {ActivityMetadata} [update] */
  async #editMetadata(file, text, update) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" ||
        !this.#transportPermitted() || this.#metadataAbort || this.#labelAbort || !this.#labelForm.hidden) return;

    const controller = new AbortController();
    this.#metadataAbort = controller;
    const fields = this.#metadataForm.querySelector("fieldset");
    if (fields) fields.disabled = true;
    this.#fileActionStatus = update ? "metadata_saving" : "metadata_loading";
    this.#render(false);
    try {
      const response = await hass.fetchWithAuth("/api/trackatlas/metadata", {
        method: update ? "PUT" : "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: file.id, ...update}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if (response.status === 401 || response.status === 403 || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
      } else if (!response.ok || !result) {
        this.#fileActionStatus = result?.error === "metadata_stale" ? "metadata_stale"
          : result?.error === "metadata_invalid" ? "metadata_invalid"
          : result?.error === "classification_unavailable" ? "classification_unavailable"
          : response.status === 404 ? "file_not_found" : "metadata_failed";
      } else if (update) {
        this.#metadataAbort = undefined;
        await this.#loadFiles(this.#fileCursors, "metadata_saved");
      } else {
        const items = await this.#loadClassificationItems(hass, controller.signal);
        if (controller.signal.aborted) return;
        this.#fileActionStatus = "";
        this.#showMetadataForm(file, text, result, items);
      }
    } catch (error) {
      if (error instanceof Error && error.message === "vault_locked") {
        this.#showClassificationError(error, controller.signal);
      } else if (!controller.signal.aborted) {
        this.#fileActionStatus = "metadata_failed";
      }
    } finally {
      if (!controller.signal.aborted) {
        this.#metadataAbort = undefined;
        if (fields) fields.disabled = false;
        this.#render(false);
        if (update && this.#metadataForm.hidden) this.#focusEdit(file);
      }
    }
  }

  /** @param {GPXFile} file */
  #focusEdit(file) {
    const edit = this.#fileList.querySelector('[data-edit-id="' + CSS.escape(file.id) + '"]');
    if (edit instanceof HTMLButtonElement) edit.focus();
  }

  /** @param {GPXFile} file @param {typeof messages.en} text @param {ActivityMetadata} metadata
   * @param {Classification[]} items */
  #showMetadataForm(file, text, metadata, items) {
    const fields = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = text.editMetadata;
    fields.append(legend);

    const name = document.createElement("input");
    name.required = true;
    name.maxLength = 255;
    name.value = metadata.name;
    addField(fields, text.activityName, name);
    const assignmentHeading = document.createElement("h3");
    assignmentHeading.className = "assignment-heading";
    assignmentHeading.textContent = text.assignClassifications;
    fields.append(assignmentHeading);
    const choices = {
      category: this.#assignmentOptions(fields, "category", text, items, metadata),
      equipment: this.#assignmentOptions(fields, "equipment", text, items, metadata),
      tag: this.#assignmentOptions(fields, "tag", text, items, metadata),
    };
    if (!Object.values(choices).some((boxes) => boxes.length)) {
      const empty = document.createElement("p");
      empty.textContent = text.noAssignableLabels;
      fields.append(empty);
    }

    const notes = document.createElement("textarea");
    notes.rows = 3;
    notes.maxLength = 2000;
    notes.value = metadata.notes ?? "";
    addField(fields, text.notes, notes);
    const rating = document.createElement("select");
    rating.add(new Option(text.unrated, ""));
    for (const value of ["1", "2", "3", "4", "5"]) rating.add(new Option(value, value));
    rating.value = String(metadata.rating ?? "");
    addField(fields, text.rating, rating);
    const favorite = document.createElement("input");
    favorite.type = "checkbox";
    favorite.checked = metadata.favorite;
    addField(fields, text.favorite, favorite);
    const date = document.createElement("input");
    date.type = "date";
    date.max = "9999-12-31";
    date.value = metadata.date_override ?? "";
    const dates = document.createElement("fieldset");
    dates.className = "activity-dates";
    const gpxDate = document.createElement("p");
    const gpxDateLabel = document.createElement("strong");
    gpxDateLabel.textContent = text.gpxDate;
    const gpxDateValue = document.createElement("span");
    gpxDateValue.textContent = file.gpx_date ?? text.noGpxDate;
    gpxDate.append(gpxDateLabel, gpxDateValue);
    const overrideHelp = document.createElement("small");
    overrideHelp.id = "date-override-help";
    overrideHelp.textContent = text.overrideHelp;
    date.setAttribute("aria-describedby", overrideHelp.id);
    dates.append(gpxDate);
    addField(dates, text.dateOverride, date);
    dates.append(overrideHelp);
    fields.append(dates);

    const save = this.#button("save", text.saveMetadata);
    const cancel = this.#button("cancel", text.cancelMetadata);
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      this.#clearMetadata();
      this.#fileActionStatus = "";
      this.#render(false);
      this.#focusEdit(file);
    });
    const actions = document.createElement("div");
    actions.className = "editor-actions";
    save.classList.add("activity-primary");
    actions.append(save, cancel);
    fields.append(actions);
    this.#metadataForm.replaceChildren(fields);
    this.#metadataForm.hidden = false;
    this.#metadataForm.onsubmit = (event) => {
      event.preventDefault();
      const selected = (/** @type {ClassificationKind} */ kind) =>
        choices[kind].filter((box) => box.checked).map((box) => box.value);
      const associations = {
        category: selected("category"), equipment: selected("equipment"), tag: selected("tag"),
      };
      if (Object.values(associations).some((ids) => ids.length > 50)) {
        this.#fileActionStatus = "associationLimit";
        this.#render(false);
        return;
      }
      void this.#editMetadata(file, text, {
        name: name.value,
        notes: notes.value || null,
        rating: rating.value ? Number(rating.value) : null,
        favorite: favorite.checked,
        date_override: date.value || null,
        revision: metadata.revision,
        associations,
      });
    };
    name.focus();
  }

  /** @param {HTMLElement} parent @param {ClassificationKind} kind
   * @param {typeof messages.en} text @param {Classification[]} items
   * @param {ActivityMetadata} metadata */
  #assignmentOptions(parent, kind, text, items, metadata) {
    const linked = new Set(metadata.associations?.[kind] ?? []);
    const available = items.filter((item) =>
      item.kind === kind && item.id !== null && (!item.archived || linked.has(item.id))
    );
    if (!available.length) return [];

    const group = document.createElement("fieldset");
    group.className = "assignment-group";
    const title = document.createElement("legend");
    title.textContent = text[kind];
    group.append(title);
    const options = document.createElement("div");
    options.className = "association-options assignment-options";
    // Put current links first on open while keeping checkbox positions stable during editing.
    available.sort((first, second) =>
      Number(linked.has(second.id ?? "")) - Number(linked.has(first.id ?? ""))
    );
    const boxes = available.map((item) => {
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = item.id ?? "";
      checkbox.checked = linked.has(checkbox.value);
      addField(options, classificationName(item, text), checkbox);
      return checkbox;
    });

    if (available.length > 8) {
      const search = document.createElement("input");
      search.type = "search";
      search.maxLength = 100;
      addField(group, text.searchLabels, search);
      const empty = document.createElement("small");
      empty.textContent = text.noMatchingLabels;
      empty.hidden = true;
      search.addEventListener("input", () => {
        const query = search.value.trim().toLocaleLowerCase();
        let matches = 0;
        for (const [index, checkbox] of boxes.entries()) {
          const label = checkbox.closest("label");
          if (!label) continue;
          label.hidden = !available[index].name.toLocaleLowerCase().includes(query);
          if (!label.hidden) matches += 1;
        }
        empty.hidden = matches > 0;
      });
      group.append(empty);
      const selectedCount = document.createElement("small");
      selectedCount.setAttribute("aria-live", "polite");
      const updateCount = () => {
        selectedCount.textContent = boxes.filter((box) => box.checked).length + " " + text.selectedLabels;
      };
      options.addEventListener("change", updateCount);
      updateCount();
      group.append(selectedCount);
    }
    group.append(options);
    parent.append(group);
    return boxes;
  }

  /** @param {typeof messages.en} text @param {string} language */
  #renderFiles(text, language) {
    this.#filesSection.hidden = this.#state !== "unlocked" || !this.#transportPermitted();
    if (this.#filesSection.hidden) {
      this.#filters = emptyFilters();
      this.#clearFiles();
    }
    this.#filesSection.lang = language;
    this.#filesHeading.textContent = text.savedFiles;
    this.#manageLabels.textContent = text.manageClassifications;
    const deleting = !this.#deleteForm.hidden;
    const filtering = !this.#filterForm.hidden || Boolean(this.#filterAbort);
    const editorOpen = Boolean(this.#labelAbort || this.#metadataAbort || this.#bulkAbort || this.#filterAbort) ||
      !this.#labelForm.hidden || !this.#metadataForm.hidden || !this.#bulkForm.hidden ||
      filtering || deleting;
    this.#filterButton.disabled = editorOpen;
    this.#filterButton.textContent = text.filterActivities;
    this.#clearFilterButton.disabled = editorOpen;
    this.#clearFilterButton.textContent = text.clearFilters;
    this.#clearFilterButton.hidden = !this.#hasFilters();
    const start = this.#calendar?.start;
    const end = this.#calendar?.end;
    this.#calendarControls.hidden = !start;
    this.#calendarLabel.textContent = start && end && start !== end
      ? start + " – " + end : start ?? "";
    this.#previousCalendar.hidden = !this.#calendar?.anchor;
    this.#nextCalendar.hidden = !this.#calendar?.anchor;
    this.#previousCalendar.textContent = text.previousPeriod;
    this.#nextCalendar.textContent = text.nextPeriod;
    this.#previousCalendar.disabled = editorOpen || !this.#calendar?.previous;
    this.#nextCalendar.disabled = editorOpen || !this.#calendar?.next;
    this.#manageLabels.disabled = editorOpen;
    this.#addCategoryButton.textContent = text.addCategory;
    this.#addCategoryButton.disabled = editorOpen;
    this.#bulkButton.textContent = text.bulkEdit;
    this.#bulkButton.hidden = !this.#files.length;
    this.#bulkButton.disabled = editorOpen;
    this.#filesMessage.textContent = this.#filesStatus ? text[this.#filesStatus] : "";
    this.#filesMessage.hidden = !this.#filesStatus;
    this.#exportWarning.textContent = text.exportWarning;
    this.#exportWarning.hidden = !this.#files.length;
    this.#fileActionMessage.textContent = this.#fileActionStatus ? text[this.#fileActionStatus] : "";
    this.#fileActionMessage.hidden = !this.#fileActionStatus;
    this.#fileList.replaceChildren(...this.#files.map((file) => {
      const row = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = file.filename;
      const download = this.#button("export", text.exportOriginal);
      download.type = "button";
      download.disabled = Boolean(this.#fileActionAbort) || deleting;
      download.setAttribute("aria-label", `${text.exportOriginal} ${file.filename}`);
      download.setAttribute("aria-describedby", "gpx-export-warning");
      download.addEventListener("click", () => void this.#runFileAction(file, "export"));
      if (file.name && file.name !== file.filename) {
        const activityName = document.createElement("strong");
        activityName.className = "activity-name";
        activityName.textContent = file.name;
        row.append(activityName);
      }
      const edit = this.#button("edit", text.editMetadata);
      edit.type = "button";
      edit.dataset.editId = file.id;
      edit.disabled = editorOpen;
      edit.setAttribute("aria-label", text.editMetadata + " " + file.filename);
      edit.addEventListener("click", () => void this.#editMetadata(file, text));
      const remove = this.#button("delete", text.deleteActivity);
      remove.type = "button";
      remove.dataset.deleteId = file.id;
      remove.disabled = editorOpen || Boolean(this.#fileActionAbort);
      remove.setAttribute("aria-label", text.deleteActivity + " " + file.filename);
      remove.addEventListener("click", () => this.#confirmActivityDelete(file, text));
      row.append(name, download, edit, remove);
      if (file.effective_date !== undefined) {
        const summary = document.createElement("p");
        summary.className = "activity-details";
        const detail = [
          file.effective_date ?? text.undated,
          file.rating ? text.rating + " " + file.rating + "/5" : text.unrated,
          file.favorite ? text.favorite : "",
          ...classificationKinds.map((kind) => {
            const labels = file.labels?.[kind] ?? [];
            return labels.length ? text[kind] + ": " + labels.join(", ") : "";
          }),
        ];
        summary.textContent = detail.filter(Boolean).join(" · ");
        row.append(summary);
      }
      if (file.metrics_ready) {
        const summary = document.createElement("small");
        summary.textContent = formatMetrics(file, text, language);
        row.append(summary);
      } else {
        const calculate = this.#button("metrics", text.calculateMetrics);
        calculate.type = "button";
        calculate.disabled = Boolean(this.#fileActionAbort) || deleting;
        calculate.setAttribute("aria-label", `${text.calculateMetrics} ${file.filename}`);
        calculate.addEventListener("click", () => void this.#runFileAction(file, "metrics"));
        row.append(calculate);
      }
      return row;
    }));
    this.#previousFiles.textContent = text.previousFiles;
    this.#previousFiles.hidden = this.#fileCursors.length <= 1;
    this.#previousFiles.disabled = deleting || filtering || !this.#bulkForm.hidden || Boolean(this.#bulkAbort);
    this.#nextFiles.textContent = text.nextFiles;
    this.#nextFiles.hidden = !this.#nextFileCursor;
    this.#nextFiles.disabled = this.#previousFiles.disabled;
  }

  #render(rebuild = true) {
    const language = this.#hass?.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en";
    const text = messages[language];
    this.#renderFiles(text, language);
    this.#message.lang = language;
    if (this.#state !== "unlocked" || !this.#transportPermitted()) this.#clearImports();
    const previewing = this.#batchMode === "preview";
    this.#message.textContent = this.#uploadAbort
      ? (previewing ? text.previewingGPX : text.importingGPX)
      : this.#importResults.length
        ? (previewing ? text.previewComplete : text.importComplete)
        : text[this.#state];
    this.#importList.lang = language;
    this.#importList.hidden = this.#importResults.length === 0;
    this.#importList.setAttribute("aria-label", previewing ? text.previewResults : text.importResults);
    this.#importList.replaceChildren(...this.#importResults.map(({name, outcome, preview}) => {
      const row = document.createElement("li");
      row.textContent = `${name} — ${text[outcome]}`;
      if (preview) {
        const summary = document.createElement("small");
        const number = new Intl.NumberFormat(language);
        const counts = `${text.tracks}: ${number.format(preview.tracks)} · ${text.segments}: ${number.format(preview.segments)} · ${text.points}: ${number.format(preview.points)}`;
        const details = formatMetrics(preview, text, language);
        summary.textContent = [preview.name, counts, details].filter(Boolean).join(" · ");
        row.append(summary);
      }
      return row;
    }));
    this.#confirmImport.lang = language;
    this.#confirmImport.textContent = text.confirmImport;
    this.#confirmImport.hidden = !previewing || this.#previewFiles.length === 0 ||
      Boolean(this.#uploadAbort) || !this.#transportPermitted();
    this.#confirmImport.disabled = this.#pending;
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
    const permitted = this.#transportPermitted();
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
      fileInput.multiple = true;
      fileInput.disabled = Boolean(this.#uploadAbort);
      fileInput.setAttribute("aria-describedby", "gpx-help");
      fileLabel.append(fileInput);
      const fileHelp = document.createElement("small");
      fileHelp.id = "gpx-help";
      fileHelp.textContent = text.gpxHelp;
      const previewButton = this.#button("preview_gpx", text.previewGPX);
      previewButton.disabled = true;
      fileInput.addEventListener("change", () => {
        this.#clearImports();
        this.#error = "";
        previewButton.disabled = !fileInput.files?.length;
        this.#render(false);
      });
      this.#controls.append(fileLabel, fileHelp, previewButton);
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
