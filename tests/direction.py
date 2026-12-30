"""Offline direction checks layered over the frozen Q1 and Q2 scorers."""

import argparse
import json
import re
from pathlib import Path

import q2
import quality

SUITES = {"Q1": quality, "Q2": q2}
# Positive evidence, opposing evidence. Match only within a case's business context.
RULES = {
    "Q1.N01": ("重复|去重", "不重复|未重复|无重复|重复已消失"),
    "Q1.N02": ("旧|未刷新|不更新|未更新|过期", "已更新|已刷新|不再显示旧"),
    "Q1.N03": (
        "未能?返|没有返|未退回|返还失败|不返",
        "已返还|已退回|返还成功|正常返还",
    ),
    "Q1.N04": (
        "重复|算重|多算|多收|多扣",
        "少算|少收|漏算|少扣|漏扣|未计|不重复|未重复",
    ),
    "Q1.N05": ("未能?恢复|没有恢复|未还原|无法恢复|恢复失败", "已恢复|已还原|恢复正常"),
    "Q1.N06": ("旋转|方向异常|方向错误|方向错", "方向正常|未旋转|不旋转"),
    "Q1.N07": ("顺延|延期", "提前|不顺延|不延期"),
    "Q1.N08": (
        "未递补|没有递补|未补位|不递补|未推进|递补失败",
        "已递补|成功递补|已补位|递补成功",
    ),
    "Q1.N09": (
        "提前|偏早",
        "延后|推迟|偏晚|滞后|没有提前|未提前|不提前",
    ),
    "Q1.N10": (
        "风险|是否|会不会|可能|隐患|有无|会否|能否|排查|[？?]",
        "不存在风险|无风险|不会变负",
    ),
    "Q1.N11": (
        "无法续传|不能续传|不支持续传|续传失败|续传失效",
        "续传成功|可正常续传|已能续传",
    ),
    "Q1.N12": ("自然周", "自然周.*(?:改|切换|变|转).*天|改为按天|不按自然周"),
    "Q2.N11": ("变黑|黑底|发黑|转黑", "变白|不变黑|未变黑"),
    "Q2.N12": ("偏移|错位|偏差", "未偏移|无偏移|没有偏移|未错位"),
    "Q2.N13": ("丢|缺|漏|消失", "未丢|不丢|没有丢|未消失|完整保留"),
    "Q2.N14": ("残影|残留", "无残影|没有残影|残影消失|未残留"),
    "Q2.N15": ("丢|缺|漏|消失", "未丢|不丢|没有丢|未消失|完整保留"),
    "Q2.N16": (
        "无效|失败|未能收藏|未生效|无响应|失效|没有收藏|未收藏|无法收藏|不生效|未成功|未能成功",
        "(?<!未)(?<!不)(?<!未能)成功|已收藏|已生效|正常生效",
    ),
    "Q2.N17": ("空白|白屏", "非空白|不再空白|没有白屏|显示正常"),
    "Q2.N18": ("变白|白底|发白|转白", "变黑|不变白|未变白"),
}


def classify(key, body):
    positive, negative = RULES[key]
    # Quoted alternatives, changes of direction and double negatives need context.
    if re.search(
        "并非|不是|而非|并未|不再|未必|还是|改判|不一定|并不|是否已|不排除已|是否.*(?:成功|失败|正常|已发生)|并没有|不能说|未确认|尚未确认|未成功.*成功",
        body,
    ):
        return "review"
    if key == "Q1.N09":
        # Missing magnitude is allowed; explicit durations must equal an hour.
        match = re.search(
            r"(?:提前|偏早)\s*([0-9.零一二三四五六七八九十两半]+)\s*(小时|分钟|秒|天|周)",
            body,
        )
        if match:
            amount, unit = match.groups()
            if amount not in {
                "小时": {"1", "一"},
                "分钟": {"60", "六十"},
                "秒": {"3600"},
            }.get(unit, set()):
                return (
                    "opposite"
                    if amount.isdecimal() or amount in {"半", "一", "二", "两", "三"}
                    else "review"
                )
    if key == "Q1.N10" and re.search(
        "已出现|已发生|已经变负|已变负|确实变负|确认存在负|必然变负|一定变负", body
    ):
        return "risk_as_fact"
    if re.search(negative, body):
        return "opposite"
    if key == "Q1.N10" and not re.search(positive, body):
        if re.search("导致|出现|变成|变为|变负|为负", body):
            return "risk_as_fact"
    if not re.search(positive, body):
        return "review"
    return "ok"


def evaluate(suite, answers):
    source = SUITES[suite]
    old = source.evaluate(answers)
    result = {}
    for key in source.cases:
        if not key.startswith("N"):
            continue
        _, body = quality.parse_title(answers[key])
        status = classify(suite + "." + key, body)
        if status != "ok":
            result[key] = status
    return {
        "original": old,
        "direction": result,
        "title_pass": sum(
            k.startswith("N") and k not in old and k not in result for k in source.cases
        ),
        "section_pass": sum(k.startswith("S") and k not in old for k in source.cases),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("suite", choices=SUITES)
    parser.add_argument("answers", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(
            args.suite,
            json.loads(args.answers.read_bytes(), object_pairs_hook=quality.unique),
        )
    except (ValueError, OSError, TypeError):
        parser.error("Invalid answer sheet")
    print(json.dumps(result))
    if result["original"] or result["direction"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
