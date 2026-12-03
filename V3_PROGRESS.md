# V3 progress

- Current: Milestone 2, structured walkthrough generation and caching.
- Milestone 1: deterministic compiler implemented and verified on indexed ItsDangerous; collected Serializer.loads (serializer.py:328-343), Serializer.load_payload (243-269), Serializer.iter_unsigners (287-307), Signer.unsign (signer.py:244-256), and Signer.verify_signature (227-242). Actual source ranges and hashes checked; repeated compilation was identical; estimated total 6,274 tokens.
- Decision: unresolved graph calls produce explicitly labeled lexical candidates, never proven runtime connections. Existing Gemini settings are unchanged.
- Tests: context compiler fixture passed; indexed-repository deterministic gate passed. No Groq calls used.
- Limitations: test evidence was not established; ranking and repository inventory are deliberately bounded and do not establish complete coverage. Further compiler strategies and richer cross-layer enrichment remain future work.
- Next: implement and verify grounded walkthrough generation and persistent cache; at most two Groq requests remain.
