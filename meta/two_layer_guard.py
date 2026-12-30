#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
two_layer_guard.py — 「两层分列＋显标层次」静态机检（v0.4.0）

工程纪律：把「理论自指层」与「工程仿真层」分列登记，跨层引用必须显标
「自指层：…／工程层：…」，同名构件禁互引，工程层循环不得反推理论相位。
本件做保守词面机检，只覆盖**显式层次标注纪律**，不判定理论对错。

判据（三类，只读、零副作用、stdlib-only、fail-closed）：
  R1_MIX_UNLABELED       同段同时出现自指层与工程层术语，且无显式层次标签
                         （`自指层：`/`工程层：` 或两词并现的元讨论）⇒ BLOCK
  R2_SAMENAME_COLLISION  出现同名异层词「固退」而未显标层次 ⇒ BLOCK
  R3_OBSOLETE_TERM       在可选配置中登记的旧口语词未附订正标记 ⇒ BLOCK
                         配置：`SB_TWO_LAYER_CONFIG` 或脑根 `two_layer_guard.json`
                         格式 {"obsolete_terms": {"旧词": "新词"}}；缺省则 R3 不启用

退出码: 0=OK / 2=BLOCK（存在明确违规）/ 3=用法或 IO 错
用法:
  python meta/two_layer_guard.py [--since YYYY-MM-DD] [--config FILE] <file_or_dir> [...]
  python meta/two_layer_guard.py --selftest

诚实边界：讨论该纪律本身的段落因含「自指层」「工程层」双词而视为已标，属有意放宽；
历史审计账不追溯改判，宜用 --since 做前瞻性门禁（audit-log.md 按条目日期切片、
sessions/YYYY-MM-DD.md 按文件名日期切片）。
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAIN = Path(os.environ.get("SB_BRAIN") or HERE.parent)

THEORY_TERMS = (
    "自指调节层", "差异采集", "预构提案", "衡准检验", "拾遗补漏",
    "退藏退役", "理论自指", "外接暗层", "拾遗", "退藏",
)
# 「待衡准」「衡准台账」是 ledger 工程列名，非自指层术语，须先剥离再判混用
LEDGER_COLUMN_RE = re.compile(r"待衡准|衡准台账")
ENG_TERMS = (
    "工程仿真层", "会话五环", "唤醒/定任", "固退",
    "eval_accept", "second_opinion", "brain_check", "declaration_gate",
    "swarm_conflict_guard", "run_all_selftests", "selfref_monthly_metrics",
    "two_layer_guard", "r_proxy_ledger",
)
LABEL_RE = re.compile(r"自指层\s*[:：]】?|工程层\s*[:：]】?")
META_DISCUSSION = ("自指层", "工程层")
CORRECTION_RE = re.compile(r"订正|早期口语|定名|正名")


def _labeled(para):
    return bool(LABEL_RE.search(para)) or all(w in para for w in META_DISCUSSION)


def load_config(path=None):
    p = Path(path) if path else (Path(os.environ.get("SB_TWO_LAYER_CONFIG"))
                                 if os.environ.get("SB_TWO_LAYER_CONFIG")
                                 else BRAIN / "two_layer_guard.json")
    if not p.is_file():
        return {}
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"配置文件非法 JSON: {e}")
    if not isinstance(cfg, dict):
        raise ValueError("配置顶层须为对象")
    terms = cfg.get("obsolete_terms", {})
    if not isinstance(terms, dict):
        raise ValueError("obsolete_terms 须为对象")
    return {"obsolete_terms": terms}


def scan_text(text, config=None):
    """返回违规列表 [{line, rule, snippet}]。纯确定性，无副作用。"""
    cfg = config or {}
    obsolete = cfg.get("obsolete_terms", {})
    hits = []
    lines_all = text.splitlines()
    paras = re.split(r"\n\s*\n", text)
    offset = 0
    for para in paras:
        lines = para.splitlines()
        first_line = offset + 1
        body = "\n".join(l for l in lines if not l.strip().startswith("#") or "自指" in l)
        probe = LEDGER_COLUMN_RE.sub("", body)
        labeled = _labeled(body)
        th = [t for t in THEORY_TERMS if t in probe]
        en = [t for t in ENG_TERMS if t in probe]
        if th and en and not labeled:
            hits.append({"line": first_line, "rule": "R1_MIX_UNLABELED",
                         "snippet": body.strip()[:160].replace("\n", " / "),
                         "terms": th[:3] + en[:3]})
        if "固退" in probe and not labeled:
            hits.append({"line": first_line, "rule": "R2_SAMENAME_COLLISION",
                         "snippet": body.strip()[:160].replace("\n", " / "),
                         "terms": ["固退"]})
        # 标题引用旧词时允许在随后 6 行内出现订正标记（节级作用域）
        scope = "\n".join(lines_all[first_line - 1:first_line + 5])
        for old in obsolete:
            if old in body and not CORRECTION_RE.search(scope):
                hits.append({"line": first_line, "rule": "R3_OBSOLETE_TERM",
                             "snippet": body.strip()[:160].replace("\n", " / "),
                             "terms": [old]})
        offset += len(lines) + 1
    return hits


def selftest():
    cfg = {"obsolete_terms": {"自指五步": "自指五环"}}
    cases = [
        ("clean_labeled",
         "自指层：差异采集／预构提案／衡准检验／拾遗补漏／退藏退役。\n"
         "工程层：会话五环唤醒/定任/执行/提取/固退，不得反推理论相位。\n", cfg, 0),
        ("clean_corrected", "「自指五步」系早期口语，已订正为「自指五环」。\n", cfg, 0),
        ("clean_meta", "两层分列纪律要求：自指层与工程层跨层引用须显标层次。\n", cfg, 0),
        ("clean_no_cfg", "自指五步与会话五环混写。\n", {}, 0),
        ("red_mix", "拾遗补漏 与 退藏退役 对应 eval_accept 与 会话五环，二者同构。\n", cfg, 1),
        ("red_samename", "会话五环末环「固退」即理论基础编译环第五相位「固退」。\n", cfg, 1),
        ("red_obsolete", "按最新的自指五步，能否模拟自指？\n", cfg, 1),
    ]
    for name, text, c, min_hits in cases:
        got = scan_text(text, c)
        if min_hits == 0:
            assert len(got) == 0, f"selftest FAIL {name}: 误拦 {got}"
        else:
            assert len(got) >= min_hits, f"selftest FAIL {name}: 未检出（红翻转失效）"
    print(f"selftest PASS {len(cases)}/{len(cases)}（含 3 类 BLOCK 红翻转 + 4 类不误拦）")
    return 0


def _since_slice(text, name, since):
    """按日期切片，供前瞻性门禁；历史条目只增不删、不追溯改判。"""
    if not since:
        return text
    if name == "audit-log.md":
        chunks = re.split(r"(?=^- \[\d{4}-\d{2}-\d{2})", text, flags=re.M)
        return "".join(c for c in chunks
                       if re.match(r"^- \[(\d{4}-\d{2}-\d{2})", c)
                       and re.match(r"^- \[(\d{4}-\d{2}-\d{2})", c).group(1) >= since)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})\.md$", name)
    if m:
        return text if m.group(1) >= since else ""
    return text


def main():
    argv = sys.argv[1:]
    if argv == ["--selftest"]:
        return selftest()
    since, cfg_path = None, None
    while argv and argv[0].startswith("--"):
        flag = argv.pop(0)
        if flag == "--since" and argv:
            since = argv.pop(0)
        elif flag == "--config" and argv:
            cfg_path = argv.pop(0)
        else:
            return 3
    if not argv or (since and not re.match(r"^\d{4}-\d{2}-\d{2}$", since)):
        print("用法: two_layer_guard.py [--since YYYY-MM-DD] [--config F] <file_or_dir> [...] | --selftest",
              file=sys.stderr)
        return 3
    try:
        cfg = load_config(cfg_path)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 3
    files = []
    for arg in argv:
        p = Path(arg)
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files.extend(sorted(f for f in p.rglob("*.md") if f.is_file()))
        else:
            print(f"[ERROR] 路径不存在: {arg}", file=sys.stderr)
            return 3
    total = 0
    for f in files:
        txt = _since_slice(f.read_text(encoding="utf-8", errors="replace"), f.name, since)
        hits = scan_text(txt, cfg) if txt else []
        total += len(hits)
        for h in hits:
            print(f"[BLOCK] {f}:{h['line']} {h['rule']} | {h['snippet']}")
    print(f"扫描 {len(files)} 文件" + (f"（since={since} 前瞻口径）" if since else "")
          + f"，BLOCK {total} 条")
    return 2 if total else 0


if __name__ == "__main__":
    sys.exit(main())
