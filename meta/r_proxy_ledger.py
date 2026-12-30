#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
r_proxy_ledger.py — R（结算／改写权）代持闭环显式记账器（v0.4.0）

背景模式：AI 只有「提案权」，结算权（采纳、记账、改写下一次行为）由人代持。
把「AI 提案 → 人拍板 → 持久层记账 → 改写下一次」四步显式记成 append-only
账本，可机器核验地回答：某条决策究竟只是提案、拍板后冻结，还是已闭环。

闭环四步：
  PROPOSAL(actor=ai) → DECISION(actor=author) → RECORD(actor=system) → REWRITE(actor=ai|system)

三段体映射：
  NO_ACCOUNT = 仅 PROPOSAL（有位无账）
  FROZEN     = 有 DECISION 无 RECORD（有位账冻结）
  CLOSED     = 四步齐且顺序正确（代持结算完成）
  OPEN       = 其他缺口 / 乱序

纪律：append-only JSONL，禁止覆盖/改写既有行；写入前断言 id 未重复且预期行数匹配
（非幂等防双写）；fail-closed：非法 step/actor/顺序/重复 id 一律非零退出、不写入。

脑根可由 SB_BRAIN 环境变量覆盖（默认本脚本上级目录），便于沙箱红绿双测。
用法:
  python meta/r_proxy_ledger.py --report [--month YYYY-MM]
  python meta/r_proxy_ledger.py --append <event.json|[event,...]>
  python meta/r_proxy_ledger.py --selftest
"""
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAIN = Path(__import__("os").environ.get("SB_BRAIN") or HERE.parent)
DEFAULT_LEDGER = BRAIN / "audits" / "r_proxy_ledger.jsonl"

STEPS = ("PROPOSAL", "DECISION", "RECORD", "REWRITE")
ACTORS = {
    "PROPOSAL": {"ai"},
    "DECISION": {"author"},
    "RECORD": {"system"},
    "REWRITE": {"ai", "system"},
}
REQUIRED = ("id", "chain", "step", "actor", "timestamp", "target", "ref", "note")


def validate_event(ev):
    """返回 (ok, reason)。纯确定性。"""
    if not isinstance(ev, dict):
        return False, "事件须为对象"
    for k in REQUIRED:
        if k not in ev or not isinstance(ev[k], str) or not ev[k].strip():
            return False, f"缺字段或非法: {k}"
    if ev["step"] not in STEPS:
        return False, f"非法 step: {ev['step']}"
    if ev["actor"] not in ACTORS[ev["step"]]:
        return False, f"step={ev['step']} 不允许 actor={ev['actor']}"
    if not re.match(r"^\d{4}-\d{2}-\d{2}T", ev["timestamp"]):
        return False, "timestamp 须为 ISO8601（YYYY-MM-DDT...）"
    return True, "OK"


def chain_state(events):
    """按 chain 分组，返回 {chain: {state, steps, missing}}。纯确定性。"""
    groups = {}
    for ev in events:
        groups.setdefault(ev["chain"], []).append(ev)
    out = {}
    for chain, evs in groups.items():
        steps = [e["step"] for e in evs]
        idxs = [STEPS.index(s) for s in steps if s in STEPS]
        ordered = idxs == sorted(set(idxs)) and len(idxs) == len(set(idxs))
        seen = set(idxs)
        missing = [STEPS[i] for i in range(len(STEPS)) if i not in seen]
        if not ordered:
            state = "INVALID_ORDER"
        elif not missing:
            state = "CLOSED"
        elif steps == ["PROPOSAL"]:
            state = "NO_ACCOUNT"
        elif seen == {0, 1}:
            state = "FROZEN"
        else:
            state = "OPEN"
        out[chain] = {"state": state, "steps": steps, "missing": missing}
    return out


def _load(ledger):
    if not ledger.is_file():
        return []
    rows = []
    for ln, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"账本第 {ln} 行非法 JSON: {e}")
        ok, why = validate_event(ev)
        if not ok:
            raise ValueError(f"账本第 {ln} 行非法事件: {why}")
        rows.append(ev)
    return rows


def append_events(ledger, events):
    """写入前断言 id 唯一 + 行数预期；仅 append，绝不覆盖既有行。"""
    existing = _load(ledger)
    known = {e["id"] for e in existing}
    for ev in events:
        ok, why = validate_event(ev)
        if not ok:
            return False, why
        if ev["id"] in known:
            return False, f"重复 id（拒绝双写）: {ev['id']}"
        known.add(ev["id"])
    expected = len(existing) + len(events)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8", newline="\n") as fh:
        for ev in events:
            fh.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")
    actual = sum(1 for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip())
    if actual != expected:
        return False, f"写入后行数断言失败: expected {expected}, actual {actual}"
    return True, f"已追加 {len(events)} 条（行数 {len(existing)} → {actual}，append-only）"


def selftest():
    base = {
        "id": "RP-TEST-001", "chain": "CH-1", "step": "PROPOSAL",
        "actor": "ai", "timestamp": "2026-12-30T15:00:00+08:00",
        "target": "meta/x.py", "ref": "sessions/2026-12-30.md", "note": "提案",
    }
    evs = [dict(base, id=f"RP-TEST-00{i}", step=s,
                actor={"PROPOSAL": "ai", "DECISION": "author",
                       "RECORD": "system", "REWRITE": "system"}[s])
           for i, s in enumerate(STEPS, 1)]
    st = chain_state(evs)
    assert st["CH-1"]["state"] == "CLOSED", st
    assert chain_state([evs[0]])["CH-1"]["state"] == "NO_ACCOUNT"
    assert chain_state(evs[:2])["CH-1"]["state"] == "FROZEN"
    assert chain_state([evs[0], evs[2]])["CH-1"]["state"] == "OPEN"
    assert chain_state([evs[1], evs[0]])["CH-1"]["state"] == "INVALID_ORDER"
    assert validate_event(dict(base, actor="author"))[0] is False  # 提案不得由作者写

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "t.jsonl"
        ok, _ = append_events(p, [evs[0]])
        assert ok
        ok, why = append_events(p, [evs[0]])  # 重复 id 红翻转
        assert not ok and "重复 id" in why, why
        ok, _ = append_events(p, evs[1:])
        assert ok
        assert chain_state(_load(p))["CH-1"]["state"] == "CLOSED"
    print("selftest PASS 7/7（含四态 + 乱序 + actor 约束 + 重复 id 红翻转）")
    return 0


def main():
    argv = sys.argv[1:]
    if argv == ["--selftest"]:
        return selftest()
    ledger = DEFAULT_LEDGER
    if "--ledger" in argv:
        i = argv.index("--ledger")
        if i + 1 >= len(argv):
            return 3
        ledger = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    month = None
    if "--month" in argv:
        i = argv.index("--month")
        if i + 1 >= len(argv):
            return 3
        month = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if argv == ["--report"]:
        try:
            evs = _load(ledger)
        except ValueError as e:
            print(f"[BLOCK] {e}", file=sys.stderr)
            return 2
        if month:
            evs = [e for e in evs if e["timestamp"].startswith(month)]
        states = chain_state(evs)
        print(f"=== R 代持闭环账本读数（{month or '全量'}）===")
        try:
            print(f"账本: {ledger.relative_to(BRAIN).as_posix()}")
        except ValueError:
            print(f"账本: {ledger}")
        print(f"事件 {len(evs)} 条 / 闭环链 {len(states)} 条")
        for ch, info in states.items():
            print(f"  - {ch}: {info['state']} | 已走 {'→'.join(info['steps'])}"
                  + (f" | 缺 {'/'.join(info['missing'])}" if info["missing"] else ""))
        cnt = {}
        for info in states.values():
            cnt[info["state"]] = cnt.get(info["state"], 0) + 1
        print("三段体映射：有位无账(NO_ACCOUNT)=%d｜有位账冻结(FROZEN)=%d｜闭环(CLOSED)=%d｜其他=%d"
              % (cnt.get("NO_ACCOUNT", 0), cnt.get("FROZEN", 0),
                 cnt.get("CLOSED", 0),
                 cnt.get("OPEN", 0) + cnt.get("INVALID_ORDER", 0)))
        print("诚实边界：注入位外接／结算位本地／R 由本地代持／代持者带 E 为架构认定，"
              "本账只记代持闭环是否留痕，不自动判定结构条件。")
        return 0
    if len(argv) == 2 and argv[0] == "--append" and Path(argv[1]).is_file():
        try:
            payload = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        except Exception as e:
            print(f"[BLOCK] 事件文件读取失败: {e}", file=sys.stderr)
            return 3
        events = payload if isinstance(payload, list) else [payload]
        ok, detail = append_events(ledger, events)
        print(("[OK] " if ok else "[BLOCK] ") + detail)
        return 0 if ok else 3
    print("用法: r_proxy_ledger.py --report [--month YYYY-MM] | --append <event.json> | --selftest",
          file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
