import json
import re
import struct
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    baseline = json.loads((root / "docs/images/capture.json").read_text())
    assert baseline["source"] == "native-window"
    viewport = baseline["viewport"]
    expected = [round(value * baseline["devicePixelRatio"]) for value in viewport]
    readme = (root / "README.md").read_text()
    images = re.findall(r'<img\b[^>]*src="(docs/images/[^"]+)"[^>]*>', readme)
    assert images, "README 没有功能截图"
    failures = []
    for match in re.finditer(r'<img\b[^>]*src="(docs/images/[^"]+)"[^>]*>', readme):
        path = root / match.group(1)
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", path
        size = list(struct.unpack(">II", data[16:24]))
        if size != expected:
            failures.append(f"{path.name}: {size}，实测原生视口要求 {expected}")
        if re.search(r"\bheight\s*=|\bstyle\s*=", match.group()):
            failures.append(f"{path.name}: README 不应指定截图高度或内联样式")
    if failures:
        raise SystemExit("\n".join(failures))
    print(
        json.dumps(
            {"screenshots": len(images), "viewport": viewport, "pixels": expected},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
