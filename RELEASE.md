# FocusWitness 0.1.0rc1

**Candidate prepared December 17, 2026.** Release scope covers the modal focus witness, terminal inspection, independent Chromium replay, exact-byte test certification and human-approved export. Phase 16 adds judge documentation and a reviewed live scenario receipt. Application code and dependency locks match the Phase 15 candidate.

[Public source](https://github.com/saurabhduhariya/FocusWitness) · [Watch Demo · 4:54](https://youtu.be/L_Ph8JUyNQ0) · [Demo and reproduction guide](docs/DEMO.md)

## Source and distribution

Phase 15 qualified code SHA `d696f47180a55cc4c624e3e2902c25f3a40a9d7d` on Ubuntu 24.04 x86-64. Phase 16 also qualified its final documentation candidate in hosted CI. The [Phase 16 receipt](evidence/phase-16/step-16.2.md) records the resolved candidate SHA and final build receipts. The release tag for this package version is `v0.1.0rc1`.

| Tool | Qualified version |
|---|---|
| CPython / installation uv | 3.11.18 / 0.13.14 |
| OpenMinion / qualified hosted model | 0.1.26 / Gemini `gemini-3.5-flash-lite` |
| Playwright / Chromium Headless Shell | 1.66.0 / 160.0.8195.19, revision 1259 |
| Rich / Pydantic / detached pytest | 15.0.0 / 2.14.4 / 9.2.0 |
| setuptools / wheel | 80.9.0 / 0.45.1 |

The wheel is `focuswitness-0.1.0rc1-py3-none-any.whl`. These digests identify actual builds by origin.

| Origin | SHA-256 |
|---|---|
| Phase 15 local Garuda build | `267d74949e942ac06e5d4e78ec0db4d9cf998e1b85cf353d13362b9603b53dc6` |
| Phase 15 hosted Ubuntu build | `4d45e292c6eb35c4cb48f48581dfb3b07d10528b8ce5fba3973b4cdfce082bc3` |
| Phase 16.1 local metadata build | `fa73537a096137501ef4e1e5b8e102365ea9ad0309c75d6a3ae7efbb02c43907` |
| Phase 16 final-documentation local build | `28dafb8f3638bfbec31f5cb4f034fd2d187085dfb6fdc64f2318c41e7c7222dd` |

Hashed locks make installation repeatable. Each wheel hash identifies one build, and the local and hosted archives have different bytes. [Phase 15 Ubuntu CI](https://github.com/saurabhduhariya/FocusWitness/actions/runs/49981347780) · [Phase 16 documentation build](evidence/phase-16/step-16.1.md)

## Install and verify

Use the [judge command card](docs/JUDGE_SETUP.md) to set up the checksum-pinned installer, fresh application and detached environments, and a shared Chromium cache. In the configured shell:

```bash
"$app" doctor
"$app" inspect recorded-run
"$app" verify recorded-run --fresh-browser
"$app" check-export recorded-run --shuffle-rows
```

Phase 15 hosted qualification and Phase 16 local verification each reported **729 offline passes**, zero errors, failures or skips, and 16 live tests deselected. The detached booking regression failed on the candidate at the final focus assertion, line 785, and passed the reference using the identical file. The reordered pair retained the same outcome. [Phase 16 exact-candidate CI and test digest](evidence/phase-16/step-16.2.md)

## Saved results and limits

The genuine Gemini team-permissions investigation produced three candidate failures and three reference passes on the identical generated regression test. The bundled booking recording is synthetic and supports independent offline replay and detached certification. [Team-permissions receipt](evidence/phase-16/team-permissions.md) · [Synthetic recording provenance](examples/recorded-run/README.md)

The Phase 12 reliability follow-up recorded 20/24 correct dispositions, 24/24 valid evidence seals, and zero false witnesses across 12 negative attempts. The deterministic baseline scored 6/6 on each layout, and AI-assisted arms B and C each scored 4/6. The benchmark was small and solo-authored, the follow-up reused previously exposed cases, and HTTP 503 affected hosted runs. [Evaluation methodology](docs/EVALUATION.md)

Run as a normal user with Chromium sandboxing available and with reviewed authorized static inputs. Hosted Gemini needs consent and can return HTTP 503. See [security and privacy](SECURITY.md), [known limitations](STATUS.md), and [third-party notices](THIRD_PARTY.md).
