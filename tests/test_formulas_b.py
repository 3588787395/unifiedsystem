"""family_b 增补函数（任务 5·B 批）单元测试。

覆盖设计规范 v1.4 §13.4.2 形态 B 缺失 5 函数：rolling_cov /
rolling_corr / EWMA_cov / EWMA_corr / ADX。独立于
tests/test_formulas.py（该文件任务 5 期间冻结）。批参照交叉验证依据
§19.40（docs/deepseek_text_20261109_27e47a.txt:1591-1592：「形态 B
增量算法与批量计算交叉验证通过；数值稳定性纳入验收」），用 family_a
现成函数（cov/corr/ewma_vol）与测试内显式重算双路。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import json
import math
import random
import unittest

import formulas.family_a as family_a
import formulas.family_b as family_b


def _rel_close(actual, expected, tol=1e-9):
    if actual == expected:
        return True
    return abs(actual - expected) <= tol * max(abs(actual), abs(expected))


def _assert_series_close(testcase, actual, expected, tol=1e-9, label=""):
    testcase.assertEqual(len(actual), len(expected), f"{label}: 长度不一致")
    for i, (a, e) in enumerate(zip(actual, expected)):
        if e is None or a is None:
            testcase.assertEqual(a, e, f"{label}[{i}]")
        else:
            testcase.assertTrue(_rel_close(a, e, tol), f"{label}[{i}]: {a} !~ {e}")


def _run_steps(init_state, step, items):
    state = init_state
    outs = []
    for item in items:
        state, y = step(state, item)
        outs.append(y)
    return state, outs


class RollingPairTests(unittest.TestCase):
    def test_rolling_cov(self):
        # 手算锚（w=2）：(1,2),(3,4) → cov=1.0；满窗替换 (5,0) → cov=-2.0
        _, outs = _run_steps(
            family_b.rolling_cov_init(2),
            family_b.rolling_cov,
            [(1.0, 2.0), (3.0, 4.0), (5.0, 0.0)],
        )
        self.assertEqual(outs, [None, 1.0, -2.0])
        # §19.40（27e47a:1591-1592）批参照交叉验证：每步满窗输出 ≡ family_a.cov（seed=17 双流）
        rng = random.Random(17)
        xs = [rng.uniform(50.0, 150.0) for _ in range(40)]
        ys = [0.3 * x + rng.gauss(0.0, 5.0) for x in xs]
        w = 6
        _, outs = _run_steps(
            family_b.rolling_cov_init(w), family_b.rolling_cov, list(zip(xs, ys))
        )
        for i in range(w - 1, len(xs)):
            expected = family_a.cov(xs[i - w + 1 : i + 1], ys[i - w + 1 : i + 1])
            self.assertTrue(_rel_close(outs[i], expected, 1e-9), f"step {i}")

    def test_rolling_cov_stability(self):
        # w==1 快路径：单点窗口 cov 恒 0.0，无 /(w-1) 除零
        _, outs = _run_steps(
            family_b.rolling_cov_init(1),
            family_b.rolling_cov,
            [(3.0, 7.0), (4.0, 1.0), (5.0, 2.0)],
        )
        self.assertEqual(outs, [0.0, 0.0, 0.0])
        # 常量对：满窗协方差为 0
        _, outs = _run_steps(
            family_b.rolling_cov_init(3), family_b.rolling_cov, [(2.0, 5.0)] * 5
        )
        self.assertEqual(outs[:2], [None, None])
        for y in outs[2:]:
            self.assertEqual(y, 0.0)
        # 非法窗口
        with self.assertRaises(ValueError):
            family_b.rolling_cov_init(0)
        # NaN 污染均值/矩后永久传播（Welford 全流累计量，窗口滑出不恢复）
        poisoned = [
            (1.0, 1.0),
            (2.0, 2.0),
            (float("nan"), 3.0),
            (4.0, 4.0),
            (5.0, 5.0),
            (6.0, 6.0),
        ]
        _, outs = _run_steps(
            family_b.rolling_cov_init(2), family_b.rolling_cov, poisoned
        )
        self.assertIsNone(outs[0])
        self.assertEqual(outs[1], 0.25)  # cov([1,2],[1,2]) = 0.25
        for i in range(2, 6):
            self.assertTrue(math.isnan(outs[i]), f"outs[{i}] 须为 NaN")

    def test_rolling_corr(self):
        # 手算锚（w=2）：完美同向 → 1.0；满窗替换完美反向 → -1.0
        _, outs = _run_steps(
            family_b.rolling_corr_init(2),
            family_b.rolling_corr,
            [(1.0, 2.0), (3.0, 4.0), (5.0, 0.0)],
        )
        self.assertEqual(outs, [None, 1.0, -1.0])
        # §19.40（27e47a:1591-1592）批参照交叉验证：每步满窗输出 ≡ family_a.corr（seed=17 同双流）
        rng = random.Random(17)
        xs = [rng.uniform(50.0, 150.0) for _ in range(40)]
        ys = [0.3 * x + rng.gauss(0.0, 5.0) for x in xs]
        w = 6
        _, outs = _run_steps(
            family_b.rolling_corr_init(w), family_b.rolling_corr, list(zip(xs, ys))
        )
        for i in range(w - 1, len(xs)):
            expected = family_a.corr(xs[i - w + 1 : i + 1], ys[i - w + 1 : i + 1])
            self.assertTrue(_rel_close(outs[i], expected, 1e-9), f"step {i}")

    def test_rolling_corr_stability(self):
        # 常量对：双零方差 → 0.0（family_a.corr 同约）
        _, outs = _run_steps(
            family_b.rolling_corr_init(3), family_b.rolling_corr, [(2.0, 5.0)] * 4
        )
        self.assertEqual(outs[:2], [None, None])
        for y in outs[2:]:
            self.assertEqual(y, 0.0)
        # x 恒定、y 变化：m2x=0 → 0.0
        _, outs = _run_steps(
            family_b.rolling_corr_init(3),
            family_b.rolling_corr,
            [(2.0, 1.0), (2.0, 2.0), (2.0, 3.0), (2.0, 4.0)],
        )
        self.assertEqual(outs[2:], [0.0, 0.0])
        # w==1 快路径：单点方差 0 → 0.0，无除零
        _, outs = _run_steps(
            family_b.rolling_corr_init(1),
            family_b.rolling_corr,
            [(3.0, 7.0), (4.0, 1.0)],
        )
        self.assertEqual(outs, [0.0, 0.0])
        # 非法窗口 / NaN 污染后永久传播
        with self.assertRaises(ValueError):
            family_b.rolling_corr_init(0)
        poisoned = [
            (1.0, 1.0),
            (2.0, 2.0),
            (float("nan"), 3.0),
            (4.0, 4.0),
        ]
        _, outs = _run_steps(
            family_b.rolling_corr_init(2), family_b.rolling_corr, poisoned
        )
        self.assertEqual(outs[1], 1.0)
        for i in (2, 3):
            self.assertTrue(math.isnan(outs[i]), f"outs[{i}] 须为 NaN")


class EwmaPairTests(unittest.TestCase):
    def test_ewma_cov(self):
        # 手算锚（λ=0.5）：(2,3) → 6.0；(1,1) → 0.5*6+0.5*1 = 3.5
        _, outs = _run_steps(
            family_b.ewma_cov_init(0.5),
            family_b.ewma_cov,
            [(2.0, 3.0), (1.0, 1.0)],
        )
        self.assertEqual(outs, [6.0, 3.5])
        # §19.40（27e47a:1591-1592）批参照交叉验证①：测试内显式递推独立重算（seed=23 双流, 1e-12）
        rng = random.Random(23)
        pairs = [(rng.gauss(0.0, 0.02), rng.gauss(0.0, 0.01)) for _ in range(50)]
        lam = 0.94
        s_xy = pairs[0][0] * pairs[0][1]
        expected = [s_xy]
        for x, y in pairs[1:]:
            s_xy = lam * s_xy + (1.0 - lam) * x * y
            expected.append(s_xy)
        _, outs = _run_steps(family_b.ewma_cov_init(lam), family_b.ewma_cov, pairs)
        _assert_series_close(self, outs, expected, 1e-12, "ewma_cov")
        # 批参照交叉验证②：对角线 S_xx(r,r) 递推 ≡ family_a.ewma_vol(r) 的方差（开方比对）
        rets = [x for x, _ in pairs]
        vol_outs = family_a.ewma_vol(rets, lam)
        _, diag = _run_steps(
            family_b.ewma_cov_init(lam), family_b.ewma_cov, [(r, r) for r in rets]
        )
        _assert_series_close(
            self, [math.sqrt(v) for v in diag], vol_outs, 1e-12, "ewma_cov.diag"
        )

    def test_ewma_cov_stability(self):
        # 非法 lam（(0,1) 开区间两端及界外均拒绝）
        for bad in (0.0, 1.0, -0.1, 1.5):
            with self.assertRaises(ValueError):
                family_b.ewma_cov_init(bad)
        # NaN 污染累加器后永久传播
        _, outs = _run_steps(
            family_b.ewma_cov_init(0.5),
            family_b.ewma_cov,
            [(1.0, 1.0), (float("nan"), 2.0), (3.0, 3.0)],
        )
        self.assertEqual(outs[0], 1.0)
        for i in (1, 2):
            self.assertTrue(math.isnan(outs[i]), f"outs[{i}] 须为 NaN")
        # 大幅值：1e150*2e150=2e300 < 1.8e308 不溢出
        _, outs = _run_steps(
            family_b.ewma_cov_init(0.94), family_b.ewma_cov, [(1e150, 2e150)]
        )
        self.assertTrue(_rel_close(outs[0], 2e300, 1e-12))
        # 1e200² → inf 传播不崩溃
        _, outs = _run_steps(
            family_b.ewma_cov_init(0.5), family_b.ewma_cov, [(1e200, 1e200)]
        )
        self.assertEqual(outs, [float("inf")])

    def test_ewma_corr(self):
        # 手算锚（λ=0.5）：全程同向 → 1.0；全程反向 → -1.0
        _, outs = _run_steps(
            family_b.ewma_corr_init(0.5),
            family_b.ewma_corr,
            [(2.0, 2.0), (3.0, 3.0)],
        )
        self.assertEqual(outs, [1.0, 1.0])
        _, outs = _run_steps(
            family_b.ewma_corr_init(0.5),
            family_b.ewma_corr,
            [(2.0, -2.0), (3.0, -3.0)],
        )
        self.assertEqual(outs, [-1.0, -1.0])
        # §19.40（27e47a:1591-1592）批参照交叉验证：显式三累加器递推独立重算（seed=23 同双流, 1e-12）
        rng = random.Random(23)
        pairs = [(rng.gauss(0.0, 0.02), rng.gauss(0.0, 0.01)) for _ in range(50)]
        lam = 0.94
        s_xy = pairs[0][0] * pairs[0][1]
        s_xx = pairs[0][0] ** 2
        s_yy = pairs[0][1] ** 2
        expected = [s_xy / math.sqrt(s_xx * s_yy)]
        for x, y in pairs[1:]:
            s_xy = lam * s_xy + (1.0 - lam) * x * y
            s_xx = lam * s_xx + (1.0 - lam) * x * x
            s_yy = lam * s_yy + (1.0 - lam) * y * y
            expected.append(s_xy / math.sqrt(s_xx * s_yy))
        _, outs = _run_steps(family_b.ewma_corr_init(lam), family_b.ewma_corr, pairs)
        _assert_series_close(self, outs, expected, 1e-12, "ewma_corr")

    def test_ewma_corr_stability(self):
        # 零方差保护：x 恒 0 → S_xx=0 → 0.0；全零对 → 0.0（无 0/0）
        _, outs = _run_steps(
            family_b.ewma_corr_init(0.9),
            family_b.ewma_corr,
            [(0.0, 1.0), (0.0, 2.0)],
        )
        self.assertEqual(outs, [0.0, 0.0])
        _, outs = _run_steps(
            family_b.ewma_corr_init(0.9), family_b.ewma_corr, [(0.0, 0.0), (0.0, 0.0)]
        )
        self.assertEqual(outs, [0.0, 0.0])
        # 非法 lam / NaN 污染后永久传播
        for bad in (0.0, 1.0):
            with self.assertRaises(ValueError):
                family_b.ewma_corr_init(bad)
        _, outs = _run_steps(
            family_b.ewma_corr_init(0.5),
            family_b.ewma_corr,
            [(1.0, 1.0), (float("nan"), 1.0), (2.0, 2.0)],
        )
        self.assertEqual(outs[0], 1.0)
        for i in (1, 2):
            self.assertTrue(math.isnan(outs[i]), f"outs[{i}] 须为 NaN")


def _batch_adx(bars, p):
    """测试内独立批重算（数组路径，与增量实现互为对照）。

    Wilder 平滑：前 p 项简单均值作种子，其后 (prev*(p-1)+v)/p；
    ADX 于第 2p-1 根（0 基 2p-2）以首个 p 个 DX 的均值首发。
    """
    trs, ups, downs = [], [], []
    for i, (high, low, close) in enumerate(bars):
        if i == 0:
            trs.append(high - low)
            ups.append(0.0)
            downs.append(0.0)
        else:
            ph, pl, pc = bars[i - 1][:3]
            trs.append(max(high - low, abs(high - pc), abs(low - pc)))
            up_move, down_move = high - ph, pl - low
            ups.append(up_move if (up_move > down_move and up_move > 0.0) else 0.0)
            downs.append(
                down_move if (down_move > up_move and down_move > 0.0) else 0.0
            )

    def _wilder(vals):
        out = [None] * len(vals)
        total = 0.0
        for i, v in enumerate(vals):
            if i < p:
                total += v
                if i == p - 1:
                    out[i] = total / p
            else:
                out[i] = (out[i - 1] * (p - 1) + v) / p
        return out

    atr_line = _wilder(trs)
    pdm_line = _wilder(ups)
    mdm_line = _wilder(downs)
    dx_line = [None] * len(bars)
    for i in range(len(bars)):
        if atr_line[i] is None:
            continue
        if atr_line[i] <= 1e-12:
            di_plus = di_minus = 0.0
        else:
            di_plus = 100.0 * pdm_line[i] / atr_line[i]
            di_minus = 100.0 * mdm_line[i] / atr_line[i]
        denom = di_plus + di_minus
        dx_line[i] = 0.0 if denom <= 1e-12 else 100.0 * abs(di_plus - di_minus) / denom
    adx_line = [None] * len(bars)
    total = 0.0
    seen = 0
    prev = None
    for i in range(len(bars)):
        if dx_line[i] is None:
            continue
        if prev is None:
            total += dx_line[i]
            seen += 1
            if seen == p:
                prev = total / p
                adx_line[i] = prev
        else:
            prev = (prev * (p - 1) + dx_line[i]) / p
            adx_line[i] = prev
    return adx_line


class AdxTests(unittest.TestCase):
    def test_adx(self):
        # 手算锚（p=2，Wilder）：ADX 第 2p-1=3 根首发；DX 链 [100, 0] → 种子均值 50
        bars = [
            (10.0, 8.0, 9.0),
            (11.0, 8.5, 10.0),
            (10.5, 8.0, 9.5),
            (11.0, 8.5, 10.5),
        ]
        _, outs = _run_steps(family_b.adx_init(2), family_b.adx, bars)
        self.assertIsNone(outs[0])
        self.assertIsNone(outs[1])
        self.assertEqual(outs[2], 50.0)
        self.assertTrue(_rel_close(outs[3], 50.0, 1e-9))  # 后续 Wilder 平滑
        # §19.40（27e47a:1591-1592）批参照交叉验证：测试内独立批重算（数组路径, seed=29, 60 根, p=3）
        rng = random.Random(29)
        bars = []
        price = 100.0
        for _ in range(60):
            price = max(1.0, price + rng.uniform(-2.0, 2.0))
            high = price + abs(rng.gauss(0.0, 0.5)) + 0.1
            low = max(0.5, price - abs(rng.gauss(0.0, 0.5)) - 0.1)
            bars.append((high, low, price))
        p = 3
        expected = _batch_adx(bars, p)
        _, outs = _run_steps(family_b.adx_init(p), family_b.adx, bars)
        _assert_series_close(self, outs, expected, 1e-9, "adx")
        for y in outs:  # DX/ADX 域检查
            if y is not None:
                self.assertTrue(0.0 <= y <= 100.0, f"ADX 须在 [0,100]: {y}")

    def test_adx_stability(self):
        # 常量 bar：DM 恒 0 → DI=0 → DX=0 → ADX=0（无趋势强度，无除零）
        _, outs = _run_steps(
            family_b.adx_init(2), family_b.adx, [(10.0, 9.0, 9.5)] * 5
        )
        self.assertEqual(outs, [None, None, 0.0, 0.0, 0.0])
        # 平坦 bar（h=l=c）：ATR=0 → EPS 保护 DI=0，无除零
        _, outs = _run_steps(
            family_b.adx_init(2), family_b.adx, [(5.0, 5.0, 5.0)] * 4
        )
        self.assertEqual(outs, [None, None, 0.0, 0.0])
        # 非法 period
        with self.assertRaises(ValueError):
            family_b.adx_init(0)
        # NaN high 经 TR 算术路径传播（继承 atr max 语义），不崩溃
        nan_bars = [
            (10.0, 9.0, 9.5),
            (float("nan"), 9.5, 10.0),
            (11.0, 9.5, 10.5),
            (12.0, 10.0, 11.0),
        ]
        _, outs = _run_steps(family_b.adx_init(2), family_b.adx, nan_bars)
        self.assertEqual(outs[:2], [None, None])
        for i in (2, 3):
            self.assertTrue(math.isnan(outs[i]), f"outs[{i}] 须为 NaN")


class FamilyBPurityTests(unittest.TestCase):
    def test_family_b_purity(self):
        rng = random.Random(41)
        pairs = [(rng.gauss(0.0, 0.02), rng.gauss(0.0, 0.02)) for _ in range(12)]
        pairs_snapshot = [list(p) for p in pairs]
        bars = []
        price = 100.0
        for _ in range(12):
            price = max(1.0, price + rng.uniform(-2.0, 2.0))
            bars.append((price + 1.0, price - 1.0, price))
        bars_snapshot = [list(b) for b in bars]
        checks = [
            (family_b.rolling_cov_init(4), family_b.rolling_cov, pairs),
            (family_b.rolling_corr_init(4), family_b.rolling_corr, pairs),
            (family_b.ewma_cov_init(0.94), family_b.ewma_cov, pairs),
            (family_b.ewma_corr_init(0.94), family_b.ewma_corr, pairs),
            (family_b.adx_init(3), family_b.adx, bars),
        ]
        for state, step, feed in checks:
            for item in feed:
                returned, _ = step(state, item)
                self.assertIs(returned, state, f"{step.__name__}: 须返回同一状态对象")
            # 纯 JSON 状态：序列化往返后继续步进，结果与连续步进一致（L 槽快照语义）
            restored = json.loads(json.dumps(state))
            nxt = feed[-1]
            _, y_continuous = step(state, nxt)
            _, y_restored = step(restored, nxt)
            if y_continuous is None:
                self.assertIsNone(y_restored, step.__name__)
            else:
                self.assertTrue(
                    _rel_close(y_restored, y_continuous, 1e-12), step.__name__
                )
        self.assertEqual([list(p) for p in pairs], pairs_snapshot)
        self.assertEqual([list(b) for b in bars], bars_snapshot)


if __name__ == "__main__":
    unittest.main()
