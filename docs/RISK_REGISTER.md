# Risk register

Use the [approved risk table](planning/planning/DELIVERY.md#25-risk-and-contingency-register) for R01–R27, owners, severity, detection and gates.

| Setup observation | Plan risk | Gate |
|---|---|---|
| Garuda is outside Playwright's published Linux support matrix. The command sandbox blocks a system call Chromium needs. | R07–R08 | Run the matching browser with Chromium sandboxing enabled from an ordinary non-root terminal on the chosen build host. Retain Ubuntu 24.04 for release verification. |
| Ollama weights and real tool reliability are unverified. Initial RAM headroom is limited and GPU acceleration is unverified. | R03–R06, R17–R18 | Supply one compatible local or already authorized hosted model. Complete Phase 1 Step 1.1 and the native tool gate in Step 1.2. |
| Ollama setup reports configured provider as unverified. Stock SDK dispatch still requires evidence. | R02, R16 | Validate the exact profile and effective tool exposure in the assigned Phase 1 experiment. |
| Exact DoraHacks cutoff, PR destination, live fields and focused-hours capacity await entrant checks. | R22–R23 | Use the December 17 internal target and record the current form, target and available focus time. |
