"""Read only the simple key: value story header; prose is never interpreted."""

from pathlib import Path


def read_stories(directory):
    stories = []
    for path in sorted((Path(directory) / "stories").glob("*.md")):
        header = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                break
            key, separator, value = line.partition(":")
            if not separator:
                raise ValueError(f"invalid story header in {path.name}: {line}")
            key = key.strip()
            if key in header:
                raise ValueError(f"duplicate story header: {key}")
            header[key] = value.strip()
        header["claims"] = [claim.strip() for claim in header.get("claims", "").split(",") if claim.strip()]
        header["slug"] = path.stem
        stories.append(header)
    return stories
