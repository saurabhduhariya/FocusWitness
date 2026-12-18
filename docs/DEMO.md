# FocusWitness demonstration

**[Watch Demo on YouTube · 4:54](https://youtu.be/L_Ph8JUyNQ0)**

## Gemini-backed team-permissions investigation

Finance, Engineering and Support each have a **Manage access** button. In the genuine Gemini 3.5 Flash-Lite run through OpenMinion 0.1.26, the agent used the Finance group and the observations returned by its tools to identify the intended opener. The candidate returned focus to Engineering after Escape. The reference returned it to Finance. The saved run records six successful provider responses and three completed browser tool calls. [Runnable input](../examples/team-permissions/README.md) · [Reviewed live receipt](../evidence/phase-16/team-permissions.md)

## Bundled synthetic booking reproduction

The public `recorded-run` example packages a synthetic booking recording. Use it to inspect sealed evidence, replay the keyboard interaction in fresh Chromium contexts and certify the generated test on the candidate and reference without an API key. The generated test also runs in an ordinary pytest environment with no agent runtime. [Recording provenance](../examples/recorded-run/README.md) · [Judge setup and detached pytest commands](JUDGE_SETUP.md)

## Independent checks

Fresh replay verifies the modal lifecycle and final focus against a human-confirmed expectation. Detached pytest checks the same file on both builds. In the team-permissions run, that file failed at the focus assertion in three candidate trials and passed in three reference trials. The team-permissions run sits outside the frozen evaluation. [Evaluation and limitations](EVALUATION.md)

## Reviewed captures

- [Terminal dashboard](../evidence/phase-14/screens/dashboard-refined-120.png) shows the offline entry point.
- [Bundled booking comparison](assets/booking-comparison.png) shows the synthetic candidate and reference.
- [Team Access Management pipeline](assets/team-permissions-live.webp) shows the genuine operator capture.

[Release information](../RELEASE.md) · [Source repository](https://github.com/saurabhduhariya/FocusWitness) · [Cortensor Hackathon #5](https://docs.cortensor.network/community-and-ecosystem/hackathon/hackathon-5) · [DoraHacks event](https://dorahacks.io/hackathon/2418/detail)
