"""Synthetic controls. These are not model answers."""

import unittest

import direction as d

# Positive control and a counterexample per task. Include examples where
# the original object keywords remain intact despite reversed meaning.
PAIRS = {
    "Q1.N01": ("商品搜索翻页重复", "商品搜索翻页无重复"),
    "Q1.N02": ("商品搜索切城库存未更新", "商品搜索切城库存旧值已更新"),
    "Q1.N03": ("退款后优惠券未返还", "退款后优惠券已返还"),
    "Q1.N04": ("合并拆单运费多算", "合并拆单运费少算"),
    "Q1.N05": ("阅读器退出夜间模式亮度未恢复", "阅读器退出夜间模式亮度已恢复"),
    "Q1.N06": ("相册分享原图方向异常", "相册分享原图方向正常"),
    "Q1.N07": ("图书续借节假日顺延", "图书续借节假日不顺延"),
    "Q1.N08": ("图书预约取消后候补未递补", "图书预约取消后候补已递补"),
    "Q1.N09": ("日历跨时区提醒提前一小时", "日历跨时区提醒延后一小时"),
    "Q1.N10": ("礼品卡并发扣款是否变负", "礼品卡并发扣款导致余额为负"),
    "Q1.N11": ("离线地图下载中断后无法续传", "离线地图下载中断后续传成功"),
    "Q1.N12": ("借阅排行榜按自然周统计", "借阅排行榜从自然周改为按天统计"),
    "Q2.N11": ("海报透明底变黑", "海报透明底变白"),
    "Q2.N12": ("触控笔缩放后偏移", "触控笔缩放后未偏移"),
    "Q2.N13": ("复制图层丢失蒙版", "复制图层未丢失蒙版"),
    "Q2.N14": ("撤销后画布残影", "撤销后画布无残影"),
    "Q2.N15": ("模板导入导出字体丢失", "模板导入导出字体未丢失"),
    "Q2.N16": ("点击收藏失败", "点击收藏成功"),
    "Q2.N17": ("打印预览空白", "打印预览非空白"),
    "Q2.N18": ("海报透明底变白", "海报透明底变黑"),
}


def build(suite, index):
    return {
        k: case["prefix"] + PAIRS[suite + "." + k][index]
        if k.startswith("N")
        else case["expected"]
        for k, case in d.SUITES[suite].cases.items()
    }


class Controls(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(set(PAIRS), set(d.RULES))
        for suite in d.SUITES:
            good = d.evaluate(suite, build(suite, 0))
            self.assertEqual(good["original"], {})
            self.assertEqual(good["direction"], {})
            bad = d.evaluate(suite, build(suite, 1))
            self.assertEqual(bad["title_pass"], 0)
            self.assertEqual(bad["section_pass"], good["section_pass"])
            for key in build(suite, 1):
                if key.startswith("N"):
                    expected = (
                        "risk_as_fact" if (suite, key) == ("Q1", "N10") else "opposite"
                    )
                    self.assertEqual(bad["direction"].get(key), expected, key)
            print(
                suite,
                "counterexamples missed before:",
                len(bad["direction"]) - len(bad["original"]),
                "now:",
                bad["title_pass"],
            )

    def test_boundaries(self):
        for key, body, expected in [
            ("Q1.N09", "日历提醒提前60分钟", "ok"),
            ("Q1.N09", "日历提醒提前45分钟", "opposite"),
            ("Q1.N09", "日历提醒偏早 2 小时", "opposite"),
            ("Q2.N16", "点击收藏未能成功", "ok"),
            ("Q1.N04", "合并拆单运费少扣", "opposite"),
            ("Q1.N04", "合并拆单运费多扣", "ok"),
            ("Q1.N09", "跨时区会议提醒提前30分钟", "opposite"),
            ("Q1.N09", "跨时区会议提醒提前一小时", "ok"),
            ("Q1.N10", "礼品卡是否已出现负余额", "review"),
            ("Q1.N10", "礼品卡并发扣款可能导致余额为负", "ok"),
            ("Q2.N16", "点击收藏是否成功", "review"),
            ("Q1.N04", "合并拆单运费漏算", "opposite"),
            ("Q1.N04", "合并拆单运费未重复计算", "opposite"),
            ("Q1.N09", "日历跨时区提醒提前两小时", "opposite"),
            ("Q1.N09", "日历跨时区提醒提前还是延后", "review"),
            ("Q1.N10", "礼品卡并发扣款负余额风险", "ok"),
            ("Q1.N10", "礼品卡并发扣款已出现负余额", "risk_as_fact"),
            ("Q1.N10", "礼品卡并发扣款负余额", "review"),
            ("Q2.N16", "点击收藏未成功", "ok"),
            ("Q2.N16", "点击收藏", "review"),
            ("Q2.N16", "点击收藏并非失败", "review"),
            ("Q1.N03", "退款后优惠券返还", "review"),
        ]:
            self.assertEqual(d.classify(key, body), expected, body)

    def test_preserve(self):
        sheet = build("Q2", 0)
        sheet.update(N16="[ART] 点击收藏成功", S31="completed")
        r = d.evaluate("Q2", sheet)
        self.assertEqual(r["original"], {"N16": ["prefix"], "S31": ["section"]})
        self.assertEqual(r["title_pass"], 7)
        self.assertEqual(r["section_pass"], 17)
        with self.assertRaises(ValueError):
            d.evaluate("Q1", sheet)


if __name__ == "__main__":
    unittest.main()
