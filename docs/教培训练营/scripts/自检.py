#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""训练营课程四件套自检脚本（Muse 自查 + 夜间值班共用）。

用法: python3 自检.py <课程目录> [<课程目录> ...]
通过输出 PASS 并退出码 0；任一硬指标不达标输出 FAIL 明细并退出码 1。
"""
import re, sys, glob, pathlib

RED_LINE = re.compile(r"私信|加微信|限时|限量|最后.{0,6}名额|代充|镜像站|翻墙|VPN|合租")
NEG_CTX = re.compile(r"不教|不讲|禁|一律不|反面|误报")


def check_course(d: pathlib.Path):
    msgs, hard = [], []
    def need(ok, label, detail=""):
        (msgs if ok else hard).append(f"{'✅' if ok else '❌'} {label} {detail}")

    jc = d / "教程.md"; zb = d / "直播脚本.md"; lb = d / "录播脚本.md"; al = d / "案例/案例说明.md"
    need(all(p.exists() for p in (jc, zb, lb, al)), "四件套存在", f"{[p.name for p in (jc,zb,lb,al) if not p.exists()]}")

    if jc.exists():
        t = jc.read_text(encoding="utf-8")
        steps = re.findall(r"^### 步骤\s*\d+", t, re.M)
        need(len(steps) >= 8, f"教程步骤 ≥8", f"实得 {len(steps)}")
        okc = t.count("怎么算做对了")
        need(okc >= len(steps), "每步有「怎么算做对了」", f"{okc}/{len(steps)}")
        m = re.search(r"## 常见问题(.*?)(\n## |\Z)", t, re.S)
        qs = re.findall(r"\*\*Q\d+", m.group(1)) if m else []
        need(len(qs) >= 5, "常见问题 ≥5", f"实得 {len(qs)}")
        ph, ph2 = t.count("截图占位"), t.count("拍摄说明")
        need(ph >= 6 and ph == ph2, "截图占位 ≥6 且都带拍摄说明", f"占位 {ph} / 说明 {ph2}")

    if zb.exists():
        t = zb.read_text(encoding="utf-8")
        rows = re.findall(r"\|\s*(\d+):(\d+)\s*[–\-~]\s*(\d+):(\d+)\s*\|", t)
        total = sum((int(c)*60+int(d2)) - (int(a)*60+int(b)) for a, b, c, d2 in rows) if rows else 0
        need(total == 90, "直播时间轴合计 90 分钟", f"实得 {total}（{len(rows)} 段）")
        need(t.count("预设答案") >= 3, "互动题 ≥3 含预设答案", f"实得 {t.count('预设答案')}")
        m = re.search(r"## 答疑预案(.*?)(\n## |\Z)", t, re.S)
        qs = re.findall(r"^\s*(\d+[.、]|\*\*Q|[-*]\s)", m.group(1), re.M) if m else []
        need(len(qs) >= 5, "答疑预案 ≥5", f"实得 {len(qs)}")

    if lb.exists():
        t = lb.read_text(encoding="utf-8")
        durs = [float(x) for x in re.findall(r"\|\s*(\d+(?:\.\d+)?)\s*分钟\s*\|", t)]
        s = sum(durs)
        need(20 <= s <= 35, "录播分镜合计 20~35 分钟", f"实得 {s}")
        m = re.search(r"## 录屏清单(.*?)(\n## |\Z)", t, re.S)
        segs = re.findall(r"^\s*\d+[.、]", m.group(1), re.M) if m else []
        need(len(segs) >= 3, "录屏清单 ≥3 段", f"实得 {len(segs)}")

    if al.exists():
        files = [p for p in (d / "案例").rglob("*") if p.is_file()]
        need(len(files) >= 3, "案例文件 ≥3（说明+素材+成品）", f"实得 {len(files)}")

    for f in d.rglob("*"):
        if f.is_file() and f.suffix in (".md", ".txt"):
            for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if RED_LINE.search(ln) and not NEG_CTX.search(ln):
                    hard.append(f"❌ 红线话术 {f.name}:{i} {ln.strip()[:40]}")
    msgs.append("✅ 红线扫描完成")
    return msgs, hard


def main():
    dirs = [pathlib.Path(p) for p in sys.argv[1:]] or sorted(
        p for p in pathlib.Path(__file__).resolve().parent.parent.iterdir()
        if p.is_dir() and re.match(r"\d\d-", p.name))
    fail = 0
    for d in dirs:
        print(f"\n===== {d.name} =====")
        msgs, hard = check_course(d)
        for x in msgs + hard:
            print(x)
        if hard:
            fail = 1
    print("\nRESULT:", "FAIL" if fail else "PASS")
    sys.exit(fail)


if __name__ == "__main__":
    main()
