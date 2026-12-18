#!/usr/bin/env python3
"""Multi-scenario analytical models for trademark-skill (100% single-MCP closed loop).

Supports two empirically verified high-value trademark intelligence scenarios beyond
single-enterprise portfolio & pre-registration brand conflict screening:
  1. `compare`   — Multi-enterprise 45-Class Nice Defense Matrix & Gap Analysis,
                   10-year filing/registration curves, asset health ratio,
                   recent-12m sub-brand launch radar, and Current vs Historical
                   trademark-infringement litigation comparison.
  2. `lifecycle` — Trademark Full Lifecycle Renewal Countdown (statutory 10-year
                   exclusive term stratification), top `trademark_detail`
                   procedure drilldown, contested/cancellation risk snapshot,
                   and Current vs Historical trademark-infringement defense audit.
"""
from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import risk_time_split as rts
from common import REPORT_BANNER, REPORT_TYPE, _pagination_total, attach_pagination, billing_unconfirmed, collect_detail_pages
from tm_hygiene import clean_tm_payload, norm_key, summarize_hygiene
from tm_matrix_model import NICE_CLASSES

# --------------------------------------------------------------------------- #
# Scenario metadata & filename registry
# --------------------------------------------------------------------------- #

SCENARIO_META: Dict[str, Dict[str, str]] = {
    "enterprise": {
        "label": "单企商标资产与45类防线分析",
        "html_prefix": "商标45类防线与冲突看板",
        "xlsx_prefix": "商标资产与45类矩阵台账",
        "docx_prefix": "商标资产与45类防线专报",
        "brief_prefix": "商标防线速报",
        "cover_tag": "企业商标资产盘点 · 专项分析报告",
        "report_title_suffix": "商标资产与45类防线分析",
    },
    "brand_conflict": {
        "label": "新品牌注册前45类冲突筛查",
        "html_prefix": "商标预注册冲突筛查看板",
        "xlsx_prefix": "商标预注册45类冲突矩阵",
        "docx_prefix": "商标预注册冲突筛查专报",
        "brief_prefix": "商标防线速报",
        "cover_tag": "新品牌注册前冲突预检 · 专项分析报告",
        "report_title_suffix": "商标注册前近似冲突筛查",
    },
    "compare": {
        "label": "多企商标防线与45类布局横向对标",
        "html_prefix": "商标防线横向对标看板",
        "xlsx_prefix": "商标防线横向对标台账",
        "docx_prefix": "商标防线横向对标专报",
        "brief_prefix": "商标防线横向对标速报",
        "cover_tag": "多企商标45类防线对标 · 专项决策报告",
        "report_title_suffix": "商标防线与45类布局横向对标",
    },
    "lifecycle": {
        "label": "商标全生命周期续展预警与侵权维权审计",
        "html_prefix": "商标全生命周期续展与维权审计看板",
        "xlsx_prefix": "商标全生命周期续展与维权审计台账",
        "docx_prefix": "商标全生命周期续展与维权审计专报",
        "brief_prefix": "商标全生命周期续展与维权审计速报",
        "cover_tag": "商标法定续展预警与侵权维权审计 · 专项决策报告",
        "report_title_suffix": "商标全生命周期续展预警与侵权维权审计",
    },
}

T_FUZZY = "trademark_bigdata_fuzzy_search"
T_SEARCH = "trademark_bigdata_trademark_search"
T_PROFILE = "trademark_bigdata_trademark_profile"
T_STATS = "trademark_bigdata_trademark_stats"
T_DETAIL = "trademark_bigdata_detail"
T_REGISTER_SEARCH = "trademark_bigdata_register_search"
T_COURT_HEARINGS = "trademark_bigdata_court_hearings"
MAX_COURT_PAGES = 100

_TM_DISPUTE_KEYWORDS = (
    "侵害商标权",
    "商标权",
    "商标行政",
    "商标侵权",
    "不正当竞争",
    "知识产权与竞争",
    "侵害企业名称",
    "字号",
)

_SHORT_SUFFIXES = (
    "集团股份有限公司",
    "技术有限公司",
    "科技有限公司",
    "电器股份有限公司",
    "股份有限公司",
    "集团有限公司",
    "有限责任公司",
    "有限公司",
)


def validate_court_max_pages(value: Optional[int]) -> None:
    if value is not None and (type(value) is not int or not 1 <= value <= MAX_COURT_PAGES):
        raise ValueError(f"开庭公告页数必须在 1 到 {MAX_COURT_PAGES} 之间")


def resolve_scenario_mode(payload: Mapping[str, Any]) -> str:
    ds = payload.get("data_source") or {}
    core = payload.get("core_analysis") or {}
    subj = payload.get("subject") or {}
    raw = str(ds.get("scenario_mode") or core.get("scenario_mode") or subj.get("mode") or "").strip().lower()
    if raw in SCENARIO_META:
        return raw
    if core.get("tm_compare"):
        return "compare"
    if core.get("tm_lifecycle"):
        return "lifecycle"
    return "enterprise"


def get_scenario_meta(mode: str) -> Dict[str, str]:
    return dict(SCENARIO_META.get(mode, SCENARIO_META["enterprise"]))


def short_enterprise_name(name: str) -> str:
    s = str(name or "").strip()
    if len(s) <= 6:
        return s
    for suf in _SHORT_SUFFIXES:
        if s.endswith(suf) and len(s) - len(suf) >= 2:
            out = s[: -len(suf)]
            if len(out) >= 2:
                return out
    return s[:8]


def _text(val: Any, default: str = "-") -> str:
    if val in (None, "", [], {}):
        return default
    s = " ".join(str(val).split())
    return s or default


def _int(val: Any, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return int(val)
    m = re.search(r"-?\d+", str(val).replace(",", ""))
    if not m:
        return default
    try:
        return int(m.group(0))
    except ValueError:
        return default


def _parse_class_no(label: Any) -> Optional[int]:
    s = str(label or "").strip()
    if not s or "其他" in s or "未分类" in s:
        return None
    m = re.search(r"(?:第\s*)?0?(\d{1,2})(?:\s*[-类\s]|$)", s)
    if not m:
        m = re.search(r"(\d{1,2})", s)
    if not m:
        return None
    no = int(m.group(1))
    return no if 1 <= no <= 45 else None


def _parse_iso_date(val: Any) -> Optional[dt.date]:
    if not val:
        return None
    s = str(val).strip()
    if not s or s in ("-", "null", "None", "9999-12-31"):
        return None
    m = re.search(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})", s)
    if not m:
        return None
    y, mo, da = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1950 <= y <= 2100 and 1 <= mo <= 12):
        return None
    for d_try in (da, 28, 1):
        try:
            return dt.date(y, mo, min(d_try, 31))
        except ValueError:
            continue
    return None


def _add_years_safe(d: dt.date, years: int, minus_one_day: bool = False) -> dt.date:
    try:
        res = d.replace(year=d.year + years)
    except ValueError:
        res = dt.date(d.year + years, d.month, 28)
    if minus_one_day:
        res = res - dt.timedelta(days=1)
    return res


def _format_related_persons(raw: Any, limit: int = 4) -> str:
    if isinstance(raw, list):
        names: List[str] = []
        for it in raw:
            if isinstance(it, Mapping):
                n = _text(it.get("name"), "")
            else:
                n = _text(it, "")
            if n and n != "-" and n not in names:
                names.append(n)
        if not names:
            return "-"
        txt = "、".join(names[:limit])
        if len(names) > limit:
            txt += f" 等{len(names)}方"
        return txt
    if isinstance(raw, Mapping):
        return _text(raw.get("name"))
    return _text(raw)


def _extract_counterparties(raw: Any, self_name: str = "") -> List[str]:
    self_short = short_enterprise_name(self_name)
    out: List[str] = []
    if isinstance(raw, list):
        for it in raw:
            n = _text(it.get("name") if isinstance(it, Mapping) else it, "")
            if not n or n == "-":
                continue
            if self_name and (n == self_name or (len(self_short) >= 2 and self_short in n)):
                continue
            if n not in out:
                out.append(n)
    return out


def _is_tm_dispute(rec: Mapping[str, Any]) -> bool:
    reason = str(rec.get("caseReason") or rec.get("title") or "")
    return any(k in reason for k in _TM_DISPUTE_KEYWORDS)


def _format_service_contents(raw: Any, limit: int = 4) -> Tuple[str, List[str]]:
    if not isinstance(raw, list):
        return "-", []
    items: List[str] = []
    groups: List[str] = []
    for it in raw:
        if isinstance(it, Mapping):
            det = _text(it.get("detail"), "")
            grp = _text(it.get("similarGroup"), "")
            if grp and grp != "-" and grp not in groups:
                groups.append(grp)
            if det and det != "-":
                lbl = f"{det}({grp})" if grp and grp != "-" else det
                if lbl not in items:
                    items.append(lbl)
        elif it:
            s = _text(it, "")
            if s and s != "-" and s not in items:
                items.append(s)
    summary = "、".join(items[:limit]) + (f" 等{len(items)}项" if len(items) > limit else "") if items else "-"
    return summary, groups[:10]


# --------------------------------------------------------------------------- #
# Shared Court Hearings & Trademark Infringement Dual-Track Analyzer
# --------------------------------------------------------------------------- #

def prepare_court_hearings(payload: Dict[str, Any], *, dataset: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Count notice identities separately from the number of transported rows."""
    normalized = []
    missing_ids = invalid_rows = 0
    for row in payload["resultList"]:
        if not isinstance(row, Mapping):
            invalid_rows += 1
            continue
        # Several notices may share a case number. The product documents _id as an alias of caseId.
        case_id = next((row[k] for k in ("caseId", "_id")
                        if type(row.get(k)) in (str, int) and norm_key(row[k])), None)
        if case_id is None:
            missing_ids += 1
            normalized.append({**row, "caseId": None})
        else:
            normalized.append({**row, "caseId": case_id})
    cleaned, audit = clean_tm_payload({**payload, "resultList": normalized}, dataset=dataset, key_fields=("caseId",))
    duplicate_ids = audit["dedup_removed"]
    pages = dict(payload["_pagination"])
    stop = pages["stop_reason"]
    total = pages["upstream_total"]
    short_prefix = any(page < (pages["total_pages"] or 0) for page in pages["short_pages"])
    source_meta = payload.get("meta")
    first_page_mismatch = isinstance(source_meta, Mapping) and source_meta.get("paginationCountMismatch") is True
    # The collector may receive data from a server version without per-page metadata.
    count_mismatch = stop == "count_mismatch" or short_prefix or first_page_mismatch or (
        total is not None and stop == "empty_page" and pages["rows_scanned"] < total
    )
    pages.update(
        verified_hearing_ids=audit["clean_count"] - missing_ids,
        repeated_hearing_ids=duplicate_ids,
        missing_hearing_ids=missing_ids,
        invalid_hearing_rows=invalid_rows,
        hearing_page_count_mismatch=count_mismatch,
    )
    issue = ("count_mismatch" if count_mismatch else "duplicate_rows" if duplicate_ids
             else "identity_unverified" if missing_ids or invalid_rows else None)
    if issue:
        if stop in {"total_exhausted", "empty_page", "max_pages"}:
            pages["stop_reason"] = issue
        pages.update(source_exhausted=False, remaining_rows=None, unfetched_rows=None, remaining_pages=None)
    cleaned["_pagination"] = pages
    return cleaned, audit


def analyze_court_hearings_tm(
    hearings_payload: Any,
    *,
    enterprise_name: str = "",
    months: int = 12,
    ref_date: Optional[dt.date] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Analyze court hearings via `risk_time_split` and isolate Trademark Infringement cases.

    Returns ``(risk_dual_track, court_hearings_summary)``.
    """
    ref = ref_date or dt.date.today()
    raw_list: List[Dict[str, Any]] = []
    disclosed_total = None
    pagination: Mapping[str, Any] = {}
    if isinstance(hearings_payload, Mapping):
        disclosed_total = _pagination_total(hearings_payload.get("total"))
        pagination = hearings_payload.get("_pagination") or {}
        for k in ("resultList", "list", "items", "records", "data"):
            if isinstance(hearings_payload.get(k), list):
                raw_list = [dict(x) for x in hearings_payload[k] if isinstance(x, Mapping)]
                break
    elif isinstance(hearings_payload, list):
        raw_list = [dict(x) for x in hearings_payload if isinstance(x, Mapping)]
    total_hearings = disclosed_total if disclosed_total is not None else len(raw_list)
    transport_rows = pagination.get("rows_scanned", len(raw_list))
    verified = pagination.get("verified_hearing_ids")
    duplicate_ids = pagination.get("repeated_hearing_ids", 0)
    unverifiable = pagination.get("missing_hearing_ids", 0) + pagination.get("invalid_hearing_rows", 0)
    discrepant = (
        pagination.get("stop_reason") in ("count_mismatch", "total_changed", "repeated_page")
        or pagination.get("hearing_page_count_mismatch", False)
        or (disclosed_total is not None and transport_rows > disclosed_total)
    )
    scope_note = ""
    if discrepant or duplicate_ids or unverifiable:
        reported = f"来源披露 {disclosed_total:,} 条" if disclosed_total is not None else "来源总量待核实"
        inspected = f"核对 {verified:,} 个公告编号" if verified is not None else f"纳入核查 {len(raw_list):,} 条"
        scope_note = f"{reported}，取得明细 {transport_rows:,} 条，{inspected}。"
        if discrepant:
            scope_note += "来源披露量与明细数待核实。"
        if duplicate_ids:
            scope_note += f"合并 {duplicate_ids:,} 条重复公告编号。"
        if unverifiable:
            scope_note += f"另有 {unverifiable:,} 条待核实公告编号或明细格式。"
    elif disclosed_total is None:
        scope_note = f"核查 {len(raw_list):,} 条，来源总量待核实"

    # Normalize `date` -> `hearingDate` if needed so risk_time_split picks it up cleanly
    norm_list: List[Dict[str, Any]] = []
    for rec in raw_list:
        r = dict(rec)
        if not r.get("hearingDate") and r.get("date"):
            r["hearingDate"] = r["date"]
        norm_list.append(r)

    dual = rts.analyze_risk_bundle_dual(
        court_hearings={"total": total_hearings, "resultList": norm_list} if norm_list else None,
        months=months,
        ref_date=ref,
    )
    if scope_note:
        for item in dual.get("current_items", []):
            if item.get("category") == "开庭公告（近12月/当年案号）":
                item["label"] = f"近12月/当年案号开庭 {item['count']} 条，{scope_note}"

    # Isolate trademark-infringement / unfair-competition cases
    tm_raw = [r for r in norm_list if _is_tm_dispute(r)]
    tm_split = rts.split_records_by_recency(
        tm_raw,
        ("hearingDate", "publishDate", "openTime", "date"),
        case_no_keys=("relatedCaseNumber", "caseNumber"),
        months=months,
        ref_date=ref,
    )

    # Inject explicit trademark-infringement dual-track items at top of dual track
    tm_cur_n = int(tm_split["current_count"])
    tm_hist_n = int(tm_split["historical_count"])
    tm_undated_n = int(tm_split["undated_count"])
    tm_total_sample = len(tm_raw)
    tm_share_pct = round(tm_total_sample / len(norm_list) * 100.0, 1) if norm_list else 0.0

    if tm_cur_n > 0:
        dual.setdefault("current_items", []).insert(0, {
            "category": "侵害商标权/不正当竞争开庭（当年/近12月）",
            "count": tm_cur_n,
            "latest_date": tm_split.get("latest_current_date") or "",
            "label": (
                f"当年/近12个月案号或公告涉商标侵权/不正当竞争开庭 {tm_cur_n} 条"
                f"（占样本开庭 {tm_total_sample}/{len(norm_list)} 条、约 {tm_share_pct:.1f}%）"
            ),
            "severity": "high" if tm_cur_n >= 10 else "medium",
        })
        dual["current_count"] = len(dual["current_items"])
    if tm_hist_n > 0:
        dual.setdefault("historical_items", []).insert(0, {
            "category": "历史侵害商标权/不正当竞争开庭",
            "count": tm_hist_n,
            "latest_date": tm_split.get("latest_historical_date") or "",
            "label": f"历史年份（12个月前）涉商标侵权/不正当竞争开庭样本 {tm_hist_n} 条",
        })
        dual["historical_count"] = len(dual["historical_items"])

    dual.setdefault("dimensions", {})["tm_infringement_hearings"] = {
        "total_hearings": total_hearings,
        "sample_hearings": len(norm_list),
        "tm_dispute_sample": tm_total_sample,
        "tm_share_pct": tm_share_pct,
        "current": tm_cur_n,
        "historical": tm_hist_n,
        "undated": tm_undated_n,
    }
    if tm_cur_n >= 10:
        dual["verdict"] = f"高频活跃维权/涉诉（当年/近12月涉商标侵权开庭 {tm_cur_n} 条，历史 {tm_hist_n} 条）"
    elif tm_cur_n > 0:
        dual["verdict"] = f"近期存在商标涉诉动态（当年/近12月涉商标侵权开庭 {tm_cur_n} 条，历史 {tm_hist_n} 条）"

    # Build distributions (reasons across ALL hearings + courts/counterparties for TM disputes)
    all_reason_counter: Counter[str] = Counter()
    tm_reason_counter: Counter[str] = Counter()
    court_counter: Counter[str] = Counter()
    party_counter: Counter[str] = Counter()
    year_counter: Counter[str] = Counter()

    for r in norm_list:
        rsn = _text(r.get("caseReason"), "未披露案由")
        all_reason_counter[rsn] += 1

    bucket_map = {"current": "当年/近期", "historical": "历史年份", "undated": "未披露日期"}
    tm_records: List[Dict[str, Any]] = []
    ordered_tm = list(tm_split["current"]) + list(tm_split["historical"]) + list(tm_split["undated"])
    for r in ordered_tm:
        b_key = str(r.get("_risk_bucket") or "undated")
        b_lbl = bucket_map.get(b_key, "未披露日期")
        rsn = _text(r.get("caseReason"), "未披露案由")
        court = _text(r.get("publishUnit"), "-")
        case_no = _text(r.get("relatedCaseNumber"), "-")
        pub_dt = _text(r.get("publishDate") or r.get("hearingDate") or r.get("date"), "")
        if not pub_dt or pub_dt == "-":
            cy = rts.parse_case_year(case_no)
            pub_dt = f"{cy}年案号" if cy else "-"
        yr = pub_dt[:4] if len(pub_dt) >= 4 and pub_dt[:4].isdigit() else "未披露"
        year_counter[yr] += 1
        tm_reason_counter[rsn] += 1
        if court != "-":
            court_counter[court] += 1
        for cp in _extract_counterparties(r.get("caseRelatedPerson"), enterprise_name):
            party_counter[cp] += 1

        tm_records.append({
            "时效分层": b_lbl,
            "案由": rsn,
            "案号": case_no,
            "公告日期": pub_dt,
            "开庭法院": court,
            "公告类型": _text(r.get("caseType"), "开庭公告"),
            "相关当事人": _format_related_persons(r.get("caseRelatedPerson")),
            "_bucket": b_key,
            "_year": yr,
        })

    # Overall split counts from dual["dimensions"]["court_hearings"]
    ch_dim = (dual.get("dimensions") or {}).get("court_hearings") or {}
    if disclosed_total is not None and ch_dim:
        ch_dim["total"] = disclosed_total
    summary = {
        "enterprise": enterprise_name,
        "total_hearings": total_hearings,
        "scope_note": scope_note,
        "disclosed_hearings": disclosed_total,
        "retrieved_hearings": transport_rows,
        "verified_hearings": verified,
        "hearing_count_inconsistent": discrepant,
        "sample_hearings": len(norm_list),
        "all_current_count": int(ch_dim.get("current") or 0),
        "all_historical_count": int(ch_dim.get("historical") or 0),
        "tm_dispute_count": tm_total_sample,
        "tm_current_count": tm_cur_n,
        "tm_historical_count": tm_hist_n,
        "tm_undated_count": tm_undated_n,
        "tm_share_pct": tm_share_pct,
        "cutoff_date": dual.get("cutoff_date") or "",
        "all_reason_dist": [{"reason": k, "count": v} for k, v in all_reason_counter.most_common(10)],
        "tm_reason_dist": [{"reason": k, "count": v} for k, v in tm_reason_counter.most_common(8)],
        "top_courts": [{"court": k, "count": v} for k, v in court_counter.most_common(10)],
        "top_counterparties": [{"party": k, "count": v} for k, v in party_counter.most_common(10)],
        "year_dist": [{"year": k, "count": v} for k, v in sorted(year_counter.items())],
        "tm_dispute_records": tm_records,
    }
    return dual, summary



def hearing_disclosure(summary: Mapping[str, Any]) -> str:
    note = summary.get("scope_note")
    if note:
        return str(note).rstrip("。")
    return f"累计披露 {int(summary.get('total_hearings') or 0):,} 条"

# --------------------------------------------------------------------------- #
# Renewal Countdown Calculator (Statutory 10-year Exclusive Term)
# --------------------------------------------------------------------------- #

def compute_renewal_record(
    item: Mapping[str, Any],
    *,
    ref_date: Optional[dt.date] = None,
) -> Dict[str, Any]:
    """Compute exact 10-year statutory renewal countdown from tmSpecialBeginDate / tmSpecialEndDate."""
    ref = ref_date or dt.date.today()
    begin_d = _parse_iso_date(item.get("tmSpecialBeginDate"))
    end_d = _parse_iso_date(item.get("tmSpecialEndDate"))
    reg_d = _parse_iso_date(item.get("tmRegTime"))
    app_d = _parse_iso_date(item.get("tmApplicationTime"))

    due_d: Optional[dt.date] = None
    due_source = "未披露"
    if end_d is not None:
        due_d = end_d
        due_source = "公告专有权截止日"
    elif begin_d is not None:
        due_d = _add_years_safe(begin_d, 10, minus_one_day=True)
        due_source = "专有权起算+10年推算"
    elif reg_d is not None:
        due_d = _add_years_safe(reg_d, 10, minus_one_day=True)
        due_source = "注册日期+10年推算"

    days_left: Optional[int] = None
    urgency = "专有权日未披露"
    urgency_rank = 9
    renewal_open = "-"
    grace_end = "-"
    expiry_year = "未披露"

    if due_d is not None:
        days_left = (due_d - ref).days
        expiry_year = str(due_d.year)
        renewal_open = _add_years_safe(due_d, -1).isoformat()
        grace_end = (due_d + dt.timedelta(days=183)).isoformat()
        if days_left < 0:
            urgency = "已届满/超期"
            urgency_rank = 0
        elif days_left <= 365:
            urgency = "1年内急需续展"
            urgency_rank = 1
        elif days_left <= 730:
            urgency = "2年内续展预警"
            urgency_rank = 2
        else:
            urgency = "安全在期"
            urgency_rank = 3

    cls_raw = _text(item.get("tmSingleInternationalClass") or item.get("internationalClass"))
    cls_no = _parse_class_no(cls_raw)
    cls_label = f"第{cls_no}类-{NICE_CLASSES.get(cls_no, '')}" if cls_no else cls_raw
    svc_summary, svc_groups = _format_service_contents(item.get("tmServiceContents"), limit=3)

    return {
        "tm_id": _text(item.get("_id") or item.get("tmId") or item.get("id"), ""),
        "商标名称": _text(item.get("tmName")),
        "注册号": _text(item.get("tmRegNum")),
        "国际分类": cls_label,
        "class_no": cls_no,
        "商标状态": _text(item.get("tmStatus")),
        "申请日期": app_d.isoformat() if app_d else _text(item.get("tmApplicationTime")),
        "注册日期": reg_d.isoformat() if reg_d else _text(item.get("tmRegTime")),
        "专有权起算日": begin_d.isoformat() if begin_d else _text(item.get("tmSpecialBeginDate")),
        "续展届满日": due_d.isoformat() if due_d else "-",
        "法定续展窗开启日": renewal_open,
        "宽展截止日": grace_end,
        "剩余天数": days_left,
        "剩余期说明": (
            f"已超期 {abs(days_left)} 天" if (days_left is not None and days_left < 0)
            else (f"剩 {days_left} 天（约 {days_left / 30.4:.1f} 月）" if days_left is not None else "-")
        ),
        "续展预警分级": urgency,
        "urgency_rank": urgency_rank,
        "届满年份": expiry_year,
        "到期口径": due_source,
        "代理机构": _text(item.get("tmAgentName")),
        "商品服务项": svc_summary,
        "类似群组": "、".join(svc_groups[:5]) if svc_groups else "-",
    }


def _extract_profile_nice_set(profile: Mapping[str, Any]) -> set[int]:
    out: set[int] = set()
    tlist = profile.get("tmTypeList")
    if isinstance(tlist, list):
        for item in tlist:
            no = _parse_class_no(item)
            if no is not None:
                out.add(no)
    return out


def _extract_stats_type_counts(stats: Mapping[str, Any]) -> Tuple[Dict[int, int], int]:
    counts: Dict[int, int] = {}
    other_cnt = 0
    for it in (stats.get("tmTypeStats") or []):
        if not isinstance(it, Mapping):
            continue
        lbl = str(it.get("tmName") or "")
        cnt = _int(it.get("count"), 0)
        no = _parse_class_no(lbl)
        if no is not None:
            counts[no] = counts.get(no, 0) + cnt
        else:
            other_cnt += cnt
    return counts, other_cnt


def _extract_year_map(stats: Mapping[str, Any], key: str) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for it in (stats.get(key) or []):
        if not isinstance(it, Mapping):
            continue
        yr = _text(it.get("year"), "")
        if yr and yr != "-":
            out[yr] = _int(it.get("count"), 0)
    return out


def _complete_year_trend_note(year_map: Mapping[str, int], cur_year: int) -> Dict[str, Any]:
    pts = sorted((int(y), v) for y, v in year_map.items() if str(y).isdigit())
    complete = [(y, v) for y, v in pts if y < cur_year]
    if not complete:
        return {"peak_year": "-", "peak_val": 0, "yoy_pct": None, "last_complete_year": "-", "last_complete_val": 0}
    peak_y, peak_v = max(complete, key=lambda x: x[1])
    last_y, last_v = complete[-1]
    yoy = None
    if len(complete) >= 2 and complete[-2][1] > 0:
        yoy = round((last_v - complete[-2][1]) / complete[-2][1] * 100.0, 1)
    return {
        "peak_year": str(peak_y),
        "peak_val": peak_v,
        "last_complete_year": str(last_y),
        "last_complete_val": last_v,
        "prev_complete_year": str(complete[-2][0]) if len(complete) >= 2 else "-",
        "yoy_pct": yoy,
    }


def _collect_stratified_registered_pages(
    safe_call: Callable[[str, Dict[str, Any]], Any],
    is_error: Callable[[Any], bool],
    first_list: Callable[[Any], List[Any]],
    enterprise: str,
    *,
    page_size: int = 50,
    max_pages: int = 6,
) -> Tuple[Dict[str, Any], List[int]]:
    """Collect registered trademarks with smart head + 10-year renewal tail stratification."""
    base_args = {
        "matchKeyword": enterprise,
        "keywordType": "申请人",
        "tmStatus": "商标已注册",
        "pageSize": page_size,
    }
    p1 = safe_call(T_SEARCH, {**base_args, "pageIndex": 1})
    pending = billing_unconfirmed(p1)
    failed_page: Optional[int] = 1 if pending or is_error(p1) else None
    total = _pagination_total(p1.get("total")) if failed_page is None and isinstance(p1, Mapping) else None
    rows = list(first_list(p1)) if failed_page is None else []
    total_pages = (total + page_size - 1) // page_size if total is not None else None
    stratified = total_pages is not None and total_pages > max_pages
    target_pages = list(range(1, min(max_pages, max(1, total_pages or 0)) + 1))
    if total_pages is not None and stratified:
        # Head pages (legacy anomalies + newest) + tail 10-year renewal cliff window (88%~97%)
        cand: List[int] = [1]
        if max_pages >= 2:
            cand.append(2)
        rem = max_pages - len(cand)
        if rem > 0:
            # Spread tail anchors across 0.87..0.97 of total_pages so 2026-2028 expiry cohort is captured
            if rem == 1:
                fracs = [0.93]
            elif rem == 2:
                fracs = [0.90, 0.95]
            elif rem == 3:
                fracs = [0.89, 0.93, 0.96]
            else:
                step = (0.97 - 0.88) / max(1, rem - 1)
                fracs = [0.88 + i * step for i in range(rem)]
            for fr in fracs:
                pg = max(3, min(total_pages, int(round(total_pages * fr))))
                while pg in cand and pg < total_pages:
                    pg += 1
                if pg not in cand:
                    cand.append(pg)
        unfilled = max_pages - len(cand)
        if unfilled:
            selected = set(cand)
            other_pages = [page for page in range(1, total_pages + 1) if page not in selected]
            cand.extend(other_pages[(2 * i + 1) * len(other_pages) // (2 * unfilled)] for i in range(unfilled))
        target_pages = sorted(cand)

    attempted_pages = [1]
    sampled_pages: List[int] = []
    succeeded = int(failed_page is None)
    stop_reason = None
    latest_total = total
    short_pages: List[int] = []
    missing_total_pages: List[int] = []
    seen = set()
    fetched = invalid = duplicates = 0

    def accept_page(page: int, page_rows: List[Any]) -> None:
        nonlocal fetched, invalid, duplicates
        fetched += len(page_rows)
        if total is not None and len(page_rows) != min(page_size, max(0, total - (page - 1) * page_size)):
            short_pages.append(page)
        previous = len(rows)
        for row in page_rows:
            if not isinstance(row, Mapping):
                invalid += 1
                continue
            identifier = _text(row.get("_id"), "")
            reg_num = _text(row.get("tmRegNum"), "")
            nice_class = _text(row.get("tmSingleInternationalClass") or row.get("internationalClass"), "")
            if identifier and identifier != "-":
                key = ("id", identifier)
            elif reg_num and reg_num != "-" and nice_class and nice_class != "-":
                key = ("registration", reg_num, nice_class)
            else:
                invalid += 1
                # An identifiable trademark number still supports case-by-case review.
                if reg_num and reg_num != "-":
                    rows.append(row)
                continue
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            rows.append(row)
        if len(rows) > previous:
            sampled_pages.append(page)

    initial_rows, rows = rows, []
    if failed_page is None:
        accept_page(1, initial_rows)
        for pg in target_pages[1:]:
            attempted_pages.append(pg)
            res = safe_call(T_SEARCH, {**base_args, "pageIndex": pg})
            pending = billing_unconfirmed(res)
            if pending or is_error(res):
                failed_page = pg
                break
            succeeded += 1
            latest_total = _pagination_total(res.get("total")) if isinstance(res, Mapping) else None
            page_rows = first_list(res)
            if latest_total is None:
                missing_total_pages.append(pg)
            elif latest_total != total:
                fetched += len(page_rows)
                stop_reason = "total_changed"
                failed_page = pg
                break
            accept_page(pg, page_rows)

    stable = not (short_pages or duplicates or invalid or missing_total_pages or stop_reason == "total_changed")
    exhausted = stable and failed_page is None and total is not None and len(rows) == total and not stratified
    if stop_reason is None:
        if failed_page is not None:
            stop_reason = "billing_unconfirmed" if pending else "error"
        elif total is None:
            stop_reason = "missing_total"
        elif duplicates:
            stop_reason = "duplicate_rows"
        elif not stable:
            stop_reason = "count_mismatch"
        elif exhausted:
            stop_reason = "total_exhausted"
        else:
            stop_reason = "stratified_budget" if stratified else "count_mismatch"
    # The declared total remains as evidence. It is not a usable coverage denominator on mismatch.
    usable_total = total if stable or pending else None
    remaining_rows = max(0, total - len(rows)) if total is not None and stable else None
    pag_info = {
        "sample_size": None,
        "page_size": page_size,
        "max_pages": max_pages,
        "call_budget": max_pages,
        "estimated_calls": len(target_pages) if total_pages is not None else None,
        "collection_mode": "stratified_renewal_window" if stratified else "coverage",
        "upstream_total": usable_total,
        "disclosed_total": total,
        "latest_total": latest_total,
        "total_pages": total_pages if stable else None,
        "pages_fetched": len(attempted_pages),
        "pages_succeeded": succeeded,
        "rows_fetched": fetched,
        "rows_accepted": len(rows),
        "rows_scanned": len(rows),
        "sample_count": len(rows),
        "remaining_rows": remaining_rows,
        "unfetched_rows": remaining_rows,
        "remaining_pages": max(0, total_pages - succeeded) if total_pages is not None and stable else None,
        "source_exhausted": exhausted,
        "stop_reason": stop_reason,
        "failed_page": failed_page,
        "attempted_pages": attempted_pages,
        "sampled_pages": sampled_pages,
        "short_pages": short_pages,
        "missing_total_pages": missing_total_pages,
        "unverified_identity_rows": invalid,
        "duplicate_rows": duplicates,
    }
    result: Dict[str, Any] = {"total": total, "resultList": rows, "_pagination": pag_info}
    if pending:
        pag_info["billing_status"] = "unconfirmed"
        result["billing_status"] = "unconfirmed"
        if failed_page == 1:
            result.update(pending)
    return result, sampled_pages


# --------------------------------------------------------------------------- #
# Scenario 1: Multi-Enterprise Trademark Comparison (`--compare`)
# --------------------------------------------------------------------------- #

def _assemble_tm_compare_report(
    ent_bundles: Sequence[Mapping[str, Any]],
    *,
    hygiene_audits: Sequence[Mapping[str, Any]],
    pagination_sources: Mapping[str, Any],
    dry_run: bool,
    ref_date: Optional[dt.date] = None,
) -> Dict[str, Any]:
    ref = ref_date or dt.date.today()
    cur_year = ref.year
    cut_12m = ref - dt.timedelta(days=365)
    gen_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")

    names = [str(b["enterprise"]) for b in ent_bundles]
    short_names = [short_enterprise_name(n) for n in names]
    compare_title = " vs ".join(short_names)
    full_label = "、".join(names)

    ent_cards: List[Dict[str, Any]] = []
    all_years_set: set[str] = set()
    core_class_union: set[int] = set()
    recent_radar_rows: List[Dict[str, Any]] = []
    merged_cur_risks: List[Dict[str, Any]] = []
    merged_hist_risks: List[Dict[str, Any]] = []
    all_tm_hearings_samples: List[Dict[str, Any]] = []

    for b in ent_bundles:
        ent = str(b["enterprise"])
        sname = short_enterprise_name(ent)
        profile_value = b.get("profile")
        stats_value = b.get("stats")
        prof = profile_value if isinstance(profile_value, Mapping) else {}
        stats = stats_value if isinstance(stats_value, Mapping) else {}
        recent_raw = list(b.get("recent_filings") or [])
        court_dual_value = b.get("court_dual")
        court_summary_value = b.get("court_summary")
        ch_dual = court_dual_value if isinstance(court_dual_value, Mapping) else {}
        ch_sum = court_summary_value if isinstance(court_summary_value, Mapping) else {}

        tm_total = _int(prof.get("tmCount"), 0)
        tm_valid = _int(prof.get("tmValidNumber"), 0)
        tm_invalid = _int(prof.get("tmInvalidNumber"), 0)
        tm_this_year = _int(prof.get("tmNumberThisYear"), 0)
        valid_rate = round(tm_valid / tm_total * 100.0, 1) if tm_total > 0 else 0.0
        invalid_rate = round(tm_invalid / tm_total * 100.0, 1) if tm_total > 0 else 0.0
        status_stat_value = prof.get("tmStatusStat")
        status_stat_map = status_stat_value if isinstance(status_stat_value, Mapping) else {}
        reg_count = _int(status_stat_map.get("商标已注册"), 0)
        pending_count = (
            _int(status_stat_map.get("等待实质审查"), 0)
            + _int(status_stat_map.get("初审公告"), 0)
            + _int(status_stat_map.get("商标申请中"), 0)
            + _int(status_stat_map.get("驳回复审中"), 0)
        )
        contested_count = _int(status_stat_map.get("撤销/无效宣告申请审查中"), 0) + _int(status_stat_map.get("商标异议中"), 0)

        nice_set = _extract_profile_nice_set(prof)
        type_counts, other_cnt = _extract_stats_type_counts(stats)
        for cno in type_counts:
            nice_set.add(cno)
            core_class_union.add(cno)
        top_classes_sorted = sorted(type_counts.items(), key=lambda x: (-x[1], x[0]))

        app_map = _extract_year_map(stats, "tmAppTimeStat")
        reg_map = _extract_year_map(stats, "tmRegTimeStat")
        all_years_set.update(app_map.keys())
        all_years_set.update(reg_map.keys())
        app_trend_info = _complete_year_trend_note(app_map, cur_year)
        reg_trend_info = _complete_year_trend_note(reg_map, cur_year)

        # Recent 12m new trademark / sub-brand radar
        r12_rows: List[Dict[str, Any]] = []
        sub_brand_names: List[str] = []
        r12_class_counter: Counter[str] = Counter()
        for item in recent_raw:
            if not isinstance(item, Mapping):
                continue
            app_d = _parse_iso_date(item.get("tmApplicationTime"))
            if app_d is None or app_d < cut_12m:
                continue
            tname = _text(item.get("tmName"), "-")
            cls_raw = _text(item.get("tmSingleInternationalClass") or item.get("internationalClass"), "-")
            recent_cno = _parse_class_no(cls_raw)
            cls_lbl = f"第{recent_cno}类-{NICE_CLASSES.get(recent_cno, '')}" if recent_cno else cls_raw
            r12_class_counter[cls_lbl] += 1
            if tname not in ("-", "图形", "纯图形") and len(tname) <= 24 and tname not in sub_brand_names:
                sub_brand_names.append(tname)
            row_obj = {
                "企业主体": ent,
                "企业简称": sname,
                "商标名称": tname,
                "申请号": _text(item.get("tmRegNum")),
                "国际分类": cls_lbl,
                "申请日期": app_d.isoformat(),
                "当前状态": _text(item.get("tmStatus")),
                "代理机构": _text(item.get("tmAgentName")),
                "是否命名子品牌": "命名子品牌" if tname not in ("-", "图形", "纯图形") else "图形标识",
            }
            r12_rows.append(row_obj)
            recent_radar_rows.append(row_obj)

        r12_rows.sort(key=lambda x: x["申请日期"], reverse=True)

        # Litigation summary
        tot_h = int(ch_sum.get("total_hearings") or 0)
        samp_h = int(ch_sum.get("sample_hearings") or 0)
        tm_disp = int(ch_sum.get("tm_dispute_count") or 0)
        tm_cur = int(ch_sum.get("tm_current_count") or 0)
        tm_hist = int(ch_sum.get("tm_historical_count") or 0)
        tm_share = float(ch_sum.get("tm_share_pct") or 0.0)

        if tm_cur > 0:
            merged_cur_risks.append({
                "category": f"{sname} · 商标侵权/不正当竞争（当年/近12月）",
                "count": tm_cur,
                "label": f"{hearing_disclosure(ch_sum)}，样本 {samp_h} 条中涉商标/不正当竞争 {tm_disp} 条（约 {tm_share:.1f}%），其中当年/近12个月 {tm_cur} 条",
                "severity": "high" if tm_cur >= 10 else "medium",
            })
        if tm_hist > 0:
            merged_hist_risks.append({
                "category": f"{sname} · 历史商标侵权/不正当竞争",
                "count": tm_hist,
                "label": f"12个月前历史年份涉商标侵权/不正当竞争开庭样本 {tm_hist} 条",
            })

        for hr in (ch_sum.get("tm_dispute_records") or [])[:25]:
            all_tm_hearings_samples.append({"企业主体": ent, "企业简称": sname, **hr})

        ent_cards.append({
            "enterprise": ent,
            "short_name": sname,
            "tm_total": tm_total,
            "tm_valid": tm_valid,
            "tm_invalid": tm_invalid,
            "tm_registered": reg_count,
            "tm_pending": pending_count,
            "tm_contested": contested_count,
            "tm_this_year": tm_this_year,
            "valid_rate_pct": valid_rate,
            "invalid_rate_pct": invalid_rate,
            "covered_classes_45": len(nice_set),
            "nice_set": sorted(nice_set),
            "type_counts": type_counts,
            "other_class_count": other_cnt,
            "top_classes": [{"class_no": c, "label": f"第{c}类({NICE_CLASSES.get(c, '')})", "count": n} for c, n in top_classes_sorted],
            "top_classes_display": "、".join(f"第{c}类({n:,})" for c, n in top_classes_sorted[:3]) or "-",
            "app_year_map": app_map,
            "reg_year_map": reg_map,
            "app_trend_info": app_trend_info,
            "reg_trend_info": reg_trend_info,
            "recent_12m_sample_count": len(r12_rows),
            "recent_named_sub_brands": sub_brand_names[:15],
            "recent_top_classes": [{"class_label": k, "count": v} for k, v in r12_class_counter.most_common(5)],
            "total_hearings": tot_h,
            "scope_note": ch_sum.get("scope_note", ""),
            "verified_hearings": ch_sum.get("verified_hearings"),
            "sample_hearings": samp_h,
            "tm_dispute_count": tm_disp,
            "tm_current_count": tm_cur,
            "tm_historical_count": tm_hist,
            "tm_share_pct": tm_share,
            "top_courts": list(ch_sum.get("top_courts") or [])[:5],
            "tm_reason_dist": list(ch_sum.get("tm_reason_dist") or [])[:5],
            "court_dual": ch_dual,
        })

    # Compute 5-dimension relative defense radar scores (0-100 normalized to peer max)
    max_total = max([c["tm_total"] for c in ent_cards] or [1])
    max_yr = max([c["tm_this_year"] for c in ent_cards] or [1])
    max_hear = max([c["total_hearings"] for c in ent_cards] or [1])
    for c in ent_cards:
        c["radar_values"] = [
            round(c["tm_total"] / max(1, max_total) * 100, 1),
            round(c["valid_rate_pct"], 1),
            round(c["covered_classes_45"] / 45.0 * 100.0, 1),
            round(c["tm_this_year"] / max(1, max_yr) * 100, 1),
            round(c["total_hearings"] / max(1, max_hear) * 100, 1),
        ]

    # Build 45-class side-by-side matrix & gap analysis
    matrix_45_compare: List[Dict[str, Any]] = []
    shared_fortress: List[str] = []
    exclusive_fortress: Dict[str, List[str]] = {c["short_name"]: [] for c in ent_cards}
    gap_classes: List[str] = []
    full_covered_classes = 0

    for no in range(1, 46):
        per_ent: List[Dict[str, Any]] = []
        covered_n = 0
        fortress_holders: List[Tuple[str, int]] = []
        for c in ent_cards:
            is_cov = no in set(c["nice_set"])
            exact_cnt = int(c["type_counts"].get(no, 0))
            if is_cov:
                covered_n += 1
            if exact_cnt > 0:
                fortress_holders.append((c["short_name"], exact_cnt))
            per_ent.append({
                "short_name": c["short_name"],
                "covered": is_cov,
                "exact_count": exact_cnt,
                "display": f"{exact_cnt:,} 件（重兵核心）" if exact_cnt > 0 else ("已覆盖（归入其他）" if is_cov else "未覆盖（空白）"),
            })
        if covered_n == len(ent_cards):
            full_covered_classes += 1
        if len(fortress_holders) >= 2:
            tag = "双方重兵对垒类"
            shared_fortress.append(f"第{no}类({NICE_CLASSES[no]})")
        elif len(fortress_holders) == 1:
            leader_s, leader_n = fortress_holders[0]
            tag = f"{leader_s}主战场核心类"
            exclusive_fortress[leader_s].append(f"第{no}类({NICE_CLASSES[no]}·{leader_n:,}件)")
        elif covered_n == len(ent_cards):
            tag = "全员防御覆盖"
        elif covered_n > 0:
            tag = "差异防御缺口"
            gap_classes.append(f"第{no}类({NICE_CLASSES[no]})")
        else:
            tag = "均未布局"

        matrix_45_compare.append({
            "class_no": no,
            "class_label": f"第{no}类",
            "name": NICE_CLASSES[no],
            "per_ent": per_ent,
            "covered_enterprises": covered_n,
            "battle_tag": tag,
        })

    # Core fortress classes grouped bar chart data
    core_classes_sorted = sorted(
        core_class_union,
        key=lambda no: -sum(int(c["type_counts"].get(no, 0)) for c in ent_cards),
    )[:10]
    core_class_battle = [
        {
            "class_no": no,
            "label": f"第{no}类({NICE_CLASSES.get(no, '')})",
            "values": {c["short_name"]: int(c["type_counts"].get(no, 0)) for c in ent_cards},
        }
        for no in core_classes_sorted
    ]

    # 10-year aligned curves
    trend_years = sorted(y for y in all_years_set if y.isdigit())
    apply_series = [{"name": c["short_name"], "data": [int(c["app_year_map"].get(y, 0)) for y in trend_years]} for c in ent_cards]
    reg_series = [{"name": c["short_name"], "data": [int(c["reg_year_map"].get(y, 0)) for y in trend_years]} for c in ent_cards]

    recent_radar_rows.sort(key=lambda x: (x["申请日期"], x["是否命名子品牌"] == "命名子品牌"), reverse=True)

    # Top comparative leaders for headline conclusions
    by_total = sorted(ent_cards, key=lambda x: -x["tm_total"])
    by_health = sorted(ent_cards, key=lambda x: -x["valid_rate_pct"])
    by_this_year = sorted(ent_cards, key=lambda x: -x["tm_this_year"])
    by_hearings = sorted(ent_cards, key=lambda x: -x["total_hearings"])

    lead_tot = by_total[0]
    sec_tot = by_total[1] if len(by_total) > 1 else by_total[0]
    lead_health = by_health[0]
    lead_yr = by_this_year[0]
    lead_lit = by_hearings[0]
    litigation_title = (
        "对标企业开庭公告与商标维权样本核查"
        if any(c["scope_note"] for c in ent_cards)
        else f"{lead_lit['short_name']}涉诉维权强度突出，当年/近期商标侵权开庭密集"
    )

    ratio_scale = round(lead_tot["tm_total"] / max(1, sec_tot["tm_total"]), 2) if len(by_total) > 1 else 1.0

    inv_summary = "、".join(f"{c['short_name']} {c['invalid_rate_pct']:.1f}%" for c in ent_cards)
    cov_summary = "、".join(f"{c['short_name']} {c['covered_classes_45']}/45 类" for c in ent_cards)
    yr_summary = " vs ".join(f"{c['short_name']} {c['tm_this_year']:,} 件" for c in ent_cards)

    # 4 Executive Highlights
    exec_highlights = [
        {
            "tone": "navy",
            "tag": "资产规模与有效率",
            "title": f"{lead_tot['short_name']}商标体量领先 {ratio_scale} 倍，{lead_health['short_name']}资产有效率更高",
            "body": (
                f"「{lead_tot['short_name']}」累计商标 {lead_tot['tm_total']:,} 件（有效 {lead_tot['tm_valid']:,} 件、有效率 {lead_tot['valid_rate_pct']:.1f}%），"
                f"约为「{sec_tot['short_name']}」（{sec_tot['tm_total']:,} 件、有效 {sec_tot['tm_valid']:,} 件、有效率 {sec_tot['valid_rate_pct']:.1f}%）的 {ratio_scale} 倍；"
                f"无效率方面，{inv_summary}，建议结合驳回与未续展清单核查核心字号损耗。"
            ),
        },
        {
            "tone": "ok",
            "tag": "45类商标覆盖情况",
            "title": f"尼斯类别共同覆盖与各企业件数较多的类别",
            "body": (
                f"45 类覆盖方面：{cov_summary}（共同覆盖 {full_covered_classes} 类）。"
                f"共同列入前五的类别为「{'、'.join(shared_fortress[:4]) or '暂无重叠前五类'}」；"
                + "；".join(
                    f"{k}件数较多的类别：{'、'.join(v[:3])}" for k, v in exclusive_fortress.items() if v
                ) + "。"
            ),
        },
        {
            "tone": "accent",
            "tag": "近12月新推品牌雷达",
            "title": f"{lead_yr['short_name']}本年新申 {lead_yr['tm_this_year']:,} 件保持高速推新",
            "body": (
                f"本年度新增申请：{yr_summary}。"
                f"近 12 个月公开上新样本共捕获 {len(recent_radar_rows)} 条，代表命名子品牌："
                + "；".join(
                    f"{c['short_name']}（{'、'.join(c['recent_named_sub_brands'][:4]) or '以图形/防御补注为主'}）"
                    for c in ent_cards
                ) + "。"
            ),
        },
        {
            "tone": "warn",
            "tag": "近期及历史商标侵权案件",
            "title": litigation_title,
            "body": (
                "公开开庭公告口径："
                + "。".join(f"{c['short_name']}{hearing_disclosure(c)}" for c in ent_cards)
                + "；在核查样本中，涉商标侵权/不正当竞争占比分别为 "
                + "、".join(f"{c['short_name']} {c['tm_share_pct']:.1f}%（当年/近期 {c['tm_current_count']} 条 / 历史 {c['tm_historical_count']} 条）" for c in ent_cards)
                + "，需重点关注当年开庭记录较多的法院与核心涉诉渠道。"
            ),
        },
    ]

    metrics = [
        {"label": "对标主体数量", "value": f"{len(ent_cards)} 家", "hint": full_label},
        {"label": "商标总量领先", "value": f"{lead_tot['tm_total']:,} 件", "hint": f"{lead_tot['short_name']} vs {sec_tot['short_name']} {sec_tot['tm_total']:,} 件"},
        {"label": "最高有效资产率", "value": f"{lead_health['valid_rate_pct']:.1f}%", "hint": f"{lead_health['short_name']}（{lead_health['tm_valid']:,}/{lead_health['tm_total']:,}）"},
        {"label": "45类共同覆盖", "value": f"{full_covered_classes} / 45 类", "hint": f"共同列入前五 {len(shared_fortress)} 类，差异缺口 {len(gap_classes)} 类"},
        {"label": "本年新申领先", "value": f"{lead_yr['tm_this_year']:,} 件", "hint": f"{lead_yr['short_name']}；近12月样本捕获 {len(recent_radar_rows)} 件"},
        {"label": "涉商标侵权开庭(当年/近期)", "value": f"{sum(c['tm_current_count'] for c in ent_cards)} 条", "hint": f"样本共检出商标侵权 {sum(c['tm_dispute_count'] for c in ent_cards)} 条（历史 {sum(c['tm_historical_count'] for c in ent_cards)} 条）"},
    ]

    insights = [
        {"feature": "[核心发现] 资产体量与有效健康度分化", "evidence": exec_highlights[0]["body"], "interpretation": f"建议对标头部有效率 {lead_health['valid_rate_pct']:.1f}%，复核历史无效/驳回商标成因并清理低效冗余注册。"},
        {"feature": "[核心发现] 各企业商标前五类别的重合与差异", "evidence": exec_highlights[1]["body"], "interpretation": "建议对多家企业共同列入前五的类别持续查阅新申请，关注近似商标及异议公告。"},
        {"feature": "[核心发现] 近12月子品牌上新与产品线动向", "evidence": exec_highlights[2]["body"], "interpretation": "建议持续跟踪对手在初审公告与实质审查阶段释放的新子品牌，前置预判新品类与生态布局方向。"},
        {"feature": "[高关注] 近期及历史商标侵权案件", "evidence": exec_highlights[3]["body"], "interpretation": "建议区分原告主动打假维权与被告侵权应诉，重点跟踪当年/近12个月新增案号，排查渠道联防与字号合规边界。"},
    ]

    verdict = (
        f"高频维权动态（对标主体当年/近12个月共检出商标侵权/不正当竞争开庭 {sum(c['tm_current_count'] for c in ent_cards)} 条，"
        f"历史年份 {sum(c['tm_historical_count'] for c in ent_cards)} 条）"
        if merged_cur_risks
        else "当前清洁（近12个月未检出商标侵权开庭记录）"
    )
    risk_dual_track = {
        "cutoff_date": cut_12m.isoformat(),
        "months": 12,
        "verdict": verdict,
        "current_count": len(merged_cur_risks),
        "historical_count": len(merged_hist_risks),
        "current_items": merged_cur_risks,
        "historical_items": merged_hist_risks,
        "dimensions": {
            c["short_name"]: {
                "total_hearings": c["total_hearings"],
                "sample_hearings": c["sample_hearings"],
                "tm_dispute": c["tm_dispute_count"],
                "tm_current": c["tm_current_count"],
                "tm_historical": c["tm_historical_count"],
            }
            for c in ent_cards
        },
    }

    products_used = [
        {"name": "商标概况统计", "product_id": "671357d127ab3417e1f3f21b"},
        {"name": "商标十年趋势与类别统计", "product_id": "66d5b7df537c3f61d646c2dc"},
        {"name": "商标检索与新推状态筛选", "product_id": "66b485eadaf8c77fb249a3cc"},
        {"name": "开庭公告与商标维权检索", "product_id": "66a0e123bc2d198e864482c4"},
    ]
    data_hygiene = summarize_hygiene(hygiene_audits)

    core_analysis = {
        "scenario_mode": "compare",
        "sections": [
            {"key": "tm_compare", "title": "多企商标资产与45类防线对标", "kind": "custom"},
            {"key": "matrix_45_compare", "title": "45类尼斯防线矩阵对照", "kind": "table"},
            {"key": "trend_compare", "title": "十年申请与注册趋势曲线", "kind": "line"},
            {"key": "recent_brand_radar", "title": "近12月新推品牌与子品牌雷达", "kind": "table"},
            {"key": "litigation_compare", "title": "近期及历史商标侵权案件对比", "kind": "table"},
        ],
        "tm_compare": {
            "compare_title": compare_title,
            "enterprises": ent_cards,
            "matrix_45_compare": matrix_45_compare,
            "core_class_battle": core_class_battle,
            "shared_fortress": shared_fortress,
            "exclusive_fortress": exclusive_fortress,
            "gap_classes": gap_classes,
            "full_covered_classes": full_covered_classes,
            "trend_years": trend_years,
            "apply_series": apply_series,
            "reg_series": reg_series,
            "recent_brand_radar": recent_radar_rows[:120],
            "all_tm_hearings_samples": all_tm_hearings_samples[:100],
            "cutoff_12m": cut_12m.isoformat(),
            "generated_at": gen_at,
        },
        "matrix_45_compare": matrix_45_compare,
        "trend_compare": {"years": trend_years, "apply": apply_series, "reg": reg_series},
        "recent_brand_radar": recent_radar_rows[:120],
        "litigation_compare": [
            {
                "企业主体": c["enterprise"],
                "开庭累计披露": c["total_hearings"],
                "核查样本条数": c["sample_hearings"],
                **({"开庭数量核对": c["scope_note"]} if c["scope_note"] else {}),
                "涉商标/不正当竞争": c["tm_dispute_count"],
                "商标纠纷占比": f"{c['tm_share_pct']:.1f}%",
                "当年/近期案号": c["tm_current_count"],
                "历史年份案号": c["tm_historical_count"],
                "高频法院": "、".join(f"{x['court']}({x['count']})" for x in c["top_courts"][:2]) or "-",
            }
            for c in ent_cards
        ],
    }

    quality_report = {
        "total_sections": 5,
        "populated_sections": sum(1 for k in ("tm_compare", "matrix_45_compare", "trend_compare", "recent_brand_radar", "litigation_compare") if core_analysis.get(k)),
        "empty_sections": 0,
        "coverage_pct": 100,
    }
    quality_report["empty_sections"] = quality_report["total_sections"] - quality_report["populated_sections"]
    quality_report["coverage_pct"] = round(quality_report["populated_sections"] / quality_report["total_sections"] * 100)

    abstract = (
        f"本报告围绕「{full_label}」开展多企商标防线与 45 类布局横向对标，覆盖企业商标总量与资产有效率、"
        f"45 类尼斯国际分类覆盖缺项、2017–{cur_year} 年十年申请注册曲线、近 12 个月新推品牌雷达（捕获 {len(recent_radar_rows)} 条）"
        f"及近期及历史商标侵权案件对比（当年/近期 {sum(c['tm_current_count'] for c in ent_cards)} 条 vs 历史 {sum(c['tm_historical_count'] for c in ent_cards)} 条）。"
    )

    report: Dict[str, Any] = {
        "schema_version": "v2",
        "report_type": REPORT_TYPE,
        "title": f"{compare_title} · 商标防线与45类布局横向对标报告",
        "banner": REPORT_BANNER,
        "subject": {
            "mode": "compare",
            "enterprise": compare_title,
            "enterprises": names,
            "short_names": short_names,
            "matchKeyword": compare_title,
            "keywordType": "compare",
            "match_raw": full_label,
            "resolved": True,
        },
        "abstract": abstract,
        "summary": abstract,
        "executive_highlights": exec_highlights,
        "executive_summary": [f"【{c['tag']}】{c['title']}：{c['body']}" for c in exec_highlights],
        "metrics": metrics,
        "caliber": {
            "match_target": full_label,
            "match_type": "按各对标企业全称分别提取全量商标概况、十年年度统计、近期申请/初审状态样本及开庭公告记录",
            "data_scope": (
                f"对标主体包括 {full_label}；全量概况与十年趋势（{trend_years[0] if trend_years else '2017'}–{trend_years[-1] if trend_years else cur_year}）"
                f"及 45 类覆盖矩阵为企业整体统计口径；近 12 个月（自 {cut_12m.isoformat()} 起）上新雷达取自初审公告/商标申请中/实质审查/驳回复审状态样本；"
                f"涉诉维权按分页样本执行当年/近12个月与较早年份分组。"
            ),
            "reference_basis": "国家知识产权局商标局公开登记概况、尼斯 45 类分类统计、商标状态与申请公告及人民法院公开开庭公告记录。",
            "products": [p["name"] for p in products_used],
            "limit": (
                "商标类别统计中除件数最多的前五类列示精确件数外，其余已覆盖类别归入「其他」聚合桶，是否覆盖 45 类以商标概况全量类别清单为准；"
                "年度申请量与注册量分属不同审查队列，仅作规模趋势观察；开庭公告未逐条区分原被告角色，案由和当事人角色需以裁判文书核实。"
            ),
        },
        "core_analysis": core_analysis,
        "representative_records": recent_radar_rows[:20],
        "insights": insights,
        "risk_dual_track": risk_dual_track,
        "data_source": {
            "mcp_server": "trademark-mcp-server",
            "scenario_mode": "compare",
            "products": products_used,
            "generated_at": gen_at,
            "dry_run": dry_run,
            "quality_report": quality_report,
            "data_hygiene": data_hygiene,
            "enabled_modules": {
                "mode": "compare",
                "extended_enabled": True,
                "deep_probe_enabled": True,
            },
        },
    }
    if pagination_sources:
        report = attach_pagination(report, dict(pagination_sources))
    return report


def build_tm_compare_payload(
    enterprises: Sequence[str],
    *,
    safe_call: Callable[[str, Dict[str, Any]], Any],
    resolve_enterprise: Callable[[str], Dict[str, Any]],
    is_error: Callable[[Any], bool],
    first_list: Callable[[Any], List[Any]],
    safe_total: Callable[[Any], Any],
    max_pages: int = 6,
    court_max_pages: Optional[int] = None,
    court_enterprise: Optional[str] = None,
    ref_date: Optional[dt.date] = None,
) -> Dict[str, Any]:
    """Collect live single-MCP trademark data for 2-5 enterprises and assemble comparison payload."""
    ref = ref_date or dt.date.today()
    cleaned_inputs = [e.strip() for e in enterprises if e and e.strip()][:5]
    if len(cleaned_inputs) < 2:
        raise ValueError("--compare 至少需要 2 家企业（以逗号分隔）")
    validate_court_max_pages(court_max_pages)
    if court_max_pages is not None and court_enterprise not in cleaned_inputs:
        raise ValueError("对标采集须从输入企业中指定一家开庭公告采集对象")

    ent_bundles: List[Dict[str, Any]] = []
    hygiene_audits: List[Dict[str, Any]] = []
    pag_sources: Dict[str, Any] = {}
    default_hearing_pages = min(max(1, max_pages), 4)

    for raw_ent in cleaned_inputs:
        res = resolve_enterprise(raw_ent)
        ent = res.get("enterprise") or raw_ent
        sname = short_enterprise_name(ent)
        mk = {"matchKeyword": ent, "keywordType": "name"}

        prof = safe_call(T_PROFILE, mk)
        stats = safe_call(T_STATS, mk)

        # Recent sub-brand / new filing radar across active recent statuses
        recent_rows_raw: List[Dict[str, Any]] = []
        for st_name, ps in (("商标申请中", 50), ("初审公告", 50), ("等待实质审查", 50), ("驳回复审中", 25)):
            sr = safe_call(T_SEARCH, {
                "matchKeyword": ent,
                "keywordType": "申请人",
                "tmStatus": st_name,
                "pageIndex": 1,
                "pageSize": ps,
            })
            if not is_error(sr):
                for row in first_list(sr):
                    if isinstance(row, Mapping):
                        recent_rows_raw.append(dict(row))
        recent_clean, r_aud = clean_tm_payload(
            recent_rows_raw,
            dataset=f"{sname}近期上新样本",
            key_fields=("tmRegNum", "tmName", "tmSingleInternationalClass"),
        )
        hygiene_audits.append(r_aud)

        # Multi-page court hearings with Current vs Historical split
        hearing_pages = default_hearing_pages
        if court_max_pages is not None and raw_ent == court_enterprise:
            hearing_pages = court_max_pages
        ch_raw = collect_detail_pages(
            safe_call,
            T_COURT_HEARINGS,
            {"matchKeyword": ent, "keywordType": "name", "pageSize": 50},
            get_rows=first_list,
            get_total=safe_total,
            is_error=is_error,
            max_pages=hearing_pages,
        )
        ch_clean, ch_aud = prepare_court_hearings(ch_raw, dataset=f"{sname}开庭公告样本")
        hygiene_audits.append(ch_aud)
        pag_sources[f"{sname}开庭公告"] = ch_clean
        ch_dual, ch_sum = analyze_court_hearings_tm(ch_clean, enterprise_name=ent, months=12, ref_date=ref)

        ent_bundles.append({
            "enterprise": ent,
            "profile": prof if isinstance(prof, Mapping) and not is_error(prof) else {},
            "stats": stats if isinstance(stats, Mapping) and not is_error(stats) else {},
            "recent_filings": recent_clean if isinstance(recent_clean, list) else [],
            "court_dual": ch_dual,
            "court_summary": ch_sum,
        })

    return _assemble_tm_compare_report(
        ent_bundles,
        hygiene_audits=hygiene_audits,
        pagination_sources=pag_sources,
        dry_run=False,
        ref_date=ref,
    )


def build_tm_compare_dry_run_payload(enterprises: Sequence[str], *, ref_date: Optional[dt.date] = None) -> Dict[str, Any]:
    ref = ref_date or dt.date.today()
    cleaned = [e.strip() for e in enterprises if e and e.strip()][:5]
    if len(cleaned) < 2:
        cleaned = ["示例科技股份有限公司", "示例电器集团有限公司"]

    ent_bundles: List[Dict[str, Any]] = []
    hygiene_audits: List[Dict[str, Any]] = []
    for idx, ent in enumerate(cleaned):
        base = 12000 if idx == 0 else 8000
        valid = int(base * (0.72 if idx == 0 else 0.78))
        inv = base - valid
        all45 = [f"{i}-{NICE_CLASSES[i]}" for i in range(1, 46 if idx == 0 else 41)]
        top_stats = (
            [{"tmName": "9-科学仪器", "count": 4800}, {"tmName": "42-设计研究", "count": 2100}, {"tmName": "35-广告销售", "count": 900}, {"tmName": "其他", "count": 4200}]
            if idx == 0
            else [{"tmName": "11-灯具空调", "count": 2900}, {"tmName": "7-机械设备", "count": 1200}, {"tmName": "9-科学仪器", "count": 850}, {"tmName": "其他", "count": 3050}]
        )
        yrs = [str(ref.year - 9 + k) for k in range(10)]
        app_stat = [{"year": y, "count": 300 + (k * 45 if idx == 0 else (9 - k) * 35)} for k, y in enumerate(yrs)]
        reg_stat = [{"year": y, "count": 260 + (k * 38 if idx == 0 else (9 - k) * 28)} for k, y in enumerate(yrs)]
        rec_raw = [
            {"tmName": f"智擎{idx+1}", "tmRegNum": f"880000{idx}1", "tmSingleInternationalClass": "9-科学仪器", "tmApplicationTime": (ref - dt.timedelta(days=45)).isoformat(), "tmStatus": "初审公告", "tmAgentName": "示例知识产权代理有限公司"},
            {"tmName": f"星云生态{idx+1}", "tmRegNum": f"880000{idx}2", "tmSingleInternationalClass": "42-设计研究", "tmApplicationTime": (ref - dt.timedelta(days=90)).isoformat(), "tmStatus": "商标申请中", "tmAgentName": "示例知识产权代理有限公司"},
        ]
        ch_raw = {
            "total": 420 if idx == 0 else 180,
            "resultList": [
                {"caseId": f"c{idx}1", "caseReason": "侵害商标权纠纷", "publishUnit": "北京市西城区人民法院", "relatedCaseNumber": f"({ref.year})京0102民初10{idx}号", "publishDate": (ref - dt.timedelta(days=30)).isoformat(), "caseRelatedPerson": [{"name": "示例商贸部"}]},
                {"caseId": f"c{idx}2", "caseReason": "不正当竞争纠纷", "publishUnit": "深圳市中级人民法院", "relatedCaseNumber": f"({ref.year - 1})粤03民初20{idx}号", "publishDate": (ref - dt.timedelta(days=450)).isoformat(), "caseRelatedPerson": [{"name": "示例科技商行"}]},
            ],
        }
        ch_dual, ch_sum = analyze_court_hearings_tm(ch_raw, enterprise_name=ent, months=12, ref_date=ref)
        _, aud = clean_tm_payload(rec_raw, dataset=f"{short_enterprise_name(ent)}样例")
        hygiene_audits.append(aud)
        ent_bundles.append({
            "enterprise": ent,
            "profile": {
                "tmCount": base, "tmValidNumber": valid, "tmInvalidNumber": inv, "tmNumberThisYear": 520 if idx == 0 else 240,
                "tmTypeList": all45,
                "tmStatusStat": {"商标已注册": valid - 400, "等待实质审查": 300, "初审公告": 100, "商标无效": inv},
            },
            "stats": {"tmAppTimeStat": app_stat, "tmRegTimeStat": reg_stat, "tmTypeStats": top_stats},
            "recent_filings": rec_raw,
            "court_dual": ch_dual,
            "court_summary": ch_sum,
        })

    return _assemble_tm_compare_report(
        ent_bundles,
        hygiene_audits=hygiene_audits,
        pagination_sources={},
        dry_run=True,
        ref_date=ref,
    )


# --------------------------------------------------------------------------- #
# Scenario 2: Full Lifecycle Renewal Countdown & Infringement Defense (`--mode lifecycle`)
# --------------------------------------------------------------------------- #

def _parse_detail_drilldown(det: Mapping[str, Any], base_rec: Mapping[str, Any]) -> Dict[str, Any]:
    procedure_value = det.get("tmProcedure")
    procs_raw = procedure_value if isinstance(procedure_value, list) else []
    procs: List[Dict[str, str]] = []
    for p in procs_raw:
        if not isinstance(p, Mapping):
            continue
        procs.append({
            "date": _text(p.get("procedureDate")),
            "business": _text(p.get("procedureBusinessName")),
            "segment": _text(p.get("procedureSegmentName")),
            "conclusion": _text(p.get("procedureConclusion")),
        })
    procs.sort(key=lambda x: x["date"], reverse=True)

    notice_list_value = det.get("tmNoticeList")
    notices_raw = notice_list_value if isinstance(notice_list_value, list) else []
    notices: List[Dict[str, str]] = []
    renewal_notice_cnt = 0
    for n in notices_raw:
        if not isinstance(n, Mapping):
            continue
        ntype = _text(n.get("noticeType"))
        if "续展" in ntype:
            renewal_notice_cnt += 1
        notices.append({
            "date": _text(n.get("noticeTime")),
            "no": _text(n.get("noticeNo")),
            "type": ntype,
        })
    notices.sort(key=lambda x: x["date"], reverse=True)

    svc_summary, svc_groups = _format_service_contents(det.get("tmServiceContents"), limit=5)
    icls = det.get("tmInternationalClass")
    cls_txt = "、".join(_text(x) for x in icls if x) if isinstance(icls, list) and icls else _text(base_rec.get("国际分类"))

    latest_p = procs[0] if procs else {}
    latest_step_str = f"{latest_p.get('business', '-')} / {latest_p.get('segment', '-')}" if latest_p else "-"
    return {
        "tm_id": base_rec.get("tm_id", ""),
        "商标名称": _text(det.get("tmName") or base_rec.get("商标名称")),
        "注册号": _text(det.get("tmRegNum") or base_rec.get("注册号")),
        "国际分类": cls_txt,
        "当前状态": _text(det.get("tmStatusValue") or base_rec.get("商标状态")),
        "专有权起算日": _text(det.get("tmSpecialBeginDate") or base_rec.get("专有权起算日")),
        "续展届满日": _text(det.get("tmSpecialEndDate") or base_rec.get("续展届满日")),
        "续展预警分级": _text(base_rec.get("续展预警分级")),
        "剩余期说明": _text(base_rec.get("剩余期说明")),
        "代理机构": _text(det.get("tmAgentName") or base_rec.get("代理机构")),
        "流程节点数": len(procs),
        "续展公告次数": renewal_notice_cnt,
        "最新流程日期": latest_p.get("date", "-"),
        "最新流程节点": latest_step_str,
        "公告期数": len(notices),
        "核心商品服务": svc_summary,
        "类似群组": "、".join(svc_groups[:6]) if svc_groups else _text(base_rec.get("类似群组")),
        "procedures": procs[:10],
        "notices": notices[:6],
    }


def _assemble_tm_lifecycle_report(
    *,
    enterprise: str,
    profile: Mapping[str, Any],
    stats: Mapping[str, Any],
    registered_rows: Sequence[Mapping[str, Any]],
    total_registered: Optional[int],
    sampled_pages: Sequence[int],
    total_reg_pages: Optional[int],
    detail_drilldowns: Sequence[Mapping[str, Any]],
    contested_rows: Sequence[Mapping[str, Any]],
    court_dual: Mapping[str, Any],
    court_summary: Mapping[str, Any],
    hygiene_audits: Sequence[Mapping[str, Any]],
    pagination_sources: Mapping[str, Any],
    dry_run: bool,
    ref_date: Optional[dt.date] = None,
) -> Dict[str, Any]:
    ref = ref_date or dt.date.today()
    cur_year = ref.year
    gen_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    sname = short_enterprise_name(enterprise)

    # Portfolio baseline
    tm_total = _int(profile.get("tmCount"), 0)
    tm_valid = _int(profile.get("tmValidNumber"), 0)
    tm_invalid = _int(profile.get("tmInvalidNumber"), 0)
    tm_this_year = _int(profile.get("tmNumberThisYear"), 0)
    valid_rate = round(tm_valid / tm_total * 100.0, 1) if tm_total > 0 else 0.0
    invalid_rate = round(tm_invalid / tm_total * 100.0, 1) if tm_total > 0 else 0.0
    nice_set = _extract_profile_nice_set(profile)

    status_stat_value = profile.get("tmStatusStat")
    status_stat_raw = status_stat_value if isinstance(status_stat_value, Mapping) else {}
    status_rows: List[Dict[str, Any]] = [
        {"status": str(k), "count": _int(v, 0)} for k, v in status_stat_raw.items() if _int(v, 0) > 0
    ]
    status_rows.sort(key=lambda x: -x["count"])
    cancel_review_total = _int(status_stat_raw.get("撤销/无效宣告申请审查中"), 0)
    refusal_review_total = _int(status_stat_raw.get("驳回复审中"), 0)
    objection_total = _int(status_stat_raw.get("商标异议中"), 0)

    app_map = _extract_year_map(stats, "tmAppTimeStat")
    reg_map = _extract_year_map(stats, "tmRegTimeStat")
    trend_years = sorted(y for y in (set(app_map) | set(reg_map)) if str(y).isdigit())
    year_rows = [{"year": y, "apply": int(app_map.get(y, 0)), "reg": int(reg_map.get(y, 0))} for y in trend_years]

    # Renewal countdown stratification
    renewal_records = [compute_renewal_record(r, ref_date=ref) for r in registered_rows if isinstance(r, Mapping)]
    renewal_records.sort(key=lambda x: (x["urgency_rank"], x["剩余天数"] if x["剩余天数"] is not None else 999999))

    bucket_order = ("已届满/超期", "1年内急需续展", "2年内续展预警", "安全在期", "专有权日未披露")
    bucket_counts = Counter(r["续展预警分级"] for r in renewal_records)
    bucket_rows = [{"bucket": b, "count": int(bucket_counts.get(b, 0))} for b in bucket_order if bucket_counts.get(b, 0) > 0 or b != "专有权日未披露"]

    expired_n = int(bucket_counts.get("已届满/超期", 0))
    urgent_1y_n = int(bucket_counts.get("1年内急需续展", 0))
    warn_2y_n = int(bucket_counts.get("2年内续展预警", 0))
    safe_n = int(bucket_counts.get("安全在期", 0))
    urgent_combined = expired_n + urgent_1y_n
    registered_pagination = (pagination_sources.get("已注册商标分层样本") or {}).get("_pagination") or {}
    billing_pending = registered_pagination.get("stop_reason") == "billing_unconfirmed"
    renewal_unknown = not renewal_records and total_registered != 0
    total_description = f"披露总量 {total_registered:,} 件" if total_registered is not None else "总量未知"
    if renewal_unknown:
        renewal_summary = (
            "续展分层查询计费状态待确认，续展风险件数待核实"
            if billing_pending else "续展分层缺少可核查的明细，续展风险件数待核实"
        )
        bucket_rows = []
    else:
        renewal_summary = (
            f"已取得的 {len(renewal_records)} 件样本中发现已届满/超期 {expired_n} 件、"
            f"1 年内急需续展 {urgent_1y_n} 件、2 年内预警 {warn_2y_n} 件"
        )

    expiry_year_counter = Counter(r["届满年份"] for r in renewal_records if r["届满年份"] != "未披露")
    expiry_year_rows = [{"year": y, "count": c} for y, c in sorted(expiry_year_counter.items())]

    urgent_agents = Counter(
        r["代理机构"] for r in renewal_records
        if r["urgency_rank"] <= 2 and r["代理机构"] not in ("-", "")
    )
    urgent_classes = Counter(
        r["国际分类"] for r in renewal_records
        if r["urgency_rank"] <= 2 and r["国际分类"] not in ("-", "")
    )

    # Litigation summary numbers
    tot_h = int(court_summary.get("total_hearings") or 0)
    hearing_scope = hearing_disclosure(court_summary)
    hearing_count = f"{tot_h:,} 条" if not court_summary.get("scope_note") else hearing_scope
    samp_h = int(court_summary.get("sample_hearings") or 0)
    tm_disp = int(court_summary.get("tm_dispute_count") or 0)
    tm_cur = int(court_summary.get("tm_current_count") or 0)
    tm_hist = int(court_summary.get("tm_historical_count") or 0)
    tm_share = float(court_summary.get("tm_share_pct") or 0.0)
    top_courts = list(court_summary.get("top_courts") or [])
    top_court_str = "、".join(f"{c['court']}({c['count']}次)" for c in top_courts[:3]) or "-"

    # Contested / at-risk status records formatted cleanly
    contested_list: List[Dict[str, Any]] = []
    for item in contested_rows:
        if not isinstance(item, Mapping):
            continue
        cls_raw = _text(item.get("tmSingleInternationalClass") or item.get("internationalClass"))
        cno = _parse_class_no(cls_raw)
        cls_lbl = f"第{cno}类-{NICE_CLASSES.get(cno, '')}" if cno else cls_raw
        contested_list.append({
            "商标名称": _text(item.get("tmName")),
            "注册/申请号": _text(item.get("tmRegNum")),
            "国际分类": cls_lbl,
            "申请日期": _text(item.get("tmApplicationTime")),
            "当前风险状态": _text(item.get("tmStatus")),
            "代理机构": _text(item.get("tmAgentName")),
        })

    # 4 Executive Highlights
    exec_highlights = [
        {
            "tone": "navy" if renewal_unknown else "warn" if urgent_combined > 0 else "ok",
            "tag": "法定10年续展倒计时",
            "title": "续展风险件数待核实" if renewal_unknown else f"样本检出已届满/超期 {expired_n} 件、1年内急需续展 {urgent_1y_n} 件、2年内预警 {warn_2y_n} 件",
            "body": (
                f"{renewal_summary}。"
                if renewal_unknown else
                f"对「{enterprise}」已注册商标（{total_description}，已取样本 {len(renewal_records)} 件）按法定 10 年专有权期限测算："
                f"已届满/超期 {expired_n} 件（需立即核验续展/宽展或状态同步滞后）、1 年内进入法定续展期 {urgent_1y_n} 件、2 年内预警 {warn_2y_n} 件、安全在期 {safe_n} 件。"
            ),
        },
        {
            "tone": "accent",
            "tag": "重点标的全流程穿透",
            "title": f"完成 {len(detail_drilldowns)} 件临期/核心商标审查与续展轨迹穿透",
            "body": (
                f"逐标穿透商标全生命周期流程节点与官方公告，覆盖续展公告、代理机构变更、注册核准及指定类似群组；"
                f"其中临期标的高频涉及类别为「{'、'.join(f'{k}({v}件)' for k, v in urgent_classes.most_common(3)) or '多类分散'}」，"
                f"主力代理机构为「{'、'.join(f'{k}({v}件)' for k, v in urgent_agents.most_common(2)) or '未披露'}」。"
            ),
        },
        {
            "tone": "warn" if (cancel_review_total + refusal_review_total + objection_total) > 0 else "navy",
            "tag": "撤三/异议/驳回复审敞口",
            "title": f"全库在审争议状态合计 {cancel_review_total + refusal_review_total + objection_total:,} 件",
            "body": (
                f"「{sname}」当前商标总量 {tm_total:,} 件（有效 {tm_valid:,} 件、有效率 {valid_rate:.1f}%，无效 {tm_invalid:,} 件、无效率 {invalid_rate:.1f}%）；"
                f"其中撤销/无效宣告审查中 {cancel_review_total:,} 件、驳回复审中 {refusal_review_total:,} 件、商标异议中 {objection_total:,} 件，需优先核查核心字号使用证据与复审答辩期限。"
            ),
        },
        {
            "tone": "warn" if tm_cur >= 10 else "navy",
            "tag": "近期及历史商标侵权案件",
            "title": f"开庭样本中商标侵权/不正当竞争占 {tm_share:.1f}%（当年/近期 {tm_cur} 条 vs 历史 {tm_hist} 条）",
            "body": (
                f"企业公开开庭公告{hearing_scope}。核查样本 {samp_h} 条中精准隔离涉商标侵权/不正当竞争 {tm_disp} 条（约 {tm_share:.1f}%），"
                f"按案号年份及公告日期分组：当年/近 12 个月 {tm_cur} 条、历史年份 {tm_hist} 条；高频管辖法院：{top_court_str}。"
            ),
        },
    ]

    metrics = [
        {"label": "商标总量 / 有效率", "value": f"{tm_total:,} 件", "hint": f"有效 {tm_valid:,} 件（{valid_rate:.1f}%）· 覆盖 {len(nice_set)}/45 类"},
        {"label": "已届满 + 1年内急需续展", "value": f"{urgent_combined} 件", "hint": f"已届满/超期 {expired_n} 件 · 1年内续展窗 {urgent_1y_n} 件（样本 {len(renewal_records)} 件）"},
        {"label": "2年内续展预警", "value": f"{warn_2y_n} 件", "hint": f"安全在期 {safe_n} 件 · 建议提前纳入年度续展预算"},
        {"label": "撤三/复审/异议敞口", "value": f"{cancel_review_total + refusal_review_total + objection_total:,} 件", "hint": f"撤三/无效审查 {cancel_review_total:,} · 驳回复审 {refusal_review_total:,} · 异议 {objection_total:,}"},
        {"label": "开庭披露 / 样本商标纠纷占比", "value": hearing_count, "hint": f"样本 {samp_h} 条中涉商标/不正当竞争 {tm_disp} 条（{tm_share:.1f}%）"},
        {"label": "当年/近期 vs 历史商标诉讼", "value": f"{tm_cur} / {tm_hist} 条", "hint": f"近12月/当年案号 {tm_cur} 条 · 历史年份 {tm_hist} 条"},
    ]
    if renewal_unknown:
        for metric in metrics[1:3]:
            metric.update(value="-", hint=f"{renewal_summary}。")

    insights = [
        {"feature": "[高关注] 法定10年续展窗口分层与超期核查", "evidence": exec_highlights[0]["body"], "interpretation": "建议立即复核「已届满/超期」清单是否已在商标局完成续展但公开库存在同步延迟，并对「1年内急需续展」标的在期满前 12 个月内分批提交续展申请。"},
        {"feature": "[中关注] 重点商标全流程节点与代理所协同", "evidence": exec_highlights[1]["body"], "interpretation": "建议将临期核心商标的代理机构与类似群组清单同步至内部知产台账，防止代理机构变更导致的通知漏达或单点漏续。"},
        {"feature": "[中关注] 撤销三年不使用与驳回复审防守", "evidence": exec_highlights[2]["body"], "interpretation": f"针对 {cancel_review_total:,} 件撤销/无效宣告审查中及 {refusal_review_total:,} 件驳回复审中商标，建议按核心业务线梳理近三年发票、合同与产品包装使用证据。"},
        {"feature": "[高关注] 近期及历史商标侵权案件与高频管辖法院", "evidence": exec_highlights[3]["body"], "interpretation": f"当年/近12个月商标侵权开庭维持高位（{tm_cur} 条），高频集中在 {top_court_str}，建议结合电商与线下经销渠道常态化推进品牌监测与批量维权。"},
    ]
    if renewal_unknown:
        del insights[:2]

    products_used = [
        {"name": "商标概况统计", "product_id": "671357d127ab3417e1f3f21b"},
        {"name": "商标十年趋势与类别统计", "product_id": "66d5b7df537c3f61d646c2dc"},
        {"name": "已注册及争议状态商标分页检索", "product_id": "66b485eadaf8c77fb249a3cc"},
        {"name": "单商标全流程详情穿透", "product_id": "66ed53be15858a879f40232a"},
        {"name": "开庭公告与商标维权检索", "product_id": "66a0e123bc2d198e864482c4"},
    ]
    data_hygiene = summarize_hygiene(hygiene_audits)

    pages_desc = ",".join(str(p) for p in sampled_pages)
    sampled_note = f"已保留第 {pages_desc} 页的 {len(renewal_records)} 件样本" if renewal_records else "尚未取得可核查的明细"
    if billing_pending:
        sampling_note = f"已注册商标{total_description}。第 {registered_pagination['failed_page']} 页查询计费状态待确认，已停止继续分页，{sampled_note}。"
    elif total_reg_pages is None or (registered_pagination and not registered_pagination.get("source_exhausted")
                                     and registered_pagination.get("stop_reason") != "stratified_budget"):
        sampling_note = f"已注册商标{total_description}，{sampled_note}。"
        if registered_pagination.get("stop_reason") in ("count_mismatch", "total_changed", "duplicate_rows"):
            sampling_note += "分页总量、返回条数或记录标识存在差异，续展件数按已核查记录统计。"
    elif total_reg_pages > len(sampled_pages):
        sampling_note = (
            f"已注册商标{total_description}（{total_reg_pages} 页），采用首段及续展窗口位置分层抽样，{sampled_note}。"
            "公开明细支持按申请人和状态筛选，续展窗口风险件数按样本统计。"
        )
    else:
        sampling_note = f"已完整采集全部已注册商标 {len(renewal_records)} 件（共 {len(sampled_pages)} 页）。"

    core_analysis = {
        "scenario_mode": "lifecycle",
        "sections": [
            {"key": "renewal_audit", "title": "法定10年续展倒计时分层审计", "kind": "table"},
            {"key": "procedure_drilldowns", "title": "重点商标全流程审查与续展轨迹穿透", "kind": "table"},
            {"key": "contested_marks", "title": "撤三/无效宣告与驳回复审风险快照", "kind": "table"},
            {"key": "litigation_audit", "title": "商标侵权案件开庭记录", "kind": "table"},
        ],
        "tm_lifecycle": {
            "enterprise": enterprise,
            "short_name": sname,
            "ref_date": ref.isoformat(),
            "generated_at": gen_at,
            "portfolio": {
                "tm_total": tm_total,
                "tm_valid": tm_valid,
                "tm_invalid": tm_invalid,
                "tm_this_year": tm_this_year,
                "valid_rate_pct": valid_rate,
                "invalid_rate_pct": invalid_rate,
                "covered_classes_45": len(nice_set),
                "total_registered": total_registered,
                "cancel_review_total": cancel_review_total,
                "refusal_review_total": refusal_review_total,
                "objection_total": objection_total,
                "status_rows": status_rows,
                "year_rows": year_rows,
            },
            "renewal_audit": {
                "total_registered": total_registered,
                "sampled_count": len(renewal_records),
                "sampled_pages": list(sampled_pages),
                "total_reg_pages": total_reg_pages,
                "sampling_note": sampling_note,
                "expired_count": None if renewal_unknown else expired_n,
                "urgent_1y_count": None if renewal_unknown else urgent_1y_n,
                "warn_2y_count": None if renewal_unknown else warn_2y_n,
                "safe_count": None if renewal_unknown else safe_n,
                "bucket_rows": bucket_rows,
                "expiry_year_rows": expiry_year_rows,
                "urgent_agents": [{"agent": k, "count": v} for k, v in urgent_agents.most_common(6)],
                "urgent_classes": [{"class_label": k, "count": v} for k, v in urgent_classes.most_common(6)],
                "records": renewal_records,
            },
            "procedure_drilldowns": list(detail_drilldowns),
            "contested_marks": {
                "cancel_review_total": cancel_review_total,
                "refusal_review_total": refusal_review_total,
                "objection_total": objection_total,
                "records": contested_list,
            },
            "litigation_audit": court_summary,
        },
        "renewal_audit": renewal_records,
        "procedure_drilldowns": list(detail_drilldowns),
        "contested_marks": contested_list,
        "litigation_audit": court_summary,
        "court_hearings_summary": court_summary,
    }

    quality_report = {
        "total_sections": 4,
        "populated_sections": sum(1 for k in ("renewal_audit", "procedure_drilldowns", "contested_marks", "litigation_audit") if core_analysis.get(k)),
        "empty_sections": 0,
        "coverage_pct": 100,
    }
    quality_report["empty_sections"] = quality_report["total_sections"] - quality_report["populated_sections"]
    quality_report["coverage_pct"] = round(quality_report["populated_sections"] / quality_report["total_sections"] * 100)

    abstract = (
        f"本报告对「{enterprise}」开展商标全生命周期续展预警与侵权维权审计：全库商标 {tm_total:,} 件（有效率 {valid_rate:.1f}%），"
        f"{renewal_summary}。"
        f"对 {len(detail_drilldowns)} 件重点商标核查审查及续展公告；同步核查开庭公告 {samp_h:,} 条（{hearing_scope}），精准隔离涉商标侵权/不正当竞争 {tm_disp} 条"
        f"（当年/近 12 个月 {tm_cur} 条 vs 历史年份 {tm_hist} 条）。"
    )

    report: Dict[str, Any] = {
        "schema_version": "v2",
        "report_type": REPORT_TYPE,
        "title": f"{enterprise} · 商标全生命周期续展预警与侵权维权审计报告",
        "banner": REPORT_BANNER,
        "subject": {
            "mode": "lifecycle",
            "enterprise": enterprise,
            "matchKeyword": enterprise,
            "keywordType": "name",
            "match_raw": enterprise,
            "resolved": True,
        },
        "abstract": abstract,
        "summary": abstract,
        "executive_highlights": exec_highlights,
        "executive_summary": [f"【{c['tag']}】{c['title']}：{c['body']}" for c in exec_highlights],
        "metrics": metrics,
        "caliber": {
            "match_target": enterprise,
            "match_type": "按企业全称提取全量商标概况、十年趋势、已注册商标分页分层样本、单标全流程详情及开庭公告",
            "data_scope": (
                f"分析对象为「{enterprise}」（审计基准日：{ref.isoformat()}）；{sampling_note}"
                f"本次查阅审查及公告记录涉及 {len(detail_drilldowns)} 件优先临期/争议商标；开庭公告核查 {samp_h:,} 条（{hearing_scope}）并精准隔离涉商标侵权/不正当竞争案由。"
            ),
            "reference_basis": "《中华人民共和国商标法》第39–40条（注册商标有效期10年、期满前12个月续展期、期满后6个月宽展期）、国家知识产权局商标局公开登记与流程公告及人民法院开庭公告。",
            "products": [p["name"] for p in products_used],
            "limit": (
                "续展届满日优先取自公开库专有权截止日期，缺失时按专有权起算日或注册日加 10 年法定有效期推算；"
                "个别状态仍显示「商标已注册」但届满日早于基准日的记录可能系已续展数据同步延迟或待注销状态，请以商标局官方续展证明原件为准；"
                "开庭公告未区隔原告维权与被告应诉，重大涉诉评估建议结合裁判文书核验。"
            ),
        },
        "core_analysis": core_analysis,
        "representative_records": renewal_records[:20],
        "insights": insights,
        "risk_dual_track": dict(court_dual),
        "data_source": {
            "mcp_server": "trademark-mcp-server",
            "scenario_mode": "lifecycle",
            "products": products_used,
            "generated_at": gen_at,
            "dry_run": dry_run,
            "quality_report": quality_report,
            "data_hygiene": data_hygiene,
            "enabled_modules": {
                "mode": "lifecycle",
                "extended_enabled": True,
                "deep_probe_enabled": True,
            },
        },
    }
    if pagination_sources:
        report = attach_pagination(report, dict(pagination_sources))
    return report


def build_tm_lifecycle_payload(
    raw_enterprise: str,
    *,
    safe_call: Callable[[str, Dict[str, Any]], Any],
    resolve_enterprise: Callable[[str], Dict[str, Any]],
    is_error: Callable[[Any], bool],
    first_list: Callable[[Any], List[Any]],
    safe_total: Callable[[Any], Any],
    max_pages: int = 6,
    detail_top: int = 10,
    court_max_pages: Optional[int] = None,
    registered_max_pages: Optional[int] = None,
    ref_date: Optional[dt.date] = None,
) -> Dict[str, Any]:
    """Collect live single-MCP trademark lifecycle data (renewal countdown + procedure drilldown + infringement hearings)."""
    validate_court_max_pages(court_max_pages)
    if registered_max_pages is not None and (type(registered_max_pages) is not int or registered_max_pages < 1):
        raise ValueError("已注册商标采集页数须为正整数")
    ref = ref_date or dt.date.today()
    res = resolve_enterprise(raw_enterprise)
    enterprise = res.get("enterprise") or raw_enterprise
    mk = {"matchKeyword": enterprise, "keywordType": "name"}

    prof = safe_call(T_PROFILE, mk)
    stats = safe_call(T_STATS, mk)

    # 1. Stratified multi-page registered trademark collection for renewal countdown
    reg_payload, sampled_pages = _collect_stratified_registered_pages(
        safe_call, is_error, first_list, enterprise, page_size=50,
        max_pages=registered_max_pages if registered_max_pages is not None else max_pages,
    )
    reg_clean, reg_aud = clean_tm_payload(
        reg_payload,
        dataset="已注册商标续展审计样本",
        key_fields=("_id", "tmRegNum", "tmName", "tmSingleInternationalClass"),
    )
    reg_rows = first_list(reg_clean)
    total_reg = reg_payload.get("total")
    total_reg_pages = reg_payload["_pagination"]["total_pages"]

    # 2. Contested status snapshot (撤销/无效宣告申请审查中 + 驳回复审中)
    contested_raw: List[Dict[str, Any]] = []
    for st_name in ("撤销/无效宣告申请审查中", "驳回复审中"):
        cr = safe_call(T_SEARCH, {
            "matchKeyword": enterprise,
            "keywordType": "申请人",
            "tmStatus": st_name,
            "pageIndex": 1,
            "pageSize": 30,
        })
        if not is_error(cr):
            for row in first_list(cr):
                if isinstance(row, Mapping):
                    contested_raw.append(dict(row))
    contested_clean, cont_aud = clean_tm_payload(
        contested_raw,
        dataset="撤三/复审在审风险样本",
        key_fields=("tmRegNum", "tmName", "tmSingleInternationalClass"),
    )

    # 3. Prioritize top `detail_top` distinct named trademarks for `trademark_bigdata_detail` procedure drilldown
    scored_reg = [compute_renewal_record(r, ref_date=ref) for r in reg_rows if isinstance(r, Mapping)]
    scored_reg.sort(key=lambda x: (
        x["urgency_rank"],
        1 if str(x.get("商标名称") or "").strip() in ("", "-", "图形", "纯图形") else 0,
        x["剩余天数"] if x["剩余天数"] is not None else 999999,
    ))

    picks: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    # Balanced selection across urgency tiers, preferring distinct named marks first
    quotas = {0: 3, 1: 4, 2: 3, 3: 4}
    used_q: Counter[int] = Counter()
    for require_distinct_name in (True, False):
        for rec in scored_reg:
            tid = rec.get("tm_id")
            rk = rec["urgency_rank"]
            tname = str(rec.get("商标名称") or "").strip()
            if not tid or tid in seen_ids:
                continue
            if require_distinct_name and (tname in ("", "-", "图形", "纯图形") or tname in seen_names):
                continue
            if used_q[rk] < quotas.get(rk, 2):
                picks.append(rec)
                seen_ids.add(tid)
                if tname:
                    seen_names.add(tname)
                used_q[rk] += 1
            if len(picks) >= detail_top:
                break
        if len(picks) >= detail_top:
            break
    # Fill remaining if under detail_top
    if len(picks) < detail_top:
        for rec in scored_reg:
            tid = rec.get("tm_id")
            if tid and tid not in seen_ids:
                picks.append(rec)
                seen_ids.add(tid)
            if len(picks) >= detail_top:
                break

    detail_drilldowns: List[Dict[str, Any]] = []
    for rec in picks:
        det = safe_call(T_DETAIL, {"matchKeyword": str(rec["tm_id"])})
        if isinstance(det, Mapping) and not is_error(det) and (det.get("tmName") or det.get("tmProcedure")):
            detail_drilldowns.append(_parse_detail_drilldown(det, rec))

    # 4. Court hearings share the main budget unless a separate budget was given.
    ch_raw = collect_detail_pages(
        safe_call,
        T_COURT_HEARINGS,
        {"matchKeyword": enterprise, "keywordType": "name", "pageSize": 50},
        get_rows=first_list,
        get_total=safe_total,
        is_error=is_error,
        max_pages=court_max_pages if court_max_pages is not None else max_pages,
    )
    ch_clean, ch_aud = prepare_court_hearings(ch_raw, dataset="开庭公告与商标维权样本")
    ch_dual, ch_sum = analyze_court_hearings_tm(ch_clean, enterprise_name=enterprise, months=12, ref_date=ref)

    return _assemble_tm_lifecycle_report(
        enterprise=enterprise,
        profile=prof if isinstance(prof, Mapping) and not is_error(prof) else {},
        stats=stats if isinstance(stats, Mapping) and not is_error(stats) else {},
        registered_rows=reg_rows,
        total_registered=total_reg,
        sampled_pages=sampled_pages,
        total_reg_pages=total_reg_pages,
        detail_drilldowns=detail_drilldowns,
        contested_rows=contested_clean if isinstance(contested_clean, list) else [],
        court_dual=ch_dual,
        court_summary=ch_sum,
        hygiene_audits=[reg_aud, cont_aud, ch_aud],
        pagination_sources={"已注册商标分层样本": reg_payload, "开庭公告样本": ch_clean},
        dry_run=False,
        ref_date=ref,
    )


def build_tm_lifecycle_dry_run_payload(raw_enterprise: str, *, ref_date: Optional[dt.date] = None) -> Dict[str, Any]:
    ref = ref_date or dt.date.today()
    ent = (raw_enterprise or "示例科技股份有限公司").strip()
    yrs = [str(ref.year - 9 + k) for k in range(10)]
    prof = {
        "tmCount": 3600, "tmValidNumber": 2700, "tmInvalidNumber": 900, "tmNumberThisYear": 210,
        "tmTypeList": [f"{i}-{NICE_CLASSES[i]}" for i in range(1, 46)],
        "tmStatusStat": {"商标已注册": 2400, "等待实质审查": 220, "初审公告": 80, "撤销/无效宣告申请审查中": 45, "驳回复审中": 110, "商标异议中": 12, "商标无效": 733},
    }
    stats = {
        "tmAppTimeStat": [{"year": y, "count": 220 + k * 25} for k, y in enumerate(yrs)],
        "tmRegTimeStat": [{"year": y, "count": 190 + k * 20} for k, y in enumerate(yrs)],
        "tmTypeStats": [{"tmName": "9-科学仪器", "count": 1400}, {"tmName": "42-设计研究", "count": 620}, {"tmName": "其他", "count": 1580}],
    }
    reg_rows = [
        {"_id": "d1", "tmName": "示例核心标", "tmRegNum": "10010001", "tmSingleInternationalClass": "9-科学仪器", "tmStatus": "商标已注册", "tmApplicationTime": "2014-05-10", "tmRegTime": "2015-08-14", "tmSpecialBeginDate": "2015-08-14", "tmSpecialEndDate": (ref - dt.timedelta(days=120)).isoformat(), "tmAgentName": "示例知识产权代理有限公司", "tmServiceContents": [{"detail": "计算机软件", "similarGroup": "0901"}]},
        {"_id": "d2", "tmName": "示例智联", "tmRegNum": "10010002", "tmSingleInternationalClass": "42-设计研究", "tmStatus": "商标已注册", "tmApplicationTime": "2016-03-18", "tmRegTime": "2017-04-20", "tmSpecialBeginDate": "2017-04-20", "tmSpecialEndDate": (ref + dt.timedelta(days=135)).isoformat(), "tmAgentName": "示例知识产权代理有限公司", "tmServiceContents": [{"detail": "云计算服务", "similarGroup": "4220"}]},
        {"_id": "d3", "tmName": "示例鸿翼", "tmRegNum": "10010003", "tmSingleInternationalClass": "35-广告销售", "tmStatus": "商标已注册", "tmApplicationTime": "2017-06-11", "tmRegTime": "2018-07-05", "tmSpecialBeginDate": "2018-07-05", "tmSpecialEndDate": (ref + dt.timedelta(days=520)).isoformat(), "tmAgentName": "示例商标事务所", "tmServiceContents": [{"detail": "替他人推销", "similarGroup": "3503"}]},
        {"_id": "d4", "tmName": "示例星河", "tmRegNum": "10010004", "tmSingleInternationalClass": "9-科学仪器", "tmStatus": "商标已注册", "tmApplicationTime": "2023-01-12", "tmRegTime": "2024-02-01", "tmSpecialBeginDate": "2024-02-01", "tmSpecialEndDate": (ref + dt.timedelta(days=2600)).isoformat(), "tmAgentName": "示例知识产权代理有限公司", "tmServiceContents": [{"detail": "智能硬件", "similarGroup": "0907"}]},
    ]
    cont_rows = [
        {"tmName": "示例轻云", "tmRegNum": "20020001", "tmSingleInternationalClass": "42-设计研究", "tmApplicationTime": "2020-04-08", "tmStatus": "撤销/无效宣告申请审查中", "tmAgentName": "示例知识产权代理有限公司"},
        {"tmName": "示例超感", "tmRegNum": "20020002", "tmSingleInternationalClass": "9-科学仪器", "tmApplicationTime": (ref - dt.timedelta(days=150)).isoformat(), "tmStatus": "驳回复审中", "tmAgentName": "示例商标事务所"},
    ]
    base_recs = [compute_renewal_record(r, ref_date=ref) for r in reg_rows[:2]]
    details = [
        _parse_detail_drilldown(
            {
                "tmName": b["商标名称"], "tmRegNum": b["注册号"], "tmInternationalClass": [b["国际分类"]],
                "tmStatusValue": "商标已注册", "tmSpecialBeginDate": b["专有权起算日"], "tmSpecialEndDate": b["续展届满日"],
                "tmAgentName": b["代理机构"], "tmServiceContents": [{"detail": "计算机软件", "similarGroup": "0901"}],
                "tmProcedure": [{"procedureDate": "2022-03-10", "procedureBusinessName": "商标续展", "procedureSegmentName": "核准通知打印发送", "procedureConclusion": "结束"}],
                "tmNoticeList": [{"noticeTime": "2022-03-13", "noticeNo": "第1783期", "noticeType": "注册商标续展公告"}],
            },
            b,
        )
        for b in base_recs
    ]
    ch_raw = {
        "total": 260,
        "resultList": [
            {"caseId": "lc1", "caseReason": "侵害商标权纠纷", "publishUnit": "上海市静安区人民法院", "relatedCaseNumber": f"({ref.year})沪0106民初101号", "publishDate": (ref - dt.timedelta(days=20)).isoformat(), "caseRelatedPerson": [{"name": "示例电商行"}]},
            {"caseId": "lc2", "caseReason": "不正当竞争纠纷", "publishUnit": "广东省深圳市福田区人民法院", "relatedCaseNumber": f"({ref.year - 1})粤0304民初202号", "publishDate": (ref - dt.timedelta(days=440)).isoformat(), "caseRelatedPerson": [{"name": "示例电子厂"}]},
        ],
    }
    ch_dual, ch_sum = analyze_court_hearings_tm(ch_raw, enterprise_name=ent, months=12, ref_date=ref)
    _, aud = clean_tm_payload(reg_rows, dataset="已注册商标样例")
    return _assemble_tm_lifecycle_report(
        enterprise=ent,
        profile=prof,
        stats=stats,
        registered_rows=reg_rows,
        total_registered=2400,
        sampled_pages=[1],
        total_reg_pages=1,
        detail_drilldowns=details,
        contested_rows=cont_rows,
        court_dual=ch_dual,
        court_summary=ch_sum,
        hygiene_audits=[aud],
        pagination_sources={},
        dry_run=True,
        ref_date=ref,
    )
