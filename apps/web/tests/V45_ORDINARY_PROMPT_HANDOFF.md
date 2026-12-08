# Ordinary completion contract handoff

The ordinary-completion instruction now includes the authoritative compact JSON schema, a minimal validated example, citation rules, and guidance to preserve conditions and explain analogy limits. The schema comes from the existing compact contract. The strict experiment's prompt and schema are unchanged. The ordinary cache identity includes the new prompt.

The offline capture prepared one request for Groq openai/gpt-oss-120b, low reasoning, with a 3,072-token completion ceiling. It retains the previously reviewed MyPortfolio revision 010aa3ac and ProjectIndex.tsx ranges 28–53 and 1–26, their order, question and evidence identifiers. Compared with the previous ordinary request, only the system instructions changed.

The serialized request is 6,251 bytes with SHA-256 b68b16bf0b0c20436f36cfeccddd6cadd85563b005b558899349a0e2bdff187c. Reproduce the capture with the command in V45_GENERATION_DIAGNOSTICS.md. The capture transport is mocked and cannot send requests.

Focused checks passed 26 tests and Ruff. Zero live inference, embedding or image requests were made. The seven reserved pilot slots remain untouched. A single new physical request requires separate explicit authorization and the same scoped source-sharing controls. Successful schema validation will still require manual review of source support and analogy accuracy.
