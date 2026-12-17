# Security and privacy

## Supported use

Operate FocusWitness as a normal unprivileged user on a supported Linux x86-64 host. Provide reviewed local static builds you own or are authorized to investigate. The app assumes the operator has reviewed the supplied assets and synthetic complaint. Arbitrary sites, logged-in applications, untrusted packages and general accessibility auditing are outside the supported scope.

## Enforced boundaries

| Boundary | Control and regression evidence |
|---|---|
| Static build and browser | Intake validates roots, rejects symlinks and bounds inputs. A loopback server serves a selected snapshot with a restrictive CSP. Chromium launches with its sandbox enabled. The browser blocks service workers and restricts network and navigation to the approved local snapshot. [Static intake and browser isolation tests](tests/browser/test_isolation.py) |
| Provider disclosure | Hosted execution requires affirmative disclosure consent. The selected model can receive the complaint, confirmed behavior and bounded candidate observations and tool outputs. Use synthetic data suitable for the selected provider. Reference contents and verifier results stay out of the authoring prompt. [Exposure tests](tests/integration/test_exposure.py) · [CLI author tests](tests/e2e/test_cli_author.py) |
| Model capability | The candidate-only agent has scoped observation and guarded physical-key tools. Host checks constrain targets, paths and effects. Shell, arbitrary JavaScript evaluation, arbitrary filesystem or network access, and publication are outside the agent tool surface. [Tool controls](tests/integration/test_tools.py) · [Dispatch and scope tests](tests/integration/test_exposure.py) |
| Intent and evidence | The confirmed intent is hash-bound to approved behavior. Evidence inspection validates sealed artifacts. Digests detect inconsistency relative to a known manifest. Trust in a shared bundle still depends on its source, since a party able to replace the contents and entire manifest can make a different bundle. [Evidence tests](tests/integration/test_evidence.py) |
| Detached execution | Only host-rendered test bytes matching certification input are executed. The isolated interpreter uses the pinned export lock, without OpenMinion or FocusWitness installed. [Detached tests](tests/export/test_detached.py) |
| Publication and cleanup | File publication requires explicit approval for the reviewed digest and destination. The package rejects unsafe paths and avoids replacing an existing file. Bounded operations and cancellation reap owned workers. Terminal jobs isolate subprocess output from the interface. [Publication tests](tests/integration/test_publish.py) · [Recovery tests](tests/integration/test_recovery.py) · [Terminal tests](tests/tui/test_terminal.py) |

Playwright routing and the Chromium sandbox provide application-level controls. They are not an operating-system network isolation policy. Use a separately controlled host environment when stronger egress isolation is required. Avoid running with elevated privileges or disabling the Chromium sandbox.

## Credentials and local evidence

Provide credentials privately through the environment for the selected provider. Keep secrets out of case JSON, examples, screenshots and shared run directories. A provider has its own data handling and availability policies. Browser and detached pytest subprocesses use restricted environments. Run-scoped SDK data stays separate from the user's global SDK configuration.

Run directories are private local artifacts and can contain complaints, accessible labels, and evidence about authorized builds. Secret detection and bounded projections reduce exposure, but cannot identify every sensitive business fact. Review any bundle, screenshot, terminal recording or exported artifact before sharing it. Share reviewed evidence separately from raw runtime directories. Gemini signature parts used for the native continuation are held in memory rather than included in public receipts.

## Failure behavior

Provider throttling, HTTP 503, timeout, unsupported controls and incomplete certification can produce an inconclusive result. Recorded inspection and fresh offline replay remain available during provider outages. A sealed inconclusive run documents the limitation and supplies no certified witness. [Hosted configuration and offline reproduction](docs/JUDGE_SETUP.md)

## Reporting a vulnerability

Use GitHub's **Report a vulnerability** option on the repository's Security tab when available. If it is unavailable, open a minimal issue asking the maintainer for a private reporting channel. Share only a non-sensitive description in public. Supply the affected version, scope, safe reproduction and a sanitized artifact through the private channel once established.
