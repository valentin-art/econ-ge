# EP-67: Harden the IPUMS extraction cache path

## What this is

A consolidation pass over `src/extractors/`. It grew organically rather than from a
single ticket, but the changes share one subject: **how a manifest entry is validated,
matched, and trusted** before the extractor decides to reuse a file instead of spending
an IPUMS extract on re-downloading it.

That decision was previously spread across four near-identical loops, each with its own
idea of what a "well-formed entry" is. This branch gives them one shared validator, makes
the trust rules explicit, and covers them with tests.

No new features. Behavior is unchanged except where listed below.

---

## Behavior changes

These are the only places where the same manifest produces a different outcome than on
`main`:

1. **A recorded size that disagrees with the file on disk now rejects the entry.**

   `_recorded_checksum` compares `size_bytes` against `stat().st_size` (actual file size)
   before trusting anything else, and logs `ipums_data_file_size_mismatch` at `error`.
   Previously a truncated or corrupted download was reused as a cache hit.

   *Caveat:* this rejects the entry for **matching** purposes only. The file stays on
   disk and `build_coverage` still accepts it, so it can still reach the parse stage.
   Detection without remediation - remediation is a follow-up.

2. **A cache hit no longer appends to the manifest.**

   `append_to_manifest` moved inside the `cached is None` branch. A cache hit writes no new
   file; a second entry would only re-point at the same `extract_id` while growing a file
   that `append_to_manifest` rewrites whole.

   *Consequence:* cache-hit appends were also the only thing that refreshed an entry's
   `flag_parser_version` stamp in place. A stale-stamped entry now re-parses its codebook
   on every call - cheap next to one API round trip, but it is a deliberate trade.

3. **`find_matching_extract` searches newest-first and requires `extraction_id`.**

   Previously a last-write-wins loop over every entry; now `reversed()` with an early
   return, which is equivalent but returns sooner.

   The added `extraction_id` requirement makes its accepted-entry set a strict superset of
   `build_coverage`'s — without that, the cache could accept an entry the planner cannot see,
   and `extract_incremental` would re-plan the same sample forever without converging.

4. **`try_summarize_ddi` no longer negative-caches an environment failure.**

   `MemoryError` and `OSError` no longer write `_SUMMARY_CACHE[key] = None`.

   A parse failure is a property of the file (and mtime/size are in the cache key); a resource
   failure is not, and must not become a permanent "this codebook is unreadable".

5. **Malformed flag-map and `delivered_variables` values are dropped with a warning
   instead of silently coerced.**

   `tuple()` on a scalar turns `"QINCWAGE"` into `('Q','I','N','C',…)`, which quietly drops the
   real flag column out of the registry.

---

## API surface

- `find_matching_extract` returns a `CachedExtract` NamedTuple instead of a bare
  `(data_path, ddi_path, extract_id)` tuple, and now carries the recorded
  `size_bytes`/`sha256` so the caller can skip re-hashing a file that has not moved.

- `summary_from_metadata`'s keyword `require_current_parser` is renamed
  `require_current_flag_parser` - it gates only the flag maps, never the variable list,
  and the old name implied otherwise. Breaking for any caller passing it by keyword.

---

## Structural changes

- **`iter_valid_entries`** (`manifest.py`) — one validating iterator yielding
  `(entry, metadata)`, warning once per skipped entry. Replaces the hand-rolled guard
  blocks in `find_matching_extract`, `build_coverage`, and `collection_flag_registry`.

- **`as_name_list`** moved to `manifest.py`, next to the manifest reader whose values it
  validates, and shared by all three modules.

- **`_SampleAccumulator`** (`ipums_coverage.py`) — three dicts keyed identically
  (`requested_by_sample`, `delivered_by_sample`, `extraction_ids_by_sample`) collapsed
  into one record type with `add`/`freeze`, removing the second walk over the samples at
  the end of `build_coverage`.

- **`plan_force_requests`** split out as a sibling of `plan_delta_requests`, so
  `extract_incremental` picks a planner instead of threading `force` through the delta
  logic.

- **`_submit_and_download`** extracted from `extract`, which was long enough that the
  cache decision at the top was hard to see.
- **`_summarize_and_cache`** extracted so the cache key is computed once per call.

---


## Known limitations and follow-ups

**not** fixed here, to keep the diff to `src/extractors/`:

- **Non-atomic manifest writes.**

  `append_to_manifest` truncates and rewrites the whole file with no temp file and no lock,
  while `save_coverage` twenty lines away already does tmp + `replace()`.

  A partial write silently loses entries, since `yaml.safe_load` parses the surviving prefix
  without error.

- `iter_valid_entries` validates key presence, not value shape.

  `file_path: null` raises `TypeError`; `file_path: ""` is worse, because `Path("").exists()`
  is `True`, so the sample enters coverage and is never re-pulled.

- A fourth copy of the validation loop

  remains in `src/pipelines/ipums_parse_pipeline.py`, still emitting the older
  `ipums_manifest_entry_skipped` event name. Converting it belongs with finishing the
  rename, in a branch that is allowed to touch `pipelines/`.

- Corrupted files are detected but not removed.

---

## Review guide

The diff is large but reads in one direction. Suggested order:

1. `manifest.py` — the new shared vocabulary (`as_name_list`, `iter_valid_entries`).
2. `ipums_api.py::_recorded_checksum` and `find_matching_extract` — the trust rules.
3. `ipums_api.py::extract` — the three-way record decision: fresh download, trusted
   recorded checksum, or re-hash from disk.
4. `ipums_coverage.py::build_coverage` — the same validation from the planner's side.
5. `ipums_ddi.py` — caching and flag-map hardening, largely independent of the above.

🤖 PREPARED WITH [Claude Code](https://claude.com/claude-code) HELP
