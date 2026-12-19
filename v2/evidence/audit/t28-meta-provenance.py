"""探针：阶段 2 退出条件「6 统一体全部由元统一体生成」与 R12「重新生成哈希一致」的实测。

三件事，全部只读工作区（产物写 %TEMP%）：
  A. 重新生成到临时目录 → 与工作区 v2/artifacts 逐字节比对（R12 真实执行，不是只看已有文件）
  B. meta.self 的 _generated() 输出 vs 产物所需 payload → 元统一体到底产出了什么
  C. pipeline.artifact_source() L53 的 "generator: meta.self v1.0.0" 是字面量还是元统一体给出的事实

用法：python v2/evidence/audit/t28-meta-provenance.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from v2.meta.assemble import assemble, flatten  # noqa: E402
from v2.meta.config_loader import load_config  # noqa: E402
from v2.pipeline import artifact_source, generate, verify_artifacts  # noqa: E402


def main() -> int:
    config = load_config(ROOT / "config")
    bodies = config["bodies"]
    print(f"配置体数 = {len(bodies)}")

    definitions = {}
    for body in bodies:
        definitions[body["id"]] = assemble(body)
    print(f"装配成功 = {len(definitions)}")

    # ------------------------------------------------ A. R12 重新生成
    print("\n" + "=" * 90)
    print("A. R12 重新生成哈希一致（真实执行 generate()，产物写临时目录）")
    print("=" * 90)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fresh = generate(config, definitions, tmp)
        print(f"重新生成 {len(fresh)} 份到 {tmp}")
        disk_dir = ROOT / "artifacts"
        print(f"\n{'id':<24}{'磁盘字节':<10}{'重生成字节':<12}{'逐字节':<10}{'hash 相等'}")
        ok_bytes = ok_hash = 0
        for bid, meta in sorted(fresh.items()):
            disk = disk_dir / f"{bid}.generated.txt"
            d_bytes = disk.read_bytes() if disk.exists() else b""
            n_bytes = (tmp / f"{bid}.generated.txt").read_bytes()
            same_bytes = d_bytes == n_bytes
            same_hash = meta["hash"] == __import__("hashlib").sha256(
                artifact_source(next(b for b in bodies if b["id"] == bid), definitions[bid]).encode()
            ).hexdigest()
            ok_bytes += same_bytes
            ok_hash += same_hash
            print(f"{bid:<24}{len(d_bytes):<10}{len(n_bytes):<12}{'一致' if same_bytes else '不一致':<10}{'是' if same_hash else '否'}")
        print(f"\n逐字节一致 {ok_bytes}/{len(fresh)}；hash 相等 {ok_hash}/{len(fresh)}")
        mism = verify_artifacts(config, definitions, disk_dir)
        print(f"verify_artifacts(磁盘产物) 不匹配清单 = {mism or '(空)'}")

    # ------------------------------------------------ B. 元统一体产出了什么
    print("\n" + "=" * 90)
    print("B. 元统一体 meta.self 的「生成」到底产出了什么")
    print("=" * 90)
    meta_cfg = next(b for b in bodies if b["id"] == "meta.self")
    print(f"meta.self 的 fn = {meta_cfg.get('fn')}")
    print(f"meta.self 的 role = {meta_cfg.get('role')}")
    # 复刻 MetaBody._generated() 的输出形状（不实例化整个运行时）
    generated_shape = [
        {"id": d["id"], "version": d["version"], "flat": len(flatten(d))} for d in definitions.values()
    ]
    print(f"\n_generated() 每项键集 = {sorted(generated_shape[0])}  （源码 L221 的三个键）")
    print("产物 payload 需要的键集 = ['children', 'definition', 'source']（pipeline.artifact_source L43-47）")
    need = {"children", "definition", "source"}
    have = set(generated_shape[0])
    print(f"缺口 = {sorted(need - have)}")
    print(f"→ 元统一体输出{'不能' if not need <= have else '能'}直接喂给 artifact_source()")

    # ------------------------------------------------ C. generator 行的来源
    print("\n" + "=" * 90)
    print("C. 产物第 4 行 '// generator: meta.self v1.0.0' 的来源")
    print("=" * 90)
    sample = artifact_source(next(b for b in bodies if b["id"] == "calc.ma20"), definitions["calc.ma20"])
    line4 = sample.split("\n")[3]
    print(f"产物第 4 行 = {line4!r}")
    src_file = ROOT / "pipeline.py"
    text = src_file.read_text(encoding="utf-8")
    literal = 'f"// generator: meta.self v1.0.0"'
    print(f"该行在 pipeline.py 中是硬编码 f-string = {literal in text}")
    print(f"pipeline.py 是否读取 meta.self 的版本号 = {'meta.self' in text.replace(literal, '')}")
    print("→ 结论：产物里的生成器署名来自 pipeline.py 的字面量，不是元统一体在运行时提供的版本事实")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
