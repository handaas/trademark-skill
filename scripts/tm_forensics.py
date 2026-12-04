#!/usr/bin/env python3
"""L3 domain-internal + L4 cross-MCP deep forensic analysis for trademark-skill."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Mapping, Optional

_DEFENSE_CLASSES = [
    (9, "第9类", "科学仪器/软件电子"),
    (35, "第35类", "广告销售/商业经营"),
    (42, "第42类", "科技研发/软件服务"),
    (7, "第7类", "机械设备/工业自动化"),
    (41, "第41类", "教育培训/文娱服务"),
]


def _f(v: Any) -> Optional[float]:
    try:
        s = str(v or "").replace(",", "").replace("%", "").strip()
        return float(s) if s and s != "-" else None
    except (TypeError, ValueError):
        return None


def analyze_tm_forensics(
    core: Mapping[str, Any],
    *,
    cross_probe: Optional[Mapping[str, Any]] = None,
    deep_probe_enabled: bool = False,
    extended_enabled: bool = True,
) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    prof = core.get("profile_overview") if isinstance(core.get("profile_overview"), Mapping) else {}
    records = [r for r in (core.get("search_records") or []) if isinstance(r, Mapping)]
    type_stat = [r for r in (core.get("type_stat") or []) if isinstance(r, Mapping)]

    total_tm = _f(prof.get("商标总数"))
    valid_tm = _f(prof.get("有效商标数"))
    invalid_tm = _f(prof.get("无效商标数"))
    covered_text = str(prof.get("涵盖类别") or "")

    # L3-1: Core defensive class gap check
    present_cls: set[int] = set()
    for row in type_stat:
        lbl = str(row.get("名称/类别/年份") or "")
        for cno, clbl, _ in _DEFENSE_CLASSES:
            if clbl in lbl or f"0{cno}类" in lbl or f"第{cno}类" in lbl:
                present_cls.add(cno)
    for rec in records:
        cls_s = str(rec.get("国际分类") or "")
        for cno, clbl, _ in _DEFENSE_CLASSES:
            if clbl in cls_s or cls_s.strip() == str(cno) or cls_s.strip() == f"0{cno}":
                present_cls.add(cno)
    for cno, clbl, _ in _DEFENSE_CLASSES:
        if clbl in covered_text or f"第{cno}类" in covered_text:
            present_cls.add(cno)

    missing_def = [f"{clbl}({desc})" for cno, clbl, desc in _DEFENSE_CLASSES if cno not in present_cls]
    if total_tm and total_tm > 0 and missing_def:
        findings.append({
            "layer": "L3-防御缺口",
            "title": "关键防御类别覆盖缺口检查",
            "risk_level": "中关注" if len(missing_def) >= 3 else "提示参考",
            "evidence": f"在 5 项高发防御类别（第9/35/42/7/41类）中，当前口径下未见布局：{', '.join(missing_def[:4])}。",
            "action": "结合主营产品与线上渠道形态，优先补齐第9类（软件/硬件）、第35类（电商/广告）及第42类（技术服务）防御注册，防范抢注。",
        })

    # L3-2: Invalid ratio & renewal/rejection pressure
    if total_tm and total_tm >= 5 and invalid_tm is not None:
        inv_pct = invalid_tm / total_tm * 100.0
        if inv_pct >= 25.0:
            findings.append({
                "layer": "L3-失效结构",
                "title": "无效商标占比偏高",
                "risk_level": "中关注" if inv_pct >= 40.0 else "提示参考",
                "evidence": f"商标总数 {int(total_tm)} 件中无效 {int(invalid_tm)} 件（约 {inv_pct:.1f}%），有效 {int(valid_tm or 0)} 件。",
                "action": "复核核心主品牌是否出现驳回、未续展或撤三失效情况，避免核心字号出现权属断档。",
            })

    # L3-3: Agency concentration in returned sample
    agents = Counter(
        str(r.get("代理机构")).strip()
        for r in records
        if str(r.get("代理机构") or "").strip() not in ("", "-", "无")
    )
    if agents and len(records) >= 5:
        top_ag, top_cnt = agents.most_common(1)[0]
        share = top_cnt / len(records) * 100.0
        findings.append({
            "layer": "L3-代理集中度",
            "title": "商标代理机构分布特征",
            "risk_level": "提示参考",
            "evidence": f"样本 {len(records)} 条中识别代理机构 {len(agents)} 家，主力代理「{top_ag}」承办 {top_cnt} 件（约 {share:.0f}%）。",
            "action": "高集中度便于集中续展管理，但需确认代理所资质与续展提醒机制，避免单点漏续。",
        })

    # L3-4: Extended conflict hint (only if extended_enabled)
    if extended_enabled and isinstance(core.get("tm_register_search_ext"), Mapping):
        ext_reg = core["tm_register_search_ext"]
        c_list = ext_reg.get("resultList") or ext_reg.get("list") or []
        if isinstance(c_list, list) and c_list:
            findings.append({
                "layer": "L3-近似冲突",
                "title": "同业/跨主体近似注册线索",
                "risk_level": "中关注" if len(c_list) >= 3 else "提示参考",
                "evidence": f"扩展注册检索在核心类别命中近似/同业记录 {len(c_list)} 条，需排查是否存在“搭便车”或同业字号冲突。",
                "action": "对同类目高近似商标核验公告期与在先使用证据，必要时启动异议或无效宣告程序。",
            })

    # L4: Cross-MCP deep verification (ONLY when enabled!)
    cross_rows: List[Dict[str, Any]] = []
    if deep_probe_enabled and isinstance(cross_probe, Mapping) and cross_probe.get("probed"):
        tm_disp = int(cross_probe.get("tm_dispute_samples") or 0)
        hear_cnt = int(cross_probe.get("hearing_samples") or 0)
        brands = list(cross_probe.get("brand_names") or [])
        cross_rows.append({
            "核验维度": "商标侵权/字号纠纷开庭核查",
            "来源MCP": "enterprise-risk-mcp-server",
            "核查结果": f"开庭样本 {hear_cnt} 条中命中商标/不正当竞争/侵权相关 {tm_disp} 条",
            "关注级别": "高关注" if tm_disp >= 2 else ("中关注" if tm_disp == 1 else "提示参考"),
        })
        if brands:
            tm_names_joined = " ".join(str(r.get("商标名称") or "") for r in records)
            unmatched = [b for b in brands if b and b not in tm_names_joined]
            cross_rows.append({
                "核验维度": "经营品牌与商标样本对齐",
                "来源MCP": "enterprise-operation-mcp-server",
                "核查结果": f"识别经营品牌 {len(brands)} 个（{'、'.join(brands[:4])}）；样本明细未直接命中 {len(unmatched)} 个",
                "关注级别": "中关注" if unmatched else "提示参考",
            })
        if tm_disp > 0:
            findings.append({
                "layer": "L4-跨源涉诉",
                "title": "商标/不正当竞争涉诉线索交叉印证",
                "risk_level": "高关注" if tm_disp >= 2 else "中关注",
                "evidence": f"穿透 enterprise-risk 开庭样本 {hear_cnt} 条，检出 {tm_disp} 条涉商标/字号/不正当竞争案由。",
                "action": "调取裁判文书核验主体为原告维权还是被告侵权，防范核心渠道下架与赔偿风险。",
            })

    if not findings:
        findings.append({
            "layer": "L3-基线核查",
            "title": "商标布局结构基线复核",
            "risk_level": "提示参考",
            "evidence": f"当前口径汇总商标样本 {len(records)} 条、类别统计 {len(type_stat)} 项，未检出显著失效或高冲突异常。",
            "action": "保持年度续展巡检与新业务核心类目预注册监控。",
        })

    return {
        "deep_probe_enabled": bool(deep_probe_enabled),
        "extended_enabled": bool(extended_enabled),
        "missing_defense_classes": missing_def,
        "findings": findings,
        "cross_verifications": cross_rows,
        "summary_kpis": [
            {"label": "核心防御缺口", "value": f"{len(missing_def)}/5 类", "hint": "第9/35/42/7/41类高发防御类别未见布局数"},
            {"label": "深度研判信号", "value": f"{len(findings)} 项", "hint": "L3防御缺口/失效结构" + (" + L4跨源维权对齐" if deep_probe_enabled else "")},
        ],
    }
