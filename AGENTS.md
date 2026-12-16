# AGENTS.md

# TrackAtlas Development Guidelines

TrackAtlas is a privacy-first Home Assistant custom integration
for importing, storing, visualizing, and exploring personal
activity and location history through interactive maps,
heatmaps, and statistics.

The primary goal is to produce reliable, secure, readable,
and maintainable software that human developers can easily
understand, debug, and extend.

TrackAtlas handles sensitive personal location history.
Privacy and security are fundamental architectural
requirements, not optional features.

Code must be written for human maintainers, not just for
execution or to satisfy automated tests.

Always prioritize clarity, simplicity, security, and
consistency over cleverness, brevity, or unnecessary abstraction.

---

## 1. Core Principles

Follow these principles when writing or modifying code:

- Prioritize readability over cleverness.
- Prefer simple, explicit solutions.
- Follow existing project conventions.
- Avoid unnecessary abstractions and indirection.
- Avoid overengineering and speculative generalization.
- Use descriptive and meaningful names.
- Keep functions focused on a clear responsibility.
- Prefer straightforward control flow.
- Minimize nesting using early returns where appropriate.
- Avoid unnecessary dependencies.
- Do not introduce design patterns without a clear benefit.
- Do not optimize for fewer lines of code.
- Avoid premature optimization.
- Keep related logic together when it improves readability.

The simplest secure solution that correctly solves the
problem is usually the preferred solution.

### TrackAtlas Principles

The following principles are mandatory:

- Privacy by design.
- Encryption by default.
- Secure by default.
- Local-first architecture.
- Activity-agnostic design.
- Immutable original track data.
- Editable user-managed metadata.
- Mobile-first user experience.
- Responsive desktop and tablet layouts.
- Comprehensive and meaningful testing.
- User ownership and control of personal data.
- Human-readable and maintainable code.
- No telemetry or user tracking.

Security and privacy requirements must never be weakened
to simplify implementation or improve development speed.

---

## 2. Human Readability

Code must be understandable without requiring AI-generated
explanations.

### Naming

- Use descriptive variable, function, class, and method names.
- Names should communicate intent rather than implementation details.
- Avoid abbreviations unless they are widely understood.
- Avoid single-letter variables except for trivial loop indices
  or established mathematical notation.
- Use consistent terminology throughout the project.
- Prefer domain-specific terminology when it improves clarity.

### Functions and Methods

- Each function should have a clear purpose.
- Keep functions reasonably small, but do not split them
  into trivial helper functions unnecessarily.
- Avoid functions that merely forward arguments without
  adding meaningful behavior.
- Prefer explicit control flow over clever expressions.
- Avoid deeply nested conditions.
- Use early returns when they simplify the logic.
- Use meaningful intermediate variables for complex calculations.

### Comments

- Comments should explain WHY something is done.
- Avoid comments that merely repeat what the code does.
- Document non-obvious behavior, constraints, and workarounds.
- Explain complex calculations and geospatial algorithms.
- Document important security-related decisions.
- Remove outdated comments when modifying code.
- Use docstrings for public interfaces and complex behavior.

### Complexity

- Avoid unnecessary layers of abstraction.
- Do not create helper classes for simple operations.
- Do not introduce interfaces or base classes without a real need.
- Avoid generic frameworks for problems with a narrow scope.
- Prefer direct implementations when they are easier to maintain.

A developer should be able to follow the main execution
path without constantly navigating between functions or files.

---

## 3. Python Guidelines

Follow modern Python conventions and Home Assistant
development practices.

### General

- Follow PEP 8 and existing project formatting conventions.
- Use type hints for functions, methods, and public interfaces.
- Prefer clear and explicit Python constructs.
- Use standard library functionality when appropriate.
- Avoid unnecessary third-party dependencies.
- Avoid overly compact comprehensions when loops are clearer.
- Avoid deeply nested conditional expressions.
- Use constants for meaningful repeated values.
- Prefer pathlib for filesystem operations when appropriate.
- Use the Python version supported by the targeted
  Home Assistant versions.

### Async Programming

Home Assistant is built around asyncio.

- Use async/await correctly.
- Never block the Home Assistant event loop.
- Use Home Assistant executor helpers for blocking operations.
- Perform blocking database, filesystem, cryptographic,
  GPX parsing, and geospatial operations outside the event loop.
- Avoid unnecessary background tasks.
- Handle task cancellation correctly.
- Do not introduce concurrency without a clear reason.
- Follow existing Home Assistant patterns for scheduling tasks.
- Ensure background tasks are stopped during integration unload.

### Error Handling

- Catch specific exceptions whenever possible.
- Do not silently suppress errors.
- Avoid broad exception handlers unless justified.
- Do not use exceptions for normal control flow.
- Provide meaningful and actionable error messages.
- Log errors at appropriate severity levels.
- Never hide programming errors behind fallback values.
- Do not expose sensitive information in error messages.

Security-related failures must fail safely.

Never fall back to unencrypted storage because encryption,
authentication, or key management has failed.

### Defensive Programming

Avoid unnecessary defensive programming.

- Do not add redundant None checks.
- Do not validate values already guaranteed by a trusted interface.
- Do not introduce speculative fallback behavior.
- Validate external and untrusted data at appropriate boundaries.
- Handle realistic failure scenarios explicitly.
- Do not confuse necessary security validation with
  unnecessary defensive programming.

---

## 4. Home Assistant Integration Guidelines

Follow Home Assistant architecture and integration conventions.

### Architecture

- Use the integration domain `trackatlas`.
- Follow the established structure of the integration.
- Use Home Assistant APIs instead of reinventing functionality.
- Keep integration setup and teardown logic clear.
- Separate entity behavior from API communication when appropriate.
- Avoid unnecessary service layers.
- Do not introduce architectural changes without justification.
- Prefer supported and documented Home Assistant APIs.
- Avoid monkey patching Home Assistant internals.
- Do not rely on undocumented frontend behavior for
  essential functionality.

The integration should support installation as a Home Assistant
custom integration and be structured for HACS compatibility.

### Entities

- Follow Home Assistant entity lifecycle conventions.
- Use appropriate entity properties and methods.
- Avoid unnecessary state updates.
- Use coordinators when they provide meaningful benefits.
- Do not create coordinators for functionality that does not need them.
- Maintain stable unique IDs.
- Preserve entity registry compatibility.
- Avoid unnecessary changes to existing entity identifiers.
- Use appropriate device classes, state classes, and units.
- Do not expose sensitive route or location history through entities.

### Data Updates

- Avoid redundant API requests.
- Respect configured update intervals.
- Use DataUpdateCoordinator when appropriate.
- Handle unavailable external services gracefully.
- Avoid blocking operations.
- Do not introduce unnecessary polling.
- Refresh affected statistics when activity metadata changes.
- Ensure deleted activities are removed from relevant
  statistics and visualizations.

### Configuration

- Follow Home Assistant config flow conventions.
- Prefer UI-based configuration.
- Prefer existing configuration patterns.
- Avoid duplicate configuration logic.
- Preserve backward compatibility when reasonable.
- Do not introduce breaking configuration changes unnecessarily.
- Keep configuration understandable to non-technical users.
- Never persist raw database encryption keys or database
  passphrases in ordinary Home Assistant configuration entries.

### Lifecycle

- Handle setup, reload, unload, and removal correctly.
- Close database connections when no longer needed.
- Clean up tasks, timers, subscriptions, and listeners.
- Release map and frontend resources appropriately.
- Do not leave orphaned background processes.
- Do not silently delete user activity data when unloading
  or disabling the integration.

### Logging

- Use Python logging conventions.
- Prefer meaningful and actionable log messages.
- Avoid excessive debug logging.
- Never log credentials, tokens, encryption keys, or sensitive data.
- Avoid logging the same error repeatedly without benefit.
- Follow the privacy and security requirements in this document
  at every logging level.

---

## 5. JavaScript and TypeScript Guidelines

Frontend code must prioritize clarity, maintainability,
and predictable behavior.

### General

- Use modern syntax supported by the target environment.
- Prefer const over let when reassignment is unnecessary.
- Avoid var.
- Use descriptive names.
- Prefer strict equality.
- Avoid unnecessary type coercion.
- Avoid deeply nested callbacks.
- Prefer async/await over complicated promise chains.
- Avoid unnecessary dependencies.
- Use meaningful types when working with TypeScript.
- Avoid unnecessary use of the any type.
- Do not introduce a frontend framework without justification.

### Functions

- Keep functions focused and understandable.
- Avoid unnecessarily compact arrow functions.
- Do not combine unrelated operations into one expression.
- Prefer explicit conditions when they improve readability.
- Avoid unnecessary helper functions.

### State Management

- Keep state management simple.
- Avoid duplicating state unnecessarily.
- Make state changes predictable.
- Avoid hidden side effects.
- Keep UI updates understandable.
- Do not keep sensitive location data in frontend state
  longer than necessary.
- Clear sensitive frontend state when the database is locked.

### DOM and Events

- Use standard browser APIs when appropriate.
- Avoid unnecessary DOM manipulation.
- Register and remove event listeners correctly.
- Avoid memory leaks.
- Prefer clear event handling logic.
- Render user-provided metadata safely.
- Never inject untrusted user content as executable HTML.

---

## 6. HTML, CSS, and UI Guidelines

HTML should be semantic, accessible, and easy to maintain.

- Use semantic HTML elements.
- Keep markup readable and consistently formatted.
- Avoid unnecessary wrapper elements.
- Avoid excessive nesting.
- Separate structure, styling, and behavior when practical.
- Use meaningful element names and attributes.
- Follow accessibility best practices.
- Avoid inline JavaScript event handlers.
- Avoid duplicating markup unnecessarily.
- Prefer reusable styling conventions over duplicated CSS.
- Use Home Assistant theme variables where appropriate.

### Home Assistant Frontend

When working with Home Assistant frontend components:

- Follow existing frontend conventions.
- Use supported Home Assistant frontend APIs.
- Avoid relying on undocumented internal behavior.
- Preserve compatibility with supported Home Assistant versions.
- Keep component rendering logic understandable.
- Avoid unnecessary re-rendering.
- Clean up resources and event listeners appropriately.
- Support Home Assistant light and dark themes.
- Keep the visual appearance consistent with Home Assistant.

Do not modify or patch the native Home Assistant Map Dashboard
unless a supported extension mechanism exists.

Prefer a maintainable custom panel when native extension points
are insufficient for TrackAtlas requirements.

---

## 7. Mobile-First and Responsive Design

Mobile usability is a first-class requirement.

Do not design the application exclusively for desktop and
attempt to adapt it to mobile devices afterwards.

All core workflows must be usable on both mobile and desktop.

### Required Mobile Workflows

Users must be able to perform the following on a phone:

- Browse and search activities.
- View activity details.
- View individual tracks.
- View heatmaps.
- Configure and apply map filters.
- Import supported activity files.
- Edit activity metadata.
- Assign categories, equipment, and tags.
- Add ratings and notes.
- Manage categories and equipment.
- View relevant statistics.
- Lock and unlock the encrypted database.
- Access integration settings.

Platform-specific limitations must be documented and
must not be silently ignored.

### Touch Interaction

- Support touch-based map navigation.
- Support pinch-to-zoom and panning.
- Use sufficiently large touch targets.
- Aim for touch targets of at least 44 x 44 CSS pixels.
- Avoid tightly grouped interactive controls.
- Do not rely on mouse hover for essential functionality.
- Do not require drag-and-drop as the only import mechanism.
- Provide a standard file picker for file uploads.
- Ensure dialogs and forms work with mobile keyboards.
- Prevent accidental destructive actions.

### Responsive Layouts

- Use responsive layouts rather than fixed-width designs.
- Avoid unnecessary horizontal page scrolling.
- Support portrait and landscape orientations.
- Support tablets and large desktop displays.
- Use available screen space effectively.
- Do not simply stretch mobile layouts across large displays.
- Adapt filter panels, navigation, dialogs, tables,
  and map controls to the available screen size.
- Keep the map usable when filters and other panels are open.
- Account for Home Assistant navigation and safe-area insets.

### Accessibility

- Support keyboard navigation.
- Provide visible focus indicators.
- Use descriptive labels for interactive controls.
- Provide accessible names for icon-only buttons.
- Maintain adequate color contrast.
- Do not communicate important information using color alone.
- Provide understandable loading, error, and empty states.
- Preserve focus correctly when opening or closing dialogs.
- Respect reduced-motion preferences where appropriate.
- Aim for WCAG 2.2 AA accessibility.

### Responsive Validation

Validate representative viewport sizes, including:

- 320 x 568
- 390 x 844
- 844 x 390
- 768 x 1024
- 1024 x 768
- 1440 x 900
- 1920 x 1080
- 2560 x 1440

Validate both light and dark themes.

Test compatibility with representative modern browsers
and the Home Assistant Companion App.

Browser viewport emulation is useful but does not replace
all real-device testing.

Do not claim real-device or Companion App compatibility
unless it has actually been verified.

---

## 8. Security and Privacy Requirements

TrackAtlas stores highly sensitive personal location history.

Location history may reveal a user's home address, routines,
travel patterns, frequently visited locations, and periods
during which the user is away from home.

Treat this information as sensitive throughout the entire
application lifecycle.

Privacy and security requirements apply to all features,
including prototypes, development implementations, migrations,
diagnostics, caches, exports, and future integrations.

### Sensitive Data

Sensitive data includes, but is not limited to:

- GPS coordinates.
- Original GPX and other activity files.
- Track geometry.
- Activity timestamps.
- Activity start and end locations.
- Activity names and notes.
- Ratings, categories, tags, and equipment associations.
- Personal activity statistics.
- Heatmap data.
- Derived geospatial data.
- Matched road segments and visited areas.
- User-created map markers.
- Personal attachments and photographs.
- External provider credentials and access tokens.
- Database encryption keys and passphrases.

Derived data must not be considered safe merely because
it does not contain the original activity file.

### Mandatory Encryption at Rest

All persisted sensitive user data must be encrypted.

- Encryption must be enabled by default.
- Encryption must not be optional.
- Do not provide an unencrypted database mode.
- Do not temporarily implement plaintext persistence with
  the intention of adding encryption later.
- Never fall back to plaintext storage.
- Encrypt original imported activity files.
- Encrypt user-managed metadata.
- Encrypt persisted derived statistics and spatial data.
- Protect database journals, write-ahead logs, and temporary files.
- Protect sensitive caches and migration artifacts.
- Protect backups containing sensitive TrackAtlas data.

The encryption mechanism must be established before
implementing persistent storage of real user activity data.

### Cryptographic Implementation

- Use established, maintained cryptographic libraries.
- Do not implement custom cryptographic algorithms.
- Use modern, reviewed encryption and key derivation mechanisms.
- Verify that encrypted data is protected against unauthorized
  modification where required by the chosen design.
- Use cryptographically secure randomness.
- Follow the selected library's documented security requirements.
- Never use fixed, hardcoded, or predictable encryption keys.
- Do not weaken cryptographic settings for convenience
  or performance without explicit security review.

Evaluate established encrypted database solutions,
such as SQLCipher.

Verify compatibility with the supported Home Assistant
environments and architectures before selecting a solution.

Do not assume that a library works on Home Assistant OS
merely because it works in a local development environment.

Document the selected encryption architecture and its
security properties before relying on it in production.

### Encryption Key Management

- Keep encryption keys separate from encrypted data.
- Never store raw encryption keys alongside the database.
- Never hardcode encryption keys, passwords, or secrets.
- Never commit keys or credentials to version control.
- Never include keys in diagnostics or error messages.
- Derive keys from passphrases using an appropriate,
  established password-based key derivation mechanism.
- Keep decrypted keys in memory only as long as necessary.
- Support secure database locking and unlocking.
- Default to requiring the user to unlock the database
  after Home Assistant restarts.
- Define and document the consequences of losing a key
  or forgetting a passphrase.

Automatic unlocking, if introduced, must be explicitly
enabled by the user and must use a documented secure
key-storage mechanism.

Do not present automatic unlocking as providing the same
protection against full-system theft as a manually
unlocked database.

Key rotation, password changes, and recovery mechanisms
must be deliberately designed and tested before being offered.

Do not invent an insecure recovery mechanism to recover
data without the required cryptographic credentials.

### Database Locking

When the encrypted database is locked:

- Do not expose activity data through APIs.
- Do not expose activity data through the frontend.
- Do not expose sensitive data through entities or events.
- Do not accept imports that require unavailable encrypted storage.
- Suspend external synchronization when secure storage
  is unavailable.
- Do not queue sensitive data in plaintext.
- Close applicable database connections.
- Clear decrypted application caches.
- Clear sensitive frontend state.
- Release cryptographic material from application-managed
  memory to the extent supported by the runtime.

Do not claim guaranteed memory erasure where the programming
language or runtime cannot provide such guarantees.

### Authentication and Authorization

- Use Home Assistant authentication mechanisms where appropriate.
- Verify authorization on the backend.
- Never rely on frontend visibility as access control.
- Restrict access to sensitive activity data by default.
- Verify ownership and permissions for individual resources.
- Protect all import, export, editing, and deletion endpoints.
- Prevent unauthorized access through guessed resource identifiers.
- Do not expose unauthenticated endpoints containing
  sensitive TrackAtlas data.
- Do not put credentials or sensitive data in URLs.

If multi-user functionality is introduced, activities must
remain private unless the owner explicitly shares them.

### Home Assistant Data Leakage

Sensitive activity data must not leak into:

- Home Assistant Recorder databases.
- Entity states or attributes.
- Home Assistant event payloads.
- Diagnostic exports.
- Debug logs.
- Error reports.
- Configuration entries.
- Unencrypted temporary files.
- Publicly accessible static directories.
- Persistent browser storage.
- Browser caches.
- Crash reports.
- Unprotected backup or migration files.

Do not expose exact activity timestamps or personal statistics
through entities merely because the data is not a GPS coordinate.

User-facing sensors must be deliberately designed with privacy
implications in mind.

Optional sensitive aggregate sensors should require explicit
user enablement.

### Frontend Security

- Treat all imported content and user metadata as untrusted input.
- Escape user-provided text appropriately.
- Prevent cross-site scripting.
- Prevent unauthorized cross-origin access.
- Do not persist decrypted activity data in localStorage,
  sessionStorage, or IndexedDB.
- Prevent sensitive API responses from being cached persistently.
- Never include secrets in frontend application bundles.
- Do not load unnecessary third-party scripts or analytics.

### Threat Model

Document the threats that the chosen architecture addresses.

Consider at least:

- Theft of database files.
- Theft of storage media.
- Unauthorized access to backups.
- Unauthorized Home Assistant users.
- Malicious activity files.
- Compromised external provider credentials.
- Sensitive information exposed through logs or diagnostics.
- Unintended disclosure through map services.
- Compromise of the running Home Assistant environment.

Be explicit about the limitations of encryption at rest.

An unlocked database cannot be assumed to be protected
against an attacker with full control of the running host.

Do not claim that encryption protects against threats
that the selected architecture does not actually address.

---

## 9. Local-First Architecture and External Services

TrackAtlas must remain usable without mandatory cloud services.

### Local Processing

- Process activity files locally.
- Calculate statistics locally.
- Generate heatmaps locally.
- Store personal activity history locally.
- Prefer local geospatial processing.
- Do not introduce telemetry or analytics.
- Do not require an external account for core functionality.
- Do not transmit personal data without explicit authorization.

### External Map Services

External map providers may receive geographic tile requests
that reveal the areas a user is viewing.

- Document which external map services are used.
- Document what information is sent to those services.
- Do not send activity geometry to map tile providers.
- Do not send personal metadata to map tile providers.
- Follow map provider attribution and usage requirements.
- Avoid unnecessary external map requests.
- Provide a path towards local or self-hosted map sources.
- Clearly communicate when external map access is required.

### External Activity Providers

Future providers may include:

- Garmin.
- Strava.
- Traccar.
- Other activity recording services.
- Generic authenticated import APIs.

External providers must be optional.

- Isolate provider-specific implementation details.
- Do not couple the core domain model to a specific provider.
- Store credentials and access tokens securely.
- Request only the permissions required by the feature.
- Respect provider rate limits.
- Respect provider data retention and deletion requirements.
- Verify current API terms before implementing a provider.
- Do not circumvent provider restrictions.
- Do not overwrite user-managed metadata during synchronization.
- Do not send data to external services without informed consent.

Provider synchronization must not compromise local data
integrity, privacy, or encryption requirements.

---

## 10. Activity-Agnostic Design

TrackAtlas must not be designed around a specific sport,
vehicle, hobby, or method of movement.

Users must be able to define their own activities,
categories, equipment, and tags.

Examples may include:

- Motorcycling.
- Mountain biking.
- Road cycling.
- Hiking.
- Running.
- Paddling.
- Sailing.
- Skiing.
- Driving.
- Walking.

These are examples, not mandatory built-in classifications.

Do not hardcode activity-specific behavior into the core
domain model unless a documented requirement explicitly
justifies it.

### Categories

- Categories must be user-defined.
- Users must be able to create, edit, and archive categories.
- Activities may belong to multiple categories.
- Category associations must remain editable after import.
- Categories may have user-defined names, colors, and icons.
- Categories must be available as filters.
- Archived categories must remain associated with historical
  activities unless explicitly removed.

### Equipment

- Equipment must be user-defined.
- Do not assume equipment is a vehicle.
- An activity may have multiple equipment associations.
- Equipment associations must remain editable after import.
- Equipment must be available as a map and statistics filter.
- Archived equipment must remain associated with historical
  activities unless explicitly removed.
- Equipment usage statistics must not cause activity totals
  to be counted multiple times.

### Tags

- Support user-defined tags.
- Tags must remain editable after import.
- Tags must be available for searching and filtering.
- Avoid hardcoded tag classifications.
- Keep tags distinct from categories and equipment.

Activities must remain valid even if no category,
equipment, or tag has been assigned.

---

## 11. Activity Data and Metadata

Separate original recorded activity data from
user-managed metadata and derived information.

### Immutable Original Track Data

Original recorded data must remain unchanged after import.

This includes:

- Original activity file content.
- Original GPS coordinates.
- Original recorded timestamps.
- Original recorded elevation values.
- Original recorded measurements.
- Original track segments.
- Original source information.

- Do not provide track geometry editing.
- Do not overwrite imported source files.
- Do not modify the original source data when editing metadata.
- Preserve original data when improving parsing algorithms.
- Preserve original data when recalculating statistics.
- Preserve original data when performing map matching.

Immutability prevents accidental or unauthorized modification.

It does not prevent an authorized user from deleting
an activity and its associated data.

### Editable Metadata

Users must be able to edit user-managed activity metadata
after an activity has been imported.

Editable metadata includes:

- Activity name.
- Description and notes.
- Rating.
- Categories.
- Equipment.
- Tags.
- Favorite status.
- Other explicitly user-managed properties.

Ratings must support values from one to five stars,
as well as an unrated state.

Do not treat an unrated activity as a one-star activity.

Activities must be editable regardless of their original
import source.

### Derived Data

Derived data may include:

- Distance.
- Duration.
- Moving time.
- Average speed.
- Elevation gain and loss.
- Heatmap geometry.
- Simplified track geometry.
- Matched road segments.
- Explored areas.
- Equipment usage statistics.

Derived data must be reproducible from original data and
relevant metadata where practical.

Derived data may be recalculated when algorithms change.

Do not present unavailable or unknown measurements as
zero unless zero is the correct value.

### Data Consistency

Metadata changes must automatically propagate to affected:

- Activity lists.
- Search results.
- Map filters.
- Heatmaps.
- Category statistics.
- Equipment statistics.
- Home Assistant entities.
- Other derived views.

Activity deletion must remove or invalidate affected
derived data and cached results.

Use transactions where multiple related database changes
must succeed or fail together.

---

## 12. Activity Import Architecture

The architecture must allow additional import sources
without requiring unnecessary changes to core functionality.

Start with the import sources required by the current
development milestone.

Do not implement speculative providers merely because
they may be needed in the future.

### Import Sources

Potential import sources include:

- Manual GPX upload.
- Bulk GPX import.
- FIT files.
- TCX files.
- Watched import directories.
- Garmin.
- Strava.
- Generic authenticated import APIs.

### Separation of Concerns

Keep the following responsibilities appropriately separated:

- Import source handling.
- File parsing.
- Input validation.
- Activity normalization.
- Duplicate detection.
- Encrypted persistence.
- Metadata management.
- Statistics calculation.
- Spatial processing.

Introduce shared interfaces only when they provide
a concrete maintainability or extensibility benefit.

### Input Validation

Treat all imported files as untrusted.

- Validate supported file formats.
- Validate file sizes and processing limits.
- Handle malformed and incomplete files safely.
- Validate geographic coordinate ranges.
- Handle missing timestamps.
- Handle missing elevation information.
- Handle multiple tracks and track segments.
- Handle invalid or inconsistent recorded values.
- Prevent XML external entity processing.
- Prevent XML entity expansion attacks.
- Prevent path traversal through uploaded filenames.
- Prevent uncontrolled resource consumption.
- Avoid trusting file extensions or MIME types alone.
- Provide meaningful errors without exposing sensitive data.

GPX files without timestamps must be handled explicitly.

Do not invent recorded timestamps or silently present
estimated values as original measurements.

### Duplicate Detection

- Prevent accidental duplicate imports.
- Prefer deterministic and explainable duplicate detection.
- Distinguish exact duplicates from potentially similar activities.
- Do not silently discard ambiguous matches.
- Preserve user-managed metadata during repeated imports.
- Ensure repeated synchronization does not create duplicates.
- Consider activities imported from multiple providers.

### Bulk Import

- Support efficient processing of multiple files.
- Provide understandable progress and results.
- Report individual file failures appropriately.
- Do not lose successfully imported activities because
  an unrelated file failed.
- Maintain database consistency.
- Do not block the Home Assistant event loop.
- Avoid unbounded memory consumption.
- Do not persist plaintext import staging files.

---

## 13. Map and Geospatial Guidelines

Maps are a core feature of TrackAtlas.

Map functionality must remain understandable,
responsive, maintainable, and privacy-conscious.

### Map Architecture

- Prefer established and maintained mapping libraries.
- Evaluate supported Home Assistant map extension points.
- Reuse Home Assistant functionality where appropriate.
- Avoid dependencies on private frontend implementation details.
- Document the selected mapping architecture.
- Keep activity data separate from base map data.
- Separate map presentation from geospatial business logic.
- Do not require a separate routing engine for basic
  activity visualization.

### Track Visualization

- Display imported activities on an interactive map.
- Preserve geographic accuracy within documented limits.
- Do not connect unrelated GPX track segments.
- Do not invent route geometry across recording gaps.
- Use appropriate coordinate systems.
- Document geometry simplification behavior.
- Keep original track data unchanged.

### Heatmaps

- Heatmaps must respect all active filters.
- Ensure imported or deleted activities update relevant heatmaps.
- Avoid misleading density calculations.
- Account for differences in GPS sampling frequency.
- Avoid treating stationary GPS points as repeated travel.
- Document the meaning of heatmap intensity.
- Keep rendering responsive with large activity histories.
- Do not modify source data to optimize rendering.

### Filtering

Map and activity filtering must be predictable and testable.

Support relevant filters such as:

- Day.
- Week.
- Month.
- Year.
- Custom date range.
- Categories.
- Equipment.
- Tags.
- Ratings.
- Favorite status.

Filters must be combinable.

Define and document:

- AND/OR behavior between filter groups.
- Selection behavior within a filter group.
- Behavior when no filters are selected.
- Handling of activities without metadata.
- Date range boundaries.
- Time zone handling.
- Behavior when no activities match.

Store timestamps consistently and apply the configured
display time zone when interpreting calendar-based filters.

Do not silently exclude activities with incomplete timestamps
without documenting the behavior.

### Road Discovery and Exploration

Future exploration features may include:

- Visited and unvisited roads.
- Unique distance traveled.
- Visited geographic areas.
- Road surface filtering.
- Map matching.
- Exploration statistics.
- Route planning.

When implementing these features:

- Keep geospatial matching rules explainable.
- Document data sources and known limitations.
- Distinguish confirmed coverage from inferred coverage.
- Account for partial road segment traversal.
- Account for changes in external road network data.
- Preserve historical activity data.
- Respect known access restrictions when planning routes.
- Do not imply that map data guarantees legal access
  or physical suitability.

Do not implement advanced exploration features before
they are required by the development roadmap.

---

## 14. Database and Persistence Guidelines

The TrackAtlas database must be separate from
the Home Assistant Recorder database.

### General

- Use an appropriate encrypted persistence mechanism.
- Maintain a
