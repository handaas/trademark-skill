#!/usr/bin/env python3
"""Trademark defensive-gap, pre-registration conflict screening & dispute forensics for trademark-skill."""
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


def _analyze_brand_conflict_forensics(core: Mapping[str, Any]) -> Dict[str, Any]:
    tm_mat = core.get("tm_matrix") if isinstance(core.get("tm_matrix"), Mapping) else {}
    cstats = dict(tm_mat.get("conflict_stats") or {})
    matrix_45 = list(tm_mat.get("matrix_45") or [])
    target_classes = list(tm_mat.get("target_classes") or [])
    top_holders = list(tm_mat.get("top_holders") or [])
    density = list(tm_mat.get("class_density_rows") or [])
    brand_kw = str(tm_mat.get("brand_keyword") or "拟注册品牌")

    findings: List[Dict[str, Any]] = []
    sample_n = int(cstats.get("sample_count") or 0)
    tot_matches = int(cstats.get("total_matches") or sample_n)
    val_n = int(cstats.get("valid_total") or 0)
    pend_n = int(cstats.get("pending_total") or 0)
    inv_n = int(cstats.get("invalid_total") or 0)
    ex_v = int(cstats.get("exact_valid_total") or 0)
    hi_cnt = int(cstats.get("high_risk_class_count") or 0)
    clr_cnt = int(cstats.get("clear_class_count") or 0)

    # 1. Target class specific conflict verdict
    if target_classes:
        t_rows = [m for m in matrix_45 if m.get("class_no") in set(target_classes)]
        hi_t = [m for m in t_rows if m.get("conflict_level") == "高冲突风险"]
        med_t = [m for m in t_rows if m.get("conflict_level") == "中冲突风险"]
        clr_t = [m for m in t_rows if "未见冲突" in str(m.get("conflict_level") or "") or "低风险" in str(m.get("conflict_level") or "")]
        if hi_t:
            cls_txt = "、".join(f"{m['class_label']}({m['name']}，有效{m['valid_conflicts']}件/同名有效{m['exact_valid_hits']}件)" for m in hi_t[:5])
            findings.append({
                "layer": "拟申报类冲突预警",
                "title": f"拟申报类别中 {len(hi_t)}/{len(t_rows)} 类存在高冲突阻断风险",
                "risk_level": "高关注",
                "evidence": f"字号「{brand_kw}」在重点核查类中检出高冲突阻断：{cls_txt}。",
                "action": "建议优先更换差异化显著字号，或核查在先权利人商标是否满三年未使用（撤三评估）及受让/共存可能性。",
            })
        elif med_t:
            cls_txt = "、".join(f"{m['class_label']}({m['name']}，有效{m['valid_conflicts']}/在审{m['pending_conflicts']})" for m in med_t[:5])
            findings.append({
                "layer": "拟申报类冲突预警",
                "title": f"拟申报类别存在中度近似冲突（{len(med_t)} 类）",
                "risk_level": "中关注",
                "evidence": f"重点类别命中在先有效/在审近似商标：{cls_txt}。",
                "action": "逐项比对指定商品/服务类似群组（四位群组号），避开重叠群组或补充图形显著要素后申报。",
            })
        elif clr_t:
            cls_txt = "、".join(f"{m['class_label']}({m['name']})" for m in clr_t[:6])
            findings.append({
                "layer": "拟申报类评估",
                "title": f"拟申报类别样本未见有效直接冲突（{cls_txt}）",
                "risk_level": "核心发现",
                "evidence": f"当前检索样本 {sample_n} 件中未在拟申报类别检出在先有效同名或高近似商标。",
                "action": "仍需对同音、字形近似与图形要素做代理所复核后尽快提交占位申请。",
            })

    # 2. Overall valid vs invalid conflict structure
    if sample_n > 0:
        active_n = val_n + pend_n
        active_pct = active_n / sample_n * 100.0
        inv_pct = inv_n / sample_n * 100.0
        findings.append({
            "layer": "有效与无效冲突结构",
            "title": f"在先有效/在审阻断占约 {active_pct:.1f}%（{active_n}/{sample_n} 件），已无效占 {inv_pct:.1f}%",
            "risk_level": "高关注" if (ex_v >= 2 or active_pct >= 60) else ("中关注" if active_n >= 1 else "提示参考"),
            "evidence": f"公开库匹配总量 {tot_matches:,} 件；当前样本含有效阻断 {val_n} 件（其中完全同名有效 {ex_v} 件）、在审/异议 {pend_n} 件、已无效失效 {inv_n} 件。",
            "action": "对有效阻断商标排查小项群组与三年未使用撤三空间，对已无效商标回溯驳回原因避免踩坑绝对禁注条款。",
        })

    # 3. Class-by-class density across 45 Nice classes
    if density:
        top3 = "、".join(f"{d['tm_class']}({d['count']}件/有效{d['valid']})" for d in density[:3])
        findings.append({
            "layer": "45类注册密度分布",
            "title": f"高冲突风险覆盖 {hi_cnt} 个尼斯分类，样本未见冲突窗口 {clr_cnt} 类",
            "risk_level": "中关注" if hi_cnt >= 5 else "核心发现",
            "evidence": f"在先注册最密集类别：{top3}；共在 {int(cstats.get('hit_class_count') or 0)}/45 类检出历史或现存记录。",
            "action": "在核心主营类别与 9/35/42 等关联防御类同步规避高密度红海，优先锁定空白或无有效冲突的细分类目。",
        })

    # 4. Top prior rights holders
    if top_holders:
        h0 = top_holders[0]
        top3_h = "、".join(f"{h['holder']}({h['valid']}件有效/{h['class_count']}类)" for h in top_holders[:3])
        findings.append({
            "layer": "主要在先权利人分布",
            "title": f"识别 {len(top_holders)} 家在先权利人，首位「{h0['holder']}」持有效商标 {h0['valid']} 件",
            "risk_level": "中关注" if (h0["valid"] >= 3 or h0["class_count"] >= 3) else "核心发现",
            "evidence": f"核心在先权利人：{top3_h}。",
            "action": "若头部权利人已跨多类布局防御矩阵，强行硬报驳回与异议概率较高，建议评估改名或定向商洽转让许可。",
        })

    return {
        "mode": "brand_conflict",
        "deep_probe_enabled": False,
        "extended_enabled": True,
        "missing_defense_classes": [],
        "findings": findings,
        "cross_verifications": [],
        "summary_kpis": [
            {"label": "有效阻断/样本", "value": f"{val_n}/{sample_n} 件", "hint": f"含完全同名有效 {ex_v} 件"},
            {"label": "高冲突类别数", "value": f"{hi_cnt}/45 类", "hint": f"样本未见冲突 {clr_cnt} 类"},
        ],
    }


def analyze_tm_forensics(
    core: Mapping[str, Any],
    *,
    cross_probe: Optional[Mapping[str, Any]] = None,
    deep_probe_enabled: bool = False,
    extended_enabled: bool = True,
) -> Dict[str, Any]:
    tm_mat = core.get("tm_matrix") if isinstance(core.get("tm_matrix"), Mapping) else {}
    if tm_mat.get("mode") == "brand_conflict":
        return _analyze_brand_conflict_forensics(core)

    findings: List[Dict[str, Any]] = []
    prof = core.get("profile_overview") if isinstance(core.get("profile_overview"), Mapping) else {}
    records = [r for r in (core.get("search_records") or []) if isinstance(r, Mapping)]
    type_stat = [r for r in (core.get("type_stat") or []) if isinstance(r, Mapping)]

    total_tm = _f(prof.get("商标总数"))
    valid_tm = _f(prof.get("有效商标数"))
    invalid_tm = _f(prof.get("无效商标数"))
    covered_text = str(prof.get("涵盖类别") or "")

    # 1. Core defensive class gap check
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
            "layer": "防御缺口",
            "title": "关键防御类别覆盖缺口检查",
            "risk_level": "中关注" if len(missing_def) >= 3 else "提示参考",
            "evidence": f"在 5 项高发防御类别（第9/35/42/7/41类）中，当前口径下未见布局：{', '.join(missing_def[:4])}。",
            "action": "结合主营产品与线上渠道形态，优先补齐第9类（软件/硬件）、第35类（电商/广告）及第42类（技术服务）防御注册，防范抢注。",
        })

    # 2. Invalid ratio & renewal/rejection pressure
    if total_tm and total_tm >= 5 and invalid_tm is not None:
        inv_pct = invalid_tm / total_tm * 100.0
        if inv_pct >= 25.0:
            findings.append({
                "layer": "失效结构",
                "title": "无效商标占比偏高",
                "risk_level": "中关注" if inv_pct >= 40.0 else "提示参考",
                "evidence": f"商标总数 {int(total_tm)} 件中无效 {int(invalid_tm)} 件（约 {inv_pct:.1f}%），有效 {int(valid_tm or 0)} 件。",
                "action": "复核核心主品牌是否出现驳回、未续展或撤三失效情况，避免核心字号出现权属断档。",
            })

    # 3. Agency concentration
    agents = Counter(
        str(r.get("代理机构")).strip()
        for r in records
        if str(r.get("代理机构") or "").strip() not in ("", "-", "无")
    )
    if agents and len(records) >= 5:
        top_ag, top_cnt = agents.most_common(1)[0]
        share = top_cnt / len(records) * 100.0
        findings.append({
            "layer": "代理集中度",
            "title": "商标代理机构分布特征",
            "risk_level": "提示参考",
            "evidence": f"样本 {len(records)} 条中识别代理机构 {len(agents)} 家，主力代理「{top_ag}」承办 {top_cnt} 件（约 {share:.0f}%）。",
            "action": "高集中度便于集中续展管理，但需确认代理所资质与续展提醒机制，避免单点漏续。",
        })

    # 4. Extended conflict hint
    if extended_enabled and isinstance(core.get("tm_register_search_ext"), Mapping):
        ext_reg = core["tm_register_search_ext"]
        c_list = ext_reg.get("resultList") or ext_reg.get("list") or []
        if isinstance(c_list, list) and c_list:
            findings.append({
                "layer": "近似冲突",
                "title": "同业/跨主体近似注册线索",
                "risk_level": "中关注" if len(c_list) >= 3 else "提示参考",
                "evidence": f"扩展注册检索在核心类别命中近似/同业记录 {len(c_list)} 条，需排查是否存在“搭便车”或同业字号冲突。",
                "action": "对同类目高近似商标核验公告期与在先使用证据，必要时启动异议或无效宣告程序。",
            })

    # 5. Deep dispute verification
    cross_rows: List[Dict[str, Any]] = []
    if deep_probe_enabled and isinstance(cross_probe, Mapping) and cross_probe.get("probed"):
        tm_disp = int(cross_probe.get("tm_dispute_samples") or 0)
        hear_cnt = int(cross_probe.get("hearing_samples") or 0)
        brands = list(cross_probe.get("brand_names") or [])
        cross_rows.append({
            "核验维度": "商标侵权/字号纠纷开庭核查",
            "来源": "司法涉诉与品牌专项数据",
            "核查结果": f"开庭样本 {hear_cnt} 条中命中商标/不正当竞争/侵权相关 {tm_disp} 条",
            "关注级别": "高关注" if tm_disp >= 2 else ("中关注" if tm_disp == 1 else "提示参考"),
        })
        if brands:
            tm_names_joined = " ".join(str(r.get("商标名称") or "") for r in records)
            unmatched = [b for b in brands if b and b not in tm_names_joined]
            cross_rows.append({
                "核验维度": "经营品牌与商标样本对齐",
                "来源": "司法涉诉与品牌专项数据",
                "核查结果": f"识别经营品牌 {len(brands)} 个（{'、'.join(brands[:4])}）；样本明细未直接命中 {len(unmatched)} 个",
                "关注级别": "中关注" if unmatched else "提示参考",
            })
        if tm_disp > 0:
            findings.append({
                "layer": "涉诉维权核查",
                "title": "商标/不正当竞争涉诉线索印证",
                "risk_level": "高关注" if tm_disp >= 2 else "中关注",
                "evidence": f"核查开庭公告样本 {hear_cnt} 条，检出 {tm_disp} 条涉商标/字号/不正当竞争案由。",
                "action": "调取裁判文书核验主体为原告维权还是被告侵权，防范核心渠道下架与赔偿风险。",
            })

    if not findings:
        findings.append({
            "layer": "基线核查",
            "title": "商标布局结构基线复核",
            "risk_level": "提示参考",
            "evidence": f"当前口径汇总商标样本 {len(records)} 条、类别统计 {len(type_stat)} 项，未检出显著失效或高冲突异常。",
            "action": "保持年度续展巡检与新业务核心类目预注册监控。",
        })

    return {
        "mode": "enterprise",
        "deep_probe_enabled": bool(deep_probe_enabled),
        "extended_enabled": bool(extended_enabled),
        "missing_defense_classes": missing_def,
        "findings": findings,
        "cross_verifications": cross_rows,
        "summary_kpis": [
            {"label": "核心防御缺口", "value": f"{len(missing_def)}/5 类", "hint": "第9/35/42/7/41类高发防御类别未见布局数"},
            {"label": "深度研判信号", "value": f"{len(findings)} 项", "hint": "覆盖防御缺口、失效结构与维权风险核查"},
        ],
    }
