# Bluye Phase C1 — Gemini 3.1 Flash-Lite Independent Test

Date: 2026-12-13

## Test scope

Model tested: `gemini-3.1-flash-lite`

Endpoint: `generateContent`

Prompt: `Reply with OK.`

Generation settings: temperature `0`, max output tokens `5`, text input/output.

Execution was sequential in the required order KEY_1 through KEY_7. Each key received exactly one request. No retries, fallback, rotation, or concurrency were used.

## Result matrix

| Model | KEY_1 | KEY_2 | KEY_3 | KEY_4 | KEY_5 | KEY_6 | KEY_7 |
|---|---|---|---|---|---|---|---|
| `gemini-3.1-flash-lite` | SUCCESS | SUCCESS | SUCCESS | SUCCESS | SUCCESS | SUCCESS | SUCCESS |

## Per-key results

| Key | Masked identifier | HTTP | Latency | Input tokens | Output tokens | Total tokens | Classification |
|---|---|---:|---:|---:|---:|---:|---|
| KEY_1 | `...YWJA` | 200 | 1087.0 ms | 4 | 1 | 5 | SUCCESS |
| KEY_2 | `...4i6g` | 200 | 2394.2 ms | 4 | 1 | 5 | SUCCESS |
| KEY_3 | `..._Nxw` | 200 | 4170.5 ms | 4 | 1 | 5 | SUCCESS |
| KEY_4 | `...aBPw` | 200 | 676.1 ms | 4 | 1 | 5 | SUCCESS |
| KEY_5 | `...TAqA` | 200 | 3484.6 ms | 4 | 1 | 5 | SUCCESS |
| KEY_6 | `...QmsA` | 200 | 4112.7 ms | 4 | 1 | 5 | SUCCESS |
| KEY_7 | `...IjTA` | 200 | 849.9 ms | 4 | 1 | 5 | SUCCESS |

## Quota and project findings

- Successful keys: 7 of 7.
- Keys returning 429: none.
- Quota metric exhausted: none observed.
- RPM verified: UNKNOWN.
- TPM verified: UNKNOWN.
- RPD verified: UNKNOWN.
- Project IDs: UNKNOWN.
- Project grouping: UNKNOWN.
- Remaining quota: UNKNOWN.

The generation responses contained usage metadata but no project identity or quota-limit metadata. A successful one-request probe cannot establish RPM, TPM, or RPD capacity.

## Latency observation

Fastest response: KEY_4 at 676.1 ms.

Slowest response: KEY_3 at 4170.5 ms.

Average latency: approximately 2396.4 ms.

Latency is an observation from one request per key, not a stable performance ranking.

## Bluye suitability

`gemini-3.1-flash-lite` successfully generated a minimal text response on all seven keys at test time. It is therefore generation-compatible and currently usable for all seven keys based on this probe.

This test does not prove independent quota pools, sustained throughput, or production stability.

## Permanent model priority recorded

1. `gemini-flash-lite-latest`
2. `gemini-3.5-flash-lite`
3. `gemini-3.1-flash-lite`
4. `gemini-2.5-flash-lite`

## Final answers

1. Seven keys successfully generated responses.
2. No keys returned 429.
3. No quota metric was exhausted.
4. Shared project status is UNKNOWN; the API response did not expose project IDs.
5. RPM, TPM, and RPD limits are UNKNOWN from this test.
6. The model is suitable as a verified generation-compatible candidate for Bluye.
7. All seven keys should be considered usable for this model at the time of testing.

No Bluye source code or configuration was modified. The next model phase was not started.
