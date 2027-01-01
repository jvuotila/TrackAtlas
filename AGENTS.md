# AGENTS.md

# TrackAtlas Development Guidelines

TrackAtlas is a privacy-first Home Assistant custom integration
for importing, storing, visualizing, and exploring personal
activity history through interactive maps, heatmaps, and statistics.

The primary goal is to produce reliable, secure, readable,
and maintainable software that human developers can easily
understand, debug, and extend.

Human-readable code is a requirement, not an optional improvement.

## 1. Project Documentation

Read the relevant project documentation before implementing changes.

| Document | Purpose |
| --- | --- |
| docs/SPECIFICATION.md | Functional requirements and MVP scope |
| docs/ARCHITECTURE.md | Proposed technical architecture |
| docs/SECURITY_ARCHITECTURE.md | Mandatory security and privacy requirements |
| docs/TESTING.md | Testing strategy and validation requirements |
| docs/UI_GUIDELINES.md | Responsive design and accessibility |
| docs/LAYOUT_PATTERNS.md | Approved panel layout, design tokens and decisions that must not be reversed |
| docs/ACCEPTANCE.md | Release acceptance criteria |
| docs/DECISIONS.md | Architecture decisions and their rationale |
| docs/ROADMAP.md | Development milestones and future scope |
| docs/PROGRESS.md | Current progress, blockers and next tasks |
| SECURITY.md | Security policy |
| CONTRIBUTING.md | Contribution guidelines |
| LICENSE | Applicable software license |

At the beginning of each development session:

- Read docs/PROGRESS.md.
- Review relevant decisions in docs/DECISIONS.md.
- Read the requirements applicable to the assigned task.
- Inspect existing code before introducing changes.

Distinguish mandatory requirements from proposed architecture
and unverified technology candidates.

If documents conflict, do not silently resolve the conflict
by weakening security or privacy requirements.

## 2. Core Principles

- Prioritize readability over cleverness.
- Prefer simple, explicit solutions.
- Follow existing project conventions.
- Avoid unnecessary abstractions and indirection.
- Avoid overengineering and speculative generalization.
- Use descriptive and meaningful names.
- Keep functions focused on a clear responsibility.
- Prefer straightforward control flow.
- Minimize unnecessary nesting.
- Avoid unnecessary dependencies.
- Do not introduce design patterns without a clear benefit.
- Do not optimize for fewer lines of code.
- Avoid premature optimization.
- Keep related logic together when it improves readability.

The simplest secure solution that correctly solves the
problem is usually the preferred solution.

## 3. Mandatory Product Principles

- Privacy by design.
- Mandatory encryption at rest for sensitive data.
- Secure by default.
- Local-first architecture.
- Activity-agnostic design.
- Immutable original track data.
- Independently editable user-managed metadata.
- Mobile-first and responsive desktop usability.
- Comprehensive, meaningful testing.
- User ownership and control of personal data.
- No telemetry or user tracking.

Security, privacy, and maintainability must never be
sacrificed to simplify implementation or increase
development speed.

## 4. Human Readability

Code must be understandable without requiring AI-generated
explanations.

### Naming

- Use descriptive variable, function, class, and method names.
- Names should communicate intent.
- Avoid unnecessary abbreviations.
- Avoid single-letter variables except for trivial loop indices
  or established mathematical notation.
- Use consistent domain terminology.

### Functions and Methods

- Each function should have a clear purpose.
- Keep functions reasonably small without unnecessary fragmentation.
- Avoid functions that merely forward arguments.
- Prefer explicit control flow over clever expressions.
- Use early returns where they simplify logic.
- Use intermediate variables to explain complex calculations.
- Keep related operations together.

### Comments

- Comments should explain WHY something is done.
- Avoid comments that merely repeat what the code does.
- Document non-obvious decisions, constraints, and workarounds.
- Explain complex algorithms and geospatial calculations.
- Document important security-related decisions.
- Use docstrings for public interfaces and complex behavior.
- Remove outdated comments when modifying code.

### Complexity

- Avoid unnecessary abstraction layers.
- Do not introduce interfaces or base classes without a real need.
- Avoid generic frameworks for narrow problems.
- Do not split simple logic across multiple files.
- Prefer implementations that are easy to follow during debugging.

A developer should be able to follow the main execution
path without constantly navigating between functions or files.

## 5. Python Guidelines

Follow modern Python conventions and Home Assistant
development practices.

### General

- Follow PEP 8 and established project formatting conventions.
- Use meaningful type annotations.
- Prefer clear and explicit Python constructs.
- Use standard library functionality when appropriate.
- Avoid unnecessarily compact comprehensions.
- Avoid deeply nested conditional expressions.
- Use constants for meaningful repeated values.
- Prefer pathlib for filesystem operations where appropriate.
- Respect the supported Home Assistant Python runtime.

### Async Programming

- Use async/await correctly.
- Never block the Home Assistant event loop.
- Use Home Assistant executor helpers for blocking operations.
- Execute blocking database, filesystem, cryptographic,
  parsing, and geospatial operations outside the event loop.
- Respect database driver threading requirements.
- Avoid unnecessary background tasks and concurrency.
- Handle cancellation correctly.
- Clean up tasks and resources during integration unload.

### Error Handling

- Catch specific exceptions whenever possible.
- Do not silently suppress errors.
- Avoid broad exception handlers unless justified.
- Do not use exceptions unnecessarily for normal control flow.
- Provide meaningful and actionable errors.
- Never hide programming errors behind fallback values.
- Never expose sensitive data through error messages.

### Defensive Programming

- Avoid redundant validation and unnecessary None checks.
- Do not validate guarantees already established by trusted interfaces.
- Validate external and untrusted data at appropriate boundaries.
- Handle realistic failure scenarios explicitly.
- Do not introduce speculative fallback behavior.

Necessary security validation must never be removed
in the name of simplicity.

## 6. Home Assistant Integration Guidelines

- Use the integration domain `trackatlas`.
- Follow supported Home Assistant integration conventions.
- Prefer documented public APIs.
- Do not monkey-patch Home Assistant internals.
- Verify API and dependency compatibility against target versions.
- Keep setup, reload, unload, and removal behavior clear.
- Use UI-based configuration.
- Maintain stable identifiers where applicable.
- Use DataUpdateCoordinator only where it provides a clear benefit.
- Avoid unnecessary polling and state updates.
- Close connections and remove tasks, listeners, and subscriptions.
- Preserve existing user data during upgrades and unload.
- Maintain a HACS-compatible repository structure.

Do not expose private activity data through Home Assistant
entities, attributes, events, Recorder, or diagnostics.

Only a privacy-reviewed, non-sensitive lock state entity
may be considered for the alpha release.

Do not claim Home Assistant compatibility based solely
on successful execution in a local Python environment.

## 7. JavaScript and TypeScript Guidelines

Frontend code must prioritize clarity and predictable behavior.

- Use modern syntax supported by target environments.
- Prefer const over let where reassignment is unnecessary.
- Avoid var.
- Use descriptive names and meaningful types.
- Avoid unnecessary use of the any type.
- Prefer strict equality.
- Avoid unnecessary type coercion.
- Prefer async/await over complicated promise chains.
- Avoid deeply nested callbacks.
- Keep functions focused and understandable.
- Keep state management simple.
- Avoid duplicated state and hidden side effects.
- Register and remove event listeners correctly.
- Avoid memory leaks and unnecessary re-rendering.
- Render user-provided content safely.

Do not introduce a frontend framework or dependency
without a concrete benefit.

## 8. HTML, CSS, and User Interface

Follow docs/UI_GUIDELINES.md and docs/LAYOUT_PATTERNS.md.

Before changing how the panel looks:

- Read docs/LAYOUT_PATTERNS.md and find the pattern for the window you touch.
- Put visual rules in `frontend/panel-layout.js` and use its `--ta-*` tokens.
- Keep existing controls, handlers and translations; change presentation only.
- Do not reintroduce a decision listed there as rejected without asking the owner.

- Use semantic HTML.
- Keep markup readable and consistently formatted.
- Avoid unnecessary wrappers and excessive nesting.
- Separate structure, styling, and behavior where practical.
- Follow Home Assistant frontend conventions.
- Use Home Assistant theme variables where appropriate.
- Support light and dark themes.
- Support English, Finnish and Swedish translations.
- Do not hardcode user-facing strings unnecessarily.
- Provide meaningful loading, empty, error, and locked states.
- Follow accessibility best practices.

Mobile usability is mandatory from the first implementation.

- All core workflows must work on phones and desktops.
- Support touch and keyboard interaction.
- Avoid hover-only functionality.
- Provide accessible controls and sufficiently large touch targets.
- Support mobile file pickers.
- Avoid fixed layouts that break on narrow screens.
- Use available space effectively on large screens.
- Validate representative mobile, tablet, and desktop viewports.

Do not claim real-device or Home Assistant Companion App
compatibility unless it has actually been verified.

## 9. Security and Privacy

Follow docs/SECURITY_ARCHITECTURE.md for mandatory
security requirements.

Treat all personal activity history and associated
metadata as highly sensitive.

### Encryption and Storage

- Encrypt all persisted sensitive user data.
- Protect original files, metadata, derived data, indexes,
  caches, journals, temporary files, and backup artifacts.
- Never implement plaintext persistence as a temporary solution.
- Never fall back to unencrypted storage.
- Use established, maintained cryptographic libraries.
- Do not implement custom cryptographic algorithms.
- Verify actual encryption behavior and library compatibility.
- Do not store passphrases or usable unlocking keys persistently.
- Never implicitly recreate or overwrite an existing vault.

### Authorization and Locking

For the alpha release:

- Support one vault and one explicitly configured active
  Home Assistant administrator as owner.
- Enforce owner authorization on the backend.
- Other authenticated users, including other administrators,
  must not automatically gain access.
- Require manual unlock after restart.
- Support explicit and configurable idle locking.
- Do not implement automatic unlocking.
- Reject private operations while the vault is locked.
- Clear sensitive caches and frontend state on lock.
- Prevent stale requests from exposing data after locking.
- Fail closed when authentication or encryption fails.

### Sensitive Data Handling

Never expose sensitive activity data through:

- Logs, including debug logs.
- Home Assistant Recorder.
- Entity states or attributes.
- Home Assistant events.
- Diagnostics or error reports.
- Public static directories.
- Unencrypted temporary files.
- Persistent browser storage or caches.
- Unprotected migration or backup artifacts.

Do not include real user activity data in development
fixtures, screenshots, commits, or CI artifacts.

Use synthetic data until mandatory security controls
have been implemented and verified.

### External Services

- No telemetry or analytics.
- No mandatory cloud services.
- No external map provider requests by default.
- Bundle frontend resources locally.
- External basemaps require explicit informed opt-in.
- Never send private route geometry or metadata to
  basemap providers.
- Verify provider terms before adding external integrations.

Do not claim security guarantees that the implementation
cannot provide.

Encryption at rest does not protect an unlocked database
against an attacker with full control of the running host.

## 10. Domain Model and Data Integrity

Follow docs/SPECIFICATION.md and docs/ARCHITECTURE.md.

- Do not hardcode sports, vehicles, or activity types.
- Keep original imported track data immutable.
- Preserve original file bytes.
- Keep user-managed metadata independently editable.
- Support user-defined categories, equipment, and tags.
- Support multiple associations without double counting.
- Keep recorded timestamps separate from user date overrides.
- Treat missing measurements as unknown rather than invented values.
- Preserve track segment boundaries.
- Never invent geometry across recording gaps.
- Keep derived data reproducible where practical.
- Use deterministic and explainable duplicate detection.
- Do not silently merge ambiguous activities.
- Preserve metadata during repeated imports.
- Update affected views and statistics after changes.
- Use transactions and appropriate integrity constraints.
- Make migrations explicit, safe, and testable.

Authorized deletion is an explicit exception to
source-data retention.

## 11. Import and Geospatial Processing

Treat all imported files and metadata as untrusted.

- Validate file contents, size, point counts, and coordinate ranges.
- Reject unsafe XML, DTDs, external entities, and external resources.
- Prevent path traversal and uncontrolled resource consumption.
- Do not allow plaintext upload staging.
- Handle incomplete measurements explicitly.
- Preserve original source data during processing.

For maps and heatmaps:

- Keep visualization separate from core domain logic.
- Use consistent filter semantics across views.
- Account for GPS sampling frequency and stationary points.
- Document heatmap intensity and calculation behavior.
- Avoid unsupported Home Assistant map internals.
- Measure performance before adding complex optimizations.
- Do not present inferred road coverage as exact truth.

Implement only features required by the current milestone.

## 12. Testing and Validation

Follow docs/TESTING.md and docs/ACCEPTANCE.md.

Testing is a mandatory part of implementation.

- Add or update tests when behavior changes.
- Prefer tests that verify observable behavior.
- Use descriptive test names.
- Keep tests readable and purposeful.
- Cover realistic edge cases and failure scenarios.
- Add regression tests for fixed bugs.
- Avoid excessive mocking.
- Avoid tests tightly coupled to implementation details.
- Do not write meaningless tests to increase coverage.
- Use synthetic, deterministic test data.
- Test actual encryption and database behavior.
- Test backend authorization and locked-state behavior.
- Test Home Assistant lifecycle and resource cleanup.
- Test mobile and desktop behavior when UI changes.
- Test migrations and recovery where applicable.

Each important test must protect against an identifiable
risk, regression, or incorrect behavior.

Run relevant tests, linters, type checks, and builds
before completing work.

Do not disable or weaken checks merely to make CI pass.

Do not claim that tests passed unless they were executed.

Do not treat skipped security tests as successful validation.

## 13. Refactoring and Existing Code

Refactoring must improve maintainability without introducing
unnecessary complexity.

- Understand existing behavior before changing it.
- Identify the actual maintainability problem.
- Choose the simplest reasonable improvement.
- Preserve existing behavior unless a change is required.
- Minimize the scope of changes.
- Avoid unrelated formatting changes.
- Avoid rewriting working code unnecessarily.
- Preserve public interfaces where practical.
- Remove obsolete code introduced by the change.
- Avoid speculative compatibility layers.
- Preserve security, privacy, and data integrity properties.
- Verify the result with relevant tests.

Prefer small, focused changes over large rewrites.

## 14. Avoid AI-Generated Code Smells

Do not:

- Create unnecessary helper functions.
- Introduce excessive abstraction layers.
- Add redundant validation.
- Add speculative error handling.
- Create generic utilities for one-time operations.
- Introduce unnecessary configuration options.
- Add comments explaining obvious code.
- Use clever one-liners that reduce readability.
- Duplicate existing functionality.
- Introduce unnecessary dependencies.
- Split simple logic across multiple files.
- Add undocumented fallback behavior.
- Build speculative provider frameworks.
- Implement fake or placeholder security.
- Generate meaningless tests.

Prefer straightforward code that an experienced developer
would naturally write and maintain.

## 15. Development Workflow

Work on one clearly defined milestone or task at a time.

- Follow docs/ROADMAP.md and docs/PROGRESS.md.
- Do not implement unrelated future features.
- Keep changes focused and reviewable.
- Document significant architectural decisions.
- Record new dependencies and their justification.
- Update documentation when behavior changes.
- Report unresolved technical blockers.
- Do not silently expand the agreed scope.
- Do not silently weaken requirements to finish a task.

Update docs/PROGRESS.md after every substantial development task.

Record significant decisions and supporting evidence
in docs/DECISIONS.md.

Do not rely on conversation history as the only source
of important project knowledge.

## 16. Definition of Done

A development task is complete when:

- The agreed scope has been implemented.
- The implementation is readable and maintainable.
- Applicable security and privacy requirements are satisfied.
- Relevant tests have been added or updated.
- Relevant validation has actually been executed.
- Mobile and desktop behavior has been considered.
- Documentation and progress records are current.
- Remaining limitations and blockers are clearly identified.

Before completion, review:

1. Is this the simplest reasonable implementation?
2. Can another developer understand it without explanation?
3. Are names and control flow clear?
4. Are all abstractions and dependencies justified?
5. Does the implementation follow project conventions?
6. Did I avoid unrelated changes?
7. Are privacy and security properties preserved?
8. Are the tests meaningful?
9. Would the code be easy to debug six months from now?

Simplify or improve the implementation where necessary.

## 17. Completion Report

After completing a coding task, briefly report:

- What was implemented.
- Important files changed.
- Significant implementation decisions.
- Dependencies introduced and their justification.
- Tests and validation commands actually executed.
- Actual validation results.
- Compatibility, security, and migration implications.
- Remaining blockers and unverified assumptions.
- Recommended next task.

Avoid lengthy explanations of obvious code.

Do not claim functionality, compatibility, or security
properties that have not been verified.

## 18. Git, Licensing, and Releases

- Preserve the existing PolyForm Noncommercial license.
- Do not change licensing without explicit authorization.
- Review new dependency licenses and distribution requirements.
- Preserve required third-party notices.
- Preserve existing branding assets.
- Never commit credentials, private activity files,
  encryption keys, backups, or personal investigation data.
- Prefer focused development branches and pull requests.
- Do not commit, push, merge, publish releases, or create
  version tags without explicit maintainer authorization.
- Do not publish a release before required validation
  and maintainer approval.

## Final Principle

Write code for the developer who will maintain it next.

Prefer clarity over cleverness.
Prefer simplicity over abstraction.
Prefer consistency over novelty.
Prefer maintainability over brevity.
Prefer security over convenience.
Prefer privacy over unnecessary exposure.

Human-readable, secure, and maintainable code is
a fundamental requirement of TrackAtlas.