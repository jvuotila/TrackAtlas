import { ActivityMap, supportsBasemap } from "./activity-map.js";

/** @typedef {{language: string, user?: {id: string}, config?: {latitude?: number, longitude?: number, location_name?: string}, fetchWithAuth(path: string, options?: RequestInit): Promise<Response>}} HomeAssistant */
/** @typedef {"loading" | "uninitialized" | "locked" | "unlocked" | "unavailable"} State */
const MAX_GPX_BYTES = 16 * 1024 * 1024;
const MAX_BATCH_FILES = 100;
/** @typedef {{id: string, filename: string, name?: string, revision: number, metrics_ready: boolean,
 * distance_m: number | null, elapsed_us: number | null, gpx_date?: string | null, effective_date?: string | null,
 * rating?: number | null, favorite?: boolean, labels?: Record<ClassificationKind, string[]>}} GPXFile */
/** @typedef {"routes" | "heatmap"} MapMode */
/** @typedef {{files: GPXFile[], activity_count: number, activities_limited: boolean,
 * distance_m: number | null, elapsed_us: number | null, truncated: boolean,
 * routes?: import("./activity-map.js").Routes,
 * heat?: import("./activity-map.js").HeatSample[], spacing_m?: number}} LibraryMap */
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
    mapRoutes: "Routes",
    mapHeatmap: "Heatmap",
    mapLayer: "Map layer",
    mapHeatLegend: "Less travel",
    mapHeatMore: "More travel",
    mapHeatScale: "Relative to the visible area and zoom",
    mapSampleSpacing: "Sample spacing",
    mapHeatEmpty: "No movement to show in the heatmap.",
    mapFailed: "Could not load the activity map.",
    mapTitle: "Activity map",
    mapActivityList: "Activity list",
    mapSelectedActivity: "View selected activity",
    mapImport: "Import GPX",
    mapManage: "Manage categories, equipment, and tags",
    mapFilterCategory: "Filter by category",
    mapFilterEquipment: "Filter by equipment",
    mapFilterTag: "Filter by tag",
    mapFilterDate: "Filter by date",
    mapDate: "Date",
    mapFilterRating: "Filter by rating",
    mapClose: "Close panel",
    mapZoomIn: "Zoom in",
    mapZoomOut: "Zoom out",
    mapReset: "Reset map view",
    mapHome: "Home",
    mapCenterHome: "Center map on home",
    mapLocation: "Location",
    mapElapsed: "Elapsed",
    basemap: "Basemap",
    basemapGrid: "Local grid",
    basemapWarning: "OpenStreetMap receives your IP address, Home Assistant site origin, and the map areas you view. TrackAtlas draws routes and heatmaps locally. This choice resets when the vault locks or the panel reloads.",
    basemapEnable: "Enable OpenStreetMap",
    basemapUnavailable: "OpenStreetMap needs a Home Assistant home location within its map coverage.",
    mapLoading: "Loading tracks…",
    mapEmpty: "No tracks to show.",
    mapLimited: "Showing the newest 200 matching activities.",
    mapTruncated: "The map reached its geometry limit.",
    activitiesArea: "Activities",
    classificationArea: "Classifications",
    vaultSettings: "Vault settings",
    workspaceNav: "TrackAtlas views",
    importActivities: "Import GPX",
    activityDetail: "Activity details",
    selectActivity: "Select an activity to see its details.",
    viewActivity: "View activity",
    backToActivities: "Back to activities",
    originalFilename: "Original file",
    effectiveDate: "Activity date",
    loading: "Connecting to TrackAtlas…",
    uninitialized: "Create an encrypted vault for synthetic testing.",
    locked: "The TrackAtlas vault is locked.",
    lockedHeading: "Your vault is locked",
    unlocked: "The TrackAtlas vault is unlocked.",
    gpxFile: "Synthetic GPX files",
    gpxHelp: `Use synthetic data only. Select up to ${MAX_BATCH_FILES} files, each up to 16 MiB and 150,000 points.`,
    clearGPXSelection: "Clear selection",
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
    import_batch_too_large: `Select no more than ${MAX_BATCH_FILES} GPX files at a time.`,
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
    localHttpEnabledNotice: "Local HTTP enabled",
    localHttpWarning: "On local HTTP, someone on your network can intercept your vault passphrase, Home Assistant session, or vault data. The database stays encrypted on disk. Enable this only on a trusted local network.",
    allowLocalHttp: "I understand the risk. Allow vault access over local HTTP",
    localHttpAccess: "Allow local HTTP access",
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
    mapRoutes: "Reitit",
    mapHeatmap: "Lämpökartta",
    mapLayer: "Karttataso",
    mapHeatLegend: "Vähemmän kulkua",
    mapHeatMore: "Enemmän kulkua",
    mapHeatScale: "Suhteessa näkyvään alueeseen ja zoomaukseen",
    mapSampleSpacing: "Näyteväli",
    mapHeatEmpty: "Lämpökartalla ei ole näytettävää liikettä.",
    mapFailed: "Aktiviteettikarttaa ei voitu ladata.",
    mapTitle: "Aktiviteettikartta",
    mapActivityList: "Aktiviteettiluettelo",
    mapSelectedActivity: "Näytä valittu aktiviteetti",
    mapImport: "Tuo GPX",
    mapManage: "Hallitse luokkia, varusteita ja tunnisteita",
    mapFilterCategory: "Suodata luokan mukaan",
    mapFilterEquipment: "Suodata varusteen mukaan",
    mapFilterTag: "Suodata tunnisteen mukaan",
    mapFilterDate: "Suodata päivämäärän mukaan",
    mapDate: "Päivämäärä",
    mapFilterRating: "Suodata arvosanan mukaan",
    mapClose: "Sulje paneeli",
    mapZoomIn: "Lähennä",
    mapZoomOut: "Loitonna",
    mapReset: "Palauta karttanäkymä",
    mapHome: "Koti",
    mapCenterHome: "Keskitä kartta kotiin",
    mapLocation: "Sijainti",
    mapElapsed: "Kesto",
    basemap: "Taustakartta",
    basemapGrid: "Paikallinen ruudukko",
    basemapWarning: "OpenStreetMap saa IP-osoitteesi, Home Assistant -sivustosi alkuperän ja katsomasi kartta-alueet. TrackAtlas piirtää reitit ja lämpökartat paikallisesti. Valinta palautuu, kun holvi lukittuu tai paneeli ladataan uudelleen.",
    basemapEnable: "Ota OpenStreetMap käyttöön",
    basemapUnavailable: "OpenStreetMap tarvitsee Home Assistantin kotisijainnin kartan kattamalla alueella.",
    mapLoading: "Ladataan reittejä…",
    mapEmpty: "Ei näytettäviä reittejä.",
    mapLimited: "Näytetään 200 uusinta hakuehtoja vastaavaa aktiviteettia.",
    mapTruncated: "Kartan geometrian enimmäismäärä saavutettiin.",
    activitiesArea: "Aktiviteetit",
    classificationArea: "Luokitukset",
    vaultSettings: "Holvin asetukset",
    workspaceNav: "TrackAtlas-näkymät",
    importActivities: "Tuo GPX",
    activityDetail: "Aktiviteetin tiedot",
    selectActivity: "Valitse aktiviteetti nähdäksesi sen tiedot.",
    viewActivity: "Näytä aktiviteetti",
    backToActivities: "Takaisin aktiviteetteihin",
    originalFilename: "Alkuperäinen tiedosto",
    effectiveDate: "Aktiviteetin päivämäärä",
    loading: "Yhdistetään TrackAtlasiin…",
    uninitialized: "Luo salattu holvi synteettistä testausta varten.",
    locked: "TrackAtlasin holvi on lukittu.",
    lockedHeading: "Holvisi on lukittu",
    unlocked: "TrackAtlasin holvi on avattu.",
    gpxFile: "Synteettiset GPX-tiedostot",
    gpxHelp: `Käytä vain synteettistä dataa. Valitse enintään ${MAX_BATCH_FILES} tiedostoa, joissa on kussakin enintään 16 MiB ja 150 000 pistettä.`,
    clearGPXSelection: "Tyhjennä valinta",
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
    import_batch_too_large: `Valitse kerralla enintään ${MAX_BATCH_FILES} GPX-tiedostoa.`,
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
    localHttpEnabledNotice: "Paikallinen HTTP on käytössä",
    localHttpWarning: "Paikallisessa HTTP-yhteydessä joku verkossasi voi kaapata holvin tunnuslauseen, Home Assistant -istunnon tai holvin tietoja. Tietokanta säilyy salattuna levyllä. Ota käyttöön vain luotetussa lähiverkossa.",
    allowLocalHttp: "Ymmärrän riskin. Salli holvin käyttö paikallisella HTTP-yhteydellä",
    localHttpAccess: "Salli paikallinen HTTP-yhteys",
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

/** @param {number} meters @param {string} language @param {number} [maximumFractionDigits] */
function formatDistance(meters, language, maximumFractionDigits = 2) {
  return new Intl.NumberFormat(language, {
    style: "unit", unit: meters >= 1000 ? "kilometer" : "meter", maximumFractionDigits,
  }).format(meters >= 1000 ? meters / 1000 : meters);
}

/** @param {number} microseconds @param {string} language */
function formatMapDuration(microseconds, language) {
  const totalMinutes = Math.floor(microseconds / 60e6);
  const days = Math.floor(totalMinutes / 1440);
  const hours = Math.floor(totalMinutes / 60) % 24;
  const minutes = totalMinutes % 60;
  /** @param {number} value @param {string} unit */
  const formatUnit = (value, unit) => new Intl.NumberFormat(language, {style: "unit", unit}).format(value);
  return [
    days ? formatUnit(days, "day") : "",
    hours ? formatUnit(hours, "hour") : "",
    minutes || !totalMinutes ? formatUnit(minutes, "minute") : "",
  ].filter(Boolean).join(" ");
}

/** @param {{distance_m: number | null, elapsed_us: number | null}} values
 * @param {typeof messages.en} text @param {string} language */
function formatMetrics(values, text, language) {
  const distance = values.distance_m === null ? text.unknown : formatDistance(values.distance_m, language);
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
  #workspace;
  #mapSurface;
  #basemap;
  #basemapSelect;
  #basemapConsent;
  #basemapEnabled = false;
  #brand;
  #mapShortcuts;
  #mapToolbar;
  #toolbarObserver;
  #map;
  #mapMessages;
  #mapSummary;
  #mapLocation;
  #coordinateFormat = new Intl.NumberFormat("en", {maximumFractionDigits: 5, useGrouping: false});
  #mapActions;
  #drawerClose;
  /** @type {HTMLElement | undefined} */
  #drawerOpener;
  /** @type {"" | "left" | "right"} */
  #drawerSide = "";
  #mapLegend;
  /** @type {MapMode} */
  #mapMode = "routes";
  /** @type {LibraryMap | undefined} */
  #mapResult;
  /** @type {AbortController | undefined} */
  #mapAbort;
  #mapFailed = false;
  #navigation;
  #activitiesNav;
  #classificationsNav;
  #settingsNav;
  #lockButton;
  #transportStatus;
  #lockPanel;
  #vaultHeading;
  #classificationArea;
  #classificationHeading;
  #settingsArea;
  #settingsHeading;
  #settingsForm;
  #settingsControls;
  #importPanel;
  #importHeading;
  #importForm;
  #importControls;
  #importMessage;
  #detailHeading;
  #detailContent;
  #backButton;
  /** @type {"activities" | "classifications" | "settings"} */
  #area = "activities";
  /** @type {string | undefined} */
  #selectedId;
  #filesHeading;
  #filesMessage;
  #fileList;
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
  #addCategoryButton;
  #classificationChoices;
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
          font-family: var(--paper-font-body1_-_font-family, system-ui, sans-serif);
        }
        .map-brand { display: flex; align-items: center; flex: none; }
        .map-brand ha-menu-button[narrow] { margin-inline-end: 6px; }
        .brand-card {
          display: flex; align-items: center; gap: 10px; white-space: nowrap;
          box-sizing: border-box; padding: 11px 12px;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, #dfe9df); border-radius: 15px;
          box-shadow: var(--ha-card-box-shadow, 0 5px 16px rgb(0 0 0 / 12%));
        }
        .brand-card h1 { font-size: 21px; line-height: 1.15; margin: 0; }
        .brand-icon { display: block; width: 36px; height: 36px; border-radius: 10px; }
        main {
          position: relative; box-sizing: border-box; container: trackatlas-panel / inline-size;
          padding: 84px clamp(16px, 3vw, 40px) clamp(16px, 3vw, 40px);
          overflow-wrap: anywhere;
        }
        main > .map-brand { position: absolute; inset: 12px auto auto 12px; z-index: 1; }
        main:has(.vault-card[aria-labelledby]) {
          display: grid; place-items: center;
          min-block-size: 100dvh; padding-block-start: clamp(16px, 3vw, 40px);
          background: var(--secondary-background-color, Canvas);
        }
        @media (max-height: 650px) {
          main:has(.vault-card[aria-labelledby]) { padding-block-start: 78px; }
        }
        .vault-card[aria-labelledby] {
          box-sizing: border-box;
          padding: clamp(18px, 4vw, 32px);
          inline-size: min(100%, 28rem);
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 20px;
          box-shadow: var(--ha-card-box-shadow, 0 12px 40px rgb(0 0 0 / 12%));
        }
        .vault-card h2 { font-size: 1.5rem; line-height: 1.2; margin: 16px 0 0; }
        .vault-card[aria-labelledby] .vault-status { margin-block: 8px 18px; }
        .vault-icon {
          display: grid; place-items: center; inline-size: 48px; block-size: 48px;
          border-radius: 14px; background: var(--secondary-background-color, Canvas);
          color: var(--primary-color, LinkText);
        }
        .vault-icon svg {
          fill: none; stroke: currentColor; stroke-width: 1.7;
          stroke-linejoin: round; stroke-linecap: round;
        }
        .vault-card[aria-labelledby] #vault-entry input[type="password"] { border-radius: 12px; }
        .vault-card[aria-labelledby] #vault-entry button {
          border-radius: 12px; background: var(--primary-color, ButtonFace);
          color: var(--text-primary-color, ButtonText); font-weight: 650;
        }
        .vault-status.quiet {
          position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden;
          clip-path: inset(50%); white-space: nowrap;
        }
        main:has(.map-surface:not([hidden])) {
          padding: 0; min-block-size: 100dvh;
        }
        .map-surface {
          position: absolute; inset: 0;
          --map-background: color-mix(in srgb, var(--secondary-background-color, #e8eee8) 88%, #9abfa9);
          --map-grid: color-mix(in srgb, var(--primary-text-color, #18372d) 9%, transparent);
          background-color: var(--map-background, #e7eee8);
          background-image: linear-gradient(var(--map-grid, #d6e0d8) 1px, transparent 1px),
                            linear-gradient(90deg, var(--map-grid, #d6e0d8) 1px, transparent 1px);
          background-size: 48px 48px;
        }
        .map-tiles { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
        .map-tiles img { position: absolute; max-width: none; }
        .map-surface canvas { position: relative; display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
        .map-surface canvas:active { cursor: grabbing; }
        .map-toolbar {
          position: absolute; inset: 12px 12px auto; z-index: 1;
          display: grid; grid-template-columns: minmax(max-content, 1fr) auto minmax(max-content, 1fr);
          align-items: start; gap: 8px; pointer-events: none;
        }
        .map-shortcuts, .map-filters, .map-zoom {
          display: flex; align-items: center; flex-wrap: wrap; gap: 5px;
        }
        .map-shortcuts button, .map-activities, .map-filters, .map-zoom, .map-summary {
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, #c0d0cc);
          border-radius: 12px; box-shadow: var(--ha-card-box-shadow, 0 4px 16px rgb(0 0 0 / 12%));
        }
        .map-shortcuts { gap: 12px; justify-self: start; }
        .map-activities { justify-self: end; }
        .map-toolbar button, .map-filters, .map-brand ha-menu-button { pointer-events: auto; }
        .map-filters { padding: 4px; justify-content: center; }
        .map-filters button { display: flex; align-items: center; gap: 7px; border: 0; }
        .map-filters svg { width: 16px; height: 16px; flex: none; }
        .map-filters .map-chevron { width: 12px; height: 12px; }
        .map-shortcuts button { display: grid; place-items: center; width: 46px; padding: 0; }
        .map-shortcuts svg { width: 22px; height: 22px; }
        .map-toolbar svg {
          fill: none; stroke: currentColor; stroke-width: 1.65;
          stroke-linejoin: round; stroke-linecap: round;
        }
        .map-toolbar button[aria-pressed="true"] { border-color: var(--primary-color, Highlight); }
        .map-zoom { position: absolute; inset: auto 12px 12px auto; padding: 4px; flex-direction: column; }
        .map-zoom button { width: 44px; padding: 0; border: 0; }
        .map-display-controls {
          position: absolute; inset: auto 12px 170px auto; display: grid; justify-items: end; gap: 8px;
          width: min(300px, calc(100% - 24px)); pointer-events: none;
        }
        .map-display-controls > * { pointer-events: auto; }
        .map-display {
          padding: 4px; background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, #c0d0cc); border-radius: 12px;
        }
        .map-layers { display: flex; }
        .map-layers button { border: 0; padding-inline: 8px; }
        .map-layers button[aria-pressed="true"] {
          background: var(--primary-color, Highlight); color: var(--text-primary-color, HighlightText);
        }
        .map-heat-legend { margin-top: 5px; font-size: .79rem; }
        .map-heat-legend .ramp {
          display: inline-block; width: 52px; height: 7px; margin-inline: 5px;
          border-radius: 8px; background: linear-gradient(90deg, #287be7, #f8c421, #ef3010);
        }
        .map-heat-legend small { display: block; }
        .map-summary {
          position: absolute; inset: auto auto 12px 12px; width: min(420px, calc(100% - 78px));
          border-radius: 16px; overflow: hidden;
        }
        .map-summary-home {
          display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 12px 14px;
          overflow-wrap: anywhere;
        }
        .map-summary-home small { color: var(--secondary-text-color, CanvasText); }
        .map-summary-home strong { display: block; margin-top: 2px; font-size: 1.05rem; }
        .map-summary-pin {
          display: grid; place-items: center; flex: none; width: 44px; height: 44px;
          padding: 0; border: 0; border-radius: 10px;
          background: color-mix(in srgb, var(--primary-color, #00796b) 12%, transparent);
        }
        .map-summary-pin svg {
          width: 20px; height: 20px; fill: none; stroke: currentColor;
          stroke-width: 1.65; stroke-linejoin: round; stroke-linecap: round;
        }
        .map-summary-metrics {
          display: grid; grid-template-columns: minmax(0, .75fr) minmax(0, 1fr) minmax(0, 1.65fr); margin: 0;
          padding: 12px 4px; border-top: 1px solid var(--divider-color, ButtonBorder);
        }
        .map-summary-metrics > div { padding: 0 9px; display: flex; flex-direction: column; gap: 4px; }
        .map-summary-metrics > div + div { border-inline-start: 1px solid var(--divider-color, ButtonBorder); }
        .map-summary-metrics dt { font-size: .75rem; color: var(--secondary-text-color, CanvasText); }
        .map-summary-metrics dd {
          order: -1; margin: 0; font-size: 1.05rem; font-weight: 700; font-variant-numeric: tabular-nums;
        }
        .map-summary-metrics dt, .map-summary-metrics dd { overflow-wrap: normal; }
        @container trackatlas-panel (max-width: 450px) {
          .map-summary-metrics { grid-template-columns: minmax(0, .54fr) minmax(0, 1.03fr) minmax(0, 1.68fr); }
          .map-summary-metrics dd { font-size: .77rem; }
          .map-summary-metrics dt { font-size: .65rem; overflow-wrap: anywhere; }
          .map-summary-metrics > div { padding-inline: 3px; }
        }
        .map-heat-legend { padding: 0 14px 10px; }
        .map-selected { margin: 0 12px 12px; width: calc(100% - 24px); }
        .map-status:not(:empty) { padding: 8px 14px 10px; }
        .map-attribution {
          position: relative; z-index: 3; display: block; padding: 3px 4px;
          font-size: .75rem; text-align: center;
          color: var(--primary-text-color, LinkText); background: var(--card-background-color, Canvas);
        }
        .basemap {
          position: relative; z-index: 1; box-sizing: border-box;
          max-width: 100%; margin: 0;
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 12px;
          box-shadow: var(--ha-card-box-shadow, 0 4px 16px rgb(0 0 0 / 12%));
        }
        .basemap summary { cursor: pointer; min-height: 44px; box-sizing: border-box; padding: 12px; }
        .basemap[open] { width: 300px; }
        .basemap-options { padding: 0 12px 12px; }
        .basemap-options select, .basemap-options button { width: 100%; }
        .basemap-options p { margin: 8px 0; }
        @media (max-height: 560px) {
          .basemap[open] { max-height: max(75px, calc(100dvh - 260px)); overflow: auto; }
        }
        .workspace {
          container-type: inline-size; position: absolute; inset: 76px 12px 12px auto; z-index: 2;
          box-sizing: border-box; width: min(940px, calc(100% - 24px)); padding: clamp(10px, 2vw, 20px);
          overflow: auto; overscroll-behavior: contain;
          background: var(--primary-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder); border-radius: 14px;
          box-shadow: var(--ha-card-box-shadow, 0 8px 32px rgb(0 0 0 / 18%));
        }
        .workspace[data-side="left"] { inset-inline: 12px auto; width: min(520px, calc(100% - 24px)); }
        .drawer-close { display: block; margin-inline-start: auto; width: 44px; padding: 0; }
        @container trackatlas-panel (max-width: 1100px) {
          .map-toolbar { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
          .map-filters { grid-column: 1 / -1; grid-row: 2; justify-self: center; }
        }
        @container trackatlas-panel (max-width: 420px) {
          .map-shortcuts { gap: 6px; }
          .brand-card { padding: 10px 8px; gap: 6px; }
          .brand-card h1 { font-size: 15px; }
          .brand-icon { width: 30px; height: 30px; }
          .map-activities { align-self: start; }
          .map-filters button { padding-inline: 6px; }
        }
        .work-nav {
          display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
          padding-block-end: 14px; border-block-end: 1px solid var(--divider-color, ButtonBorder);
        }
        .work-nav button[aria-current="page"] {
          background: var(--primary-color, ButtonFace); color: var(--text-primary-color, ButtonText);
        }
        .work-nav .lock { margin-inline-start: auto; }
        .work-area { margin-block-start: 18px; }
        .work-area h2 { margin: 0 0 12px; font-size: 1.45rem; }
        .activity-grid { display: grid; gap: 16px; }
        .work-card {
          min-inline-size: 0; padding: clamp(12px, 2vw, 20px);
          background: var(--card-background-color, Canvas);
          border: 1px solid var(--divider-color, ButtonBorder);
          border-radius: 12px;
        }
        .activity-list { list-style: none; padding: 0; margin: 10px 0; display: grid; gap: 8px; }
        .activity-row {
          display: grid; gap: 5px; text-align: start; inline-size: 100%; padding: 10px 12px;
          border-radius: 8px; overflow-wrap: anywhere; white-space: normal;
        }
        .activity-row[aria-current="true"] {
          border-color: var(--primary-color, Highlight);
          background: var(--secondary-background-color, Canvas);
        }
        .activity-row .row-name { font-weight: 600; }
        .activity-row small, .secondary { color: var(--secondary-text-color, CanvasText); }
        .row-meta { display: block; }
        .activity-detail { display: none; }
        .activity-grid[data-detail] .activity-index { display: none; }
        .activity-grid[data-detail] .activity-detail { display: block; }
        .activity-detail .back { margin-block-end: 12px; }
        .detail-data {
          display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr));
          gap: 12px 16px; margin-block: 14px;
        }
        .detail-data dt { font-size: .85em; color: var(--secondary-text-color, CanvasText); }
        .detail-data dd { margin: 3px 0 0; }
        .detail-data .detail-labels { grid-column: 1 / -1; }
        .detail-actions, .list-toolbar, .page-controls {
          display: flex; flex-wrap: wrap; gap: 8px;
        }
        .detail-actions .danger { color: var(--error-color, CanvasText); }
        .import-panel { margin-block: 0 14px; }
        .import-panel summary { cursor: pointer; font-weight: 600; min-height: 44px; align-content: center; }
        .import-panel form { margin-block-start: 8px; }
        .classifications-panel, .settings-panel { max-inline-size: 42rem; }
        @container (min-width: 860px) {
          .activity-grid { grid-template-columns: minmax(0, .9fr) minmax(0, 1.1fr); align-items: start; }
          .activity-grid .activity-detail, .activity-grid[data-detail] .activity-index { display: block; }
          .activity-detail .back { margin-block-end: 10px; }
        }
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
        #transport { margin: 0 0 16px; }
        #transport p { margin: 0; }
        .gpx-selection-error { margin: 0; color: var(--error-color, #b3261e); }
        .gpx-selection-actions { display: flex; flex-wrap: wrap; gap: 8px; }
        .gpx-selection-actions button { flex: 1 1 auto; }
        .transport-switch {
          display: flex; align-items: center; justify-content: space-between;
          gap: 12px; text-align: start; border-radius: 12px;
          background: var(--secondary-background-color, Canvas);
        }
        .transport-switch:disabled, #transport:disabled .transport-switch { opacity: .6; }
        .transport-switch-track {
          display: flex; align-items: center; flex: none; box-sizing: border-box;
          inline-size: 40px; block-size: 24px; padding: 3px; border-radius: 999px;
          border: 1px solid currentColor;
        }
        .transport-switch-track::before {
          content: ""; inline-size: 16px; block-size: 16px;
          border-radius: 50%; background: currentColor;
        }
        .transport-switch[aria-checked="true"] .transport-switch-track {
          justify-content: flex-end; background: var(--primary-color, Highlight);
          border-color: var(--primary-color, Highlight); color: var(--text-primary-color, HighlightText);
        }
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
        #import-results li > small { display: block; }
        [hidden] { display: none; }
      </style>
      <main>
        <header class="map-brand">
          <ha-menu-button></ha-menu-button>
          <div class="brand-card">
            <img class="brand-icon" src="${new URL("./trackatlas-icon.png", import.meta.url)}" alt="">
            <h1>TrackAtlas</h1>
          </div>
        </header>
        <section class="vault-card">
          <div class="vault-icon" aria-hidden="true" hidden>
            <svg width="25" height="25" viewBox="0 0 24 24">
              <rect x="4" y="10" width="16" height="11" rx="2"/>
              <path d="M7 10V7a5 5 0 0 1 10 0v3"/><circle cx="12" cy="15.5" r="1"/>
            </svg>
          </div>
          <h2 id="vault-heading" tabindex="-1" hidden></h2>
          <p role="status" class="vault-status"></p>
          <p role="alert" hidden></p>
          <div class="vault-gate">
            <div class="gate-policy"><fieldset id="transport" hidden></fieldset></div>
            <form id="vault-entry" hidden><fieldset></fieldset></form>
          </div>
        </section>
        <section class="map-surface" hidden>
          <div class="map-tiles" aria-hidden="true"></div>
          <canvas aria-hidden="true"></canvas>
          <div class="map-toolbar">
            <div class="map-shortcuts">
              <button type="button" data-map="import" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>
              </button>
              <button type="button" data-map="manage" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="m10 3-.8 2.4-2 .9-2.3-.9-1.6 2.8 1.7 1.9v2.3l-1.7 1.9 1.6 2.8 2.3-.8 2 .9.8 2.4h3.2l.8-2.4 2-.9 2.3.8 1.6-2.8-1.7-1.9v-2.3l1.7-1.9-1.6-2.8-2.3.9-2-.9L13.2 3z"
                    transform="translate(.4 .7)"/><circle cx="12" cy="12" r="3"/>
                </svg>
              </button>
            </div>
            <div class="map-filters" role="group">
              <button type="button" data-map="category" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="17" r="3.5"/><circle cx="19" cy="17" r="3.5"/><path d="m12 17-2-4 3-4 3 3h3"/><circle cx="15" cy="5" r="1.5"/></svg>
                <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
              </button>
              <button type="button" data-map="equipment" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="17" r="3.5"/><circle cx="19" cy="17" r="3.5"/><path d="m12 17-2-4 3-4 3 3h3"/><circle cx="15" cy="5" r="1.5"/></svg>
                <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
              </button>
              <button type="button" data-map="tag" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4h7l10 10-6 6L3 9z"/><circle cx="7" cy="8" r="1"/></svg>
                <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
              </button>
              <button type="button" data-map="date" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h2m3 0h2m3 0h1"/></svg>
                <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
              </button>
              <button type="button" data-map="rating" aria-controls="activity-drawer">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/></svg>
                <span></span><svg class="map-chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
              </button>
            </div>
            <button type="button" class="map-activities" data-map="activities" aria-controls="activity-drawer"></button>
          </div>
          <div class="map-summary">
            <div class="map-summary-home">
              <div><small></small><strong></strong></div>
              <button type="button" class="map-summary-pin" data-map="home">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M19 10c0 5-7 10-7 10s-7-5-7-10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.5"/>
                </svg>
              </button>
            </div>
            <dl class="map-summary-metrics" hidden>
              <div><dt></dt><dd></dd></div>
              <div><dt></dt><dd></dd></div>
              <div><dt></dt><dd></dd></div>
            </dl>
            <button type="button" class="map-selected" data-map="selected-activity"
              aria-controls="activity-drawer" hidden></button>
            <div class="map-status" aria-live="polite"></div>
            <div class="map-heat-legend" hidden>
              <span></span><i class="ramp" aria-hidden="true"></i><span></span><small></small>
            </div>
          </div>
          <div class="map-display-controls">
            <details class="basemap">
              <summary></summary>
              <div class="basemap-options">
                <label for="basemap-select"></label>
                <select id="basemap-select">
                  <option value="grid"></option>
                  <option value="osm">OpenStreetMap</option>
                </select>
                <p class="basemap-unavailable" hidden></p>
                <div class="basemap-consent" hidden>
                  <p></p>
                  <button type="button"></button>
                </div>
              </div>
            </details>
            <div class="map-display">
              <div class="map-layers" role="group">
                <button type="button" data-map="routes"></button>
                <button type="button" data-map="heatmap"></button>
              </div>
              <a class="map-attribution" href="https://www.openstreetmap.org/copyright"
                target="_blank" rel="noopener noreferrer" hidden>© OpenStreetMap contributors</a>
            </div>
          </div>
          <div class="map-zoom">
            <button type="button" data-map="zoom-in">+</button>
            <button type="button" data-map="zoom-out">−</button>
            <button type="button" data-map="reset-view">↺</button>
          </div>
        </section>
        <div class="workspace" id="activity-drawer" hidden>
          <button type="button" class="drawer-close">×</button>
          <nav class="work-nav">
            <button type="button" class="activities-nav"></button>
            <button type="button" class="manage-classifications"></button>
            <button type="button" class="settings-nav"></button>
            <span class="transport-status secondary" hidden></span>
            <button type="button" class="lock"></button>
          </nav>
          <p class="file-action-message" aria-live="polite" hidden></p>
          <section id="saved-files" class="work-area activity-grid" aria-labelledby="saved-files-heading">
            <div class="activity-index">
              <h2 id="saved-files-heading" tabindex="-1"></h2>
              <details class="work-card import-panel">
                <summary></summary>
                <form id="import-form"><fieldset></fieldset></form>
                <p class="import-message" aria-live="polite" hidden></p>
                <ul id="import-results" hidden></ul>
                <button id="confirm-import" type="button" hidden></button>
              </details>
              <div class="work-card">
                <div class="list-toolbar">
                  <button type="button" class="filter-activities"></button>
                  <button type="button" class="clear-filters" hidden></button>
                  <button type="button" class="bulk-classifications"></button>
                </div>
                <form id="filter-editor" autocomplete="off" hidden></form>
                <form id="bulk-editor" autocomplete="off" hidden></form>
                <div class="calendar-controls" hidden>
                  <p class="calendar-label"></p>
                  <div class="page-controls">
                    <button type="button" class="previous-period"></button>
                    <button type="button" class="next-period"></button>
                  </div>
                </div>
                <p class="files-message" aria-live="polite"></p>
                <ul class="activity-list" role="list" aria-labelledby="saved-files-heading"></ul>
                <div class="page-controls">
                  <button type="button" class="previous"></button>
                  <button type="button" class="next"></button>
                </div>
              </div>
            </div>
            <section class="work-card activity-detail" aria-labelledby="detail-heading">
              <button type="button" class="back" hidden></button>
              <h2 id="detail-heading" tabindex="-1"></h2>
              <div class="detail-content"></div>
              <form id="activity-editor" autocomplete="off" hidden></form>
              <form id="delete-editor" autocomplete="off" hidden></form>
            </section>
          </section>
          <section class="work-area work-card classifications-panel" aria-labelledby="classification-heading" hidden>
            <h2 id="classification-heading" tabindex="-1"></h2>
            <div class="activity-toolbar">
              <button type="button" class="add-category activity-primary"></button>
              <button type="button" class="classification-collection" data-kind="category"></button>
              <button type="button" class="classification-collection" data-kind="equipment"></button>
              <button type="button" class="classification-collection" data-kind="tag"></button>
            </div>
            <form id="classification-editor" autocomplete="off" hidden></form>
          </section>
          <section class="work-area work-card settings-panel" aria-labelledby="settings-heading" hidden>
            <h2 id="settings-heading" tabindex="-1"></h2>
            <div class="settings-policy"></div>
            <form id="settings-form"><fieldset></fieldset></form>
          </section>
        </div>
      </main>`;
    this.#message = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="status"]'));
    this.#errorMessage = /** @type {HTMLParagraphElement} */ (root.querySelector('[role="alert"]'));
    this.#form = /** @type {HTMLFormElement} */ (root.querySelector("#vault-entry"));
    this.#controls = /** @type {HTMLFieldSetElement} */ (this.#form.querySelector("fieldset"));
    this.#policy = /** @type {HTMLFieldSetElement} */ (root.querySelector("#transport"));
    this.#importList = /** @type {HTMLUListElement} */ (root.querySelector("#import-results"));
    this.#confirmImport = /** @type {HTMLButtonElement} */ (root.querySelector("#confirm-import"));
    this.#confirmImport.addEventListener("click", () => {
      if (!this.#pending && this.#batchMode === "preview" && this.#previewFiles.length) {
        void this.#processGPX(this.#previewFiles, "import");
      }
    });
    this.#workspace = /** @type {HTMLElement} */ (root.querySelector(".workspace"));
    this.#navigation = /** @type {HTMLElement} */ (root.querySelector(".work-nav"));
    this.#activitiesNav = /** @type {HTMLButtonElement} */ (root.querySelector(".activities-nav"));
    this.#classificationsNav = /** @type {HTMLButtonElement} */ (root.querySelector(".manage-classifications"));
    this.#settingsNav = /** @type {HTMLButtonElement} */ (root.querySelector(".settings-nav"));
    this.#lockButton = /** @type {HTMLButtonElement} */ (root.querySelector(".work-nav .lock"));
    this.#transportStatus = /** @type {HTMLElement} */ (root.querySelector(".transport-status"));
    this.#lockPanel = /** @type {HTMLElement} */ (root.querySelector(".vault-gate"));
    this.#vaultHeading = /** @type {HTMLElement} */ (root.querySelector("#vault-heading"));
    this.#classificationArea = /** @type {HTMLElement} */ (root.querySelector(".classifications-panel"));
    this.#classificationHeading = /** @type {HTMLElement} */ (root.querySelector("#classification-heading"));
    this.#settingsArea = /** @type {HTMLElement} */ (root.querySelector(".settings-panel"));
    this.#settingsHeading = /** @type {HTMLElement} */ (root.querySelector("#settings-heading"));
    this.#settingsForm = /** @type {HTMLFormElement} */ (root.querySelector("#settings-form"));
    this.#settingsControls = /** @type {HTMLFieldSetElement} */ (this.#settingsForm.querySelector("fieldset"));
    this.#importPanel = /** @type {HTMLDetailsElement} */ (root.querySelector(".import-panel"));
    this.#importHeading = /** @type {HTMLElement} */ (this.#importPanel.querySelector("summary"));
    this.#importForm = /** @type {HTMLFormElement} */ (root.querySelector("#import-form"));
    this.#importControls = /** @type {HTMLFieldSetElement} */ (this.#importForm.querySelector("fieldset"));
    this.#importMessage = /** @type {HTMLElement} */ (root.querySelector(".import-message"));
    this.#detailHeading = /** @type {HTMLElement} */ (root.querySelector("#detail-heading"));
    this.#detailContent = /** @type {HTMLElement} */ (root.querySelector(".detail-content"));
    this.#backButton = /** @type {HTMLButtonElement} */ (root.querySelector(".activity-detail .back"));
    this.#filesSection = /** @type {HTMLElement} */ (root.querySelector("#saved-files"));
    this.#filesHeading = /** @type {HTMLHeadingElement} */ (this.#filesSection.querySelector("h2"));
    this.#filesMessage = /** @type {HTMLParagraphElement} */ (root.querySelector(".files-message"));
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
    this.#classificationChoices = [...root.querySelectorAll("button.classification-collection")]
      .filter((element) => element instanceof HTMLButtonElement);
    this.#labelForm = /** @type {HTMLFormElement} */ (root.querySelector("#classification-editor"));
    this.#addCategoryButton = /** @type {HTMLButtonElement} */ (root.querySelector(".add-category"));
    this.#mapSurface = /** @type {HTMLElement} */ (root.querySelector(".map-surface"));
    this.#brand = /** @type {HTMLElement} */ (root.querySelector(".map-brand"));
    this.#mapShortcuts = /** @type {HTMLElement} */ (root.querySelector(".map-shortcuts"));
    this.#mapToolbar = /** @type {HTMLElement} */ (root.querySelector(".map-toolbar"));
    this.#toolbarObserver = new ResizeObserver(() => {
      if (this.#mapToolbar.offsetHeight) {
        this.#workspace.style.insetBlockStart =
          `${this.#mapToolbar.offsetTop + this.#mapToolbar.offsetHeight + 10}px`;
      }
    });
    this.#mapMessages = /** @type {HTMLElement} */ (root.querySelector(".map-status"));
    this.#mapLegend = /** @type {HTMLElement} */ (root.querySelector(".map-heat-legend"));
    this.#mapSummary = /** @type {HTMLElement} */ (root.querySelector(".map-summary"));
    this.#mapLocation = /** @type {HTMLElement} */ (root.querySelector(".map-summary-home strong"));
    this.#basemap = /** @type {HTMLDetailsElement} */ (root.querySelector(".basemap"));
    this.#basemapSelect = /** @type {HTMLSelectElement} */ (root.querySelector("#basemap-select"));
    this.#basemapConsent = /** @type {HTMLElement} */ (root.querySelector(".basemap-consent"));
    this.#basemapSelect.addEventListener("change", () => {
      if (this.#basemapSelect.value === "grid") {
        this.#basemapEnabled = false;
        this.#map.setBasemap(false);
      }
      this.#basemapConsent.hidden = this.#basemapSelect.value !== "osm" || this.#basemapEnabled;
    });
    this.#basemapConsent.querySelector("button")?.addEventListener("click", () => {
      if (!this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted() ||
          !supportsBasemap(this.#homeLocation()) || this.#basemapSelect.value !== "osm") return;
      this.#basemapEnabled = true;
      this.#map.setBasemap(true);
      this.#basemapConsent.hidden = true;
      this.#basemapSelect.focus();
    });
    this.#basemap.addEventListener("toggle", () => {
      if (!this.#basemap.open) {
        this.#basemapSelect.value = this.#basemapEnabled ? "osm" : "grid";
        this.#basemapConsent.hidden = true;
      }
    });
    this.#map = new ActivityMap(/** @type {HTMLCanvasElement} */ (root.querySelector("canvas")),
      /** @type {HTMLElement} */ (root.querySelector(".map-tiles")),
      /** @type {HTMLElement} */ (root.querySelector(".map-attribution")),
      (id) => {
        if (this.#basemap.open) {
          this.#basemap.open = false;
          return;
        }
        if (this.#drawerSide) {
          this.#closeDrawer(false);
          return;
        }
        this.#map.selectRoute(id);
        this.#render(false);
      },
      () => {
        const center = this.#map.center;
        if (center && this.#state === "unlocked" && this.#transportPermitted()) {
          this.#renderMapLocation(center, "");
        }
      });
    this.#drawerClose = /** @type {HTMLButtonElement} */ (root.querySelector(".drawer-close"));
    this.#drawerClose.addEventListener("click", () => this.#closeDrawer(true));
    root.addEventListener("keydown", (event) => {
      if (!(event instanceof KeyboardEvent) || event.key !== "Escape") return;
      if (this.#basemap.open) {
        this.#basemap.open = false;
        this.#basemap.querySelector("summary")?.focus();
        event.preventDefault();
      } else if (this.#closeDrawer(true)) {
        event.preventDefault();
      }
    });
    this.#mapActions = [...root.querySelectorAll("button[data-map]")]
      .filter((button) => button instanceof HTMLButtonElement);
    for (const button of this.#mapActions) {
      button.addEventListener("click", () => {
        const action = button.dataset.map;
        if (action === "zoom-in") this.#map.zoom(2 / 3);
        else if (action === "zoom-out") this.#map.zoom(1.5);
        else if (action === "reset-view") this.#map.resetView();
        else if (action === "home") this.#map.centerHome();
        else if (action === "selected-activity") {
          const file = this.#findActivity(this.#map.selection);
          if (!file) return;
          this.#area = "activities";
          this.#selectedId = file.id;
          this.#openDrawer("right", button);
          this.#detailHeading.focus();
        }
        else if (action === "routes" || action === "heatmap") {
          if (action === this.#mapMode && !this.#mapFailed) return;
          this.#mapMode = action;
          void this.#loadLibraryMap();
        }
        else {
          const left = action === "import" || action === "manage";
          this.#openDrawer(left ? "left" : "right", button);
          if (action === "manage") this.#classificationsNav.click();
          else {
            this.#activitiesNav.click();
            if (action === "import") {
              this.#importPanel.open = true;
              this.#importHeading.focus();
            } else if (action !== "activities") void this.#openFilters(action);
          }
        }
      });
    }
    this.#activitiesNav.addEventListener("click", () => {
      const wasManaging = this.#area === "classifications";
      this.#closeClassifications();
      this.#area = "activities";
      this.#selectedId = undefined;
      this.#fileActionStatus = "";
      if (wasManaging) void this.#loadFiles(this.#fileCursors);
      else this.#render(false);
      this.#filesHeading.focus();
    });
    this.#classificationsNav.addEventListener("click", () => {
      this.#area = "classifications";
      this.#selectedId = undefined;
      this.#fileActionStatus = "";
      this.#render(false);
      this.#classificationHeading.focus();
    });
    for (const choice of this.#classificationChoices) {
      choice.addEventListener("click", () => {
        this.#classificationOpener = choice;
        void this.#manageClassifications(/** @type {ClassificationKind} */ (choice.dataset.kind));
      });
    }
    this.#settingsNav.addEventListener("click", () => {
      this.#closeClassifications();
      this.#area = "settings";
      this.#selectedId = undefined;
      this.#fileActionStatus = "";
      this.#render(false);
      this.#settingsHeading.focus();
    });
    this.#lockButton.addEventListener("click", () => this.#submit("lock", this.#form));
    this.#backButton.addEventListener("click", () => {
      const previous = this.#selectedId;
      this.#selectedId = undefined;
      this.#render(false);
      if (previous) this.#focusRow(previous);
    });
    this.#addCategoryButton.addEventListener("click", () => {
      this.#classificationOpener = this.#addCategoryButton;
      void this.#manageClassifications("category");
    });
    this.#metadataForm = /** @type {HTMLFormElement} */ (root.querySelector("#activity-editor"));
    this.#deleteForm = /** @type {HTMLFormElement} */ (root.querySelector("#delete-editor"));
    this.#fileList = /** @type {HTMLUListElement} */ (root.querySelector(".activity-list"));
    this.#fileActionMessage = /** @type {HTMLParagraphElement} */ (root.querySelector(".file-action-message"));
    this.#previousFiles = /** @type {HTMLButtonElement} */ (this.#filesSection.querySelector(".previous"));
    this.#nextFiles = /** @type {HTMLButtonElement} */ (this.#filesSection.querySelector(".next"));
    this.#previousFiles.addEventListener("click", () => {
      if (this.#fileCursors.length > 1) void this.#loadFiles(this.#fileCursors.slice(0, -1), "", false);
    });
    this.#nextFiles.addEventListener("click", () => {
      if (this.#nextFileCursor) void this.#loadFiles([...this.#fileCursors, this.#nextFileCursor], "", false);
    });
    for (const form of [this.#form, this.#settingsForm, this.#importForm]) {
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        if (event.submitter instanceof HTMLButtonElement) {
          this.#submit(event.submitter.value, form);
        }
      });
    }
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
    if (languageChanged) {
      this.#coordinateFormat = new Intl.NumberFormat(value.language, {maximumFractionDigits: 5, useGrouping: false});
    }
    const menuButton = this.shadowRoot?.querySelector("ha-menu-button");
    if (menuButton) Object.assign(menuButton, { hass: value });
    if (accountChanged) this.#resetSession();
    else if (languageChanged) this.#render();
    if ((first || accountChanged) && this.isConnected) void this.#load();
  }

  connectedCallback() {
    this.#toolbarObserver.observe(this.#mapToolbar);
    this.#map.connect();
    if (this.#hass) void this.#load();
  }

  disconnectedCallback() {
    this.#toolbarObserver.disconnect();
    this.#map.disconnect();
    this.#resetSession();
  }

  #resetSession() {
    this.#clearMap();
    this.#mapMode = "routes";
    this.#drawerSide = "";
    this.#drawerOpener = undefined;
    this.#filters = emptyFilters();
    this.#selectedId = undefined;
    this.#area = "activities";
    this.#importPanel.open = false;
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
        this.#clearMap();
        this.#mapMode = "routes";
        this.#filters = emptyFilters();
        this.#selectedId = undefined;
        this.#area = "activities";
        this.#importPanel.open = false;
        this.#refreshFilesPending = false;
        this.#clearImports();
        this.#clearFiles();
        this.#render(false);
      }
      this.#controls.disabled = true;
      this.#settingsControls.disabled = true;
      this.#importControls.disabled = true;
      this.#lockButton.disabled = true;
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
        if (previousState !== this.#state) {
          if (!this.#vaultHeading.hidden) this.#vaultHeading.focus();
          else if (this.#state === "unlocked" && this.#transportPermitted()) this.#mapActions.find((button) => button.dataset.map === "activities")?.focus();
        }
        if (body?.action === "set_local_http" && !this.#policy.hidden) {
          const control = this.#policy.querySelector('button[role="switch"]:not(:disabled), input[type="checkbox"]');
          if (control instanceof HTMLElement) control.focus();
        }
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

  /** @param {string} action @param {HTMLFormElement} source */
  #submit(action, source) {
    if (this.#pending) return;
    const form = new FormData(source);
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
        source.querySelector("#gpx-selection-error")?.removeAttribute("hidden");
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

  #clearMap() {
    this.#mapAbort?.abort();
    this.#mapAbort = undefined;
    this.#map.clear(true);
    this.#basemapEnabled = false;
    this.#basemap.open = false;
    this.#basemapSelect.value = "grid";
    this.#basemapConsent.hidden = true;
    this.#mapResult = undefined;
    this.#mapFailed = false;
  }

  /** @param {string | undefined} id */
  #findActivity(id) {
    return this.#files.find((file) => file.id === id)
      ?? this.#mapResult?.files.find((file) => file.id === id);
  }

  /** @returns {import("./activity-map.js").Coordinate | undefined} */
  #homeLocation() {
    const latitude = this.#hass?.config?.latitude;
    const longitude = this.#hass?.config?.longitude;
    if (typeof latitude === "number" && typeof longitude === "number" &&
        Number.isFinite(latitude) && Number.isFinite(longitude)) return [latitude, longitude];
  }

  async #loadLibraryMap() {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    this.#mapAbort?.abort();
    const controller = new AbortController();
    this.#mapAbort = controller;
    this.#map.clear();
    this.#mapResult = undefined;
    this.#mapFailed = false;
    this.#render(false);
    try {
      const mode = this.#mapMode;
      const response = await hass.fetchWithAuth("/api/trackatlas/activity-map", {
        method: "POST",
        cache: "no-store",
        signal: controller.signal,
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({filters: this.#filters, mode}),
      });
      const result = await response.json().catch(() => undefined);
      if (controller.signal.aborted) return;
      if ([401, 403].includes(response.status) || result?.error === "vault_locked") {
        this.#resetSession();
        void this.#load();
        return;
      }
      if (!response.ok || !Array.isArray(result?.files)) {
        this.#mapFailed = true;
        return;
      }
      this.#mapResult = result;
      const home = this.#homeLocation();
      if (mode === "heatmap") this.#map.setHeat(result.heat ?? [], home);
      else this.#map.setRoutes(result.routes ?? {}, home);
    } catch {
      if (!controller.signal.aborted) this.#mapFailed = true;
    } finally {
      if (!controller.signal.aborted) {
        this.#mapAbort = undefined;
        if (!this.#filesAbort && !this.#findActivity(this.#selectedId)) this.#selectedId = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {(string | null)[]} cursors @param {"" | "activity_deleted" | "metadata_saved" | "bulk_saved" | "bulk_unchanged"} actionStatus
   * @param {boolean} refreshMap */
  async #loadFiles(cursors = [null], actionStatus = "", refreshMap = true) {
    const hass = this.#hass;
    if (!hass || !this.isConnected || this.#state !== "unlocked" || !this.#transportPermitted()) return;
    this.#clearFiles();
    const controller = new AbortController();
    this.#filesAbort = controller;
    this.#filesStatus = "filesLoading";
    this.#render(false);
    const before = cursors.at(-1);
    const mapRequest = refreshMap ? this.#loadLibraryMap() : undefined;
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
          await this.#loadFiles(cursors.slice(0, -1), actionStatus, false);
          await mapRequest;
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
        if (!this.#mapAbort && !this.#findActivity(this.#selectedId)) this.#selectedId = undefined;
        this.#render(this.#state !== "unlocked");
      }
    }
    await mapRequest;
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

  /** @param {string} [initialField] */
  async #openFilters(initialField) {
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
      this.#showFilters(text, items, initialField);
    } catch (error) {
      this.#showClassificationError(error, controller.signal);
    } finally {
      if (!controller.signal.aborted) {
        this.#filterAbort = undefined;
        this.#render(false);
      }
    }
  }

  /** @param {typeof messages.en} text @param {Classification[]} items @param {string} [initialField] */
  #showFilters(text, items, initialField) {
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
    const initial = initialField === "date" ? period : initialField === "rating" ? rating
      : classificationKinds.includes(/** @type {ClassificationKind} */ (initialField))
        ? missing.get(/** @type {ClassificationKind} */ (initialField)) : undefined;
    (initial ?? search).focus();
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
        const button = this.#detailContent.querySelector('[data-delete-id="' + CSS.escape(file.id) + '"]');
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
        if (this.#state === "unlocked" && this.#area === "activities") this.#filesHeading.focus();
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
      const opener = this.#classificationOpener ?? this.#classificationsNav;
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
    const edit = this.#detailContent.querySelector('[data-edit-id="' + CSS.escape(file.id) + '"]');
    if (edit instanceof HTMLButtonElement) edit.focus();
    else if (this.#state === "unlocked" && this.#area === "activities") this.#filesHeading.focus();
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

  /** @param {string} id */
  #focusRow(id) {
    const row = this.#fileList.querySelector('[data-activity-id="' + CSS.escape(id) + '"]');
    if (row instanceof HTMLButtonElement) row.focus();
  }

  /** @param {"left" | "right"} side @param {HTMLElement} [opener] */
  #openDrawer(side, opener) {
    this.#drawerSide = side;
    this.#drawerOpener = opener;
    this.#importPanel.open = false;
    this.#render(false);
  }

  /** @param {boolean} restoreFocus */
  #closeDrawer(restoreFocus) {
    if (!this.#drawerSide || this.#drawerClose.disabled) return false;
    this.#drawerSide = "";
    this.#selectedId = undefined;
    this.#importPanel.open = false;
    this.#closeClassifications();
    const opener = this.#drawerOpener;
    this.#drawerOpener = undefined;
    this.#render(false);
    if (restoreFocus) opener?.focus();
    return true;
  }

  /** @param {typeof messages.en} text */
  #renderBasemap(text) {
    const title = this.#basemap.querySelector("summary");
    if (title) title.textContent = text.basemap;
    const label = this.#basemap.querySelector("label");
    if (label) label.textContent = text.basemap;
    this.#basemapSelect.options[0].text = text.basemapGrid;
    const available = supportsBasemap(this.#homeLocation());
    this.#basemapSelect.options[1].disabled = !available;
    const unavailable = /** @type {HTMLElement} */ (this.#basemap.querySelector(".basemap-unavailable"));
    unavailable.textContent = text.basemapUnavailable;
    unavailable.hidden = available;
    const warning = this.#basemapConsent.querySelector("p");
    const enable = this.#basemapConsent.querySelector("button");
    if (warning) warning.textContent = text.basemapWarning;
    if (enable) enable.textContent = text.basemapEnable;
  }

  /** @param {import("./activity-map.js").Coordinate | undefined} coordinates @param {string} fallback */
  #renderMapLocation(coordinates, fallback) {
    const location = coordinates ? coordinates.map((value) => this.#coordinateFormat.format(value)).join(" · ") : fallback;
    if (this.#mapLocation.textContent !== location) this.#mapLocation.textContent = location;
  }

  /** @param {typeof messages.en} text @param {boolean} unlocked */
  #renderMap(text, unlocked) {
    this.#mapSurface.hidden = !unlocked;
    const brandHost = unlocked ? this.#mapShortcuts : this.#mapSurface.parentElement;
    if (brandHost && this.#brand.parentElement !== brandHost) brandHost.prepend(this.#brand);
    this.#mapSurface.setAttribute("aria-label", text.mapTitle);
    this.#workspace.hidden = !unlocked || !this.#drawerSide;
    this.#workspace.dataset.side = this.#drawerSide;
    this.#drawerClose.setAttribute("aria-label", text.mapClose);
    this.#renderBasemap(text);
    const language = this.#hass?.language ?? "en";
    const home = unlocked ? this.#homeLocation() : undefined;
    const locationLabel = this.#mapSummary.querySelector(".map-summary-home small");
    if (locationLabel) locationLabel.textContent = text.mapLocation;
    this.#renderMapLocation(unlocked ? this.#map.center ?? home : undefined,
      unlocked ? this.#hass?.config?.location_name || text.mapHome : "");
    const homeButton = /** @type {HTMLButtonElement} */ (this.#mapSummary.querySelector(".map-summary-pin"));
    homeButton.hidden = !home;
    const layer = this.#mapSurface.querySelector(".map-layers");
    layer?.setAttribute("aria-label", text.mapLayer);
    const result = this.#mapResult;
    const count = result?.activity_count ?? 0;
    const metrics = this.#mapSummary.querySelector("dl");
    if (metrics) {
      metrics.hidden = !unlocked || !count;
      const labels = [text.activitiesArea, text.distance, text.mapElapsed];
      const values = result && unlocked ? [
        new Intl.NumberFormat(language).format(count),
        result.distance_m === null ? text.unknown : formatDistance(result.distance_m, language, 0),
        result.elapsed_us === null ? text.unknown : formatMapDuration(result.elapsed_us, language),
      ] : ["", "", ""];
      metrics.querySelectorAll("dt").forEach((label, index) => { label.textContent = labels[index]; });
      metrics.querySelectorAll("dd").forEach((value, index) => { value.textContent = values[index]; });
    }
    this.#mapMessages.textContent = this.#mapAbort ? text.mapLoading : this.#mapFailed ? text.mapFailed
      : result && count ? [
        result.activities_limited ? text.mapLimited : "",
        result.truncated ? text.mapTruncated : "",
      ].filter(Boolean).join(" · ") : text.mapEmpty;
    this.#mapLegend.hidden = this.#mapMode !== "heatmap" || !result;
    if (!this.#mapLegend.hidden) {
      const [less, more] = this.#mapLegend.querySelectorAll("span");
      const scale = this.#mapLegend.querySelector("small");
      less.textContent = text.mapHeatLegend;
      more.textContent = text.mapHeatMore;
      if (scale) {
        const spacing = new Intl.NumberFormat(language, {
          style: "unit", unit: "meter", maximumFractionDigits: 1,
        }).format(result?.spacing_m ?? 25);
        scale.textContent = result?.heat?.length ? `${text.mapHeatScale} · ${text.mapSampleSpacing}: ${spacing}`
          : text.mapHeatEmpty;
      }
    }
    const filterKeys = /** @type {const} */ ({
      category: ["category", "mapFilterCategory"], equipment: ["equipment", "mapFilterEquipment"],
      tag: ["tag", "mapFilterTag"], date: ["mapDate", "mapFilterDate"],
      rating: ["rating", "mapFilterRating"],
    });
    const buttonLabels = /** @type {const} */ ({
      import: "mapImport", manage: "mapManage", activities: "mapActivityList",
      "zoom-in": "mapZoomIn", "zoom-out": "mapZoomOut", "reset-view": "mapReset", home: "mapCenterHome",
      routes: "mapRoutes", heatmap: "mapHeatmap", "selected-activity": "mapSelectedActivity",
    });
    for (const button of this.#mapActions) {
      const action = button.dataset.map ?? "";
      const filter = filterKeys[/** @type {keyof typeof filterKeys} */ (action)];
      if (filter) {
        const label = button.querySelector("span");
        if (label) label.textContent = text[filter[0]];
        button.setAttribute("aria-label", text[filter[1]]);
        button.setAttribute("aria-pressed", String(action === "date" ? this.#filters.period !== "all"
          : action === "rating" ? this.#filters.rating !== null
          : this.#filters.groups[/** @type {ClassificationKind} */ (action)].length > 0 ||
            this.#filters.missing.includes(/** @type {ClassificationKind} */ (action))));
      } else {
        const title = text[buttonLabels[/** @type {keyof typeof buttonLabels} */ (action)]];
        if (title) {
          button.setAttribute("aria-label", title);
          button.title = title;
          if (["activities", "routes", "heatmap", "selected-activity"].includes(action)) button.textContent = title;
          if (action === "selected-activity") {
            button.hidden = !unlocked || !this.#map.selection || !this.#mapResult || this.#mapMode !== "routes";
          }
          if (action === "routes" || action === "heatmap") {
            button.setAttribute("aria-pressed", String(this.#mapMode === action));
          }
        }
      }
      if (button.hasAttribute("aria-controls")) {
        button.disabled = Boolean(this.#drawerSide) && this.#drawerClose.disabled;
        button.setAttribute("aria-expanded", String(!this.#workspace.hidden && this.#drawerOpener === button));
      }
    }
  }

  /** @param {typeof messages.en} text @param {string} language */
  #renderFiles(text, language) {
    const unlocked = this.#state === "unlocked" && this.#transportPermitted();
    this.#workspace.lang = language;
    if (!unlocked) {
      this.#clearMap();
      this.#drawerSide = "";
      this.#drawerOpener = undefined;
      this.#filters = emptyFilters();
      this.#selectedId = undefined;
      this.#area = "activities";
      this.#importPanel.open = false;
      this.#clearFiles();
    }
    const selected = this.#findActivity(this.#selectedId);
    this.#filesSection.hidden = this.#area !== "activities";
    this.#filesSection.toggleAttribute("data-detail", Boolean(this.#selectedId));
    this.#classificationArea.hidden = this.#area !== "classifications";
    this.#settingsArea.hidden = this.#area !== "settings";
    this.#filesHeading.textContent = text.savedFiles;
    this.#classificationHeading.textContent = text.classificationArea;
    this.#settingsHeading.textContent = text.vaultSettings;
    this.#importHeading.textContent = text.importActivities;
    this.#navigation.setAttribute("aria-label", text.workspaceNav);

    const deleting = !this.#deleteForm.hidden;
    const editingDetails = deleting || !this.#metadataForm.hidden || Boolean(this.#metadataAbort);
    const filtering = !this.#filterForm.hidden || Boolean(this.#filterAbort);
    const bulkEditing = !this.#bulkForm.hidden || Boolean(this.#bulkAbort);
    const busy = Boolean(this.#labelAbort || this.#fileActionAbort);
    const activityOperation = editingDetails || filtering || bulkEditing || busy;
    this.#drawerClose.disabled = activityOperation || Boolean(this.#uploadAbort || this.#labelAbort ||
      !this.#labelForm.hidden);
    this.#renderMap(text, unlocked);
    for (const [button, area, title] of /** @type {const} */ ([
      [this.#activitiesNav, "activities", text.activitiesArea],
      [this.#classificationsNav, "classifications", text.classificationArea],
      [this.#settingsNav, "settings", text.vaultSettings],
    ])) {
      button.textContent = title;
      if (this.#area === area) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
      button.disabled = activityOperation || Boolean(this.#uploadAbort || this.#labelAbort);
    }
    this.#transportStatus.hidden = this.#transport !== "local_http" || !this.#localHttpEnabled;
    this.#transportStatus.textContent = text.localHttpEnabledNotice;
    this.#lockButton.textContent = text.lock;
    this.#lockButton.disabled = this.#pending;
    this.#filterButton.disabled = activityOperation;
    this.#filterButton.textContent = text.filterActivities;
    this.#clearFilterButton.disabled = activityOperation;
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
    this.#previousCalendar.disabled = activityOperation || !this.#calendar?.previous;
    this.#nextCalendar.disabled = activityOperation || !this.#calendar?.next;
    this.#addCategoryButton.textContent = text.addCategory;
    this.#addCategoryButton.disabled = Boolean(this.#labelAbort);
    for (const choice of this.#classificationChoices) {
      const kind = /** @type {ClassificationKind} */ (choice.dataset.kind);
      choice.textContent = text[kind];
      choice.disabled = Boolean(this.#labelAbort);
    }
    this.#bulkButton.textContent = text.bulkEdit;
    this.#bulkButton.hidden = !this.#files.length;
    this.#bulkButton.disabled = activityOperation;
    this.#filesMessage.textContent = this.#filesStatus ? text[this.#filesStatus] : "";
    this.#filesMessage.hidden = !this.#filesStatus;
    this.#fileActionMessage.textContent = this.#fileActionStatus ? text[this.#fileActionStatus] : "";
    this.#fileActionMessage.hidden = !this.#fileActionStatus;

    const focused = this.shadowRoot?.activeElement;
    const focusedId = focused instanceof HTMLButtonElement ? focused.dataset.activityId : undefined;
    this.#fileList.replaceChildren(...this.#files.map((file) => {
      const row = document.createElement("li");
      const button = this.#button("view", "");
      button.type = "button";
      button.className = "activity-row";
      button.dataset.activityId = file.id;
      button.disabled = activityOperation;
      button.setAttribute("aria-label", text.viewActivity + " " + file.filename);
      if (this.#selectedId === file.id) button.setAttribute("aria-current", "true");
      const name = document.createElement("span");
      name.className = "row-name";
      name.textContent = file.name || file.filename;
      button.append(name);
      if (file.name && file.name !== file.filename) {
        const original = document.createElement("small");
        original.textContent = file.filename;
        button.append(original);
      }
      const summary = document.createElement("small");
      summary.className = "row-meta";
      summary.textContent = [
        file.effective_date ?? text.undated,
        file.favorite ? text.favorite : "",
        file.metrics_ready ? formatMetrics(file, text, language) : "",
      ].filter(Boolean).join(" · ");
      button.append(summary);
      button.addEventListener("click", () => {
        this.#selectedId = file.id;
        this.#fileActionStatus = "";
        this.#render(false);
        this.#detailHeading.focus();
      });
      row.append(button);
      return row;
    }));
    if (focusedId) this.#focusRow(focusedId);
    this.#previousFiles.textContent = text.previousFiles;
    this.#previousFiles.hidden = this.#fileCursors.length <= 1;
    this.#previousFiles.disabled = activityOperation;
    this.#nextFiles.textContent = text.nextFiles;
    this.#nextFiles.hidden = !this.#nextFileCursor;
    this.#nextFiles.disabled = activityOperation;
    this.#renderDetail(selected, text, language, editingDetails || filtering || bulkEditing || busy);
  }

  /** @param {GPXFile | undefined} file @param {typeof messages.en} text
   * @param {string} language @param {boolean} disabled */
  #renderDetail(file, text, language, disabled) {
    this.#detailContent.replaceChildren();
    this.#detailHeading.textContent = file?.name || file?.filename || text.activityDetail;
    this.#backButton.textContent = text.backToActivities;
    this.#backButton.hidden = !this.#selectedId;
    this.#backButton.disabled = disabled;
    this.#detailContent.hidden = !this.#metadataForm.hidden || !this.#deleteForm.hidden;
    if (!file) {
      const message = document.createElement("p");
      message.className = "secondary";
      message.textContent = this.#filesAbort ? text.filesLoading : text.selectActivity;
      this.#detailContent.append(message);
      return;
    }
    const details = document.createElement("dl");
    details.className = "detail-data";
    /** @param {string} label @param {string} value @param {boolean} [wide] */
    const addDetail = (label, value, wide = false) => {
      const group = document.createElement("div");
      if (wide) group.className = "detail-labels";
      const term = document.createElement("dt");
      term.textContent = label;
      const description = document.createElement("dd");
      description.textContent = value;
      group.append(term, description);
      details.append(group);
    };
    addDetail(text.originalFilename, file.filename, true);
    addDetail(text.effectiveDate, file.effective_date ?? text.undated);
    addDetail(text.gpxDate, file.gpx_date ?? text.noGpxDate);
    addDetail(text.rating, file.rating ? file.rating + "/5" : text.unrated);
    if (file.favorite) addDetail(text.favorite, "✓");
    const emptyLabels = {category: text.noCategory, equipment: text.noEquipment, tag: text.noTag};
    for (const kind of classificationKinds) {
      const labels = file.labels?.[kind] ?? [];
      addDetail(text[kind], labels.length ? labels.join(", ") : emptyLabels[kind], true);
    }
    const actions = document.createElement("div");
    actions.className = "detail-actions";
    /** @param {string} action @param {string} title @param {() => void} run */
    const actionButton = (action, title, run) => {
      const button = this.#button(action, title);
      button.type = "button";
      button.disabled = disabled;
      button.addEventListener("click", run);
      actions.append(button);
      return button;
    };
    const edit = actionButton("edit", text.editMetadata, () => void this.#editMetadata(file, text));
    edit.dataset.editId = file.id;
    edit.className = "activity-primary";
    const download = actionButton("export", text.exportOriginal, () => void this.#runFileAction(file, "export"));
    download.setAttribute("aria-describedby", "gpx-export-warning");
    if (!file.metrics_ready) {
      actionButton("metrics", text.calculateMetrics, () => void this.#runFileAction(file, "metrics"));
    }
    const remove = actionButton("delete", text.deleteActivity, () => this.#confirmActivityDelete(file, text));
    remove.dataset.deleteId = file.id;
    remove.className = "danger";
    const warning = document.createElement("p");
    warning.className = "secondary";
    warning.id = "gpx-export-warning";
    warning.textContent = text.exportWarning;
    const metrics = document.createElement("p");
    metrics.hidden = !file.metrics_ready;
    if (file.metrics_ready) metrics.textContent = formatMetrics(file, text, language);
    this.#detailContent.append(details, metrics, actions, warning);
  }

  #render(rebuild = true) {
    const language = this.#hass?.language.toLowerCase().split("-")[0] === "fi" ? "fi" : "en";
    const text = messages[language];
    this.#renderFiles(text, language);
    this.#message.lang = language;
    const unlocked = this.#state === "unlocked" && this.#transportPermitted();
    const showVaultCard = this.#state === "locked" || this.#state === "uninitialized";
    const vaultCard = this.#vaultHeading.parentElement;
    if (showVaultCard) vaultCard?.setAttribute("aria-labelledby", this.#vaultHeading.id);
    else vaultCard?.removeAttribute("aria-labelledby");
    vaultCard?.querySelector(".vault-icon")?.toggleAttribute("hidden", !showVaultCard);
    this.#vaultHeading.hidden = !showVaultCard;
    this.#vaultHeading.lang = language;
    this.#vaultHeading.textContent = this.#state === "locked" ? text.lockedHeading : text.create;
    this.#message.classList.toggle("quiet", unlocked);
    if (!unlocked) this.#clearImports();
    const previewing = this.#batchMode === "preview";
    const importStatus = this.#uploadAbort
      ? (previewing ? text.previewingGPX : text.importingGPX)
      : this.#importResults.length ? (previewing ? text.previewComplete : text.importComplete) : "";
    this.#message.textContent = importStatus || text[this.#state];
    this.#importMessage.textContent = importStatus;
    this.#importMessage.hidden = !importStatus;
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
    this.#settingsControls.disabled = this.#pending;
    this.#importControls.disabled = this.#pending;
    this.#policy.disabled = this.#pending;
    if (!rebuild) return;
    this.#controls.replaceChildren();
    this.#settingsControls.replaceChildren();
    this.#importControls.replaceChildren();
    this.#policy.lang = language;
    const available = this.#state !== "loading" && this.#state !== "unavailable";
    const permitted = this.#transportPermitted();
    const policyHost = unlocked
      ? this.#settingsArea.querySelector(".settings-policy")
      : this.#lockPanel.querySelector(".gate-policy");
    policyHost?.append(this.#policy);
    this.#renderTransport(text, available);
    this.#lockPanel.hidden = unlocked;
    this.#form.hidden = unlocked || !available || !permitted;
    if (!available || !permitted) {
      if (available && this.#policy.hidden) {
        this.#errorMessage.hidden = false;
        this.#errorMessage.textContent = text.secure_transport;
      }
      return;
    }
    if (unlocked) {
      this.#renderVaultSettings(text);
      this.#renderImportForm(text);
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

  /** @param {typeof messages.en} text */
  #renderVaultSettings(text) {
    const select = document.createElement("select");
    select.name = "idle";
    for (const [minutes, name] of [
      [5, text.five], [15, text.fifteen], [30, text.thirty],
      [1440, text.day], [10080, text.week], [43200, text.month], [0, text.never],
    ]) {
      const selected = minutes === this.#idleMinutes;
      select.add(new Option(String(name), String(minutes), selected, selected));
    }
    const hint = document.createElement("small");
    hint.id = "idle-policy-help";
    hint.textContent = text.idleHelp;
    select.setAttribute("aria-describedby", hint.id);
    addField(this.#settingsControls, text.idle, select);
    this.#settingsControls.append(hint, this.#button("set_idle", text.save));
  }

  /** @param {typeof messages.en} text */
  #renderImportForm(text) {
    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.name = "gpx";
    fileInput.accept = ".gpx";
    fileInput.multiple = true;
    fileInput.disabled = Boolean(this.#uploadAbort);
    fileInput.setAttribute("aria-describedby", "gpx-help");
    addField(this.#importControls, text.gpxFile, fileInput);
    const fileHelp = document.createElement("small");
    fileHelp.id = "gpx-help";
    fileHelp.textContent = text.gpxHelp;
    const selectionError = document.createElement("p");
    selectionError.id = "gpx-selection-error";
    selectionError.className = "gpx-selection-error";
    selectionError.setAttribute("role", "alert");
    selectionError.textContent = text.import_batch_too_large;
    selectionError.hidden = true;
    const previewButton = this.#button("preview_gpx", text.previewGPX);
    previewButton.disabled = true;
    previewButton.classList.add("activity-primary");
    const clearButton = this.#button("clear_gpx", text.clearGPXSelection);
    clearButton.type = "button";
    clearButton.disabled = Boolean(this.#uploadAbort) || !this.#importResults.length;
    const updateSelection = () => {
      this.#clearImports();
      this.#error = "";
      const count = fileInput.files?.length ?? 0;
      const tooMany = count > MAX_BATCH_FILES;
      selectionError.hidden = !tooMany;
      fileInput.setAttribute("aria-invalid", String(tooMany));
      fileInput.setAttribute("aria-describedby", tooMany
        ? "gpx-help gpx-selection-error" : "gpx-help");
      previewButton.disabled = !count || tooMany;
      clearButton.disabled = !count;
      this.#render(false);
    };
    fileInput.addEventListener("change", updateSelection);
    clearButton.addEventListener("click", () => {
      fileInput.value = "";
      updateSelection();
      fileInput.focus();
    });
    const actions = document.createElement("div");
    actions.className = "gpx-selection-actions";
    actions.append(previewButton, clearButton);
    this.#importControls.append(fileHelp, selectionError, actions);
  }

  /** @param {typeof messages.en} text @param {boolean} available */
  #renderTransport(text, available) {
    this.#policy.replaceChildren();
    const local = this.#transport === "local_http";
    this.#policy.hidden = !available || (!local && !this.#localHttpEnabled);
    if (this.#policy.hidden) return;

    if (!this.#localHttpEnabled) {
      const warning = document.createElement("p");
      warning.textContent = text.localHttpWarning;
      this.#policy.append(warning);
    }

    if (this.#state === "uninitialized") {
      const consent = this.#localHttpConsent(text);
      const checkbox = /** @type {HTMLInputElement} */ (consent.querySelector("input"));
      checkbox.checked = this.#setupLocalHttp;
      checkbox.addEventListener("change", () => {
        this.#setupLocalHttp = checkbox.checked;
        this.#render();
        this.#policy.querySelector("input")?.focus();
      });
      this.#policy.append(consent);
      return;
    }

    const toggle = this.#button("set_local_http", text.localHttpAccess);
    toggle.type = "button";
    toggle.className = "transport-switch";
    toggle.setAttribute("role", "switch");
    toggle.setAttribute("aria-checked", String(this.#localHttpEnabled));
    const track = document.createElement("span");
    track.className = "transport-switch-track";
    track.setAttribute("aria-hidden", "true");
    toggle.append(track);
    if (!this.#localHttpEnabled) {
      const consent = this.#localHttpConsent(text);
      const checkbox = /** @type {HTMLInputElement} */ (consent.querySelector("input"));
      toggle.disabled = true;
      checkbox.addEventListener("change", () => { toggle.disabled = !checkbox.checked; });
      this.#policy.append(consent);
    }
    toggle.addEventListener("click", () => {
      void this.#load({ action: "set_local_http", allow_local_http: !this.#localHttpEnabled });
    });
    this.#policy.append(toggle);
  }

  /** @param {typeof messages.en} text */
  #localHttpConsent(text) {
    const consent = document.createElement("label");
    consent.className = "consent";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    consent.append(checkbox, text.allowLocalHttp);
    return consent;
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
