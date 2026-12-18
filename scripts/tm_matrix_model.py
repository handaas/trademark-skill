#!/usr/bin/env python3
"""Domain data model for trademark-skill deliverables (45-Class Portfolio & Brand Pre-Registration Conflict Matrix)."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Mapping


NICE_CLASSES = {
    1: "化学原料", 2: "颜料油漆", 3: "日化用品", 4: "燃料油脂", 5: "医药",
    6: "金属材料", 7: "机械设备", 8: "手工器械", 9: "科学仪器", 10: "医疗器械",
    11: "灯具空调", 12: "运输工具", 13: "军火烟火", 14: "珠宝钟表", 15: "乐器",
    16: "办公用品", 17: "橡胶制品", 18: "皮革皮具", 19: "建筑材料", 20: "家具",
    21: "厨房洁具", 22: "绳网袋篷", 23: "纱线丝", 24: "布料床单", 25: "服装鞋帽",
    26: "钮扣拉链", 27: "地毯席垫", 28: "健身器材", 29: "食品", 30: "方便食品",
    31: "农林生鲜", 32: "啤酒饮料", 33: "酒", 34: "烟草烟具", 35: "广告销售",
    36: "金融物管", 37: "建筑修理", 38: "通讯服务", 39: "运输贮藏", 40: "材料加工",
    41: "教育娱乐", 42: "科技服务", 43: "餐饮住宿", 44: "医疗园艺", 45: "社会服务",
}


def _num(val: Any) -> int:
    if val is None or isinstance(val, bool):
        return 0
    text = str(val).replace(",", "").strip()
    m = re.search(r"-?\d+", text)
    if not m:
        return 0
    try:
        return int(m.group(0))
    except ValueError:
        return 0


def _text(val: Any, default: str = "-") -> str:
    if val is None:
        return default
    t = " ".join(str(val).split())
    return t if t else default


def _parse_class_no(label: Any) -> int | None:
    s = str(label or "").strip()
    if not s or "其他" in s or "未分类" in s:
        return None
    m = re.search(r"第?\s*0?(\d{1,2})\s*类?", s)
    if not m:
        return None
    no = int(m.group(1))
    return no if 1 <= no <= 45 else None


def classify_tm_conflict_bucket(status: Any) -> str:
    """Map trademark status into conflict screening buckets: 有效阻断 / 审查异议中 / 已无效失效 / 其他."""
    s = _text(status, "")
    if not s or s == "-":
        return "其他"
    if any(k in s for k in ("无效", "注销", "撤销完成", "已驳回", "驳回失效", "失效", "终止")):
        if "审查中" in s or "复审中" in s:
            return "审查异议中"
        return "已无效失效"
    if any(k in s for k in ("已注册", "初审公告", "续展")):
        return "有效阻断"
    if any(k in s for k in ("申请中", "实质审查", "驳回复审", "异议中", "审查中", "等待")):
        return "审查异议中"
    return "其他"


def _parse_register_risk_map(raw: Any) -> Dict[int, str]:
    """Parse trademark_bigdata_register_search response {items:[{tmSingleInternationalClass, registerRisk}]}."""
    out: Dict[int, str] = {}
    if not isinstance(raw, Mapping):
        return out
    items = raw.get("items") or raw.get("resultList") or raw.get("list") or []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, Mapping):
            continue
        cno = _parse_class_no(it.get("tmSingleInternationalClass") or it.get("trademarkType") or it.get("intCls"))
        risk = _text(it.get("registerRisk"), "")
        if cno is not None and risk and risk != "-":
            out[cno] = risk
    return out


def _parse_ext_conflicts(raw: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw, Mapping):
        return []
    items = []
    for k in ("resultList", "tmList", "list", "items", "data"):
        if isinstance(raw.get(k), list):
            items = raw[k]
            break
    out: List[Dict[str, Any]] = []
    for item in items:
        if not isinstance(item, Mapping):
            continue
        # Skip register-risk-only summary objects lacking tmName/applicant
        if "registerRisk" in item and not (item.get("tmName") or item.get("trademarkName") or item.get("name")):
            continue
        out.append({
            "tm_name": _text(item.get("tmName") or item.get("trademarkName") or item.get("name")),
            "reg_no": _text(item.get("regNo") or item.get("appNo") or item.get("tmRegNum") or item.get("tmRegNo")),
            "applicant": _text(item.get("applicant") or item.get("applicantCn") or item.get("tmCompanyName") or item.get("enterpriseName")),
            "tm_class": _text(item.get("intCls") or item.get("tmSingleInternationalClass") or item.get("tmType") or item.get("trademarkType")),
            "status": _text(item.get("tmStatus") or item.get("status")),
            "app_date": _text(item.get("appDate") or item.get("tmApplicationTime") or item.get("applyDate")),
        })
    return out


def _build_brand_conflict_model(payload: Mapping[str, Any], *, dry_run: bool) -> Dict[str, Any]:
    subject = dict(payload.get("subject") or {})
    core = dict(payload.get("core_analysis") or {})
    ds = dict(payload.get("data_source") or {})

    brand_kw = _text(subject.get("brand_keyword") or subject.get("matchKeyword") or subject.get("match_raw"), "拟注册品牌")
    subject_name = _text(subject.get("enterprise") or subject.get("keywords") or brand_kw, brand_kw)
    target_classes = [int(c) for c in (subject.get("target_classes") or []) if isinstance(c, int) and 1 <= c <= 45]
    target_set = set(target_classes)
    records = [dict(r) for r in (core.get("search_records") or []) if isinstance(r, Mapping)]
    reg_risk_map = _parse_register_risk_map(core.get("tm_register_search_ext"))
    total_matches = _num(subject.get("total_matches")) or len(records)

    kw_norm = brand_kw.strip().lower()
    per_class: Dict[int, Dict[str, Any]] = {
        no: {
            "total": 0, "valid": 0, "pending": 0, "invalid": 0, "exact_valid": 0, "holders": Counter(),
        }
        for no in range(1, 46)
    }
    holder_stats: Dict[str, Dict[str, Any]] = {}
    status_counter: Counter[str] = Counter()
    bucket_counter: Counter[str] = Counter()

    valid_total = 0
    pending_total = 0
    invalid_total = 0
    exact_valid_total = 0

    for rec in records:
        tm_name = _text(rec.get("商标名称"))
        cno = _parse_class_no(rec.get("国际分类"))
        st = _text(rec.get("商标状态"))
        holder = _text(rec.get("申请人"))
        bucket = classify_tm_conflict_bucket(st)
        is_exact = tm_name.strip().lower() == kw_norm
        status_counter[st] += 1
        bucket_counter[bucket] += 1

        if bucket == "有效阻断":
            valid_total += 1
            if is_exact:
                exact_valid_total += 1
        elif bucket == "审查异议中":
            pending_total += 1
        elif bucket == "已无效失效":
            invalid_total += 1

        if cno is not None:
            cell = per_class[cno]
            cell["total"] += 1
            if bucket == "有效阻断":
                cell["valid"] += 1
                if is_exact:
                    cell["exact_valid"] += 1
            elif bucket == "审查异议中":
                cell["pending"] += 1
            elif bucket == "已无效失效":
                cell["invalid"] += 1
            if holder != "-":
                cell["holders"][holder] += 1

        if holder != "-":
            hs = holder_stats.setdefault(holder, {
                "holder": holder, "total": 0, "valid": 0, "pending": 0, "invalid": 0, "exact": 0, "classes": set(),
            })
            hs["total"] += 1
            if bucket == "有效阻断":
                hs["valid"] += 1
            elif bucket == "审查异议中":
                hs["pending"] += 1
            elif bucket == "已无效失效":
                hs["invalid"] += 1
            if is_exact:
                hs["exact"] += 1
            if cno is not None:
                hs["classes"].add(cno)

    matrix_45: List[Dict[str, Any]] = []
    high_risk_classes: List[int] = []
    med_risk_classes: List[int] = []
    clear_classes: List[int] = []
    hit_classes: List[int] = []

    for no in range(1, 46):
        c = per_class[no]
        tot = c["total"]
        val_n = c["valid"]
        pend_n = c["pending"]
        inv_n = c["invalid"]
        ex_v = c["exact_valid"]
        api_risk = reg_risk_map.get(no, "-")
        if tot > 0:
            hit_classes.append(no)
        if ex_v >= 1 or val_n >= 3:
            risk_lvl = "高冲突风险"
            high_risk_classes.append(no)
        elif val_n >= 1 or pend_n >= 1:
            risk_lvl = "中冲突风险"
            med_risk_classes.append(no)
        elif inv_n >= 1:
            risk_lvl = "历史曾注/低风险"
        else:
            risk_lvl = "未见冲突(可优先评估)"
            clear_classes.append(no)

        top_h = "、".join(f"{h}({n})" for h, n in c["holders"].most_common(2)) or "-"
        matrix_45.append({
            "class_no": no,
            "class_label": f"第{no}类",
            "name": NICE_CLASSES[no],
            "is_target": no in target_set,
            "count": tot,
            "valid_conflicts": val_n,
            "pending_conflicts": pend_n,
            "invalid_hits": inv_n,
            "exact_valid_hits": ex_v,
            "conflict_level": risk_lvl,
            "register_risk_api": api_risk,
            "top_holders": top_h,
            "covered": tot > 0,
            "status": risk_lvl,
        })

    top_holders = sorted(
        [
            {
                "holder": hs["holder"],
                "total": hs["total"],
                "valid": hs["valid"],
                "pending": hs["pending"],
                "invalid": hs["invalid"],
                "exact": hs["exact"],
                "class_count": len(hs["classes"]),
                "classes_display": "、".join(f"第{c}类" for c in sorted(hs["classes"])[:6]) or "-",
            }
            for hs in holder_stats.values()
        ],
        key=lambda x: (-x["valid"], -x["total"], x["holder"]),
    )[:15]

    class_density_rows = sorted(
        [
            {
                "class_no": m["class_no"],
                "tm_class": f"第{m['class_no']}类({m['name']})",
                "count": m["count"],
                "valid": m["valid_conflicts"],
                "pending": m["pending_conflicts"],
                "invalid": m["invalid_hits"],
                "conflict_level": m["conflict_level"],
            }
            for m in matrix_45
            if m["count"] > 0
        ],
        key=lambda x: (-x["count"], -x["valid"], x["class_no"]),
    )

    target_matrix = [m for m in matrix_45 if m["is_target"]] if target_classes else [m for m in matrix_45 if m["count"] > 0][:10]
    status_rows = [{"status": k, "count": v} for k, v in status_counter.most_common()]
    bucket_rows = [
        {"bucket": b, "count": bucket_counter[b]}
        for b in ("有效阻断", "审查异议中", "已无效失效", "其他")
        if bucket_counter[b] > 0
    ]

    disclosures: List[str] = [
        f"本次围绕拟注册字号「{brand_kw}」执行在先商标冲突初筛，商标检索库匹配总量 {total_matches:,} 件，当前纳入 45 类密度与权利人分析共 {len(records)} 件样本；并调用注册近似风险接口补充校验 {len(reg_risk_map)} 个重点类别。",
        "「综合冲突风险」以实际检索命中的有效在先同名/近似商标数量为核心依据（存在有效同名或≥3件有效近似判为高冲突风险）；样本未见冲突不代表全库零近似，正式递交前仍需核查跨群组图形/读音近似与驰名商标保护边界。",
    ]
    if dry_run or ds.get("dry_run"):
        disclosures.append("当前为演练样例数据，正式注册前冲突筛查请执行实时采集。")

    active_conflict_total = valid_total + pending_total
    top_holder_txt = f"{top_holders[0]['holder']}（有效{top_holders[0]['valid']}/共{top_holders[0]['total']}件）" if top_holders else "未识别"
    kpis = [
        {"label": "在先近似商标总量", "value": f"{total_matches:,} 件", "hint": f"本次纳入分析样本 {len(records)} 件"},
        {"label": "有效/在审冲突样本", "value": f"{active_conflict_total} 件", "hint": f"有效阻断 {valid_total} 件（同名有效 {exact_valid_total} 件）/ 在审异议 {pending_total} 件"},
        {"label": "已无效历史样本", "value": f"{invalid_total} 件", "hint": "历史失效/无效商标，可供排查驳回先例或复注机会"},
        {"label": "高冲突风险类别", "value": f"{len(high_risk_classes)} / 45 类", "hint": f"命中类别共 {len(hit_classes)} 类；样本未见冲突 {len(clear_classes)} 类"},
        {"label": "首要核心权利人", "value": top_holders[0]["holder"][:14] if top_holders else "-", "hint": top_holder_txt},
    ]

    return {
        "mode": "brand_conflict",
        "brand_keyword": brand_kw,
        "subject_name": subject_name,
        "target_classes": target_classes,
        "generated_at": _text(ds.get("generated_at")),
        "dry_run": bool(dry_run or ds.get("dry_run")),
        "total_matches": total_matches,
        "kpis": kpis,
        "profile_kv": [],
        "matrix_45": matrix_45,
        "target_matrix": target_matrix,
        "covered_count": len(hit_classes),
        "high_risk_classes": high_risk_classes,
        "med_risk_classes": med_risk_classes,
        "clear_classes": clear_classes,
        "unclassified_count": 0,
        "missing_core": [],
        "year_rows": [],
        "status_rows": status_rows,
        "bucket_rows": bucket_rows,
        "type_rows": class_density_rows,
        "class_density_rows": class_density_rows,
        "top_holders": top_holders,
        "register_risk_map": reg_risk_map,
        "conflict_stats": {
            "total_matches": total_matches,
            "sample_count": len(records),
            "valid_total": valid_total,
            "pending_total": pending_total,
            "invalid_total": invalid_total,
            "exact_valid_total": exact_valid_total,
            "hit_class_count": len(hit_classes),
            "high_risk_class_count": len(high_risk_classes),
            "med_risk_class_count": len(med_risk_classes),
            "clear_class_count": len(clear_classes),
        },
        "records": records,
        "conflicts": [],
        "detail_kv": [],
        "metrics": [dict(m) for m in (payload.get("metrics") or []) if isinstance(m, Mapping)],
        "insights": [dict(i) for i in (payload.get("insights") or []) if isinstance(i, Mapping)],
        "disclosures": disclosures,
    }


def build_tm_matrix_model(payload: Mapping[str, Any], *, dry_run: bool = False) -> Dict[str, Any]:
    """Build normalized Trademark 45-Class Nice Matrix (Enterprise Portfolio & Brand Conflict Screening modes)."""
    subject = dict(payload.get("subject") or {})
    if subject.get("mode") == "brand_conflict":
        return _build_brand_conflict_model(payload, dry_run=dry_run)

    core = dict(payload.get("core_analysis") or {})
    ds = dict(payload.get("data_source") or {})

    subject_name = _text(subject.get("enterprise") or subject.get("match_raw"), "目标企业")
    profile = dict(core.get("profile_overview") or {}) if isinstance(core.get("profile_overview"), Mapping) else {}
    apply_trend = [dict(r) for r in (core.get("apply_trend") or []) if isinstance(r, Mapping)]
    reg_trend = [dict(r) for r in (core.get("reg_trend") or []) if isinstance(r, Mapping)]
    status_stat = [dict(r) for r in (core.get("status_stat") or []) if isinstance(r, Mapping)]
    type_stat = [dict(r) for r in (core.get("type_stat") or []) if isinstance(r, Mapping)]
    records = [dict(r) for r in (core.get("search_records") or []) if isinstance(r, Mapping)]
    conflicts = _parse_ext_conflicts(core.get("tm_register_search_ext"))
    detail_ext = core.get("tm_detail_ext") if isinstance(core.get("tm_detail_ext"), Mapping) else {}
    metrics = [dict(m) for m in (payload.get("metrics") or []) if isinstance(m, Mapping)]
    insights = [dict(i) for i in (payload.get("insights") or []) if isinstance(i, Mapping)]

    class_counts: Dict[int, int] = {}
    unclassified_count = 0
    for r in type_stat:
        label = r.get("名称/类别/年份")
        cnt = _num(r.get("数量"))
        cno = _parse_class_no(label)
        if cno is not None:
            class_counts[cno] = class_counts.get(cno, 0) + cnt
        else:
            unclassified_count += cnt

    # Also incorporate full 45-class coverage from profile_overview["涵盖类别"] (tmTypeList) & sample records
    profile_covered_classes: set[int] = set()
    cov_raw = profile.get("涵盖类别")
    if isinstance(cov_raw, str) and cov_raw.strip():
        for tok in re.split(r"[、,，;；]+", cov_raw):
            cno = _parse_class_no(tok)
            if cno is not None:
                profile_covered_classes.add(cno)
    elif isinstance(cov_raw, list):
        for tok in cov_raw:
            cno = _parse_class_no(tok)
            if cno is not None:
                profile_covered_classes.add(cno)

    sample_class_counts: Dict[int, int] = {}
    for rec in records:
        cno = _parse_class_no(rec.get("国际分类"))
        if cno is not None:
            sample_class_counts[cno] = sample_class_counts.get(cno, 0) + 1

    matrix_45: List[Dict[str, Any]] = []
    for no in range(1, 46):
        exact_cnt = class_counts.get(no, 0)
        samp_cnt = sample_class_counts.get(no, 0)
        in_profile = no in profile_covered_classes
        if exact_cnt > 0:
            covered = True
            count_val = exact_cnt
            count_exact = True
            status_str = "已布局"
        elif in_profile or samp_cnt > 0:
            covered = True
            count_val = samp_cnt
            count_exact = False
            status_str = "已布局(归入其他统计)"
        else:
            covered = False
            count_val = 0
            count_exact = True
            status_str = "未布局(空白)"
        matrix_45.append({
            "class_no": no,
            "class_label": f"第{no}类",
            "name": NICE_CLASSES[no],
            "count": count_val,
            "count_exact": count_exact,
            "sample_count": samp_cnt,
            "covered": covered,
            "status": status_str,
        })

    covered_cnt = sum(1 for c in matrix_45 if c["covered"])
    core_defense_classes = [9, 35, 38, 41, 42, 45]
    missing_core = [f"第{n}类({NICE_CLASSES[n]})" for n in core_defense_classes if not matrix_45[n - 1]["covered"]]

    app_map = {_text(r.get("名称/类别/年份")): _num(r.get("数量")) for r in apply_trend}
    reg_map = {_text(r.get("名称/类别/年份")): _num(r.get("数量")) for r in reg_trend}
    all_years = sorted(set(app_map) | set(reg_map))
    year_rows = [{"year": y, "apply": app_map.get(y, 0), "reg": reg_map.get(y, 0)} for y in all_years]

    detail_kv = [
        {"label": str(k), "value": _text(v)}
        for k, v in (detail_ext.items() if isinstance(detail_ext, Mapping) else [])
        if str(k) not in ("code", "msg", "message")
    ]

    disclosures: List[str] = [
        "年度申请数量与年度注册数量分属不同年份审查队列，禁止直接相除视为审批通过率/成功率。",
        "第 1~45 类国际分类矩阵严格区分已识别分类与“其他/未分类”记录，核心防御类仅作通常实务提醒而非合规结论。",
    ]
    if dry_run or ds.get("dry_run"):
        disclosures.append("当前为演练样例模式；实时商标详情与跨企业近似商标检索需执行正式采集。")

    kpis = [
        {"label": "商标总量(标称)", "value": _text(profile.get("商标总数") or next((m.get("value") for m in metrics if m.get("label") == "商标总数"), "-")), "hint": "商标概况标称总量"},
        {"label": "有效 / 无效商标", "value": f"{_text(profile.get('有效商标数'))} / {_text(profile.get('无效商标数'))}", "hint": "当前有效 vs 历史无效状态数"},
        {"label": "45类尼斯覆盖度", "value": f"{covered_cnt} / 45 类", "hint": f"待核验核心防御类空白：{len(missing_core)} 类" if missing_core else "常见数字核心防御类已覆盖"},
        {"label": "本次明细样本", "value": str(len(records)), "hint": f"近似在申冲突探测 {len(conflicts)} 条"},
    ]

    return {
        "mode": "enterprise",
        "subject_name": subject_name,
        "generated_at": _text(ds.get("generated_at")),
        "dry_run": bool(dry_run or ds.get("dry_run")),
        "kpis": kpis,
        "profile_kv": [{"label": str(k), "value": _text(v)} for k, v in profile.items()],
        "matrix_45": matrix_45,
        "covered_count": covered_cnt,
        "unclassified_count": unclassified_count,
        "missing_core": missing_core,
        "year_rows": year_rows,
        "status_rows": [{"status": _text(s.get("名称/类别/年份")), "count": _num(s.get("数量"))} for s in status_stat],
        "type_rows": [{"tm_class": _text(t.get("名称/类别/年份")), "count": _num(t.get("数量"))} for t in type_stat],
        "records": records,
        "conflicts": conflicts,
        "detail_kv": detail_kv,
        "metrics": metrics,
        "insights": insights,
        "disclosures": disclosures,
    }
