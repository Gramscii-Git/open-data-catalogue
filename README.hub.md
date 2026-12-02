---
pretty_name: Open Data catalogue
license: other
license_name: per-dataset
license_link: https://huggingface.co/datasets/Gramscii-IT/european-open-data-catalogue/blob/main/README.md
language:
  - it
  - en
tags:
  - open-data
  - sdmx
  - statistics
  - availability
$viewer_metadata
---

# Open Data catalogue

This repository publishes independently versioned metadata and licensed source snapshots:

- A **discovery catalogue** with **$catalogue_datasets dataset entries**,
  covering the providers listed in the discovery table below.
- **$availability_indexes independently pinned availability indexes** with
  **$availability_combinations joint combinations across $availability_datasets datasets**, built from complete
  source responses within the explicitly declared scope.
- **Licensed Cruscotto source snapshots**, stored separately from the metadata,
  preserve the source photographs used to construct the index.

The metadata archives contain no observation values. Availability indexes add evidence
about existing source datasets; its combinations are not additional datasets.
The discovery archive carries its searchable descriptions' passages with their vectors,
and its manifest pins the embedder that made them by the SHA-256 of each of its files.
The archives include no credentials.

## Acknowledgements: Vincenzo Patruno and onData

Special thanks to [Vincenzo Patruno](https://www.linkedin.com/in/vincenzopatruno/) and [onData](https://github.com/ondata) for their work making official statistics easier to discover and use. Our catalogue-building workflow draws on the `istat_lookup.duckdb` territorial lookup from [onData's ISTAT MCP Server](https://github.com/ondata/istat_mcp_server) to connect ISTAT territory codes, names and geographic levels. We also use the [opensdmx](https://github.com/ondata/opensdmx) constraint archive as a source of previously collected dimension codes for ISTAT and Eurostat. These contributions helped us build territorial mappings and dataset selection tools while reducing repeated requests to the statistical services. We retain their attribution and the MIT licence of the reused artifacts. The statistical data remain attributable to their original publishers, whose dataset-specific terms continue to apply; territorial mappings and individual dimension codes do not establish that every combination of territory, period and indicator contains observations.

## Browse the tables

The viewer exposes explicitly configured subsets, each with a `data` split:
`catalogue` contains all discovery entries. Each named availability index has
separate dataset and combination tables, retaining its own source revision.
Standalone provider subsets such as `milano_catalogue` point to independently
verified provider releases and remain separate from `catalogue`.
These are metadata tables, not training examples or observation values.

Viewer tables are derived from the exact archives linked below. Nested metadata
is retained as JSON text so differing provider fields do not change the table
schema. Catalogue entries also retain their complete original row in `record_json`.
See [viewer integrity and source hashes](viewer-manifest.json).

## Availability evidence

Each download identifies a full immutable publication commit. Counts and hashes
are verified against that index's archive independently.
Archive verification does not renew source freshness. The evidence expiry
timestamps below determine whether a consumer may use an index for a new
selection; expired artifacts remain historical evidence.

| Index / pinned download | Built (UTC) | Datasets | Partitions | Combinations | Bytes | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
$availability_releases

| Index / full metadata | Provider | Dataset | Period kind | Distinct source periods | First / last identifier (lexical order) | Distinct territories | Combinations | Evidence verified (UTC) | Evidence expires (UTC) |
| --- | --- | --- | --- | ---: | --- | ---: | ---: | --- | --- |
$availability_rows

The period columns summarize the exact distinct identifiers, without enumerating
every source timestamp on this page. The first and last identifiers use lexical
order, not inferred calendar order. They do not imply continuous coverage or
fill gaps. Download each index's full metadata, or inspect its combination table
in the viewer, for every identifier and its original calendar bounds. Snapshot
timestamps and opaque source labels remain distinct from observation periods.

COFOG covers the geographies returned by DVNS for each indexed year, including
countries and European aggregates. Aggregates must not be added to their members.
The national OpenCivitas scope queries all 15 ordinary-statute regions. Its
separately named annual datasets retain their distinct municipality sets and
source contracts; they are not automatically comparable or additive. The table
reports actual source coverage for each dataset. These scopes do not cover every
dataset or year in the separate discovery catalogue.

The national Cruscotto scope indexes mapped domains with verified licences,
using the complete municipality-code universe returned by the Cruscotto source.
The exact codes, retrieval time, HTTP Last-Modified and content digest are
published in [inventories.json](availability/inventories.json);
every domain's request grid is verified against that full list. A completed
municipality request does not imply that every domain contains measurements
there. Domain inclusion is recorded in the table and the published scope; a
licence alone does not certify availability. Source inventory counts and HTTP
dates do not establish the current administrative population or its vintage.
Territorial identity and map geometry require their own dated code mappings;
adding a source domain does not update boundary assets.
Air quality, weather and morphology retain their
physical units; weather periods identify forecast validity instants.
Annual observations retain calendar bounds. School years and other source
labels retain their native meaning without invented calendar bounds. Source
snapshot dates identify a published photograph, not historical observations.
Cruscotto accepts only a municipality argument and exposes no historical-period
query. Missing domains and measurements do not acquire a fabricated year.

The SSN index preserves the whole history returned by the native DVNS endpoint.
The Eurostat index covers only its explicitly qualified annual, monthly,
quarterly and daily series. It does not certify the entire Eurostat catalogue.
Non-geographic series retain an explicit null territory, displayed as zero
distinct territories; weekends and other source gaps are not fabricated.

The index preserves actual period/territory/dimension combinations and source
receipts. `observed`, `missing` and `suppressed` are distinct; observed zero is
not missing. Numeric values are acquired after selection and confirmation, using
the original source or an explicitly pinned licensed source snapshot. Consumers
must reject expired evidence and changed
source definitions. The expiry limits use for new selections; it does not delete
this reproducible historical artifact.

See [the index contract](availability/README.md),
[declared scope](availability/scope.json), [inventory evidence](availability/inventories.json) and
[independent validation](availability/quality.json).

The [source snapshot manifest](source-snapshots/manifest.json) binds the exact
availability digest and dataset definitions to immutable response shards. It
records original HTTP receipts, permitted projection fields, licences,
attribution and source URLs. Cruscotto's native photographs can be regenerated
during a national scan; archived acquisition retains the confirmed source time
and values. It must fail on missing or altered archive bytes without replacing
them with a newer native response. Undeclared and unlicensed domains are excluded.
Readers pin the manifest and response files to their full publication revision.

## Standalone provider catalogues

Provider snapshots can be released independently after they pass the current
schema and quality contract. They do not change the combined discovery archive
described below.

### Milano

The [verified Milano release](https://huggingface.co/datasets/Gramscii-IT/european-open-data-catalogue/tree/80586f06a9d9c58053589ad932f2ff07f7b40600/providers/milano)
records the Comune di Milano CKAN inventory collected on
**2026-09-23T14:00:18.846564+00:00**. The source inventory contains 5,960
resources; the standalone release contains the 3,292 active resources with a
validated structure and search document. Of these, 2,901 expose a CKAN
DataStore query contract. The remaining source resources are not presented as
queryable structured data.

| Artifact | Value |
| --- | --- |
| Catalogue rows | 3,292 |
| Structures | 3,292 |
| Search documents | 3,292 |
| CKAN DataStore resources | 2,901 |
| [Canonical archive](https://huggingface.co/datasets/Gramscii-IT/european-open-data-catalogue/resolve/80586f06a9d9c58053589ad932f2ff07f7b40600/providers/milano/open-data-catalogue.tar.gz) | 4,358,356 bytes |
| Archive SHA-256 | `3f9cba6fe153ba9649bf55a8b609dbd4019e1e64b5929730929732ca9a8c85f4` |
| [Browsable catalogue rows](https://huggingface.co/datasets/Gramscii-IT/european-open-data-catalogue/blob/80586f06a9d9c58053589ad932f2ff07f7b40600/providers/milano/catalogue.jsonl) | 3,292 JSONL rows |
| [Validation report](https://huggingface.co/datasets/Gramscii-IT/european-open-data-catalogue/blob/80586f06a9d9c58053589ad932f2ff07f7b40600/providers/milano/quality.json) | No quality issues |

The standalone provider snapshot and the combined catalogue retain independent
inventories and source timestamps. The provider table below records the scope
of the pinned combined release.

## Discovery catalogue

Snapshot: **$catalogue_taken_at**. The discovery archive is a separate release;
publishing the availability index does not refresh its discovery tables or certify
that every catalogue entry is ready for acquisition.

| Provider | Catalogue entries |
| --- | ---: |
$catalogue_providers

| Table | Rows |
| --- | ---: |
$catalogue_tables

The archive contains one JSONL file per table and `manifest.json`. Each line is
a stored row, preserving provider identifiers, source metadata and timestamps.
Descriptions, structures, vocabulary labels and licences can be missing. Inclusion
in the catalogue alone does not prove observation availability or permission to
reuse a dataset.

`opendata_held_codes` records, for each dataset and dimension, the codes its source
publishes and the day they were checked, from the providers' own constraints and
the opensdmx archive acknowledged above; the codes are the providers' (ISTAT and
Eurostat under CC BY 4.0).

`opendata_relation_nodes` and `opendata_relation_edges` are the relation graph that
links the datasets of every provider through what they hold: the places they cover
with their administrative hierarchy (current and past, from ISTAT's and Eurostat's
official lists), the years, the dimensions and their values, the categories each
source files them under and the EU's data themes those categories are. Each edge
names the list or table it was read from; a dataset node is one the catalogue holds.
An SDG installing some providers keeps the nodes of those providers and every node
no provider owns.

[Download the pinned discovery archive]($catalogue_url).
Size: **$catalogue_bytes bytes**. SHA-256: `$catalogue_sha256`.

### Measured catalogue limitations

The currently published discovery archive **$catalogue_status** the publisher's
current strict release policy. The checks below were run against the exact
published bytes; see [the policy and report](catalogue-quality.json).

| Check | Recorded count |
| --- | ---: |
$catalogue_metrics

Structure errors, missing metadata and unresolved vocabulary references remain
release defects. A structure error that is exactly a provider answer one of its
declared dataflow rules matches is counted apart as `permanent_structure_errors`.
Defects are not made acceptable by publishing the availability index. A corrected catalogue release must pass the required checks before it
replaces the current archive. Counts above describe this published archive,
not an unpublished working database.

## Series inventory

For each provider, `series/` holds two Parquet files:

- the tables a reader may be offered whose inventory is complete and read against
  the table's present structure, each with the order of its dimensions;
- their blocks: one code list per dimension, the series those codes make, and
  their first and last periods.

[The manifest]($series_url) names every file's rows and SHA-256, and the tables
left out with their reason. Before upload, every file was checked against it and
against the rows its own Parquet footer declares.

| Provider | Tables | Blocks | Tables left out |
| --- | ---: | ---: | ---: |
$series_providers

| Provider | Why tables are left out | Tables |
| --- | --- | ---: |
$series_left_out

## Integrity and updates

Use the full commit hashes in the download links above. Branch names such as
`main` can move and must not be treated as permanent addresses for a fixed hash.
The catalogue's root `manifest.json` and `SHA256SUMS` describe the discovery
archive. The availability directory has its own manifest and checksums.

The [publisher](https://github.com/Gramscii-Git/open-data-catalogue) owns explicit
coverage, independent validation and publication receipts. The Gramscii harvester and
reader own provider access and plugin integration. An HF update does not automatically
upgrade deployed plugin code or replace an installation's immutable pin.

Geographic boundaries live in
[Gramscii-Git/boundaries](https://github.com/Gramscii-Git/boundaries).
Map joins require matching code systems and territorial vintages. Universal
coverage of every historical catalogue code is not guaranteed.

## Rights and provenance

Consult each dataset's source terms. Metadata fields retain recorded licences,
attribution and source links where available; a missing licence is not replaced
with an assumed one. This compilation does not expand upstream reuse rights.

Gramscii's own assembly and documentation are offered under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), applying to Gramscii's
contribution rather than granting additional rights to the underlying sources.
