#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
brain_check.py — 第二大脑·脑健康检查器 (v1.2, 开源便携版)

本件是「代际审阅」后补强的脑侧机械件：把"锚点毒性监测／脑健康机检／备份节律"
从软纪律升级为可由 post-commit 自动触发的硬检查。原始设计补强了审阅提出的
"锚点毒性无监测"与"单点故障／备份节律"两类病灶。

七项检查：
  1. 结构完整性  ：index.md / ledger.md / VERSION.json 存在且 VERSION 合法 JSON；
                    git 工作树是否脏（脏＝黄，避免活跃会话误红）。
  2. 台账违规    ：活跃条目须含"触发:"且无违禁词（择机/以后再说/适时/看情况）；
                    违规则红（真实协议违规）。
  3. 过期条目    ：距上次脑检（记于 state.last_brain_audit）超
                    BRAIN_AUDIT_STALE_DAYS＝30 天 → 黄（提醒跑脑检）。
  4. 日志间隙    ：本检查器自身距上次运行（state.last_run）超 SELF_RUN_STALE_DAYS
                    ＝7 天 → 黄（脑健康检查器久未跑）。
  5. 备份新鲜度  ：① git HEAD 提交时间 ② 导出副本目录 mtime（见 SB_EXPORT_DIR），
                    任一超 BACKUP_STALE_DAYS＝7 天 → 黄（备份节律红灯）。
  6. 脱脑演练    ：距上次脱脑演练（state.last_offline_drill）超
                    OFFLINE_DRILL_STALE_DAYS＝90 天或无记录 → 黄（建议定期脱脑）。
  7. 版本指针    ：v1.1 新增。三处互校，任一不一致即黄：
                    a. VERSION.json.current_commit ≡ versions[-1].commit
                       （版本主体提交；与 git HEAD 的距离**不作判据**——
                        否则每轮收口必产生纯回填空提交）；
                    c. CHANGELOG.md 逐版本 commit 登记 vs VERSION.json 同版本
                       主体提交（全量枚举判据，防"只校当前版本行"的漏检）；
                    ★ v1.2：VERSION.json 合法但缺 versions[] 时改报黄
                       「本判据当前不可触发」——判据不可与"未激活"同形
                       （承外部评审 v0.3.1 补丁建议二；恒绿模式在 v1.1 实锤）。
  8. 行尾一致性  ：v1.2 新增（承弦枢框架层两案·案一）。WARN 档不判红：
                    检脑根五册（index/ledger/CHANGELOG/failures/MEMORY，存在者）
                    ① CRLF 与裸 LF 混用 ② 行内嵌 CR（CR 不在行尾＝上次编辑
                    把 \r 挤进行中的损伤签名）。.cmd 类必须 CRLF 的文件不在受审面。
  9. 自检覆盖    ：v1.2 新增（承外部评审 v0.3.1 补丁建议一案2，替代不存在之
                    check_gates——实测 check_gates 在框架全历史从未存在，
                    grep 计数 13 commit＋6 zip 全 0）。WARN 档：meta/*.py 中
                    凡源码含判词（PASS/FAIL/证伪/悬空/不可判/红线）却既无
                    --selftest 旗、又不在 tests/ 夹具目录者报黄——
                    把「判据存在≠判据会触发」（B1）从文档纪律变成机检提醒。

退出码：0=全绿 / 1=有黄(提醒) / 2=有红(阻断)。

便携性：
  - BRAIN 由脚本位置自动推导（<brain>/meta/brain_check.py），无需硬编码。
  - 运行状态写到脑仓库内的 .state/brain_check_state.json（已纳入 .gitignore，
    不污染工作树、不触发递归提交）。
  - 导出副本目录通过环境变量 SB_EXPORT_DIR 配置；未配置时跳过第 5 项的副本子检查。

安全：只读脑库 git，绝不 git add / commit（防 post-commit 递归）。

用法：
  python meta/brain_check.py                单次检查（退出码表达严重度）
  python meta/brain_check.py --json         输出 JSON 报告
  python meta/brain_check.py --drill-done   登记一次脱脑演练（更新 last_offline_drill）
"""

import argparse
import os
import sys
import json
import re
import datetime
import subprocess

# 脑根：SB_BRAIN 环境变量优先（便携/多脑场景），缺省从脚本自身位置派生
# （此前只从 __file__ 派生、忽略 SB_BRAIN——外部报告 Issue 1 第三项修复）
BRAIN = os.environ.get("SB_BRAIN") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 状态文件落在脑仓库内 .state/（git 忽略），不污染工作树、不触发递归
STATE_DIR = os.path.join(BRAIN, ".state")
STATE_FILE = os.path.join(STATE_DIR, "brain_check_state.json")
# 导出副本目录：可选；未配置则跳过"副本 mtime"子检查
EXPORT_DIR = os.environ.get("SB_EXPORT_DIR")

# 阈值（天）
BRAIN_AUDIT_STALE_DAYS = 30
SELF_RUN_STALE_DAYS = 7
BACKUP_STALE_DAYS = 7
OFFLINE_DRILL_STALE_DAYS = 90

# 台账违禁词（ledger.md 头部规则：无触发条件不得登记）
LEDGER_BANNED = ["择机", "以后再说", "适时", "看情况"]

NOW = datetime.datetime.now()


def days_since(ts):
    if not ts:
        return None
    try:
        d = datetime.datetime.fromtimestamp(ts)
    except Exception:
        return None
    return (NOW - d).days


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    # 种子：首次运行。last_brain_audit 种子为"现在"，避免首次即黄。
    seed = {
        "last_run": NOW.timestamp(),
        "last_brain_audit": NOW.timestamp(),
        "last_offline_drill": None,
    }
    return seed


def save_state(state):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[brain_check] 状态文件写入失败（非阻塞）：{e}")


def check_structure(results):
    """①结构完整性 + git 工作树脏否。"""
    missing = []
    for fn in ("index.md", "ledger.md", "VERSION.json"):
        if not os.path.exists(os.path.join(BRAIN, fn)):
            missing.append(fn)
    if missing:
        results.append(("红", "结构完整性",
                        "缺失关键文件：" + ", ".join(missing)))
        return
    # VERSION.json 合法 JSON
    try:
        with open(os.path.join(BRAIN, "VERSION.json"), encoding="utf-8") as f:
            json.load(f)
    except Exception as e:
        results.append(("红", "结构完整性", f"VERSION.json 非法 JSON：{e}"))
        return
    # git 工作树
    try:
        st = subprocess.run(["git", "-C", BRAIN, "status", "--porcelain"],
                            capture_output=True, text=True, timeout=20)
        if st.stdout.strip():
            results.append(("黄", "结构完整性",
                            "git 工作树有未提交变更（活跃会话中属正常，提交后即清）"))
    except Exception:
        pass  # git 不可用时跳过，不误报


def check_ledger(results):
    """②台账违规：活跃条目（整块，含续行）含触发条件且无违禁词。"""
    path = os.path.join(BRAIN, "ledger.md")
    if not os.path.exists(path):
        return
    text = open(path, encoding="utf-8").read()
    # 仅取活跃条目区（## 活跃条目 → ## 归档）
    m = re.search(r"##\s*活跃条目(.*?)##\s*归档", text, re.S)
    if not m:
        m = re.search(r"##\s*活跃条目(.*)", text, re.S)
    if not m:
        return
    active = m.group(1)
    # 切分顶层条目块（以行首 "- [" 起始），每块含续行，直到下一顶层条目
    starts = [mm.start() for mm in re.finditer(r"^- \[", active, re.M)]
    entries = []
    for i, s in enumerate(starts):
        e = active[s: starts[i + 1] if i + 1 < len(starts) else len(active)]
        entries.append(e)
    bad = []
    for e in entries:
        head = e.split("\n", 1)[0]  # 首行用于显示
        # v1.2：豁免仅认显式记号（✅ 或 ［已核销 类前缀），禁散文词（核销/处置
        # 出现在正文任何位置即误豁免——外部评审实测少报 17 条，失真方向恒定只少不多报）
        closed = ("✅" in e) or bool(re.search(r"[［\[〔]\s*已核销", e))
        if ("触发:" not in e) and ("触发：" not in e) and not closed:
            bad.append(("无触发条件", head[:60]))
        for w in LEDGER_BANNED:
            if w in e:
                bad.append((f"含违禁词「{w}」", head[:60]))
        if bad:
            detail = "；".join(f"{k}:{v}" for k, v in bad[:5])
            results.append(("红", "台账违规",
                            f"活跃条目存在协议违规 {len(bad)} 处（前5）：{detail}"))

    # ★ v1.2 影子读数（承外部评审 v0.3.1 补丁建议四·F-AUDIT-02，升门时点各家自决）：
    #   豁免面收紧为仅显式记号后，同时打印"若沿用旧散文词口径会少报几条"，
    #   只报数不判红——让"豁免面有多漏"可见。失真方向恒定（只少报不多报）。
    try:
        ledger_path = os.path.join(BRAIN, "ledger.md")
        if os.path.exists(ledger_path):
            txt_l = open(ledger_path, encoding="utf-8").read()
            m1 = re.search(r"^## 活跃条目(.*?)^## 归档", txt_l, re.S | re.M)
            if m1:
                blocks = re.split(r"^- ", m1.group(1), flags=re.M)
                strict_bad = shadow_bad = 0
                for b in blocks[1:]:
                    if "触发:" not in b and "触发：" not in b:
                        has_mark = ("✅" in b or re.search(r"[［\[〔]\s*已核销", b))
                        has_loose = ("✅" in b or "核销" in b or "处置" in b)
                        if not has_mark:
                            strict_bad += 1
                            if has_loose:
                                shadow_bad += 1
                if shadow_bad > 0:
                    print(f"  [影子] 台账豁免面：严格口径违规 {strict_bad} ∥ "
                          f"其中被散文词豁免 {shadow_bad} 条（不判红，仅暴露豁免面；"
                          f"补显式记号 ✅/［已核销 后自动归零）")
    except Exception:
        pass


def check_expiry_and_self(state, results):
    """③④过期条目 + 日志间隙。"""
    ba = days_since(state.get("last_brain_audit"))
    if ba is not None and ba > BRAIN_AUDIT_STALE_DAYS:
        results.append(("黄", "过期条目",
                        f"距上次脑检 {ba} 天（> {BRAIN_AUDIT_STALE_DAYS}），建议跑脑检（ledger #4）"))
    sr = days_since(state.get("last_run"))
    if sr is not None and sr > SELF_RUN_STALE_DAYS:
        results.append(("黄", "日志间隙",
                        f"脑健康检查器自身 {sr} 天未运行（> {SELF_RUN_STALE_DAYS}）"))


def check_backup(results):
    """⑤备份新鲜度：git HEAD 时间 + 导出副本 mtime。"""
    # git HEAD
    try:
        out = subprocess.run(["git", "-C", BRAIN, "log", "-1", "--format=%ct"],
                             capture_output=True, text=True, timeout=20)
        head_ts = int(out.stdout.strip() or "0")
        dh = days_since(head_ts)
        if dh is not None and dh > BACKUP_STALE_DAYS:
            results.append(("黄", "备份新鲜度",
                            f"git HEAD 提交已 {dh} 天前（> {BACKUP_STALE_DAYS}），本地备份陈旧"))
    except Exception:
        pass
    # 导出副本（可选）
    if EXPORT_DIR:
        if os.path.isdir(EXPORT_DIR):
            try:
                mt = os.path.getmtime(EXPORT_DIR)
                de = days_since(mt)
                if de is not None and de > BACKUP_STALE_DAYS:
                    results.append(("黄", "备份新鲜度",
                                    f"导出副本 {EXPORT_DIR} 已 {de} 天未更新（> {BACKUP_STALE_DAYS}）"))
            except Exception:
                pass
        else:
            results.append(("黄", "备份新鲜度",
                            f"导出副本目录不存在：{EXPORT_DIR}（同机副本缺失）"))
    else:
        results.append(("黄", "备份新鲜度",
                        "未配置 SB_EXPORT_DIR（跳过副本新鲜度检查；建议配置导出副本目录）"))


def check_offline_drill(state, results):
    """⑥脱脑演练。"""
    dd = days_since(state.get("last_offline_drill"))
    if dd is None:
        results.append(("黄", "脱脑演练",
                        "尚无脱脑演练记录（建议定期无脑状态跑基准任务，读数入 ledger）"))
    elif dd > OFFLINE_DRILL_STALE_DAYS:
        results.append(("黄", "脱脑演练",
                        f"距上次脱脑演练 {dd} 天（> {OFFLINE_DRILL_STALE_DAYS}），建议重跑"))


def check_version_pointer(results):
    """⑦版本指针一致性（v1.1 新增，移植自私有实例 brain_check v1.5 第⑦⑧项）。

    a. VERSION.json.current_commit ≡ versions[-1].commit（版本主体提交）。
       口径说明：不判"指针落后 git HEAD"——"修指针"的提交本身又使 HEAD 前进，
       旧口径下每轮收口必产生纯回填空提交；且 git 对不可解析的 rev 返回
       非零退出码＋空 stdout（不抛异常），旧写法 behind 会被当成 0，
       导致「不可解析」分支永不触发（判据存在 ≠ 判据会触发）。
    c. CHANGELOG.md 逐版本 commit 登记 vs VERSION.json 同版本主体提交。
       判据方向＝全量枚举（不是"缺 X"型）：第 a 条只校当前版本行，
       曾有历史条目标了父提交而主体提交实为另一个，跨多轮未被任何机检触及。

    只读，不修——发现不一致时人工回填为版本主体提交。
    """
    try:
        with open(os.path.join(BRAIN, "VERSION.json"), encoding="utf-8") as f:
            vj = json.load(f)
    except Exception:
        return  # 结构检查已覆盖非法 JSON
    cur_ver = (vj.get("current_version") or "").strip()
    ptr = (vj.get("current_commit") or "").strip()
    try:
        ent_commit = ((vj.get("versions") or [{}])[-1].get("commit") or "").strip()
    except Exception:
        ent_commit = ""

    # --- a. commit 指针 ≡ 版本主体提交 ---
    # v1.2：缺 versions[] 时不再静默（v1.1 在此路径整块不触发＝恒绿模式，
    # 外部评审 10-06 首装实锤）——改报黄具名「本判据当前不可触发」。
    if not ent_commit:
        results.append(("黄", "版本指针",
                        "VERSION.json 缺 versions[] 主体提交登记 ⇒ 版本指针判据"
                        "当前不可触发（须补 [{\"version\",\"commit\",...}] 最小登记）"))
    elif ptr and ptr != ent_commit:
        results.append(("黄", "版本指针",
                        f"VERSION.json.current_commit={ptr} ≠ "
                        f"versions[-1].commit={ent_commit}（版本主体提交口径；"
                        f"snapshot/export 基准可能不对，须回填）"))

    # --- c. CHANGELOG 逐版本 commit 登记 vs VERSION.json（全量枚举）---
    cl_path = os.path.join(BRAIN, "CHANGELOG.md")
    if os.path.exists(cl_path) and cur_ver:
        try:
            with open(cl_path, encoding="utf-8") as f:
                cl_txt = f.read()
            reg = {v.get("version"): (v.get("commit") or "").strip()
                   for v in (vj.get("versions") or []) if v.get("commit")}
            pairs = re.findall(r"^## (v[\d.]+) —.*?commit\s*`([0-9a-f]{7,})`",
                               cl_txt, re.M)
            mism = [(ver, sha, reg[ver]) for ver, sha in pairs
                    if ver in reg and reg[ver] and reg[ver] != sha]
            for ver, sha, exp in mism:
                results.append(("黄", "版本指针",
                                f"CHANGELOG {ver} 标注 commit {sha} ≠ "
                                f"VERSION.json 同版本主体提交 {exp}"
                                f"（逐版本登记不一致；须回填为版本主体提交）"))
        except Exception as e:
            results.append(("黄", "版本指针", f"版本指针 CHANGELOG 对账执行异常：{e}"))


def check_line_endings(results):
    """⑧行尾一致性（v1.2 新增，承弦枢框架层两案·案一；WARN 档不判红）。

    检脑根五册（存在者）：index/ledger/CHANGELOG/failures/MEMORY。
      a. CRLF 与裸 LF 混用（同一文件两种行尾＝卫生问题非纪律违规）
      b. 行内嵌 CR（CR 不在行尾＝"整读改一行整写"把 \\r 挤进行中的损伤签名，
         弦枢 ada66a8 实锤两行受损）
    .cmd 类必须 CRLF 的文件不在受审面；混行尾只黄不红（规范化各枢自定）。
    """
    books = ["index.md", "ledger.md", "CHANGELOG.md", "failures.md", "MEMORY.md"]
    for name in books:
        p = os.path.join(BRAIN, name)
        if not os.path.exists(p):
            continue
        try:
            with open(p, "rb") as f:
                data = f.read()
        except Exception:
            continue
        crlf = data.count(b"\r\n")
        lf = data.count(b"\n") - crlf
        if crlf > 0 and lf > 0:
            results.append(("黄", "行尾一致性",
                            f"{name} 混行尾：CRLF {crlf} ∥ 裸 LF {lf}"
                            f"（卫生提醒；规范化口径各枢自定，建议 LF，.cmd 例外 CRLF）"))
        inline_cr = sum(1 for line in data.split(b"\n")
                        if line.rstrip(b"\r").count(b"\r") > 0)
        if inline_cr > 0:
            results.append(("黄", "行尾一致性",
                            f"{name} 行内嵌 CR {inline_cr} 行（CR 不在行尾＝编辑损伤，"
                            f"须逐行剥 \\r 修复；修复后本黄自动归零）"))


def check_selftest_coverage(results):
    """⑨自检覆盖（v1.2 新增，承外部评审 v0.3.1 补丁建议一案2；WARN 档）。

    meta/*.py 中凡源码含判词关键词（PASS/FAIL/证伪/悬空/不可判/红线）却
    既无 --selftest 旗、又不在 tests/ 夹具目录者报黄——提醒"判据存在≠判据会触发"，
    新造的尺要有对照（B1 的执法位；check_gates 在框架全历史从未存在，此为新建非恢复）。
    """
    meta_dir = os.path.dirname(os.path.abspath(__file__))
    keywords = ("PASS", "FAIL", "证伪", "悬空", "不可判", "红线")
    try:
        names = sorted(n for n in os.listdir(meta_dir) if n.endswith(".py"))
    except Exception:
        return
    for n in names:
        if n in ("brain_check.py", "run_all_selftests.py"):
            continue  # 本件与单一入口自身豁免
        p = os.path.join(meta_dir, n)
        try:
            src = open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        if any(k in src for k in keywords):
            has_flag = ("--selftest" in src or "--self-test" in src
                        or "selftest" in os.path.basename(n))
            if not has_flag:
                results.append(("黄", "自检覆盖",
                                f"meta/{n} 含判词关键词但无 --selftest 旗／tests 夹具"
                                f"（新造判分尺须有对照——B1 执法位提醒）"))


def main():
    ap = argparse.ArgumentParser(description="第二大脑·脑健康检查器")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    ap.add_argument("--drill-done", action="store_true",
                    help="登记一次脱脑演练（更新 last_offline_drill）")
    args = ap.parse_args()

    state = load_state()

    if args.drill_done:
        state["last_offline_drill"] = NOW.timestamp()
        save_state(state)
        print(f"[brain_check] 已登记脱脑演练：{NOW.strftime('%Y-%m-%d %H:%M')}")
        return 0

    results = []
    check_structure(results)
    check_ledger(results)
    check_expiry_and_self(state, results)
    check_backup(results)
    check_offline_drill(state, results)
    check_version_pointer(results)
    check_line_endings(results)
    check_selftest_coverage(results)

    # 更新自身运行时间（不阻塞，失败不报错）
    state["last_run"] = NOW.timestamp()
    save_state(state)

    reds = [r for r in results if r[0] == "红"]
    yellows = [r for r in results if r[0] == "黄"]

    if args.json:
        out = {
            "tool": "brain_check", "version": "1.2",
            "checked_at": NOW.strftime("%Y-%m-%d %H:%M"),
            "severity": "red" if reds else ("yellow" if yellows else "green"),
            "results": [{"level": lv, "check": ck, "detail": dt}
                        for lv, ck, dt in results],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"═══ 第二大脑·脑健康检查 v1.2 ═══  {NOW.strftime('%Y-%m-%d %H:%M')}")
        print(f"严重度：{'红(阻断)' if reds else ('黄(提醒)' if yellows else '绿(正常)')}")
        print(f"─" * 50)
        if not results:
            print("  全部通过（结构/台账/过期/日志/备份/脱脑/版本指针 九项均无异常）")
        for lv, ck, dt in results:
            print(f"  [{lv}] {ck}：{dt}")
        print(f"─" * 50)

    return 2 if reds else (1 if yellows else 0)


if __name__ == "__main__":
    sys.exit(main())
