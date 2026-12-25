# Bluye — Complete Gemini API Model, Free-Tier, Reachability & Quota Forensic Audit

**Audit Date:** December 6, 2026 (`2026-12-06T16:50+05:30`)  
**Project:** `D:\Bluye`  
**Mode:** STRICTLY READ-ONLY (Zero code, `.env`, registry, or Docker changes)

---

## 1. Executive Summary & Root Cause of Current STT Failure

- **All 7 API key slots (`slot_1`..`slot_7`)** are configured, valid, and authenticate cleanly against `GET https://generativelanguage.googleapis.com/v1beta/models` (discovering **67 models** per slot).
- **Root Cause of `404 Not Found` in `GeminiAudioSTT`:**  
  Bluye's `google-genai` client calls the **`v1`** endpoint (`https://generativelanguage.googleapis.com/v1/models/gemini-flash-lite-latest:generateContent`), which returns **`HTTP 404 Not Found`**. On **`v1beta`**, `gemini-flash-lite-latest` IS present and `REACHABLE` for both text and audio.
- **Key-Slot Divergence:** `gemini-2.5-flash-lite` is **`REACHABLE`** on `slot_1` and `slot_2`, but returns **`NOT_FOUND`** on `slot_3`–`slot_7`.
- **Verified Audio + Text Reachable Models (on `v1beta`):** `gemini-2.5-flash`, `gemini-2.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.5-flash-lite`, `gemini-3-flash-preview`, `gemini-3.1-flash-lite-preview`, and `gemini-flash-lite-latest`.

---

## 2. Bluye's Existing Model Assignments

| Component | Source File | Current Value | Status |
|---|---|---|---|
| **Audio STT (`HYBRID_STT_MODEL`)** | `backend/assistant/config.py:137`, `backend/assistant/stt/cloud.py:69` | `gemini-flash-lite-latest` (from `LOW_LATENCY_TEXT` profile) | **FAILING (`404` on `v1`)** |
| **Primary LLM (`GEMINI_PRIMARY_MODEL`)** | `backend/assistant/config.py:44`, `data/gemini_model_registry.json` | `gemini-flash-lite-latest` | **404 on `v1`** (falls back via `GeminiClient`) |
| **Fallback Models** | `backend/assistant/config.py:32-34` | `gemini-2.5-flash-lite, gemini-2.5-flash` | Both **REACHABLE** (text + audio) |

---

## 3. Deliverables Index
1. [GEMINI_MODEL_MATRIX.json](file:///d:/Bluye/docs/gemini_audit/GEMINI_MODEL_MATRIX.json) — Complete JSON matrix of all 67 discovered models, token limits, supported methods, and reachability.
2. [GEMINI_KEY_SLOT_REPORT.md](file:///d:/Bluye/docs/gemini_audit/GEMINI_KEY_SLOT_REPORT.md) — Masked per-slot authentication and reachability results.
3. [GEMINI_FREE_TIER_QUOTA_REPORT.md](file:///d:/Bluye/docs/gemini_audit/GEMINI_FREE_TIER_QUOTA_REPORT.md) — Free-tier vs paid classification, token limits, and quota verification.
4. [BLUYE_MODEL_RECOMMENDATIONS.md](file:///d:/Bluye/docs/gemini_audit/BLUYE_MODEL_RECOMMENDATIONS.md) — Ranked STT, LLM, and fallback recommendations.
