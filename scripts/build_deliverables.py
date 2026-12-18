#!/usr/bin/env python3
"""V3 Step 2 — Compile data.json (+ optional ai_insights.json) into final deliverables.

Final V3 deliverables for ALL 4 scenarios of `trademark-skill`
(`enterprise`, `brand_conflict`, `compare`, `lifecycle`):
  1. Institutional Editable Word Report (.docx) with 2x Retina ECharts PNGs & colored 「数据洞察」
  2. Clean structured data.json
Retired formats (.html / .xlsx / .md / .pdf / .pptx) are NOT produced and stale copies are purged.
`--pdf` is retained as a harmless CLI compatibility no-op.
Automatically executes `verify_gate.py` at completion.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import pathlib
import re
import sys
from typing import Any, Dict, List, Mapping, Optional

from common import json_dumps, print_json
from v2_visual_kit import sanitize_scope_copy
from verify_gate import verify_directory


_RETIRED_GLOBS = ("*.html", "*.xlsx", "*.md", "*.pdf", "*.pptx")


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name or "").strip()).strip("_")
    return (cleaned or "企业分析")[:40]


def _purge_retired_files(out_dir: pathlib.Path) -> None:
    for pat in _RETIRED_GLOBS:
        for stale in out_dir.glob(pat):
            if stale.is_file():
                stale.unlink()


def _merge_ai_insights(payload: Dict[str, Any], insights: Mapping[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(payload)
    if isinstance(insights, Mapping) and isinstance(insights.get("data_insights"), list) and insights.get("data_insights"):
        out["data_insights"] = list(insights["data_insights"])
        out["data_insights_source"] = "ai_override"
    ds = out.setdefault("data_source", {})
    exec_hl = insights.get("executive_highlights")
    if isinstance(exec_hl, list) and exec_hl:
        out["executive_highlights"] = [dict(c) for c in exec_hl if isinstance(c, Mapping) and c.get("body")][:4]
    if isinstance(insights.get("executive_summary"), list) and insights["executive_summary"]:
        out["executive_summary"] = [str(x) for x in insights["executive_summary"] if str(x).strip()]
    if isinstance(insights.get("insights"), list) and insights["insights"]:
        out["insights"] = [dict(x) for x in insights["insights"] if isinstance(x, Mapping)]
    if insights.get("summary"):
        out["summary"] = str(insights["summary"])
    ds["ai_insights_applied"] = True
    ds["ai_insights_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    return out


_REPORT_COPY_FIELDS = ("title", "banner", "abstract", "summary", "executive_summary", "executive_highlights", "insights", "synthesized_conclusions", "data_insights", "verdict", "metrics", "caliber",)
_REPORT_COPY_MODELS = ("tm_compare", "tm_lifecycle", "tm_forensics", "litigation_compare", "litigation_audit", "tm_matrix",)
_REPORT_MODEL_COPY_FIELDS = ("title", "headline", "heading", "layer", "summary_line", "brief", "hint", "subject", "label", "tag", "interpretation", "body", "subtitle", "banner_note", "dimension", "feature", "evidence", "action", "scope_note", "limit", "methodology", "basis", "summary", "description", "核验维度", "核查结果",)
_PREVIOUS_REPORT_WORDING = {
    "以精准捕获 2026–2028 续展高峰批次": "，重点查看2026–2028年届满记录",
    "重点临期商标全流程审查与续展轨迹穿透": "重点临期商标的审查及续展公告",
    "完成全流程节点穿透": "核查审查及续展公告",
    "单标穿透覆盖": "本次查阅审查及公告记录涉及",
    "研判主题": "核查事项",
    "将参与对标企业的头部高密度类别交集标为「双方重兵对垒类」，将单企重兵布局的特色类别标为「主战场核心类」，直观呈现攻防焦点。": "对比各企业按商标件数列出的前五类别，区分两家或以上企业共同入列的类别与仅一家入列的类别。",
    "建议针对重兵对垒类别（如第9类科学仪器、第42类设计研究）强化近似监控与异议预警，巩固核心类目护城河。": "建议对多家企业共同列入前五的类别持续查阅新申请，关注近似商标及异议公告。",
    "双方均实现高广度全类防御，重兵主战场呈现鲜明产业分化": "尼斯类别共同覆盖与各企业件数较多的类别",
    "45 类尼斯防线攻防缺口与近12月子品牌上新雷达": "尼斯分类覆盖与近12个月新申请",
    "45 类尼斯国际分类防线矩阵与攻防缺口分析": "45类尼斯分类覆盖与缺项",
    "直观比较双方近期商标侵权攻防密度与历史存量": "比较各企业近期开庭记录和历史记录数量",
    "商标侵权/不正当竞争开庭核查（时效双轨）": "商标侵权与不正当竞争的近期开庭及历史记录",
    "商标侵权与不正当竞争涉诉时效双轨对比": "近期及历史商标侵权与不正当竞争案件",
    "直接硬报遭遇异议与驳回的概率显著升高": "提交前宜复核重叠类别及商品服务群组",
    "45类尼斯防线重兵交集与主战场分化": "各企业商标前五类别的重合与差异",
    "商标侵权维权开庭与时效双轨审计": "商标侵权案件开庭记录",
    "商标侵权维权强度与时效双轨": "近期及历史商标侵权案件",
    "当前风险 · 历史风险双轨": "近期及历史案件",
    "重兵对垒类与主战场核心类": "共同及各企业的前五类别",
    "45类矩阵 · 攻防分域": "尼斯分类覆盖",
    "多企涉诉维权时效双轨研判": "各企业近期及历史案件",
    "按案号与公告日双轨切分": "按案号年份及公告日期分组",
    "侵权隔离 · 时效双轨": "侵权案件按期统计",
    "45类防线与攻防格局": "45类商标覆盖情况",
    "商标侵权涉诉时效双轨": "近期及历史商标侵权案件",
    "商标侵权开庭时效双轨": "近期及历史商标侵权开庭记录",
    "商标侵权维权时效双轨": "近期及历史商标侵权案件",
    "风险时效双轨综合研判": "近期及历史案件",
    "涉诉维权时效双轨研判": "近期及历史案件",
    "前五大重兵核心类目": "商标件数最多的五类",
    "前 5 大重兵类别": "件数最多的前五类",
    "续展倒计时四级分层": "按有效期划分四个续展优先级",
    "单标全流程节点穿透": "单件商标的审查及公告记录",
    "国际分类攻防缺口": "国际分类覆盖缺项",
    "历史年份双轨切分": "较早年份分组",
    "核心重兵尼斯分类": "件数较多的尼斯分类",
    "主要重兵尼斯分类": "商标件数较多的尼斯分类",
    "高频维权管辖法院": "开庭记录较多的法院",
    "双方重兵对垒类：": "两家或以上企业共同列入前五：",
    "主战场核心类：": "件数较多的类别：",
    "前三大重兵类目": "件数最多的三个类别",
    "主营核心重兵类": "商标件数较多的类别",
    "重兵交集类为": "共同列入前五的类别为",
    "侵权涉诉双轨": "侵权案件时间分布",
    "侵权开庭双轨": "侵权开庭记录",
    "攻防格局标签": "类别覆盖情况",
    "时效双轨切分": "时间分组",
    "主战场区域": "开庭公告较集中的地区",
    "核心重兵类": "件数较多的类别",
    "僵尸阻断标": "已注册且可能长期未使用的商标",
    "重兵对垒类": "共同列入前五的类别",
    "攻防格局": "类别覆盖情况",
    "全类防御": "全部类别覆盖",
}


def _scrub_user_copy(obj: Any, *, key: str = "", editorial: bool = False, model_copy: bool = False) -> Any:
    if key in (
        "mcp_server", "mcp_servers", "server", "server_name", "server_dir",
        "tool", "tools", "analysis_mode", "scenario_mode", "keywordType",
        "schema_version", "report_type", "domain", "kind", "path", "url",
        "tm_id", "caseId", "product_id", "tmRegNum", "relatedCaseNumber",
    ):
        return obj
    if key == "products" and isinstance(obj, list):
        return [_scrub_user_copy(x, key=key, editorial=editorial, model_copy=model_copy) for x in obj]
    if isinstance(obj, str):
        if editorial or (model_copy and key in _REPORT_MODEL_COPY_FIELDS):
            for previous, current in _PREVIOUS_REPORT_WORDING.items():
                obj = obj.replace(previous, current)
        return sanitize_scope_copy(obj)
    if isinstance(obj, list):
        return [_scrub_user_copy(x, key=key, editorial=editorial, model_copy=model_copy) for x in obj]
    if isinstance(obj, dict):
        return {
            k: _scrub_user_copy(
                v,
                key=str(k),
                editorial=editorial or (not key and k in _REPORT_COPY_FIELDS),
                model_copy=model_copy or (key == "core_analysis" and k in (*_REPORT_COPY_MODELS, "sections")),
            )
            for k, v in obj.items()
        }
    return obj


def _clean_v2_bundle(payload: Mapping[str, Any]) -> Dict[str, Any]:
    out = _scrub_user_copy(copy.deepcopy(dict(payload)))
    out["schema_version"] = "v3"
    ds = out.setdefault("data_source", {})
    ds.pop("semantic_review", None)
    for k in ("abstract", "summary"):
        if out.get(k):
            out[k] = sanitize_scope_copy(out[k])
    if isinstance(out.get("executive_summary"), list):
        out["executive_summary"] = [sanitize_scope_copy(x) for x in out["executive_summary"]]
    if isinstance(out.get("caliber"), dict) and out["caliber"].get("limit"):
        out["caliber"]["limit"] = sanitize_scope_copy(out["caliber"]["limit"])
    return out


def _refresh_enterprise_forensics_if_stale(bundle: Dict[str, Any]) -> None:
    """Repair stale enterprise missing_defense_classes when tm_matrix confirms those classes are covered."""
    from tm_scenarios import resolve_scenario_mode
    if resolve_scenario_mode(bundle) != "enterprise":
        return
    core = bundle.get("core_analysis")
    if not isinstance(core, dict):
        return
    ds = bundle.get("data_source") or {}
    if "tm_matrix" not in core:
        from tm_matrix_model import build_tm_matrix_model
        core["tm_matrix"] = build_tm_matrix_model(bundle, dry_run=bool(ds.get("dry_run")))
    tm_mat = core.get("tm_matrix") if isinstance(core.get("tm_matrix"), Mapping) else {}
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    missing = list(forensics.get("missing_defense_classes") or [])
    if not missing:
        return
    covered_nos = {
        int(c["class_no"])
        for c in (tm_mat.get("matrix_45") or [])
        if isinstance(c, Mapping) and c.get("covered") and c.get("class_no")
    }
    stale = False
    for m_txt in missing:
        mt = re.search(r"第\s*(\d{1,2})\s*类", str(m_txt))
        if mt and int(mt.group(1)) in covered_nos:
            stale = True
            break
    if not stale:
        return
    from tm_forensics import analyze_tm_forensics
    from tm_conclusions import synthesize_tm_conclusions
    core["tm_forensics"] = analyze_tm_forensics(
        core,
        deep_probe_enabled=bool(forensics.get("deep_probe_enabled", True)),
        extended_enabled=bool(forensics.get("extended_enabled", True)),
    )
    bundle["insights"] = [
        ins for ins in (bundle.get("insights") or [])
        if isinstance(ins, Mapping) and "防御缺口" not in str(ins.get("feature") or "") and "核心防御商标类别缺口" not in str(ins.get("feature") or "")
    ]
    bundle["executive_summary"] = []
    synthesize_tm_conclusions(bundle)
    if bundle.get("data_insights_source") != "ai_override":
        bundle.pop("data_insights", None)


def compile_deliverables(
    payload: Mapping[str, Any],
    output_dir: pathlib.Path,
    *,
    ai_insights: Optional[Mapping[str, Any]] = None,
    emit_pdf: bool = False,
) -> Dict[str, Any]:
    _ = emit_pdf  # Retained as harmless CLI compatibility no-op under V3 (Word + data.json only)
    _ndg_dir = str(pathlib.Path(__file__).resolve().parent)
    if _ndg_dir not in sys.path:
        sys.path.insert(0, _ndg_dir)
    from no_data_guard import abort_if_no_data as _abort_if_no_data
    _abort_if_no_data(payload, domain_slug="trademark-skill", domain_label="商标矩阵与品牌保护")
    out_dir = pathlib.Path(output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    _purge_retired_files(out_dir)

    bundle = _clean_v2_bundle(payload)
    _refresh_enterprise_forensics_if_stale(bundle)
    if isinstance(ai_insights, Mapping) and ai_insights:
        bundle = _merge_ai_insights(bundle, _scrub_user_copy(ai_insights))

    from report_evidence import enrich_report
    enrich_report(bundle, "trademark")

    from data_insights_engine import build_data_insights as _build_di
    bundle["data_insights"] = _build_di(bundle)

    import compose_report as _domain_entry
    raw_delivs = list(_domain_entry.generate_deliverables(bundle, out_dir) or [])
    deliverables = [
        d for d in raw_delivs
        if isinstance(d, Mapping) and str(d.get("kind") or "") == "docx" and pathlib.Path(str(d.get("path") or "")).is_file()
    ]

    # Ensure zero retired files remain on disk
    _purge_retired_files(out_dir)

    # Apply institutional Word flow: colored one-sentence 「数据洞察」 at top, strictly 口径与边界 + 术语注释 at bottom
    from report_layout_flow import apply_institutional_docx_flow as _apply_docx_flow
    for _dx_p in sorted(p for p in out_dir.glob("*.docx") if p.is_file() and not p.name.startswith("~$")):
        _apply_docx_flow(_dx_p, bundle)

    data_path = out_dir / "data.json"
    deliverables.append({"kind": "data_json", "title": "结构化分析数据包", "path": str(data_path)})
    bundle["deliverables"] = deliverables
    data_path.write_text(json_dumps(bundle, pretty=True), encoding="utf-8")

    gate = verify_directory(out_dir)
    return {
        "ok": gate["ok"],
        "output_dir": str(out_dir),
        "ai_insights_applied": bool((bundle.get("data_source") or {}).get("ai_insights_applied")),
        "deliverables": deliverables,
        "verify_gate": gate,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="V3 Step 2: Compile data.json (+ optional ai_insights.json) into Word (.docx) + data.json.")
    parser.add_argument("--input", required=True, help="Input data.json path")
    parser.add_argument("--insights", help="Optional ai_insights.json from host AI agent")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--pdf", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    payload = json.loads(pathlib.Path(args.input).expanduser().resolve().read_text(encoding="utf-8"))
    ai_ins = json.loads(pathlib.Path(args.insights).expanduser().resolve().read_text(encoding="utf-8")) if args.insights else None
    res = compile_deliverables(payload, pathlib.Path(args.output_dir), ai_insights=ai_ins, emit_pdf=args.pdf)
    print_json(res)
    if not res["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
