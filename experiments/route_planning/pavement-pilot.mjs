// Local, non-production display of reported work schedules, not current road condition.
export const pavementKinds = {
  roads: { family: "paallystystyot_tiet", filename: "maanteiden-paallystystyot", title: "Maanteiden päällystystyöt", color: "#9333ea", dark: "#c084fc" },
  cycling: { family: "paallystystyot_kavelyn_ja_pyorailyn_vaylat", filename: "kavely-pyoraily-paallystystyot", title: "Kävely- ja pyöräilyväylien päällystystyöt", color: "#007d80", dark: "#2dd4bf" },
  gravel: { family: "paallystetty_tie_soratieksi", filename: "paallystetty-tie-soratieksi", title: "Päällystetyn tien parantaminen soratieksi", color: "#c02667", dark: "#fb7185" },
};
export const pavementEndpoint = "https://avoinapi.vaylapilvi.fi/vaylatiedot/ows";
export const pavementLicense = "https://creativecommons.org/licenses/by/4.0/";
export const maxPavementBytes = 32 * 1024 * 1024;
const maxFeatures = 30000;
const maxPositions = 500000;
const numericFields = ["fid", "tienumero", "ajorata", "aosa", "aet", "losa", "let"];
const textFields = ["nimi", "kaista", "kaistapituus", "kohteen_aloitus", "paallystys_valmis", "tiemerkinta_valmis", "kohde_valmis", "elinvoimakeskus_fi", "ely_fi", "maakunta_fi", "kunta_fi", "kohteen_aloitus_date", "paallystys_valmis_date", "tiemerkinta_valmis_date", "kohde_valmis_date", "aikataulu_paivitetty_viimeksi", "urakan_tunnus", "paallystetyomenetelma"];

export function validatePavementSourceRecord(record, kind, year) {
  const definition = pavementKinds[kind];
  if (!definition || record?.filename !== `${definition.filename}-${year}.geojson` ||
      record.title !== `${definition.title} ${year}` ||
      !new RegExp(`^hanketiedot:${definition.family}_[a-z0-9_]+$`).test(record.layer) ||
      !Number.isSafeInteger(record.features) || record.features <= 0 || record.features > maxFeatures ||
      !Number.isSafeInteger(record.bytes) || record.bytes <= 0 || record.bytes > maxPavementBytes ||
      !/^[a-f0-9]{64}$/.test(record.sha256)) {
    throw new Error(`Invalid pavement source record: ${kind}`);
  }
}

export function validatePavementPilot(data) {
  const pilot = data?.pilot;
  if (data?.type !== "FeatureCollection" || data.crs !== undefined || pilot?.schema !== 1 ||
      pilot.status !== "local-pilot-not-for-distribution" || pilot.source !== "Väylävirasto" ||
      pilot.endpoint !== pavementEndpoint || pilot.license !== pavementLicense ||
      typeof pilot.year !== "string" || !/^20\d{2}$/.test(pilot.year) || typeof pilot.retrieved_utc !== "string" ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(pilot.retrieved_utc) || !Number.isFinite(Date.parse(pilot.retrieved_utc)) || !Array.isArray(data.features) ||
      data.features.length > maxFeatures || !pilot.datasets || Object.keys(pilot.datasets).length !== 3) {
    throw new Error("Invalid pavement pilot metadata");
  }
  const counts = Object.fromEntries(Object.keys(pavementKinds).map(kind => [kind, 0]));
  for (const kind of Object.keys(pavementKinds)) validatePavementSourceRecord(pilot.datasets[kind], kind, pilot.year);
  const identifiers = new Set();
  let positions = 0;
  for (const feature of data.features) {
    const props = feature?.properties;
    const kind = props?.pilot_kind;
    const source = pilot.datasets[kind];
    const geometry = feature?.geometry;
    if (feature?.type !== "Feature" || !Object.hasOwn(pavementKinds, kind) ||
        typeof props.pilot_source_id !== "string" || props.pilot_source_id !== `${source.layer.split(":")[1]}.${props.fid}` ||
        feature.id !== `${kind}:${props.pilot_source_id}` || identifiers.has(feature.id) ||
        !Number.isSafeInteger(props.fid) || props.fid < 0 || !Number.isSafeInteger(props.tienumero) ||
        numericFields.some(key => props[key] !== null && props[key] !== undefined && (!Number.isSafeInteger(props[key]) || props[key] < 0)) ||
        textFields.some(key => props[key] !== null && props[key] !== undefined && (typeof props[key] !== "string" || props[key].length > 4096)) ||
        Object.keys(props).some(key => ![...numericFields, ...textFields, "pilot_kind", "pilot_source_id"].includes(key)) ||
        !["LineString", "MultiLineString"].includes(geometry?.type)) {
      throw new Error("Invalid or duplicated pavement feature");
    }
    const lines = geometry.type === "LineString" ? [geometry.coordinates] : geometry.coordinates;
    if (!Array.isArray(lines) || !lines.length) throw new Error("Empty pavement geometry");
    for (const line of lines) {
      if (!Array.isArray(line) || line.length < 2) throw new Error("Invalid pavement line");
      for (const point of line) {
        if (++positions > maxPositions || !Array.isArray(point) || point.length !== 2 || !point.every(Number.isFinite) ||
            point[0] < 18 || point[0] > 33 || point[1] < 59 || point[1] > 71) throw new Error("Invalid or oversized Finnish WGS84 geometry");
      }
    }
    identifiers.add(feature.id);
    counts[kind]++;
  }
  if (Object.keys(counts).some(kind => counts[kind] !== pilot.datasets[kind].features)) throw new Error("Pavement feature counts do not match manifest");
  return data;
}

export function pavementLayerId(kind) { return `pavement-pilot-${kind}`; }

export function addPavementStyle(style, data, dark, selected) {
  if (!data) return style;
  style.sources["pavement-pilot"] = { type: "geojson", data: {type: "FeatureCollection", features: data.features},
    attribution: "Väylävirasto · CC BY 4.0 · " + data.pilot.year };
  // Offset dashed marks from the road centerline so the original road and
  // condition styling remain available. No status is encoded by color.
  const layers = Object.entries(pavementKinds).map(([kind, definition]) => ({
    id: pavementLayerId(kind), type: "line", source: "pavement-pilot",
    filter: ["==", ["get", "pilot_kind"], kind],
    layout: { visibility: selected.includes(kind) ? "visible" : "none", "line-join": "round" },
    paint: { "line-color": dark ? definition.dark : definition.color, "line-dasharray": [3, 2],
      "line-width": ["interpolate", ["linear"], ["zoom"], 4, 1.5, 10, 3, 16, 5],
      "line-offset": ["interpolate", ["linear"], ["zoom"], 8, 0, 12, 4, 16, 7] },
  }));
  const labelIndex = style.layers.findIndex(layer => layer.type === "symbol");
  style.layers.splice(labelIndex < 0 ? style.layers.length : labelIndex, 0, ...layers);
  return style;
}

const translations = {
  fi: {
    kinds: ["Maanteiden päällystystyöt", "Kävely- ja pyöräilyväylien päällystystyöt", "Päällystetyn tien muuttaminen soratieksi"],
    note: "Paikallinen pilotti: lähteen ilmoittamat aikataulut eivät todista työn valmistumista, tien kuntoa tai kulkukelpoisuutta.",
    labels: ["Hankkeen nimi", "Lähdeaineiston vuosi", "Ilmoitettu aloitus", "Ilmoitettu päällystyksen valmistuminen", "Ilmoitettu tiemerkinnän valmistuminen", "Ilmoitettu kohteen valmistuminen", "Urakan tunnus", "Elinvoimakeskus", "ELY-keskus", "Maakunta", "Kunta", "Tie", "Ajorata", "Tien alkuosa", "Alkuetäisyys (m)", "Tien loppuosa", "Loppuetäisyys (m)", "Kaista", "Kaistapituus (m)", "Lähteen viimeisin muokkaus", "Työmenetelmä", "Lähdetunniste", "Noudettu (UTC)", "Lähde"],
  },
  sv: {
    kinds: ["Beläggningsarbeten på landsvägar", "Beläggningsarbeten på gång- och cykelvägar", "Omvandling av belagd väg till grusväg"],
    note: "Lokal pilot: rapporterade tidplaner bekräftar inte slutfört arbete, vägens skick eller framkomlighet.",
    labels: ["Projektnamn", "Källmaterialets år", "Rapporterad start", "Rapporterat slutdatum för beläggning", "Rapporterat slutdatum för vägmarkering", "Rapporterat slutdatum för objektet", "Entreprenad-ID", "Livskraftscentral", "NTM-central", "Landskap", "Kommun", "Väg", "Körbana", "Startdel", "Startavstånd (m)", "Slutdel", "Slutavstånd (m)", "Körfält", "Körfältslängd (m)", "Senaste källändring", "Arbetsmetod", "Käll-ID", "Hämtad (UTC)", "Källa"],
  },
  en: {
    kinds: ["Road paving works", "Walking and cycling paving works", "Paved road conversion to gravel"],
    note: "Local pilot: reported schedules do not establish completed work, road condition or access.",
    labels: ["Project name", "Source collection year", "Reported start", "Reported paving completion", "Reported marking completion", "Reported project completion", "Contract ID", "Regional authority", "ELY authority", "Region", "Municipality", "Road", "Carriageway", "Start section", "Start distance (m)", "End section", "End distance (m)", "Lane", "Lane length (m)", "Last source edit", "Work method", "Source ID", "Retrieved (UTC)", "Source"],
  },
};
export function pavementText(language) { return Object.hasOwn(translations, language) ? translations[language] : translations.en; }

export function pavementDetailRows(feature, pilot, language) {
  const p = feature.properties;
  const values = [p.nimi, pilot.year, p.kohteen_aloitus ?? p.kohteen_aloitus_date, p.paallystys_valmis ?? p.paallystys_valmis_date,
    p.tiemerkinta_valmis ?? p.tiemerkinta_valmis_date, p.kohde_valmis ?? p.kohde_valmis_date, p.urakan_tunnus, p.elinvoimakeskus_fi,
    p.ely_fi, p.maakunta_fi, p.kunta_fi, p.tienumero, p.ajorata, p.aosa, p.aet, p.losa, p.let, p.kaista, p.kaistapituus,
    p.aikataulu_paivitetty_viimeksi, p.paallystetyomenetelma, p.pilot_source_id, pilot.retrieved_utc, "Väylävirasto · CC BY 4.0"];
  return pavementText(language).labels.map((label, index) => [label, values[index]])
    .filter(([, value]) => value !== null && value !== undefined && value !== "");
}

export function appendPavementDetails(target, hits, data, language) {
  const text = pavementText(language);
  const features = new Map(data.features.map(feature => [feature.id, feature]));
  const note = document.createElement("p");
  note.textContent = text.note;
  target.className = "barrier-pilot-details";
  target.append(note);
  for (const id of new Set(hits.map(hit => `${hit.properties.pilot_kind}:${hit.properties.pilot_source_id}`))) {
    const feature = features.get(id);
    if (!feature) continue;
    const heading = document.createElement("strong");
    heading.textContent = text.kinds[Object.keys(pavementKinds).indexOf(feature.properties.pilot_kind)];
    target.append(heading);
    for (const [label, value] of pavementDetailRows(feature, data.pilot, language)) {
      const row = document.createElement("div");
      row.textContent = `${label}: ${value}`;
      target.append(row);
    }
  }
}
