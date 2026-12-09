# Corrected ordinary-completion live verification

Verdict: **FAIL**. The actual proposal-to-lesson request completed, but no valid artifact was produced.

Preflight used the cached Explore projects proposal, confirmed a cold lesson cache and captured the reviewed request SHA-256 `b68b16bf0b0c20436f36cfeccddd6cadd85563b005b558899349a0e2bdff187c` (6,251 bytes). The pinned indexed excerpts matched the Git revision. The isolated request enabled sharing only for that repository and restored the original permissions afterward.

Groq returned HTTP 200, served `openai/gpt-oss-120b`, finish `stop`, 1,584 input tokens and 467 output tokens (217 reasoning), in 2,671 ms at the adapter. JSON extraction succeeded. The generated three facts used `refs: [70]` for every fact; only evidence numbers 1 and 2 existed. Local citation validation therefore rejected the output. The generation correctly named the More work project list and described names, descriptions, tools and conditional links, but its claim of safe external navigation is broader than the source establishes. It chose a story, no analogy and no experiment. No validated interactive artifact exists.

Chromium displayed the deterministic source-excerpt fallback at desktop and mobile widths. Local screenshots: `test-results/v45/live-acceptance/ordinary-corrected/actual-response.png` and `actual-mobile.png`. No lesson depth switching, interactive teaching or cached reopening could be verified. The actual response and diagnostics remain in the same directory. Browser inspection is implementation verification, not independent acceptance.

One physical Groq request, no retry, provider fallback request, remote embedding or image request. The seven reserved pilot slots remain untouched. Production provider defaults were not changed. The response's invalid source numbers establish a contract-compliance failure; the reason the model selected 70 is unknown. Personal alpha readiness for live interactive teaching remains unverified.
