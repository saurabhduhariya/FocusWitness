"""Build the installed CLI's deterministic archive from reviewed fixture assets."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = (
    "dev/candidate",
    "dev/reference",
    "controls/never-open",
    "controls/reordered-rows-candidate",
    "controls/reordered-rows-reference",
)


def main() -> None:
    resources = ROOT / "src/focuswitness/resources"
    (resources / "requirements-export.lock").write_bytes(
        (ROOT / "requirements-export.lock").read_bytes()
    )
    paths = [
        ROOT / "examples/recorded-run/step-9.1-witness.zip",
        ROOT / "examples/gemini.json",
        ROOT / "examples/groq.json",
    ]
    for fixture in FIXTURES:
        paths.extend(sorted((ROOT / "fixtures" / fixture).iterdir()))
    with ZipFile(resources / "cli-assets.zip", "w") as archive:
        for path in paths:
            entry = ZipInfo(path.relative_to(ROOT).as_posix())
            archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    main()
