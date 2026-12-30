#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
selfref_monthly_metrics.py — 自指仿真可测代理指标·零-LLM 月度读数（v0.4.0）

工程层两项可测代理指标（**仅为工程层功能仿真的读数，不代表理论层自指本体涌现**）：
  · 拾遗落地率：候选记忆从 inbox 进入脑核心并留下可核验回执的比例
  · 退藏退役率：显式登记的「应退役」对象完成退役并留下可复活留痕的比例

清单生成方向纪律（防「让漏的人查漏」）：
  · 分母一律**自底向上从原始材料侧枚举**，不从产物结构侧反推：
      - 拾遗分母 = inbox/ 中文件名日期前缀属于目标月的原始候选 .md 全量；
      - 退藏分母 = 原始账本（audits/audit-log.md、ledger.md、CHANGELOG.md、
        sessions/*.md）中**行首显式结构化登记**的「- [退役候选] / - 退藏候选： /
        - 应退役：」行，去重；正文提及该标记语法的文档行不计入（防自指污染）。
  · 叙述性提及（「退役」「退藏」等字眼）只列为 `narrative_mentions` 参考，
    **绝不计入分母**——否则把「说了要退」当「登记了应退」，等于塞数字。
  · 分母为 0 或全期无任何显式落地/退役回执标记 ⇒ 输出 NO_DATA / ABSENT_NO_SIGNAL
    而非 0%，「没有可建模的结果」是一等公民终态。

读数口径（严格、可复核、零-LLM）：
  · 拾遗落地 = 候选 front-matter status ∈ {已落地, 已采纳, 已并入, landed}
    或正文含 `落地回执: <path>` 且 <path> 存在、且落地目标含该候选内容指纹
    （「## 内容」段首 20 个非空白字符）。缺目标文件即判未落地（fail-closed）。
  · 退藏退役 = 应退役行同时含 `[已退役]`／`退役留痕` 与 `可复活` 留痕。

脑根可由 SB_BRAIN 环境变量覆盖（默认本脚本上级目录），便于沙箱红绿双测。
用法:
  python meta/selfref_monthly_metrics.py [--month YYYY-MM] [--json]
  python meta/selfref_monthly_metrics.py --selftest

只读、零副作用、stdlib-only。退出码 0=正常读数（含 NO_DATA） / 2=用法错误。
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAIN = Path(os.environ.get("SB_BRAIN") or HERE.parent)

LANDED_STATUS = {"已落地", "已采纳", "已并入", "landed"}
RECEIPT_RE = re.compile(r"落地回执\s*[:：]\s*(\S+)")
CANDIDATE_TAG_RE = re.compile(r"^\s*-\s*(?:\[退役候选\]|退藏候选\s*[:：]|应退役\s*[:：])")
RETIRED_TAG_RE = re.compile(r"\[已退役\]|退役留痕")
REVIVABLE_RE = re.compile(r"可复活")
MONTH_PREFIX_RE = re.compile(r"^(\d{4}-\d{2})[-_]")

# 允许作为「落地目标」的脑核心域（排除 inbox/tmp/audits 等过渡区，防自证）
LANDING_PREFIXES = (
    "ledger.md", "failures.md", "MEMORY.md", "CHANGELOG.md",
    "patterns/", "kb/", "meta/", "skills-registry/", "skills/", "base/",
)


def parse_front_matter(text):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"')
    return out


def fingerprint(text):
    """取候选正文「## 内容」段首 20 个非空白字符作为内容指纹（排除回执行与标题行）。"""
    idx = text.find("## 内容")
    body = text[idx + len("## 内容"):] if idx >= 0 else text
    body = "\n".join(l for l in body.splitlines()
                     if not RECEIPT_RE.search(l) and not l.strip().startswith("#"))
    compact = re.sub(r"\s+", "", body)
    return compact[:20]


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _evidence_map(extra_paths):
    """收集脑核心允许域的文本，供落地回执指纹核验。"""
    ev = {}
    for rel in LANDING_PREFIXES:
        p = BRAIN / rel
        items = [p] if p.is_file() else (p.rglob("*.md") if p.is_dir() else [])
        if rel == "meta/" and p.is_dir():
            items = list(items) + list(p.glob("*.py"))
        for f in items:
            if f.is_file():
                ev[f.relative_to(BRAIN).as_posix()] = _read(f) or ""
    for p in extra_paths:
        ev[p.name] = _read(p) or ""
    return ev


def _is_landed(text, evidence):
    fm = parse_front_matter(text)
    if fm.get("status", "").strip() in LANDED_STATUS:
        return True, "status"
    m = RECEIPT_RE.search(text)
    if not m:
        return False, "no_receipt"
    target = m.group(1).strip().strip('`"')
    fp = fingerprint(text)
    if not fp:
        return False, "empty_fingerprint"
    body = evidence.get(target)
    if body is None:
        cand = BRAIN / target
        if not cand.is_file():
            return False, "target_missing"
        body = _read(cand) or ""
    return (fp in re.sub(r"\s+", "", body)), ("fingerprint:" + target)


def _ratio(num, den):
    return None if den == 0 else round(num / den, 4)


def compute(inbox_entries, evidence, retirement_lines, month):
    """纯确定性计算。inbox_entries=[(filename, text)]；retirement_lines=[line]。"""
    month_files = [(n, t) for n, t in inbox_entries
                   if MONTH_PREFIX_RE.match(n) and MONTH_PREFIX_RE.match(n).group(1) == month]
    gathered_detail = {"landed": [], "unlanded": []}
    for name, text in month_files:
        ok, why = _is_landed(text, evidence)
        gathered_detail["landed" if ok else "unlanded"].append({"file": name, "reason": why})
    g_den = len(month_files)
    g_num = len(gathered_detail["landed"])
    explicit_gather = any(d["reason"] != "no_receipt" for d in gathered_detail["landed"])

    seen, ret_candidates = set(), []
    narrative = 0
    for line in retirement_lines:
        if re.search(r"退役|退藏|剪枝", line):
            narrative += 1
        if CANDIDATE_TAG_RE.search(line):
            key = line.strip()[:120]
            if key not in seen:
                seen.add(key)
                done = bool(RETIRED_TAG_RE.search(line) and REVIVABLE_RE.search(line))
                ret_candidates.append({"line": key, "done": done})
    r_den = len(ret_candidates)
    r_num = sum(1 for c in ret_candidates if c["done"])

    signal = ("MEASURED" if (explicit_gather or r_den > 0)
              else "ABSENT_NO_SIGNAL" if (g_den > 0 or narrative > 0)
              else "NO_DATA")
    return {
        "month": month,
        "gathering": {
            "denominator": g_den,
            "numerator": g_num,
            "rate": _ratio(g_num, g_den),
            "display": ("NO_DATA" if g_den == 0 else f"{g_num}/{g_den} = {g_num/g_den:.4f}"),
            "detail": gathered_detail,
        },
        "retirement": {
            "denominator": r_den,
            "numerator": r_num,
            "rate": _ratio(r_num, r_den),
            "display": ("NO_DATA" if r_den == 0 else f"{r_num}/{r_den} = {r_num/r_den:.4f}"),
            "narrative_mentions_excluded_from_denominator": narrative,
            "candidates": ret_candidates,
        },
        "signal": signal,
        "honesty": (
            "本指标为工程层功能仿真的代理读数，不代表理论层自指本体涌现；"
            "分母自底向上从原始材料侧枚举；叙述性提及不作分母；"
            "NO_DATA/ABSENT_NO_SIGNAL 为一等公民终态，不塞 0%。"
        ),
    }


def collect(month):
    inbox = [(p.name, _read(p) or "") for p in sorted((BRAIN / "inbox").glob("*.md"))]
    evidence = _evidence_map([])
    ret_lines = []
    for rel in ("audits/audit-log.md", "ledger.md", "CHANGELOG.md"):
        txt = _read(BRAIN / rel)
        if txt:
            ret_lines.extend(txt.splitlines())
    for p in sorted((BRAIN / "sessions").glob("*.md")):
        txt = _read(p)
        if txt:
            ret_lines.extend(txt.splitlines())
    return compute(inbox, evidence, ret_lines, month)


def selftest():
    """B1 红翻转：验证无信号/有信号/指纹核验/缺目标 fail-closed 均可由真实判据产生。"""
    c1 = ("2026-12-30_decision_01.md",
          "---\nstatus: 待审\n---\n# 候选\n## 内容\n\n用户决定做甲方案并记账到脑核心。\n")
    c2 = ("2026-12-30_reusable_01.md",
          "---\nstatus: 已采纳\n---\n# 候选\n## 内容\n\n可复用方法乙：先扫描后吸收。\n")
    c3 = ("2026-12-30_failure_01.md",
          "---\nstatus: 待审\n---\n# 候选\n## 内容\n\n落地回执: ledger.md\n新失败丙：回执指纹必须核对。\n")
    ev = {"ledger.md": "无关文本\n"}  # 指纹不匹配 ⇒ 不得计落地
    r0 = compute([c1], ev, ["- 审计中提到退藏与退役，但未结构化登记"], "2026-12")
    assert r0["signal"] == "ABSENT_NO_SIGNAL", r0["signal"]
    assert r0["gathering"]["display"] == "0/1 = 0.0000"
    assert r0["retirement"]["denominator"] == 0
    assert r0["retirement"]["narrative_mentions_excluded_from_denominator"] == 1

    r1 = compute([c1, c2, c3], ev, [], "2026-12")
    assert r1["gathering"]["numerator"] == 1, r1["gathering"]
    assert r1["signal"] == "MEASURED"
    assert r1["gathering"]["rate"] == round(1 / 3, 4)

    ev2 = {"ledger.md": "新失败丙：回执指纹必须核对。\n"}
    r2 = compute([c1, c3], ev2, [], "2026-12")
    assert r2["gathering"]["numerator"] == 1, "指纹匹配红翻转失败"

    r3 = compute([("2026-11-01_decision_01.md", c2)], ev2,
                 ["- [退役候选] 旧规则A",
                  "- [退役候选] 旧规则B [已退役]（可复活，留痕见审计）"], "2026-12")
    assert r3["gathering"]["denominator"] == 0 and r3["gathering"]["display"] == "NO_DATA"
    assert r3["retirement"]["denominator"] == 2 and r3["retirement"]["numerator"] == 1
    assert r3["signal"] == "MEASURED"
    print("selftest PASS 4/4（含 ABSENT_NO_SIGNAL / 指纹命中 / fail-closed / 退役红翻转）")
    return 0


def main():
    argv = sys.argv[1:]
    if argv == ["--selftest"]:
        return selftest()
    month = datetime.date.today().strftime("%Y-%m")
    as_json = False
    i = 0
    while i < len(argv):
        if argv[i] == "--month" and i + 1 < len(argv):
            month = argv[i + 1]
            i += 2
        elif argv[i] == "--json":
            as_json = True
            i += 1
        else:
            print("用法: selfref_monthly_metrics.py [--month YYYY-MM] [--json] | --selftest",
                  file=sys.stderr)
            return 2
    if not re.match(r"^\d{4}-\d{2}$", month):
        print("月份格式须为 YYYY-MM", file=sys.stderr)
        return 2
    res = collect(month)
    if as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        g, r = res["gathering"], res["retirement"]
        print(f"=== 自指仿真可测代理指标·零-LLM 月度读数（{month}）===")
        print(f"拾遗落地率：{g['display']}   [信号: {res['signal']}]")
        print(f"  分母来源：inbox/ 原始候选全量枚举；已落地 {g['numerator']} / 总候选 {g['denominator']}")
        print(f"退藏退役率：{r['display']}")
        print(f"  分母来源：原始账本行首结构化「应退役/退役候选」登记；"
              f"已退役 {r['numerator']} / 应退役 {r['denominator']}")
        print(f"  叙述提及（不计入分母）：{r['narrative_mentions_excluded_from_denominator']} 行")
        print(f"诚实边界：{res['honesty']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
