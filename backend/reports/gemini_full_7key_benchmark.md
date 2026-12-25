# Bluye Gemini 7-Key Benchmark — Partial Run

Date: 2026-12-13

## Scope

Phase A discovered 70 models per key, with 51 models advertising `generateContent`.
Phase B was planned as 357 sequential generation requests (51 models × 7 keys).

The run intentionally stopped after 2 requests when Google returned explicit project/model quota exhaustion. No retries, fallback, key rotation, concurrency, audio, images, or large prompts were used.

## Results

| Test | Key | Model | HTTP | Result | Details |
|---:|---|---|---:|---|---|
| 1 | KEY_1 `(...YWJA)` | `gemini-2.5-flash-preview-tts` | 400 | Failed | Text response modality is unsupported; model accepts AUDIO output. |
| 2 | KEY_1 `(...YWJA)` | `gemini-2.5-pro-preview-tts` | 429 | Failed | Explicit project/model quota exhaustion. |

The second response reported:

- Status: `RESOURCE_EXHAUSTED`
- Quota metric: `generativelanguage.googleapis.com/generate_content_free_tier_requests`
- Quota ID: `GenerateRequestsPerDayPerProjectPerModel-FreeTier`
- Limit: `0`
- Dimension: model-specific, with location `global`
- Reported model: `gemini-2.5-pro-tts`
- Retry delay: approximately `866335` seconds (about 24 hours)
- Additional quota violations also mentioned requests-per-minute and input-tokens-per-minute limits.

## Why the run stopped

The 429 explicitly identifies a project/model free-tier quota pool and a daily limit of zero. Continuing would unnecessarily send generation requests against a quota pool already reported as exhausted. The remaining 355 combinations are untested, not successful or failed.

## Key/project findings

The model-list endpoint does not expose Google Cloud project IDs. Project grouping therefore remains UNKNOWN. The 429 proves a project-scoped quota dimension for the tested request, but it does not prove whether all seven configured keys belong to that same project.

## Important limitation

This partial result does not identify the best model, best key, or complete compatibility matrix. It only establishes that the first tested TTS model is incompatible with the requested text output and that the second tested model is currently blocked by an explicit project/model free-tier quota.
