## 1. Prepared home

- [x] 1.1 Build the generated provider entry from the preset's adapter, `baseUrl` and `baseUrls`, so the default family URL is present beside every declared family.
- [x] 1.2 Add the schema-2 user `models.json` overlay for a pinned embeddings model the embedded catalog lacks, deriving its facts from the matching catalog entry.
- [x] 1.3 Copy the optional `models.json` beside `settings.json` and `providers.json` in the adapter's in-image home.
- [x] 1.4 Add the Python home tests and the generated-home fixture, then the C# test that resolves an `EmbeddingsBinding` from the fixture.

## 2. Preflight

- [x] 2.1 Add the shared warning detector and plain-print probe command to the evaluator support module.
- [x] 2.2 Run the doc-search on-arm preflight before its first question and fail with the arm and reason; leave the off arm untouched.
- [x] 2.3 Add the adapter preflight mode that runs one instance's image with the plain-print probe and reports the warning.
- [x] 2.4 Run the swebench on-arm preflight before its sample and fail the run with the arm and reason.
- [x] 2.5 Test that both harnesses stop before sample rows when the probe reports the warning and continue when it does not.

## 3. Documentation and verification

- [x] 3.1 Update `eval/README.md` and `docs/dev/eval/doc-search.md` for the derived family URLs, model overlay and preflight.
- [x] 3.2 Write the changelog fragment under `changes/`.
- [x] 3.3 Run the named Python tests, the C# embeddings test, CSharpier, a Release build of the touched projects and `openspec validate semantic-search-eval-binding --strict`.
