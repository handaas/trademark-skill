#!/usr/bin/env python3
"""Executive Conclusion Synthesis Engine for trademark-skill (Severity x Confidence ranked, sample-gated)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_SEV_WEIGHT = {
    "P0红线": 100.0,
    "P0阻断": 100.0,
    "高关注": 86.0,
    "合规核查(控股/管理)": 82.0,
    "合规核查(集团关联)": 74.0,
    "合规核查": 74.0,
    "中关注": 66.0,
    "核心发现": 58.0,
    "样本观察": 48.0,
    "提示参考": 42.0,
}

_PROTECTED_PHRASES = (
    "未提供当事人角色",
    "未按事件去重",
    "跨产品数量不可相加",
    "不代表独立案件数",
    "负面舆情提示",
    "主体未确认",
    "未返回下游行业",
    "不作违法定性",
    "采购侧统计为空，不能据此宣称该企业存在采购需求",
)

_PROTECTED_FEATURES = (
    "司法记录核验",
    "关联投资与司法暴露",
    "扩张活动与司法暴露",
    "扩张活动交叉线索",
    "采购与中标角色区分",
    "负面舆情提示",
)

_GAP_PREFIXES = ("主体解析受阻", "数据缺口", "数据状态", "输入未唯一")

_HEDGE_ONLY_RE = re.compile(
    r"(仅描述|仅表示|仅为|仅说明|仅按|不能据此|不代表|不等同|不直接|不作|不推断|不足以)"
)
_ACTION_RE = re.compile(r"(建议|优先|应当|核查|核验|跟进|重点|立即|纳入|锁定|预警|排查|切入|拓展)")


def _num(v: Any) -> Optional[float]:
    if v in (None, "", "-", "—") or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d+(?:\.\d+)?", str(v).replace(",", ""))
    return float(m.group(0)) if m else None


def _is_blocked_or_empty(report: Mapping[str, Any]) -> bool:
    subj = report.get("subject") or {}
    ds = report.get("data_source") or {}
    qr = ds.get("quality_report") or {}
    if subj.get("blocked_reason") or subj.get("requires_confirmation") or ds.get("blocked_reason"):
        return True
    if subj.get("resolved") is False:
        return True
    if "populated_sections" in qr and int(qr.get("populated_sections") or 0) == 0:
        return True
    return False


def _pagination_gate(report: Mapping[str, Any]) -> Dict[str, Any]:
    ds = report.get("data_source") or {}
    pag = ds.get("pagination") or {}
    hyg = ds.get("data_hygiene") or {}
    truncated: List[Tuple[str, int, int]] = []
    max_total = 0
    total_fetched = 0
    items = pag.items() if isinstance(pag, Mapping) else []
    for lbl, info in items:
        if not isinstance(info, Mapping):
            continue
        f = int(info.get("fetched") or info.get("count") or 0)
        t = int(info.get("total") or 0)
        total_fetched += f
        max_total = max(max_total, t)
        if t > f and f > 0:
            truncated.append((str(lbl), f, t))
    clean_n = int(hyg.get("clean_records") or hyg.get("clean_rows") or hyg.get("raw_records") or hyg.get("raw_total") or total_fetched or 0)
    small_truncated = any(f < 30 and t > f for _, f, t in truncated)
    return {
        "clean_n": clean_n,
        "max_total": max_total,
        "truncated": truncated,
        "small_truncated": small_truncated,
    }


def _detail_conf(sample_n: int, gate: Mapping[str, Any], *, is_stats: bool = False, is_deep: bool = False) -> Tuple[str, float]:
    if is_deep:
        return "高置信(多维核验)", 1.0
    if is_stats:
        return "高置信(全量统计)", 0.95
    trunc = gate.get("truncated") or []
    if sample_n >= 30:
        return f"中置信(样本{sample_n}条)", 0.85
    if trunc and sample_n > 0:
        _, f, t = trunc[0]
        return f"样本观察({f}/{t}条，可扩样复核)", 0.68
    if sample_n > 0:
        return f"样本观察(样本{sample_n}条)", 0.72
    return "线索观察(待补采)", 0.60


def _mk(
    severity: str,
    confidence: str,
    conf_score: float,
    layer: str,
    headline: str,
    evidence: str,
    action: str,
) -> Dict[str, Any]:
    sev = severity.strip() or "核心发现"
    w = _SEV_WEIGHT.get(sev, 52.0) * max(0.5, min(1.0, conf_score))
    act = action.strip().rstrip("。")
    if not act.startswith("建议"):
        act = "建议" + act
    hl = headline.strip().rstrip("。")
    ev = evidence.strip().rstrip("。")
    return {
        "severity": sev,
        "confidence": confidence,
        "score": round(w, 1),
        "layer": layer,
        "headline": hl,
        "evidence": ev,
        "action": act + "。",
        "summary_line": f"【{sev}｜{confidence}】{hl}；{act}。",
    }


def _apply_conclusions(
    report: Dict[str, Any],
    forensics_key: str,
    findings: List[Dict[str, Any]],
    *,
    consolidated_limit_note: str = "",
) -> Dict[str, Any]:
    if not findings:
        return report

    seen: set[str] = set()
    uniq: List[Dict[str, Any]] = []
    for item in sorted(findings, key=lambda x: (-float(x.get("score") or 0), x.get("headline", ""))):
        key = re.sub(r"\s+", "", item.get("headline", ""))[:26]
        if not key or key in seen:
            continue
        seen.add(key)
        uniq.append(item)

    top = uniq[:6]
    for idx, item in enumerate(top, 1):
        item["rank"] = idx

    core = report.setdefault("core_analysis", {})
    fobj = core.get(forensics_key)
    if isinstance(fobj, dict):
        fobj["synthesized_conclusions"] = top
    else:
        report["synthesized_conclusions"] = top

    existing_exec = list(report.get("executive_summary") or [])
    gap_lines = [str(x) for x in existing_exec if any(str(x).startswith(p) for p in _GAP_PREFIXES)]
    new_exec = gap_lines + [c["summary_line"] for c in top[:5]]
    report["executive_summary"] = list(dict.fromkeys(new_exec))

    old_insights = [x for x in (report.get("insights") or []) if isinstance(x, Mapping)]
    protected: List[Dict[str, Any]] = []
    other_informative: List[Dict[str, Any]] = []
    for ins in old_insights:
        feat = str(ins.get("feature") or "")
        blob = f"{feat} {ins.get('evidence', '')} {ins.get('interpretation', '')}"
        if feat in _PROTECTED_FEATURES or any(p in blob for p in _PROTECTED_PHRASES):
            protected.append(dict(ins))
        elif _ACTION_RE.search(str(ins.get("interpretation") or "")) and not _HEDGE_ONLY_RE.search(str(ins.get("interpretation") or "")):
            other_informative.append(dict(ins))

    synth_insights: List[Dict[str, Any]] = [
        {
            "feature": f"[{c['severity']}] {c['layer']}",
            "evidence": f"{c['evidence']}（{c['confidence']}）。",
            "interpretation": f"{c['headline']}；{c['action']}",
        }
        for c in top[:5]
    ]
    report["insights"] = synth_insights + protected + other_informative[:2]

    caliber = report.get("caliber")
    if isinstance(caliber, dict):
        gate = _pagination_gate(report)
        extra_bits: List[str] = []
        if consolidated_limit_note and consolidated_limit_note not in str(caliber.get("limit") or ""):
            extra_bits.append(consolidated_limit_note)
        if gate["small_truncated"]:
            lbl, f, t = gate["truncated"][0]
            gate_txt = f"采样边界提示：{lbl}当前采集 {f}/{t} 条，明细规律按样本观察解读，可按需扩大分页采样范围复核。"
            if "采样边界提示" not in str(caliber.get("limit") or ""):
                extra_bits.append(gate_txt)
        if extra_bits:
            caliber["limit"] = (str(caliber.get("limit") or "").rstrip("；。") + "；" + "；".join(extra_bits)).lstrip("；")

    return report


def _extract_findings(report: Mapping[str, Any]) -> List[Dict[str, Any]]:
    subj = report.get("subject") or {}
    core = report.get("core_analysis") or {}
    f = core.get("tm_forensics") or {}
    gate = _pagination_gate(report)
    out: List[Dict[str, Any]] = []

    if subj.get("mode") == "brand_conflict":
        sample_n = len(core.get("search_records") or [])
        conf, cs = _detail_conf(sample_n, gate)
        for fd in (f.get("findings") or [])[:5]:
            layer_clean = str(fd.get("layer") or "商标预注册冲突筛查").replace("L3", "").replace("L4", "").strip()
            out.append(_mk(
                str(fd.get("risk_level") or "核心发现"), conf, cs, layer_clean,
                str(fd.get("title") or "-"),
                str(fd.get("evidence") or "-"),
                str(fd.get("action") or "对照45类冲突矩阵核查类似群组后再行提交申报"),
            ))
        return out

    mmap = {str(m.get("label") or ""): str(m.get("value") or "-") for m in (report.get("metrics") or []) if isinstance(m, Mapping)}
    tm_tot = _num(mmap.get("商标总数"))
    tm_val = _num(mmap.get("有效商标"))
    tm_inv = _num(mmap.get("无效商标"))
    tm_cls = mmap.get("类别覆盖") or "-"
    tm_yr = mmap.get("本年度申请") or "-"
    if tm_tot is not None and tm_tot > 0:
        valid_rate = f"约 {tm_val / tm_tot * 100:.1f}%" if tm_val is not None else "-"
        conf, cs = _detail_conf(0, gate, is_stats=True)
        out.append(_mk(
            "核心发现", conf, cs, "商标资产规模与45类覆盖广度",
            f"累计公开商标 {int(tm_tot):,} 件，其中当前有效 {int(tm_val or 0):,} 件（有效率 {valid_rate}）、无效 {int(tm_inv or 0):,} 件，已覆盖 {tm_cls}（本年度新增申请 {tm_yr} 件）",
            f"45类国际分类全量统计与法律状态分布（本年度申请 {tm_yr} 件）",
            "重点跟踪即将满十年需续展的核心主标与近期驳回/异议案件，确保持续保护覆盖",
        ))

    missing = list(f.get("missing_defense_classes") or [])
    if missing:
        conf, cs = _detail_conf(0, gate, is_stats=True)
        cls_txt = "、".join(str(x.get("class") if isinstance(x, Mapping) else x) for x in missing[:5])
        out.append(_mk(
            "中关注", conf, cs, "核心防御商标类别缺口",
            f"对照 45 类国际分类矩阵，识别 {len(missing)} 个重点防御类别未覆盖（含：{cls_txt}）",
            "基于企业主营核心类别与周边防御类别（9/35/42类等）空缺扫描",
            "优先评估核心品类的防御性补注与近似商标监控，防止品牌被抢注稀释",
        ))

    for fd in (f.get("findings") or [])[:2]:
        conf, cs = _detail_conf(0, gate, is_stats=True)
        layer_clean = str(fd.get("layer") or "商标态势分析").replace("L3", "").replace("L4", "").strip()
        out.append(_mk(
            str(fd.get("risk_level") or "核心发现"), conf, cs, layer_clean,
            str(fd.get("title") or "-"),
            str(fd.get("evidence") or "-"),
            str(fd.get("action") or "核查无效/驳回商标成因并跟踪续展临期清单"),
        ))

    for cv in (f.get("cross_verifications") or [])[:2]:
        conf, cs = _detail_conf(0, gate, is_deep=True)
        out.append(_mk(
            str(cv.get("关注级别") or "提示参考"), conf, cs, f"{cv.get('核验维度', '品牌关联核对')}",
            str(cv.get("核查结果") or "-"),
            "结合公开司法涉诉与品牌经营记录核对",
            "将商标布局与企业经营及涉诉记录联动监控，及时应对商标侵权纠纷",
        ))
    return out


def synthesize_tm_conclusions(report: Dict[str, Any]) -> Dict[str, Any]:
    """Synthesize top ranked, numbered, confidence-tagged, actionable conclusions."""
    if not isinstance(report, dict) or _is_blocked_or_empty(report):
        return report
    findings = _extract_findings(report)
    if not findings:
        return report
    return _apply_conclusions(
        report,
        "tm_forensics",
        findings,
        consolidated_limit_note="所有口径局限与样本边界已统一收口至本附录，结论严格基于已获取客观数据与标注置信度。",
    )
