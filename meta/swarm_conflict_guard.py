#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
swarm_conflict_guard.py — 并行波次文件归属冲突预检器（v0.4.0）

多 AI / 多 worker 并行时，最常见的隐患是「同波次两任务写同一文件」，
合并后才发现冲突、不得不回滚。本件在**派发前**对任务文件清单做确定性
冲突预检，fail-closed：结构非法或存在跨任务归属重叠即非零退出，把冲突
从「合并后才发现」前移到「派发前拦截」。

stdlib-only、零副作用、可移植（不依赖任何私人路径或配置）。

用法:
  python meta/swarm_conflict_guard.py <tasks.json>
      JSON: {"wave": [{"id": "T1", "files": ["a.md", "b.py"]}, ...]}
      退出码: 0=无冲突 / 2=发现跨任务归属冲突 / 3=输入非法(fail-closed)
  python meta/swarm_conflict_guard.py --selftest
      B1 判据准入红翻转自测（clean / conflict / invalid 三态）
"""
import json
import os
import sys

RC_OK = 0
RC_CONFLICT = 2
RC_INVALID = 3


def _norm(p):
    return os.path.normpath(str(p).replace("\\", "/")).lower()


def check_wave(payload):
    """返回 (status, detail)。status ∈ 'OK' / 'CONFLICT' / 'INVALID'。纯确定性，无副作用。"""
    if not isinstance(payload, dict) or not isinstance(payload.get("wave"), list) or not payload["wave"]:
        return "INVALID", "顶层须为非空 dict 且含非空数组 wave"
    wave = payload["wave"]
    owners = {}
    tasks = []
    for idx, t in enumerate(wave):
        if not isinstance(t, dict):
            return "INVALID", f"wave[{idx}] 非对象"
        tid = t.get("id")
        files = t.get("files")
        if not isinstance(tid, str) or not tid.strip():
            return "INVALID", f"wave[{idx}].id 须为非空字符串"
        if not isinstance(files, list) or not files:
            return "INVALID", f"wave[{idx}].files 须为非空数组"
        normed = []
        for f in files:
            if not isinstance(f, str) or not f.strip():
                return "INVALID", f"wave[{idx}].files 含非法条目"
            normed.append(_norm(f))
        tasks.append((tid, normed))
    conflicts = {}
    for tid, normed in tasks:
        seen = set()
        for f in normed:
            if f in seen:
                continue
            seen.add(f)
            if f in owners and owners[f] != tid:
                conflicts.setdefault(f, []).append(owners[f])
                conflicts[f].append(tid)
            else:
                owners[f] = tid
    if conflicts:
        lines = ["CONFLICT: 同波次跨任务文件归属重叠，禁止直接并行派发",
                 "处置建议：① 冲突任务拆为串行子波次（首选）② 或 worktree/独立输出路径隔离"]
        for f, tids in sorted(conflicts.items()):
            lines.append(f"  - {f}: {' vs '.join(dict.fromkeys(tids))}")
        return "CONFLICT", "\n".join(lines)
    return "OK", f"OK: {len(tasks)} 个任务 / {len(owners)} 个唯一文件，无跨任务归属重叠"


def selftest():
    """B1 红翻转：直接调用 check_wave，断言三种状态均可由真实判据产生。"""
    cases = [
        ("clean", {"wave": [{"id": "T1", "files": ["a.md"]}, {"id": "T2", "files": ["b.md"]}]}, "OK"),
        ("conflict", {"wave": [{"id": "T1", "files": ["a.md", "b.md"]}, {"id": "T2", "files": ["b.md"]}]}, "CONFLICT"),
        ("sameself_dedup", {"wave": [{"id": "T1", "files": ["a.md", "a.md"]}]}, "OK"),
        ("invalid_empty", {"wave": []}, "INVALID"),
        ("invalid_missing", {"wave": [{"id": "T1"}]}, "INVALID"),
    ]
    for name, payload, expected in cases:
        got, _ = check_wave(payload)
        assert got == expected, f"selftest FAIL {name}: expected {expected}, got {got}"
    print(f"selftest PASS {len(cases)}/{len(cases)}（含 CONFLICT/INVALID 红翻转）")
    return RC_OK


def main():
    args = sys.argv[1:]
    if args == ["--selftest"]:
        return selftest()
    if len(args) != 1 or not os.path.isfile(args[0]):
        print("用法: swarm_conflict_guard.py <tasks.json> | --selftest", file=sys.stderr)
        return RC_INVALID
    try:
        with open(args[0], "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except Exception as e:
        print(f"INVALID: JSON 读取失败 {e}")
        return RC_INVALID
    status, detail = check_wave(payload)
    print(detail)
    return {"OK": RC_OK, "CONFLICT": RC_CONFLICT, "INVALID": RC_INVALID}[status]


if __name__ == "__main__":
    sys.exit(main())
