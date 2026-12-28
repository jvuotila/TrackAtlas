# TrackAtlas activity import plan

Bring GPX, TCX, and later FIT recordings into the same activity library. Let
users choose a category and Valhalla profile during import. Show the available
measurements in activity details, including for recordings without a GPS route.

Build on the existing GPX preview, encrypted vault, and local Valhalla
integration. The [roadmap](ROADMAP.md) places TCX and FIT in the same import
pipeline. The [security requirements](SECURITY_ARCHITECTURE.md) apply to the
new file types and their measurements.

## 1. Dedicated road matching view

- Move matching runs to a **Road matching** view. Open it from a route icon
  in the map toolbar with a tooltip and accessible name. Show the icon only
  while the vault is unlocked and TrackAtlas detects an installed local
  Valhalla integration. If the detected service is temporarily unavailable,
  show the error in the view and retain the user's selections.
- Keep the **Local road matching** section, the **Set up road matching**
  instructions, and the **Show road-matched routes** option in their current
  locations in Integration settings. Move only the run controls below the
  display option to the new view. These include the travel profile, run
  button, run instructions, and status counts. Remove the divider below the
  display option.
- Update the settings description. Use the existing localized name of the
  display option. Suggested English and Finnish wording for the description
  is below. Translate it in every supported locale as part of implementation.

  > **English**
  >
  > Match routes from the Road matching view in the map toolbar. The display
  > option shows accepted matches in both map modes. Uncertain and off-road
  > sections follow the recorded route. The original GPX stays unchanged.

  > **Finnish**
  >
  > Kohdista reittejä kartan työkalurivin Reittien kohdistus -näkymässä.
  > Näyttövalinta näyttää hyväksytyt kohdistukset molemmissa karttatiloissa.
  > Epävarmat ja teiden ulkopuoliset osuudet näkyvät alkuperäisen reitin
  > mukaisina. Alkuperäinen GPX säilyy muuttumattomana.

- List unmatched activities with an eligible GPS route. Provide search,
  category filtering, and selection of all rows or individual rows. Users
  can assign one profile to all selected activities or change it per row.
- Store **No profile selected**, **Driving**, **Motorcycling**, **Cycling**,
  or **Do not match** on each activity. The import action **Match after
  import** or **Match later** controls when matching runs.
- **Do not match** saves the exclusion immediately and removes the activity
  from the list without running Valhalla. Users can reverse it in activity
  details. **No profile selected** keeps the activity in the list until a
  profile is chosen. Changing a category leaves the assigned profile in place.
- Before a run, show the number of activities per profile. Process mixed
  profiles in sequence as part of the same start action. Skip activities without a profile. Show progress
  and which activities matched, were rejected, or remain unfinished. Use
  the same start action to retry rejected routes still in the selection.
- Check eligibility on the server before calling Valhalla and again before
  saving the result. A profile change, an exclusion, or a vault lock during
  a request prevents its stale result from taking effect. Excluded activities
  and activities without a route are ineligible for Valhalla.
- Migrate existing unmatched activities to **No profile selected**. The
  former global preference does not assign a profile to them. Keep accepted
  matches and their current display behavior. Users choose a profile to run
  a new match. If it fails, keep displaying the recorded or previously
  accepted route.

**Acceptance criteria.** A mixed test vault supports separate, sequential
runs with the correct profiles. Direct API requests also reject excluded
activities and activities without a profile. Verify that setup and display
controls still work in settings and that the run controls are available in
the new view. Check toolbar icon visibility, vault migration, locking, and
profile changes during a request.

## 2. Shared GPX and TCX import

- Reuse the import preview. Show the source format, detected activities,
  suggested sport where available, available measurements, and whether a
  GPS route is present. Provide batch choices and per-activity overrides.
- Offer an existing category, a new category, or no category. Use the TCX
  sport field to suggest an existing category when the mapping is clear.
  Confirm the category assignment and creation before saving.
- Offer a profile choice and default to **Match later**. When the user
  chooses **Match after import**, show the number of routes and their
  profiles before confirmation. Group mixed profiles into separate runs.
  Commit the imported activities before calling Valhalla so an outage
  cannot undo a successful import.
- Add a TCX activity reader that shares the GPX activity model. Handle
  multiple activities per TCX file, laps, track segments, and indoor
  activities without GPS. Explain when the file contains a planned workout
  or course that the activity importer cannot handle.
- Store original files unchanged in the encrypted vault and let users
  download them in their source formats. Validate file contents,
  timestamps, coordinates, and size limits on the server. Reuse the
  existing XML safeguards. Previewing leaves categories and persisted
  files untouched.

**Acceptance criteria.** Existing GPX behavior works. Mixed GPX and TCX
batches and TCX files containing multiple activities can be previewed and
imported. An indoor activity appears in the library without a map route.
An unavailable Valhalla service leaves imported activities usable.

## 3. Measurements in activity details

- Use shared measurement fields and units. Record whether each value came
  from the device or export file or was calculated by TrackAtlas. Keep
  missing values unknown, and leave gaps visible in charts.
- Show available summaries and laps, plus charts for heart rate, cadence,
  power, speed, and elevation. Show temperature where the source includes
  a recognized field. Selecting a chart point shows its location on the
  map when coordinates are available.
- Keep the filtered GPS top speed. Show any top speed reported by the
  source as a separate value with its source identified. Apply the
  existing top-speed display limit to both values and allow the user to
  reveal them in activity details.

**Acceptance criteria.** A TCX with partial sensor data and an indoor
activity without GPS show the measurements each recording supplies. Verify
chart and lap-table use on mobile and desktop, and check existing GPX details.

## 4. FIT import and additional data for existing activities

- Add FIT activity files to the same preview and activity model. Choose a
  maintained reader after checking the license and Home Assistant
  compatibility. Read supported laps, sports, measurements, and timer events.
- Detect exact duplicates. For possible matches across formats, show
  suggestions in the preview using evidence such as start time, duration,
  distance, and route when available. Users can import a separate activity,
  skip the file, or attach it and its measurements to an existing activity.
- When adding a source, preserve all original files, notes, categories,
  equipment, tags, and road matches. Before implementing this step, define
  how overlapping measurements are resolved and how the source is shown.

**Acceptance criteria.** FIT, TCX, and GPX exports of the same synthetic
activity can be imported without creating accidental duplicates or
overwriting previously saved data.

## Validation for every phase

Use synthetic test files. Cover applicable vault migrations and restore,
authorization, locking, and malformed or oversized inputs. Verify that
original files and derived measurements stay in the encrypted vault and
that road-matched geometry never changes how recorded measurements are
calculated. Check the UI on mobile and desktop. Validate the Valhalla
workflow in a running Home Assistant test environment.

Add or update every affected UI string in all supported JSON locale files
under `custom_components/trackatlas/frontend/locales/`. This includes
instructions, buttons, status messages, errors, empty states, tooltips,
and accessible names. The current locale files cover Danish, German,
Greek, English, Spanish, Estonian, Finnish, French, Italian, Norwegian
Bokmål, Polish, and Swedish. Check key and placeholder parity across the
locale files and verify that the changed views use the selected language
without falling back to English.

For HAOS acceptance, import a Garmin FIT ZIP and a mixed GPX/TCX/FIT
archive. Check both direct import and attachment to a suggested activity.
After restarting and unlocking the vault, download the originals and verify
that the activity's classifications and accepted road matches were retained.
Check active calories, moving time, the chart clock, and the reported speed
display limit. With Valhalla installed, start a batch with mixed profiles
and confirm that explicitly excluded activities stay out of subsequent runs.
Repeat import with Valhalla unavailable.

Start with phase 1 for existing GPX activities. Consider KML, KMZ, and
GeoJSON later if there is a need to import map data.
