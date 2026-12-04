#!/usr/bin/env python3
"""Domain data model for trademark-skill deliverables (4-Sheet Workbook & 45-Class Matrix HTML)."""
from __future__ import annotations

import re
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
    if "其他" in s or "未分类" in s:
        return None
    m = re.search(r"第?\s*(\d{1,2})\s*类?", s)
    if not m:
        return None
    no = int(m.group(1))
    return no if 1 <= no <= 45 else None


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
        out.append({
            "tm_name": _text(item.get("tmName") or item.get("trademarkName") or item.get("name")),
            "reg_no": _text(item.get("regNo") or item.get("appNo") or item.get("tmRegNo")),
            "applicant": _text(item.get("applicant") or item.get("applicantCn") or item.get("enterpriseName")),
            "tm_class": _text(item.get("intCls") or item.get("tmType") or item.get("trademarkType")),
            "status": _text(item.get("tmStatus") or item.get("status")),
            "app_date": _text(item.get("appDate") or item.get("applyDate")),
        })
    return out


def build_tm_matrix_model(payload: Mapping[str, Any], *, dry_run: bool = False) -> Dict[str, Any]:
    """Build normalized Trademark 45-Class Nice Matrix, Trends & Conflict Check model."""
    subject = dict(payload.get("subject") or {})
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

    matrix_45: List[Dict[str, Any]] = []
    for no in range(1, 46):
        cnt = class_counts.get(no, 0)
        matrix_45.append({
            "class_no": no,
            "class_label": f"第{no}类",
            "name": NICE_CLASSES[no],
            "count": cnt,
            "covered": cnt > 0,
            "status": "已布局" if cnt > 0 else "未布局(空白)",
        })

    covered_cnt = sum(1 for c in matrix_45 if c["covered"])
    core_defense_classes = [9, 35, 38, 41, 42, 45]
    missing_core = [f"第{n}类({NICE_CLASSES[n]})" for n in core_defense_classes if class_counts.get(n, 0) == 0]

    # Merge annual apply vs reg trends cleanly (keeping two separate columns)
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
        disclosures.append("当前为 dry-run 样例模式；实时商标详情与跨企业近似商标检索需非 dry-run 实测。")

    kpis = [
        {"label": "商标总量(标称)", "value": _text(profile.get("商标总数") or next((m.get("value") for m in metrics if m.get("label") == "商标总数"), "-")), "hint": "商标概况接口标称总量"},
        {"label": "有效 / 无效商标", "value": f"{_text(profile.get('有效商标数'))} / {_text(profile.get('无效商标数'))}", "hint": "当前有效 vs 历史无效状态数"},
        {"label": "45类尼斯覆盖度", "value": f"{covered_cnt} / 45 类", "hint": f"待核验核心防御类空白：{len(missing_core)} 类" if missing_core else "常见数字核心防御类已覆盖"},
        {"label": "本次明细样本", "value": str(len(records)), "hint": f"近似在申冲突探测 {len(conflicts)} 条"},
    ]

    return {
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
