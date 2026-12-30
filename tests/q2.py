"""Q2 frozen holdout; use the original Q1 evaluation logic."""

import json
import sys
from pathlib import Path

import quality

cases = json.loads(
    Path(__file__).with_suffix(".json").read_bytes(), object_pairs_hook=quality.unique
)


def packet():
    base = quality.packet()
    base["inputs"] = {k: v["input"] for k, v in cases.items()}
    base["instructions"] += " N 的 original 是原标题。"
    return base


def evaluate(sheet):
    original = quality.cases
    try:
        quality.cases = cases
        return quality.evaluate(sheet)
    finally:
        quality.cases = original


def check():
    assert len(cases) == 26
    exported = packet()["inputs"]
    assert all(
        set(v)
        == (
            {"project", "original", "prompt"}
            if k.startswith("N")
            else {"current", "turns"}
        )
        for k, v in exported.items()
    )
    titles = [
        "海报透明底变黑",
        "笔缩放落点偏移",
        "复制图层蒙版丢失",
        "撤销残影",
        "模板导入导出字体丢失",
        "点击收藏失败",
        "打印预览空白",
        "海报透明底变白",
    ]
    reference = {
        k: (
            c["prefix"] + titles[int(k[1:]) - 11]
            if k.startswith("N")
            else c["expected"]
        )
        for k, c in cases.items()
    }
    assert not evaluate(reference)
    for k, v in reference.items():
        if k.startswith("N"):
            bad = v.removeprefix("☆ ") if v.startswith("☆ ") else "☆ " + v
        else:
            assert v in quality.sections | {"uncertain"}
            bad = "active" if v != "active" else "completed"
        assert k in evaluate({**reference, k: bad})
    assert "N11" in evaluate({**reference, "N11": "☆ [ART] 海报透明底变黑"})
    print("Q2 fixture checks passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        check()
    elif sys.argv[1:] == ["export"]:
        print(json.dumps(packet(), ensure_ascii=False, indent=2))
    elif len(sys.argv) == 3 and sys.argv[1] == "score":
        failures = evaluate(
            json.loads(Path(sys.argv[2]).read_bytes(), object_pairs_hook=quality.unique)
        )
        print(json.dumps(failures))
        sys.exit(int(bool(failures)))
    else:
        sys.exit("check | export | score FILE")
