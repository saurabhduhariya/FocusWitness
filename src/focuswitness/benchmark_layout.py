"""Layout control for frozen static fixtures, with no page script injection."""

import re
from dataclasses import replace
from types import MappingProxyType

from focuswitness.contracts import (
    BuildAssetEntry,
    BuildManifest,
    compute_build_tree_hash,
    sha256_bytes,
)
from focuswitness.errors import ContractValidationError
from focuswitness.fixtures import BuildSnapshot

_BODY = re.compile(rb"<tbody\b[^>]*>(.*?)</tbody\s*>", re.I | re.S)
_ROWS = re.compile(rb"<tr\b[^>]*>.*?</tr\s*>", re.I | re.S)
_GROUPS = re.compile(rb"<section\s+role=[\"']group[\"'][^>]*>.*?</section\s*>", re.I | re.S)


def _reverse(document: bytes, nodes: list[re.Match[bytes]]) -> bytes:
    if len(nodes) < 2:
        raise ContractValidationError(
            "Expected a frozen fixture with movable sibling controls", stage="benchmark"
        )
    parts = []
    cursor = 0
    for slot, content in zip(nodes, reversed(nodes), strict=True):
        parts.extend((document[cursor : slot.start()], content.group()))
        cursor = slot.end()
    return b"".join((*parts, document[cursor:]))


def reordered(build: BuildSnapshot) -> BuildSnapshot:
    build.verify_integrity()
    entry = build.assets[build.build_ref.entry]
    bodies = tuple(_BODY.finditer(entry.data))
    if len(bodies) == 1:
        body = bodies[0]
        data = (
            entry.data[: body.start(1)]
            + _reverse(body[1], list(_ROWS.finditer(body[1])))
            + entry.data[body.end(1) :]
        )
    else:
        data = _reverse(entry.data, list(_GROUPS.finditer(entry.data)))
    changed = replace(entry, data=data, size=len(data), sha256=sha256_bytes(data))
    assets = dict(build.assets) | {entry.path: changed}
    inventory = tuple(
        BuildAssetEntry(path=path, mime=asset.mime, size=asset.size, sha256=asset.sha256)
        for path, asset in sorted(assets.items())
    )
    tree = compute_build_tree_hash(inventory, entry.path)
    manifest = BuildManifest(
        build_id=build.build_ref.id, entry=entry.path, assets=inventory, tree_hash=tree
    )
    result = BuildSnapshot(
        build.build_ref.model_copy(update={"tree_hash": tree}),
        manifest,
        MappingProxyType(assets),
        sum(asset.size for asset in assets.values()),
    )
    result.verify_integrity()
    return result
