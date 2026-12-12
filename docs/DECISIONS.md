# Development decisions

- Keep the published OpenMinion 0.1.26 pin and CPython 3.11.18. Develop on the existing Garuda machine and retain Ubuntu 24.04 x86-64 as the release verification baseline.
- Use existing uv for pinned interpreter acquisition, project lock, editable install and tooling. This replaces pip-tools and the proposed initial requirements.in / requirements.lock. Setuptools remains the build backend. The detached export environment belongs to its assigned phase.
- Use stdlib argparse for the future CLI. Rich and Typer arrive as OpenMinion transitive dependencies. FocusWitness has no direct dependency on either.
- Keep the plan and its internal links under docs/planning. Preserve the existing MIT license and configured Git remote. The setup CI workflow checks the setup test directory only. Release CI stays in Phase 15.
- Trial Ollama with qwen2.5:3b on CPU. Decide its suitability from actual Phase 1 results. Available focused hours and model permission remain pending. Use the [schedule and scope cuts](planning/planning/DELIVERY.md#23-solo-schedule-and-checkpoints) and preserve private raw run data separately from reviewed shareable evidence.
- Review the [setup report](planning/SETUP_REPORT.md) for source findings and runtime deviations.
