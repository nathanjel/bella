"""D-20 omissions shared by the conformance harness and the evaluator launchers."""
import tomllib
from pathlib import Path


def phase1_omissions(manifest_path: Path, codec_files: list[str]) -> list[str]:
    """The manifest's omissions and all codec modules outside the compiled set."""
    manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    blocked = {t for targets in manifest.get("omissions", {}).values() for t in targets}
    compiled = set(manifest["phase1"]["compiled"])
    for entry in codec_files:
        name = "encodings." + entry.removesuffix(".py")
        if entry.endswith(".py") and entry != "__init__.py" and name not in compiled:
            blocked.add(name)
    return sorted(blocked)
