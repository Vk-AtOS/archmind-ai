# Project export, audit, retention and deletion

Covers ARCH-88, ARCH-90 and ARCH-94. Nothing here is a statement of compliance with any law or standard.

## Canonical JSON export (ARCH-88)

`GET /api/v1/projects/{id}/export.json` (any member of the owning organisation).

```
{ "format": "archmind-project-export", "schema_version": "1.0",
  "content_sha256": "<sha256 of the compact canonical JSON of content>",
  "content": { units, project, rule_pack{id, version, ...}, rate_table, briefs[ {brief, options[
      {layout, score, checks, quantities, estimate} ]} ] } }
```

- Units: lengths in metres, areas m2, volumes m3 (stated in `content.units`); every quantity and
  estimate line also carries its own unit, and the estimate its currency.
- Check results are `pass`, `fail` or `unknown`, exactly as the check engine returns them.
- Deterministic: sorted keys, fixed list order, no timestamps and no user data inside the file, so the
  same stored project gives the same bytes. When the time of export matters, read the audit event.
- Schema: `apps/api/archmind/exports/project-export.schema.json` (JSON Schema 2020-12). Rule: a change
  that removes or renames a field raises the major version; added fields raise the minor version.
- Not included: other projects, users, passwords, sessions, audit events, private rate tables as such
  (their prices appear only as the estimate lines of this organisation's own project).
- Limit: this is an export, not an import. There is no round-trip import yet.

## Audit of exports and downloads (ARCH-90)

Every export or report download writes an `audit_events` row: actor (`actor_id`), organisation
(`org_id`), `action`, `target` (the project or option id), and in `meta`: `project_id`, `format`,
`sha256` and (when the server built the file) `bytes` of the delivered content. The time is the
row's `at`. File contents are never logged. Admins read them, `meta` included, at `GET /api/v1/audit`.

| Download | Action | Hash computed by |
|---|---|---|
| IFC model | `option.export_ifc` | server |
| Plan SVG (`plans/{n}.svg?download=true`; plain views on the page are not exports) | `option.export_plan_svg` | server |
| Project JSON | `project.export_json` | server |
| Project archive | `project.export_archive` | server |
| Estimate CSV, printable report | `option.export_csv`, `option.export_report` | the browser (SHA-256 of the CSV text, or of the report page text), reported through `POST /api/v1/options/{id}/exports`; the server records it as claimed |

Limits: the audit table has no project column (no schema change was allowed), so the project is in
`meta`. The report is printed by the browser; the event records that the report was opened for
printing, not that a PDF was saved.

## Archive, deletion and retention (ARCH-94)

- `GET /api/v1/projects/{id}/archive.zip` (organisation admin): `manifest.json` (file list with
  SHA-256), `project.json` (the canonical export), and per option the IFC model, the plan SVG of each
  floor and the estimate CSV. A private rate table the project uses is included as `rate-table.json`,
  only in this archive of the owning organisation.
- `DELETE /api/v1/projects/{id}` (organisation admin) with body `{"confirm": "<project name>"}`. The
  project, briefs, options, ratings, actual costs, saved interiors, pilot feedback and usage events
  about it (or its options), and any stored files are removed in one transaction. The archive and
  JSON export do not include pilot feedback or usage events. A `project.delete` audit event is written with the project id and row counts only (including the number of feedback entries and usage events removed),
  no name, location or user data; it stays after the deletion. The organisation's rate tables are kept
  (they belong to the organisation, not the project).
- Stored files: the API currently stores no files (drawings and models are generated on request), so
  there are none to remove today. `archmind.retention.delete_stored_files` is the one place to add
  object-storage removal when uploads exist.
- Chat assistant messages (table `assistant_messages`, ARCH-201) on the project's options are removed with the project, by the retention command and by the demo reset. The audit event counts them as `assistant_messages` (a number only). They are not in the JSON export or the archive.
- Stored `Idempotency-Key` responses (table `idempotency_keys`) are removed with the project, in the same transaction, through the API and the retention command alike. Each holds the first response of a project-create or brief-create request, which can include the project name, location and brief, and carries the id of its project. The audit event counts them as `idempotency_keys` (a number only). Rows made before this was fixed were linked to their project by the migration where the stored response allowed it; the rest were deleted. Keys also expire on their own after 24 hours (see operations.md, Idempotent writes). Rows already in a backup are not removed.
- Not covered: database backups and logs outside the application. Backups age out under the
  operator's backup policy; this must be set and stated by whoever runs the service.

### Retention setting and CLI

`ARCHMIND_RETENTION_DAYS` (default `0`, meaning keep everything). A project whose newest activity
(project creation, a brief, a rating, an actual cost or an interior save) is older than this many days is due for removal. Pilot feedback and usage events do not count as activity.

```
python -m archmind.cli retention            # dry run: lists what would be removed
python -m archmind.cli retention --delete   # removes it, one audit event per project
```

The dry run is the default; deletion happens only with `--delete`. Events written by the CLI have no
actor (`actor_id` empty).
