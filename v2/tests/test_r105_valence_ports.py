"""R105 v25 V14：化合价=端口数——画布每张卡片显式暴露 data-valence 与实际端口计数并断言一致。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_r105_v25_v14_canvas_binds_valence_to_actual_port_count():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    assert "const portCount = inp.length + outp.length" in js
    assert "Number(pr.valence) === portCount" in js
    assert 'data-valence="${pr ? esc(String(pr.valence)) : \'\'}"' in js
    assert 'data-port-count="${portCount}"' in js
    assert 'data-valence-ok="${pr ? (valenceOk ? \'1\' : \'0\') : \'\'}"' in js
    assert "valence-mismatch" in js
