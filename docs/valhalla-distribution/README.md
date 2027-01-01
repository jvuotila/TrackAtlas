# Valhalla for TrackAtlas 1.6.2 — software provenance and notices

The TrackAtlas source license applies to TrackAtlas's own code, not to the
independently licensed third-party software in this appliance. This bundle
contains software notices and source references, not map data or routing graphs.

The 1.6.2 candidate retains the reviewed 1.6.1 base image, binary package
versions, and third-party notices. New native builds must still pass the
existing package version and architecture checks before distribution.

## Exact upstream base

- Base: `ghcr.io/valhalla/valhalla-scripted@sha256:3a25135ec6f548812f558310a64accb5667e4b2668352d2d0a307f4c2e8c9f14`
- AMD64 manifest: `sha256:25efeb9bd0ac0ba92394ac70bb3cc25d7b84f74a31eb570c159284c021127d8d`
- ARM64 manifest: `sha256:9d24f2b15a2d41d68a6c4748d6fc398b90368beca471bad82b041e8fc17fda75`
- [Valhalla source revision and build instructions](https://github.com/valhalla/valhalla/tree/266e7d5da262cba675e2170904cc20e8c14b9a5e)
- [prime_server 0.14.1 source](https://github.com/kevinkreiser/prime_server/tree/974fdd2b1059e9b98ab7d6424ef669b6d01dcdc3)
- [Pinned Valhalla submodules and notices](upstream-sources.json), including
  dependencies that are only used during builds/tests. Reproducing the upstream
  executable build requires checking out its exact revision with submodules.
  The prime_server source references its own [logging header](https://gist.github.com/39f2e39273c625d96790/bf5579771878d9513a4b6992f12677b2e140ba67) (same copyright holder, no separate notice found) and testing submodules. Nested test fixtures are not part of the application binaries. The runtime nanobind robin-map submodule is included in the notices.
- License texts copied from the exact upstream revisions are in
  [upstream-notices](upstream-notices/). The upstream image also includes
  Valhalla's MIT notice in `/usr/local/share/doc/valhalla/COPYING`.

## Ubuntu packages and corresponding sources

The base image has identical package names and versions on both architectures
(188 installed packages). Build logs for workflow 52922108040 show two more
packages: osmium-tool 1.16.0-1build1 and libboost-program-options1.83.0
1.83.0-2.1ubuntu3.3. See [binary-to-source mapping](ubuntu-binary-source.tsv),
[exact source archives](ubuntu-sources.json), and [binary version gate](ubuntu-packages.tsv).
Source records include Ubuntu's `.dsc`, original source and Debian/Ubuntu
patch archives where applicable. Unlike a link to the current source tree,
these references identify the exact corresponding Ubuntu source package.
The original Ubuntu notices are available inside the image under
`/usr/share/doc/<package>/copyright` and `/usr/share/common-licenses`.

## Verification status (2026-12-31)

The unpublished native AMD64 and ARM64 build and smoke checks passed on
TrackAtlas commit `a19202615927f63197b3ae1427763ecb66799df7`. Both upstream
manifest digests and each downloaded layer digest were checked. The package
inventory and upstream version file were read from actual layers. All 134
exact Ubuntu source package publication pages advertised `.dsc` and source
archive links. All 385 distinct direct source-file URLs returned HTTP 200
after redirects on 2026-12-31 ([availability record](ubuntu-source-availability.json)).
This verifies availability, not full source downloads or archive checksums. The
prime_server BSD notice and pinned upstream dependency notices are now
collected, including robin-map and the Valhalla Python protocol notice.
This is technical provenance evidence, not a legal certification. Publication
requires successful release CI and native builds matching the reviewed
inventory, explicit maintainer approval and public image pull verification.

Access to source must be maintained while the corresponding images are
being distributed. The source links are also shipped inside each image,
under `/usr/share/doc/trackatlas/distribution/`. Report a missing source
archive through the [TrackAtlas issue tracker](https://github.com/jvuotila/TrackAtlas/issues)
so the maintainer can restore equivalent access or suspend distribution.
The Ubuntu and upstream components remain under their own respective
licenses, including applicable GPL/LGPL obligations. The TrackAtlas
Noncommercial license does not restrict those components.
