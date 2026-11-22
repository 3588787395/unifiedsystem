"""任务 17 缺口 9：端口匹配矩阵 UI（PortInspector「匹配矩阵」视图）。

- 数据面：match_ports（config/ports.py:2067）四维 S 流/K kind/M 语义/V 版本，
  失配返回首个失配维；SEM_INHERIT＝"inherit"（config/ports.py:40）豁免 M/V；
  端口边表 edges 携 valid/dim（Python 短路结果，判定列以此为准）。
- ui 面：第三视图「匹配矩阵」（data-port-view="match"）；portMatchDims 逐边重评
  四维（镜像 match_ports 语义）；portMatchMatrixHTML 输出矩阵（失配边在前）；
  判定列显示 通过 / 失配维·E-PORT-01..04（portDimCode）；CSS .pmx 系。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.ports import InPort, OutPort, match_ports, SEM_INHERIT

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def make_in(stream="s", kinds=("k",), expect_sem="Snapshot", version_range=("1",)):
    """In 端口测试件（与 ui 端 to_dict 字段一致）。"""
    return InPort(
        stream=stream,
        kinds=frozenset(kinds),
        subjects=(),
        expect_sem=expect_sem,
        version_range=version_range,
    )


def make_out(stream="s", schema=("k",), sem="Snapshot", version="1"):
    """Out 端口测试件。"""
    return OutPort(stream=stream, schema=frozenset(schema), sem=sem, version=version)


class MatchPortsDimTests(unittest.TestCase):
    """match_ports 四维语义（ui 端 portMatchDims 的镜像依据，防两端口径漂移）。"""

    def test_full_pass(self):
        """流/kind/语义/版本全合 → (True, "")。"""
        self.assertEqual(match_ports(make_out(), make_in()), (True, ""))

    def test_stream_dim_S(self):
        """流名不同 → S 维失配。"""
        result = match_ports(make_out(stream="a"), make_in(stream="b"))
        self.assertEqual(result, (False, "S"))

    def test_kind_dim_K(self):
        """kind∩schema 为空且非全空 → K 维失配。"""
        result = match_ports(make_out(schema=("k1",)), make_in(kinds=("k2",)))
        self.assertEqual(result, (False, "K"))

    def test_kind_vacuous_pass(self):
        """kinds 与 schema 全空 → K 维豁免通过（镜像 JS !(len||len) 短路）。"""
        result = match_ports(make_out(schema=()), make_in(kinds=()))
        self.assertEqual(result, (True, ""))

    def test_sem_dim_M(self):
        """expect_sem ≠ sem 且无继承 → M 维失配。"""
        result = match_ports(make_out(sem="Delta"), make_in(expect_sem="Snapshot"))
        self.assertEqual(result, (False, "M"))

    def test_sem_inherit_exempts_M_and_V(self):
        """SEM_INHERIT 豁免 M/V：inherit 端口＋版本越界仍全通过。"""
        out = make_out(sem="Snapshot", version="9")
        into = make_in(expect_sem=SEM_INHERIT, version_range=("1",))
        self.assertEqual(match_ports(out, into), (True, ""))

    def test_version_dim_V(self):
        """版本不在 version_range → V 维失配。"""
        result = match_ports(make_out(version="9"), make_in(version_range=("1",)))
        self.assertEqual(result, (False, "V"))

    def test_version_in_range_pass(self):
        """版本命中 version_range 元素 → V 维通过。"""
        result = match_ports(make_out(version="2"), make_in(version_range=("1", "2")))
        self.assertEqual(result, (True, ""))


class MatchMatrixStructuralTests(unittest.TestCase):
    """ui/ 结构锚：第三视图、矩阵助手、判定列、样式。"""

    def test_third_view_chip(self):
        """匹配矩阵视图 chip：data-port-view="match"，三态 body/registry/match。"""
        self.assertIn('data-port-view="match"', APP)
        self.assertIn('state.portView === "match"', APP)
        self.assertIn('data-port-view="body"', APP)
        self.assertIn('data-port-view="registry"', APP)

    def test_matrix_helpers(self):
        """矩阵两助手：portMatchDims（逐边四维重评）与 portMatchMatrixHTML（矩阵 HTML）。"""
        self.assertIn("function portMatchDims", APP)
        self.assertIn("function portMatchMatrixHTML", APP)

    def test_matrix_dom_ids(self):
        """矩阵容器与计数 id：port-mx / port-mx-count。"""
        self.assertIn('id="port-mx"', APP)
        self.assertIn('id="port-mx-count"', APP)

    def test_dim_code_map(self):
        """矩阵自带维→错误码映射 portDimCode（S/K/M/V → E-PORT-01..04）。"""
        self.assertIn("portDimCode", APP)
        for code in ("E-PORT-01", "E-PORT-02", "E-PORT-03", "E-PORT-04"):
            self.assertIn(code, APP, code)

    def test_inherit_literal_mirror(self):
        """JS 端 SEM_INHERIT 字面量 "inherit"（config/ports.py:40 的镜像）。"""
        self.assertIn('"inherit"', APP)

    def test_verdict_from_edge_fields(self):
        """判定列消费 Python 边表字段 edge.valid / edge.dim（短路结果为准）。"""
        self.assertIn("edge.valid", APP)
        self.assertIn("edge.dim", APP)

    def test_engineloop_port_match_column(self):
        """S11 N-类：EngineLoop「端口匹配」列——编译期静态结果（portCompileMatchText）。"""
        self.assertIn("function portCompileMatchText", APP)
        self.assertIn("编译期通过", APP)
        self.assertIn("编译期失配", APP)

    def test_css_matrix_theme(self):
        """样式：.pmx 矩阵容器与行/格/通过/失配/缺省格。"""
        for needle in (".pmx", ".pmx-row", ".pmx-head", ".pmx-edge",
                       ".pmx-cell", ".pmx-ok", ".pmx-bad", ".pmx-na"):
            self.assertIn(needle, CSS, needle)


if __name__ == "__main__":
    unittest.main()
