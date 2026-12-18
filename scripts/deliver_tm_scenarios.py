#!/usr/bin/env python3
"""Bespoke V3 institutional Word (.docx) deliverables across all 4 trademark scenarios.

Supports all four trademark-skill modes (`enterprise`, `brand_conflict`, `compare`, `lifecycle`),
rendering offline ECharts SSR SVGs strictly in memory and rasterizing them to crisp 2x Retina PNGs
embedded in editable Word (.docx) reports — zero stray .html/.xlsx/.md/.pdf files on disk.
"""
from __future__ import annotations

from collections import Counter
import datetime as dt
import html as _html
import io
import json
import math
import pathlib
import re
import unicodedata
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import docx
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import risk_time_split as rts
from static_charts import embed_static_charts
from tm_matrix_model import NICE_CLASSES, build_tm_matrix_model
from tm_scenarios import _add_years_safe, _parse_iso_date, get_scenario_meta, hearing_disclosure, resolve_scenario_mode
from v2_visual_kit import (
    V2_ENHANCE_CSS,
    _extract_caliber,
    _extract_exec_cards,
    _extract_hygiene_summary,
    highlight_conclusion_html,
    highlight_conclusion_markdown,
    sanitize_scope_copy,
)

# --------------------------------------------------------------------------- #
# Glossaries & Shared Helpers
# --------------------------------------------------------------------------- #

_SCENARIO_GLOSSARY: Dict[str, List[Tuple[str, str]]] = {
    "enterprise": [
        ("45 类尼斯国际分类矩阵", "国际通用商品（1–34 类）与服务（35–45 类）商标分类体系；全类覆盖用于核心主品牌跨类防御与防范恶意抢注。"),
        ("有效商标率与无效结构", "有效商标数及无效商标数占商标总量的比例，反映企业历史命名显著性、官方审查通过质量及续展维护规范度。"),
        ("年度独立队列口径", "历年申请量与历年注册量分属不同审查批次，仅用于观察长期布局节奏与规模变化，不直接相除视为审批通过率。"),
        ("法定 10 年专有权与续展窗口", "依据《商标法》第 39–40 条，注册商标有效期为 10 年；期满前 12 个月为法定续展申请期，期满后 6 个月为法定宽展期。"),
        ("核心防御类别缺口", "对照企业主营品类与通用高发防御类（第 9 类软件电子、第 35 类广告销售、第 42 类科技研发、第 7 类机械设备、第 41 类文娱培训），定位未覆盖盲区。"),
        ("近期及历史商标侵权开庭记录", "从公开开庭公告中精准隔离「侵害商标权纠纷」「不正当竞争纠纷」等核心案由，按近 12 个月/当年案号与历史年份切分活跃维权态势。"),
    ],
    "brand_conflict": [
        ("综合冲突风险评级", "以检索命中的在先有效同名/近似商标与在审异议数量为核心依据：存在有效精确同名或有效近似 ≥3 件判为高冲突风险，1–2 件有效或在审判为中冲突风险。"),
        ("有效阻断 vs 在审异议 vs 已无效", "「有效阻断」指已注册、初审公告或续展中的现行在先权利；「审查异议中」指实质审查、驳回复审或异议阶段；「已无效失效」指历史驳回、注销或撤销失效记录。"),
        ("四位类似群组号", "《类似商品和服务区分表》中用于判定商品/服务是否构成类似的细分组别编码（如 0901 软件、0912 电缆、4220 软件研发），同大类非重叠群组具备规避评估空间。"),
        ("在先权利人持标集中度", "统计在先近似商标的申请人分布与跨类覆盖广度；若头部权利人已形成多类防御矩阵，提交前宜复核重叠类别及商品服务群组。"),
        ("连续三年未使用撤销（撤三）", "依据《商标法》第 49 条，注册商标无正当理由连续三年不使用的，任何单位或个人可向商标局申请撤销，是清理已注册且可能长期未使用的商标的重要实务路径。"),
        ("初筛与代理所复核边界", "本报告基于字号检索与分类统计提供注册前初筛参考，正式递交前仍需核查同音近似、字形/图形要素近似、跨类类似群组及驰名商标保护范围。"),
    ],
    "compare": [
        ("45 类尼斯国际分类矩阵", "国际通用商品（1–34 类）与服务（35–45 类）商标分类体系；对比多企在全部 45 个类别中的覆盖广度与商标件数最多的五类。"),
        ("资产有效率与无效率", "有效商标数及无效商标数占商标总量的比例，反映企业历史命名显著性、审查通过质量及续展维护水平。"),
        ("共同及各企业的前五类别", "对比各企业按商标件数列出的前五类别，区分两家或以上企业共同入列的类别与仅一家入列的类别。"),
        ("年度独立队列口径", "十年申请量趋势与注册量趋势分属不同年度审查批次，仅用于观察长期注册节奏与体量对比，不直接相除视为审批通过率。"),
        ("近12个月新增商标", "汇总对标企业近一年内进入商标申请中、初审公告、实质审查及驳回复审阶段的新增商标，按申请日期及类别列示。"),
        ("近期及历史商标侵权案件", "基于公开开庭公告精准隔离「侵害商标权纠纷」「不正当竞争纠纷」等核心案由，并按案号年份与公告日期切分当年/近期与历史年份。"),
    ],
    "lifecycle": [
        ("法定 10 年专有权与续展窗口", "依据《商标法》第 39–40 条，注册商标有效期为 10 年；期满前 12 个月为法定续展申请期，期满后 6 个月为法定宽展期。"),
        ("按有效期划分四个续展优先级", "以审计基准日对照专有权届满日，划分「已届满/超期」「1年内急需续展」「2年内续展预警」「安全在期(>2年)」四个管理优先级。"),
        ("首页 + 续展尾页分层抽样", "针对超大规模商标库，优先覆盖首页样本与历史 9–11 年前对应续展高峰尾页，在可控核查预算内精准识别 2026–2028 届满高峰批次。"),
        ("单件商标的审查及公告记录", "对高优先级临期或争议商标调取完整官方审查流程（tmProcedure）与官方公告期次（tmNoticeList），核实续展公告与代理机构变更轨迹。"),
        ("撤三 / 无效宣告与驳回复审", "「撤销/无效宣告申请审查中」多涉满三年未使用撤销（撤三）或第三方挑战，「驳回复审中」反映近期近似或显著性驳回，需留存商业使用证据。"),
        ("近期及历史商标侵权开庭记录", "从企业公开开庭公告中精准剥离涉商标权/不正当竞争案件，按近 12 个月/当年案号与历史年份分层统计，识别开庭记录较多的法院。"),
    ],
}

_CN_NUMS = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]


def _class_comparison_label(value: Any) -> str:
    text = str(value or "")
    return (
        text.replace("双方重兵对垒类", "两家或以上企业共同列入前五")
        .replace("主战场核心类", "列入前五")
        .replace("（重兵核心）", "（前五类别）")
        .replace("全员防御覆盖", "各企业均覆盖")
        .replace("差异防御缺口", "部分企业未覆盖")
        .replace("均未布局", "各企业均未覆盖")
    )


_NAVY = "0B3768"
_COVER_BG = "0B2545"
_ACCENT = "0369A1"
_MUTED = "64748B"
_INK = "0F172A"
_RISK = "B91C1C"
_WARN = "B45309"
_UP = "047857"
_ZEBRA = "F8FBFF"
_LIGHT_BG = "E8F1FA"

_XL_NAVY = PatternFill("solid", fgColor="FF0B3768")
_XL_WHITE = PatternFill("solid", fgColor="FFFFFFFF")
_XL_ZEBRA = PatternFill("solid", fgColor="FFF8FBFF")
_XL_GREEN = PatternFill("solid", fgColor="FFDCFCE7")
_XL_RED = PatternFill("solid", fgColor="FFFEE2E2")
_XL_AMBER = PatternFill("solid", fgColor="FFFEF3C7")
_XL_BLUE = PatternFill("solid", fgColor="FFE0F2FE")

_XL_HFONT = Font(name="PingFang SC", size=10, bold=True, color="FFFFFFFF")
_XL_TFONT = Font(name="PingFang SC", size=13, bold=True, color="FF0B3768")
_XL_SFONT = Font(name="PingFang SC", size=11, bold=True, color="FF0B3768")
_XL_BFONT = Font(name="PingFang SC", size=10, color="FF1E293B")
_XL_BOLDFONT = Font(name="PingFang SC", size=10, bold=True, color="FF0F172A")
_XL_MFONT = Font(name="PingFang SC", size=9, color="FF64748B")
_XL_GFONT = Font(name="PingFang SC", size=10, bold=True, color="FF166534")
_XL_RFONT = Font(name="PingFang SC", size=10, bold=True, color="FF991B1B")
_XL_AFONT = Font(name="PingFang SC", size=10, bold=True, color="FF92400E")
_XL_THIN = Side(style="thin", color="FFCBD5E1")
_XL_BORDER = Border(left=_XL_THIN, right=_XL_THIN, top=_XL_THIN, bottom=_XL_THIN)


def _esc(val: Any) -> str:
    return _html.escape(str(val if val is not None else "-"), quote=True)


def _clean_text(val: Any, default: str = "-") -> str:
    if val in (None, "", [], {}):
        return default
    if isinstance(val, (list, tuple)):
        parts = [str(x).strip() for x in val if x not in (None, "", [], {})]
        txt = "、".join(parts)
    else:
        txt = str(val)
    txt = sanitize_scope_copy(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt or default


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name or "").strip()).strip("_")
    return (cleaned or "商标分析")[:42]


def _chart_card(title: str, subtitle: str, spec: Mapping[str, Any]) -> str:
    spec_json = _html.escape(json.dumps(spec, ensure_ascii=False), quote=True)
    sub = f'<div class="chart-sub">{_esc(subtitle)}</div>' if subtitle else ""
    return (
        '<div class="chart-card">'
        f'<div class="panel-title"><span>{_esc(title)}</span><span class="v2-badge">矢量图表</span></div>'
        f'{sub}'
        f'<div class="chart-canvas" data-chart="{_esc(spec.get("type", "bar"))}" data-spec="{spec_json}"></div>'
        '</div>'
    )


def _sec_head(num: str, title: str, subtitle: str, badge: str) -> str:
    return (
        '<div class="bv-sec-head"><div>'
        f'<div class="bv-sec-title-row"><span class="bv-sec-num">{_esc(num)}</span><h2 class="bv-sec-h2">{_esc(title)}</h2></div>'
        f'<p class="bv-sec-sub">{_esc(subtitle)}</p>'
        f'</div><span class="v2-badge">{_esc(badge)}</span></div>'
    )


def _render_caliber_section(payload: Mapping[str, Any], sec_num: str = "01") -> str:
    cal = _extract_caliber(payload)
    attn_cards = "".join(
        f'<div class="bv-attn-item"><span class="bv-attn-num">{i:02d}</span><span>{highlight_conclusion_html(pt)}</span></div>'
        for i, pt in enumerate(cal["attention_points"], start=1)
    )
    return (
        '<section class="v2-sec" id="v2-caliber">'
        + _sec_head(sec_num, "口径与边界", "明确本次专项分析的数据范围、公开参考依据以及阅读与使用边界。", "数据范围 · 参考依据 · 注意事项")
        + '<div class="bv-bento-caliber">'
        + '<div class="bv-cal-top">'
        + f'<div class="bv-cal-box"><div class="bv-cal-k">数据范围</div><div class="bv-cal-v">{highlight_conclusion_html(cal["data_scope"])}</div></div>'
        + f'<div class="bv-cal-box ref"><div class="bv-cal-k">参考依据</div><div class="bv-cal-v">{highlight_conclusion_html(cal["reference_basis"])}</div></div>'
        + '</div>'
        + f'<div class="bv-cal-attn"><div class="bv-cal-k">需要注意的点</div><div class="bv-attn-grid">{attn_cards}</div></div>'
        + '</div></section>'
    )


def _render_hygiene_section(payload: Mapping[str, Any], sec_num: str = "02") -> str:
    hyg = _extract_hygiene_summary(payload)
    funnel_html = (
        '<div class="bv-funnel">'
        f'<div class="bv-fcard"><div class="bv-flbl">原始采集记录</div><div class="bv-fval">{hyg["raw_count"]} 条</div></div>'
        f'<div class="bv-fcard ok"><div class="bv-flbl">清洗有效可用</div><div class="bv-fval">{hyg["clean_count"]} 条</div></div>'
        f'<div class="bv-fcard info"><div class="bv-flbl">去重归并拦截</div><div class="bv-fval">{hyg["dedup_removed"]} 条</div></div>'
        f'<div class="bv-fcard warn"><div class="bv-flbl">校准/标记异常</div><div class="bv-fval">{hyg["anomaly_count"]} 处</div></div>'
        '</div>'
    ) if (hyg["raw_count"] or hyg["clean_count"]) else ""
    issue_cards = "".join(
        '<article class="bv-issue-card">'
        f'<div class="bv-issue-head"><span class="bv-issue-title">{_esc(it.get("问题类型") or "数据核查")}</span><span class="bv-issue-badge">已核查处理</span></div>'
        f'<div class="bv-issue-find"><strong>发现情况：</strong>{highlight_conclusion_html(it.get("发现情况") or "-")}</div>'
        f'<div class="bv-issue-fix"><strong>处理方式：</strong>{highlight_conclusion_html(it.get("处理方式") or "-")}</div>'
        '</article>'
        for it in hyg["findings"]
    )
    return (
        '<section class="v2-sec" id="v2-issues">'
        + _sec_head(sec_num, "数据问题发现以及处理方式", hyg["summary_text"], "透明披露 · 自动净化")
        + f'{funnel_html}<div class="bv-issue-grid">{issue_cards}</div>'
        + '</section>'
    )


def _render_glossary_section(mode: str, target: str, gen_at: str, cover_tag: str) -> str:
    items = _SCENARIO_GLOSSARY.get(mode, _SCENARIO_GLOSSARY["compare"])
    gloss_html = "".join(
        f'<div class="bv-gloss-item"><div class="bv-gloss-term">{_esc(term)}</div><div class="bv-gloss-def">{_esc(defn)}</div></div>'
        for term, defn in items
    )
    return (
        '<section class="v2-sec" id="v2-glossary">'
        + _sec_head("注释", "指标口径与专业术语注释", "对本报告涉及的专业统计口径、法定续展规则与取证逻辑作统一解释。", "阅读说明与术语表")
        + f'<div class="bv-gloss-grid">{gloss_html}</div>'
        + '</section>'
        + f'<footer class="v2-print-footer">{_esc(target)} · {_esc(cover_tag)}（A4 打印视图） · 生成日期 {_esc(gen_at[:10])}</footer>'
    )


def _render_exec_strip(payload: Mapping[str, Any], label: str) -> str:
    ds = payload.get("data_source") or {}
    gen_at = str(ds.get("generated_at") or "")[:10] or "-"
    cards = _extract_exec_cards(payload)
    ec_html = "".join(
        f'<article class="exec-card tone-{_esc(c["tone"])}">'
        f'<div class="exec-head"><span class="exec-tag">{_esc(c["tag"])}</span><strong class="exec-title">{_esc(c["title"])}</strong></div>'
        f'<div class="exec-body">{highlight_conclusion_html(c["body"])}</div>'
        '</article>'
        for c in cards[:4]
    )
    return (
        '<section class="exec-strip" id="v2-exec">'
        '<div class="exec-strip-head">'
        f'<span class="exec-strip-pill">{_esc(label)}</span>'
        f'<span class="exec-strip-meta">数据生成日期：{_esc(gen_at)} ｜ 公开登记与司法开庭交叉建模</span>'
        '</div>'
        f'<div class="exec-grid">{ec_html}</div>'
        '</section>'
    )


_SCENARIO_EXTRA_CSS = """
:root{--bg:#f4f7fb;--card:#ffffff;--ink:#0f172a;--muted:#475569;--navy:#0b3768;--accent:#0284c7;--border:#dbe3ef;--badge:#e8f1fa;--badge-fg:#0b3768;}
body.theme-dark{--bg:#0b1220;--card:#111a2e;--ink:#e2e8f0;--muted:#94a3b8;--navy:#1e3a5f;--accent:#38bdf8;--border:#24324d;--badge:#1b2c48;--badge-fg:#93c5fd;}
*{box-sizing:border-box;}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;line-height:1.56;}
.topbar{background:linear-gradient(120deg,#0b2545 0%,#0b3768 62%,#0f4c81 100%);color:#fff;padding:20px 28px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;}
.topbar h1{margin:0;font-size:21px;letter-spacing:.2px;}
.topbar .sub{font-size:12px;opacity:.88;margin-top:5px;}
.topbar .pill{display:inline-block;padding:2px 10px;border-radius:999px;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.28);font-size:11px;font-weight:700;margin-bottom:6px;}
.actions{display:flex;gap:8px;flex-wrap:wrap;}
.btn{border:1px solid rgba(255,255,255,.34);background:rgba(255,255,255,.12);color:#fff;padding:6px 12px;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;}
.btn:hover{background:rgba(255,255,255,.22);}
.wrap{max-width:1340px;margin:0 auto;padding:18px 20px 30px;display:flex;flex-direction:column;gap:16px;}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;}
.kpi{background:var(--card);border:1px solid var(--border);border-top:3px solid var(--navy);border-radius:10px;padding:13px 15px;box-shadow:0 2px 8px rgba(15,23,42,.04);}
.kl{font-size:12px;color:var(--muted);font-weight:600;}
.kv{font-size:22px;font-weight:800;color:var(--navy);margin:4px 0;font-variant-numeric:tabular-nums;}
body.theme-dark .kv{color:var(--accent);}
.kh{font-size:11.5px;color:var(--muted);line-height:1.45;}
.chart-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:15px;}
.chart-card{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:14px;}
.panel-title{font-weight:800;color:var(--navy);font-size:13.5px;margin-bottom:8px;padding-bottom:6px;border-bottom:1.5px solid var(--border);display:flex;justify-content:space-between;align-items:center;gap:8px;}
body.theme-dark .panel-title{color:var(--accent);}
.chart-sub{font-size:11.5px;color:var(--muted);margin:-4px 0 8px;}
.chart-canvas{width:100%;height:300px;}
.stat-strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px;margin-bottom:12px;}
.stat-box{background:var(--bg);border:1px solid var(--border);border-left:4px solid #0b3768;border-radius:9px;padding:10px 12px;}
.stat-box.red{border-left-color:#dc2626;background:#fff5f5;}
.stat-box.amber{border-left-color:#d97706;background:#fffbeb;}
.stat-box.blue{border-left-color:#0284c7;background:#f0f9ff;}
.stat-box.green{border-left-color:#16a34a;background:#f0fdf4;}
body.theme-dark .stat-box.red{background:#311218;}
body.theme-dark .stat-box.amber{background:#2d210d;}
body.theme-dark .stat-box.blue{background:#0f2438;}
body.theme-dark .stat-box.green{background:#0f281c;}
.stat-box .sl{font-size:11.5px;color:var(--muted);font-weight:700;}
.stat-box .sv{font-size:20px;font-weight:800;color:var(--ink);margin:2px 0;}
.stat-box .sh{font-size:11px;color:var(--muted);}
.filter-bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px;}
.filter-bar input,.filter-bar select{padding:6px 10px;border:1px solid var(--border);border-radius:6px;background:var(--card);color:var(--ink);font-size:12.5px;}
.filter-bar .btn-sm{padding:6px 12px;border-radius:6px;border:1px solid var(--border);background:var(--badge);color:var(--badge-fg);font-size:12px;font-weight:700;cursor:pointer;}
.tbl-wrap{overflow-x:auto;}
table{width:100%;border-collapse:collapse;font-size:12.2px;}
th{background:var(--navy);color:#fff;text-align:left;padding:8px 9px;font-weight:700;white-space:nowrap;}
td{padding:7px 9px;border-bottom:1px solid var(--border);vertical-align:top;}
tr:nth-child(even) td{background:rgba(15,58,110,.025);}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--badge);color:var(--badge-fg);font-size:11px;font-weight:700;white-space:nowrap;}
.b-red{background:#fee2e2;color:#b91c1c;}
.b-amber{background:#fef3c7;color:#92400e;}
.b-green{background:#dcfce7;color:#166534;}
.b-slate{background:#e2e8f0;color:#334155;}
.row-extra{display:none;}tr.row-extra[data-expanded="1"],tr.row-extra[data-open="1"]{display:table-row;}
.drill-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:12px;margin-top:10px;}
.drill-card{background:var(--bg);border:1px solid var(--border);border-radius:9px;padding:12px 14px;display:flex;flex-direction:column;gap:6px;}
.drill-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--border);padding-bottom:6px;}
.drill-meta{font-size:11.5px;color:var(--muted);}
.drill-steps{margin:4px 0 0;padding-left:16px;font-size:11.5px;color:var(--ink);line-height:1.5;}
.cls-cmp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(168px,1fr));gap:8px;margin-top:10px;}
.cls-cmp-cell{border-radius:8px;padding:8px 9px;border:1px solid var(--border);font-size:11px;background:var(--bg);}
.cls-cmp-battle{background:#e0f2fe;border-color:#7dd3fc;color:#0c4a6e;}
.cls-cmp-lead{background:#dcfce7;border-color:#86efac;color:#14532d;}
.cls-cmp-gap{background:#fef3c7;border-color:#fcd34d;color:#78350f;}
body.theme-dark .cls-cmp-battle{background:#0f2a42;border-color:#38bdf8;color:#e0f2fe;}
body.theme-dark .cls-cmp-lead{background:#122e1f;border-color:#22c55e;color:#dcfce7;}
body.theme-dark .cls-cmp-gap{background:#33240d;border-color:#f59e0b;color:#fef3c7;}
@media print{
  .row-extra{display:table-row !important;}
  .btn-sm,.actions,.filter-bar{display:none !important;}
  .chart-grid{grid-template-columns:repeat(2,minmax(0,1fr)) !important;gap:10px !important;}
  .drill-grid{grid-template-columns:repeat(2,minmax(0,1fr)) !important;}
}
"""

_SCENARIO_JS = r"""
function filterTbl(inputId, bodyId, selId, selCol){
  var q = (document.getElementById(inputId) ? document.getElementById(inputId).value : '').trim().toLowerCase();
  var sv = (selId && document.getElementById(selId)) ? document.getElementById(selId).value : '';
  var tb = document.getElementById(bodyId);
  if(!tb) return;
  var active = !!(q || sv);
  var vis = 0;
  tb.querySelectorAll('tr').forEach(function(tr){
    var okQ = !q || tr.textContent.toLowerCase().indexOf(q) >= 0;
    var okS = true;
    if(sv && typeof selCol === 'number'){
      var td = tr.children[selCol];
      okS = td ? td.textContent.indexOf(sv) >= 0 : false;
    }
    var okFold = active || tr.getAttribute('data-open') === '1' || !tr.classList.contains('row-extra');
    var show = okQ && okS && okFold;
    tr.style.display = show ? 'table-row' : 'none';
    if(show) vis++;
  });
  var el = document.getElementById(bodyId + '_cnt');
  if(el) el.textContent = vis;
}
function toggleRows(bodyId, btn){
  var tb = document.getElementById(bodyId);
  if(!tb) return;
  var open = btn.getAttribute('data-open') !== '1';
  btn.setAttribute('data-open', open ? '1' : '0');
  tb.querySelectorAll('tr.row-extra').forEach(function(tr){
    tr.setAttribute('data-open', open ? '1' : '0');
    tr.style.display = open ? 'table-row' : 'none';
  });
  var tot = btn.getAttribute('data-total') || '';
  var lim = btn.getAttribute('data-limit') || '25';
  btn.textContent = open ? ('收起至前 ' + lim + ' 条') : ('展开全部 ' + tot + ' 条');
  var vis = 0;
  tb.querySelectorAll('tr').forEach(function(tr){ if(window.getComputedStyle(tr).display !== 'none') vis++; });
  var el = document.getElementById(bodyId + '_cnt');
  if(el) el.textContent = vis;
}
function exportTblCsv(tblId, fname){
  var tbl = document.getElementById(tblId);
  if(!tbl) return;
  var rows = [];
  tbl.querySelectorAll('tr').forEach(function(tr){
    var cols = [];
    tr.querySelectorAll('th,td').forEach(function(td){
      var t = (td.textContent || '').replace(/\s+/g, ' ').trim().replace(/"/g, '""');
      cols.push('"' + t + '"');
    });
    if(cols.length) rows.push(cols.join(','));
  });
  var blob = new Blob(['\uFEFF' + rows.join('\n')], {type: 'text/csv;charset=utf-8;'});
  var a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = fname;
  document.body.appendChild(a);
  a.click();
  setTimeout(function(){ URL.revokeObjectURL(a.href); a.remove(); }, 300);
}
(function(){
  if(typeof echarts === 'undefined' || typeof handaasChartOption !== 'function') return;
  var insts = [];
  document.querySelectorAll('.chart-frame').forEach(function(frame){
    var c = frame.querySelector('.chart-canvas');
    if(!c) return;
    try{
      var opt = handaasChartOption(JSON.parse(c.getAttribute('data-spec') || 'null'));
      if(!opt) return;
      var ch = echarts.init(c);
      ch.setOption(opt);
      frame.setAttribute('data-chart-state', 'ready');
      insts.push(ch);
    }catch(e){}
  });
  if(insts.length){
    window.addEventListener('resize', function(){ insts.forEach(function(ch){ try{ ch.resize(); }catch(e){} }); });
  }
})();
"""


def _wrap_html_doc(
    *,
    title: str,
    cover_tag: str,
    hero_h1: str,
    hero_sub: str,
    nav_links: Sequence[Tuple[str, str]],
    body_inner: str,
) -> str:
    vendor_path = pathlib.Path(__file__).resolve().parents[1] / "assets" / "vendor" / "echarts.min.js"
    vendor_js = vendor_path.read_text(encoding="utf-8") if vendor_path.exists() else ""
    nav_html = (
        '<nav class="v2-quicknav" aria-label="板块直达"><div class="v2-quicknav-in">'
        '<span style="font-size:11.5px;font-weight:700;color:var(--muted);">板块直达：</span>'
        + "".join(f'<a class="v2-qlink" href="{h}">{_esc(l)}</a>' for h, l in nav_links)
        + '</div></nav>'
    )
    raw_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title>
<style>{_SCENARIO_EXTRA_CSS}{V2_ENHANCE_CSS}</style>
</head>
<body>
<header class="topbar">
  <div>
    <div class="pill">{_esc(cover_tag)}</div>
    <h1>{_esc(hero_h1)}</h1>
    <div class="sub">{_esc(hero_sub)}</div>
  </div>
  <div class="actions">
    <button class="btn" onclick="document.body.classList.toggle('theme-dark')">深浅切换</button>
    <button class="btn" onclick="window.print()">打印 / 导出 PDF</button>
  </div>
</header>
{nav_html}
<main class="wrap">
{body_inner}
</main>
<script>{vendor_js}</script>
<script>{_SCENARIO_JS}</script>
</body>
</html>"""
    if 'class="chart-canvas"' in raw_doc:
        return embed_static_charts(raw_doc, vendor_path)
    return raw_doc


# --------------------------------------------------------------------------- #
# HTML Renderers: Compare & Lifecycle
# --------------------------------------------------------------------------- #

def render_compare_html(payload: Mapping[str, Any]) -> str:
    core = payload.get("core_analysis") or {}
    cmp_m = core.get("tm_compare") or {}
    ents = list(cmp_m.get("enterprises") or [])
    meta = get_scenario_meta("compare")
    title = str(payload.get("title") or f"{cmp_m.get('compare_title', '多企商标')} · 商标防线横向对标看板")
    gen_at = str(cmp_m.get("generated_at") or (payload.get("data_source") or {}).get("generated_at") or "-")

    # KPI strip
    kpi_html = "".join(
        f'<div class="kpi"><div class="kl">{_esc(m.get("label"))}</div>'
        f'<div class="kv">{_esc(m.get("value"))}</div>'
        f'<div class="kh">{_esc(m.get("hint"))}</div></div>'
        for m in (payload.get("metrics") or [])
    )

    # Section 03: Portfolio & Health comparison + 2 charts (Grouped Bar + 5D Radar)
    ent_names = [e["short_name"] for e in ents]
    bar_asset_spec = {
        "type": "bar",
        "orient": "v",
        "names": ent_names,
        "series": [
            {"name": "有效商标", "data": [int(e["tm_valid"]) for e in ents], "color": "#0b5ca8"},
            {"name": "无效商标", "data": [int(e["tm_invalid"]) for e in ents], "color": "#d97706"},
            {"name": "本年度新申", "data": [int(e["tm_this_year"]) for e in ents], "color": "#059669"},
        ],
    }
    radar_spec = {
        "type": "radar",
        "indicators": [
            {"name": "资产总量", "max": 100},
            {"name": "有效健康率(%)", "max": 100},
            {"name": "45类覆盖广度", "max": 100},
            {"name": "本年上新活力", "max": 100},
            {"name": "开庭公告披露量相对值", "max": 100},
        ],
        "series": [{"name": e["short_name"], "value": e.get("radar_values") or [0, 0, 0, 0, 0]} for e in ents],
    }
    score_rows = "".join(
        f'<tr><td><strong>{_esc(e["enterprise"])}</strong></td>'
        f'<td><strong>{e["tm_total"]:,}</strong></td>'
        f'<td>{e["tm_valid"]:,} <span class="badge b-green">{e["valid_rate_pct"]:.1f}%</span></td>'
        f'<td>{e["tm_invalid"]:,} <span class="badge b-amber">{e["invalid_rate_pct"]:.1f}%</span></td>'
        f'<td>{e["tm_this_year"]:,}</td>'
        f'<td><strong>{e["covered_classes_45"]} / 45</strong></td>'
        f'<td>{_esc(e["top_classes_display"])}</td>'
        f'<td>{e["total_hearings"]:,}（商标纠纷 {e["tm_share_pct"]:.1f}%）</td></tr>'
        for e in ents
    ) or '<tr><td colspan="8">暂无对标企业汇总数据。</td></tr>'

    sec03 = (
        '<section class="v2-sec" id="sec-overview">'
        + _sec_head("03", "核心商标资产与健康度横向总览", "对比对标主体的商标体量、有效/无效结构健康率、45 类覆盖度及五维相对竞争力。", "体量 · 有效率 · 五维雷达")
        + '<div class="tbl-wrap"><table><thead><tr><th>企业主体</th><th>商标总量</th><th>有效商标（有效率）</th><th>无效商标（无效率）</th><th>本年新申</th><th>45类覆盖</th><th>件数最多的三个类别</th><th>开庭总披露（商标纠纷占比）</th></tr></thead>'
        + f'<tbody>{score_rows}</tbody></table></div>'
        + '<div class="chart-grid" style="margin-top:14px;">'
        + _chart_card("有效 / 无效 / 本年新申商标规模对比（件）", "按商标概况全量口径对比资产质量与年度新增节奏", bar_asset_spec)
        + _chart_card("五维商标防线相对竞争力雷达（同行归一化 0–100）", "基于体量、有效率、45类广度、年度上新与维权活跃度相对归一化", radar_spec)
        + '</div></section>'
    )

    # Section 04: 10-year Application & Registration Trends
    t_years = list(cmp_m.get("trend_years") or [])
    app_line_spec = {
        "type": "line",
        "x": t_years,
        "series": list(cmp_m.get("apply_series") or []),
        "showLabel": False,
    }
    reg_line_spec = {
        "type": "line",
        "x": t_years,
        "series": list(cmp_m.get("reg_series") or []),
        "showLabel": False,
    }
    trend_note_rows = "".join(
        f'<tr><td><strong>{_esc(e["enterprise"])}</strong></td>'
        f'<td>{e["app_trend_info"].get("peak_year", "-")} 年（{e["app_trend_info"].get("peak_val", 0):,} 件）</td>'
        f'<td>{e["app_trend_info"].get("last_complete_year", "-")} 年 {e["app_trend_info"].get("last_complete_val", 0):,} 件'
        + (f'（同比 {e["app_trend_info"]["yoy_pct"]:+.1f}%）' if e["app_trend_info"].get("yoy_pct") is not None else "")
        + '</td>'
        f'<td>{e["reg_trend_info"].get("peak_year", "-")} 年（{e["reg_trend_info"].get("peak_val", 0):,} 件）</td>'
        f'<td>{e["tm_this_year"]:,} 件（截至基准日）</td></tr>'
        for e in ents
    ) or '<tr><td colspan="5">暂无十年趋势对比数据。</td></tr>'

    sec04 = (
        '<section class="v2-sec" id="sec-trends">'
        + _sec_head("04", "十年商标申请与注册趋势对照（独立队列）", "并排对比 2017–2026 年历年商标申请节奏与核准注册体量，识别扩张周期与拐点。", "10年双曲线 · 峰值与同比")
        + '<div class="chart-grid">'
        + _chart_card("十年年度商标申请量对比曲线（件）", "2026 年为年初至生成日累计值，同比对比严格采用完整自然年度", app_line_spec)
        + _chart_card("十年年度商标注册量对比曲线（件）", "年度注册量与年度申请量分属不同审查批次，仅作节奏对照", reg_line_spec)
        + '</div>'
        + '<div class="tbl-wrap" style="margin-top:12px;"><table><thead><tr><th>企业主体</th><th>完整年申请峰值</th><th>最近完整年度申请及同比</th><th>完整年注册峰值</th><th>本年度新申（年初至今）</th></tr></thead>'
        + f'<tbody>{trend_note_rows}</tbody></table></div></section>'
    )

    # Section 05: 45-Class Nice Defense Matrix & Gap Analysis
    battle = list(cmp_m.get("core_class_battle") or [])
    battle_chart_html = ""
    if battle:
        b_names = [b["label"] for b in battle]
        b_series = [
            {"name": e["short_name"], "data": [int((b.get("values") or {}).get(e["short_name"], 0)) for b in battle]}
            for e in ents
        ]
        battle_chart_html = (
            '<div style="margin-bottom:14px;">'
            + _chart_card(
                "件数较多的尼斯分类布局件数正面对比（TOP 类别）",
                "展示双方前五大核心类别并集的精确件数对比（非前五类归入「其他」桶展示覆盖态）",
                {"type": "bar", "orient": "v", "names": b_names, "series": b_series},
            )
            + '</div>'
        )

    mat45 = list(cmp_m.get("matrix_45_compare") or [])
    cells_html = []
    for m in mat45:
        tag = str(m.get("battle_tag") or "")
        cls_style = "cls-cmp-battle" if "对垒" in tag else ("cls-cmp-lead" if "主战场" in tag else ("cls-cmp-gap" if "缺口" in tag else ""))
        lines = "".join(
            f'<div><strong>{_esc(pe["short_name"])}：</strong>{_esc(_class_comparison_label(pe["display"]))}</div>'
            for pe in (m.get("per_ent") or [])
        )
        cells_html.append(
            f'<div class="cls-cmp-cell {cls_style}">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;"><strong>{_esc(m["class_label"])} · {_esc(m["name"])}</strong></div>'
            f'{lines}'
            f'<div style="margin-top:3px;"><span class="badge">{_esc(_class_comparison_label(tag))}</span></div>'
            '</div>'
        )

    sec05 = (
        '<section class="v2-sec" id="sec-matrix45">'
        + _sec_head(
            "05",
            "45类尼斯分类覆盖与缺项",
            f"共同覆盖 {cmp_m.get('full_covered_classes', 0)}/45 类。共同列入前五的类别为{'、'.join(cmp_m.get('shared_fortress') or ['无'])[:80]}。",
            "尼斯分类覆盖",
        )
        + battle_chart_html
        + f'<div class="cls-cmp-grid">{"".join(cells_html)}</div>'
        + '</section>'
    )

    # Section 06: Recent-12m Sub-Brand Launch Radar
    radar_rows = list(cmp_m.get("recent_brand_radar") or [])
    r_tr_parts: List[str] = []
    for idx, r in enumerate(radar_rows):
        extra_cls = ' class="row-extra"' if idx >= 25 else ""
        tag_cls = "b-green" if r.get("是否命名子品牌") == "命名子品牌" else "b-slate"
        r_tr_parts.append(
            f'<tr{extra_cls}>'
            f'<td><span class="badge">{_esc(r.get("企业简称"))}</span></td>'
            f'<td><strong>{_esc(r.get("商标名称"))}</strong> <span class="badge {tag_cls}">{_esc(r.get("是否命名子品牌"))}</span></td>'
            f'<td><code>{_esc(r.get("申请号"))}</code></td>'
            f'<td>{_esc(r.get("国际分类"))}</td>'
            f'<td>{_esc(r.get("申请日期"))}</td>'
            f'<td><span class="badge">{_esc(r.get("当前状态"))}</span></td>'
            f'<td>{_esc(r.get("代理机构"))}</td></tr>'
        )
    r_tbody = "".join(r_tr_parts) or '<tr><td colspan="7">近 12 个月样本未检出新增在审商标记录。</td></tr>'
    ent_opts = "".join(f'<option value="{_esc(e["short_name"])}">{_esc(e["short_name"])}</option>' for e in ents)
    fold_btn = (
        f'<button class="btn-sm" data-open="0" data-total="{len(radar_rows)}" data-limit="25" onclick="toggleRows(\'radarBody\',this)">展开全部 {len(radar_rows)} 条</button>'
        if len(radar_rows) > 25 else ""
    )
    sub_strip = "".join(
        f'<div class="stat-box blue"><div class="sl">{_esc(e["short_name"])} 近12月样本上新</div>'
        f'<div class="sv">{e["recent_12m_sample_count"]} 件</div>'
        f'<div class="sh">代表子品牌：{_esc("、".join(e["recent_named_sub_brands"][:5]) or "图形/防御补注为主")}</div></div>'
        for e in ents
    )
    sec06 = (
        '<section class="v2-sec" id="sec-radar">'
        + _sec_head("06", "近 12 个月新商标与子品牌上新雷达", f"截取自 {cmp_m.get('cutoff_12m', '-')} 以来的申请中、初审公告、实质审查及驳回复审动态样本，追踪产品线布局先兆。", "子品牌雷达 · 交互检索")
        + f'<div class="stat-strip">{sub_strip}</div>'
        + '<div class="filter-bar">'
        + '<input id="radarQ" type="search" placeholder="筛选子品牌名 / 分类 / 状态 / 代理机构..." oninput="filterTbl(\'radarQ\',\'radarBody\',\'radarEnt\',0)">'
        + f'<select id="radarEnt" onchange="filterTbl(\'radarQ\',\'radarBody\',\'radarEnt\',0)"><option value="">全部对标主体</option>{ent_opts}</select>'
        + f'<span class="badge">当前显示 <span id="radarBody_cnt">{min(25, len(radar_rows))}</span> / {len(radar_rows)} 条</span>'
        + fold_btn
        + f'<button class="btn-sm" onclick="exportTblCsv(\'radarTbl\',\'{_esc(_safe_filename(cmp_m.get("compare_title", "对标")))}_近12月新推品牌.csv\')">导出 CSV</button>'
        + '</div>'
        + '<div class="tbl-wrap"><table id="radarTbl"><thead><tr><th>主体</th><th>商标名称 / 类型</th><th>申请号</th><th>国际分类</th><th>申请日期</th><th>当前状态</th><th>代理机构</th></tr></thead>'
        + f'<tbody id="radarBody">{r_tbody}</tbody></table></div></section>'
    )

    # Section 07: Litigation Current vs Historical Comparison
    dual = payload.get("risk_dual_track") or {}
    dual_html = rts.render_risk_dual_track_html(dual) if dual else ""
    lit_chart_spec = {
        "type": "bar",
        "orient": "v",
        "names": ent_names,
        "series": [
            {"name": "当年/近期商标侵权", "data": [int(e["tm_current_count"]) for e in ents], "color": "#dc2626"},
            {"name": "历史年份商标侵权", "data": [int(e["tm_historical_count"]) for e in ents], "color": "#64748b"},
            {"name": "其他非商标开庭", "data": [max(0, int(e["sample_hearings"]) - int(e["tm_dispute_count"])) for e in ents], "color": "#94a3b8"},
        ],
    }
    lit_rows_parts = []
    for e in ents:
        tc_str = "、".join(f"{c['court']}({c['count']})" for c in e["top_courts"][:2]) or "-"
        lit_rows_parts.append(
            f'<tr><td><strong>{_esc(e["enterprise"])}</strong></td>'
            f'<td>{e["total_hearings"]:,}</td><td>{e["sample_hearings"]}</td>'
            f'<td><strong>{e["tm_dispute_count"]}</strong>（{e["tm_share_pct"]:.1f}%）</td>'
            f'<td><span class="badge b-red">{e["tm_current_count"]} 条</span></td>'
            f'<td><span class="badge b-slate">{e["tm_historical_count"]} 条</span></td>'
            f'<td>{_esc(tc_str)}</td></tr>'
        )
    lit_rows_sum = "".join(lit_rows_parts) or '<tr><td colspan="7">暂无涉诉对比数据。</td></tr>'
    hearing_notes = [f"{e['enterprise']}，{e['scope_note']}" for e in ents if e.get("scope_note")]

    hear_samples = list(cmp_m.get("all_tm_hearings_samples") or [])
    h_tr_parts: List[str] = []
    for idx, hr in enumerate(hear_samples):
        extra_cls = ' class="row-extra"' if idx >= 20 else ""
        b_cls = "b-red" if hr.get("时效分层") == "当年/近期" else "b-slate"
        h_tr_parts.append(
            f'<tr{extra_cls}>'
            f'<td><span class="badge">{_esc(hr.get("企业简称"))}</span></td>'
            f'<td><span class="badge {b_cls}">{_esc(hr.get("时效分层"))}</span></td>'
            f'<td><strong>{_esc(hr.get("案由"))}</strong></td>'
            f'<td><code>{_esc(hr.get("案号"))}</code></td>'
            f'<td>{_esc(hr.get("公告日期"))}</td>'
            f'<td>{_esc(hr.get("开庭法院"))}</td>'
            f'<td>{_esc(hr.get("相关当事人"))}</td></tr>'
        )
    h_tbody = "".join(h_tr_parts) or '<tr><td colspan="7">当前样本未检出商标侵权或不正当竞争开庭记录。</td></tr>'
    h_fold = (
        f'<button class="btn-sm" data-open="0" data-total="{len(hear_samples)}" data-limit="20" onclick="toggleRows(\'litBody\',this)">展开全部 {len(hear_samples)} 条</button>'
        if len(hear_samples) > 20 else ""
    )

    sec07 = (
        '<section class="v2-sec" id="v2-risk-dual">'
        + _sec_head("07", "商标侵权涉诉对比与风险时效分层（当年/近期 vs 历史）", "隔离侵害商标权与不正当竞争案由，按案号年份与公告日期执行时间分组。", "近期及历史案件")
        + dual_html
        + '<div class="chart-grid" style="margin:12px 0;">'
        + _chart_card("样本开庭公告结构对比（当年商标侵权 vs 历史商标侵权 vs 其他）", "比较各企业近期开庭记录和历史记录数量", lit_chart_spec)
        + '<div class="chart-card"><div class="panel-title"><span>对标主体商标维权涉诉汇总</span><span class="v2-badge">时效分层</span></div>'
        + '<div class="tbl-wrap"><table><thead><tr><th>企业主体</th><th>开庭总披露</th><th>核查样本</th><th>涉商标纠纷</th><th>当年/近期</th><th>历史年份</th><th>高频管辖法院</th></tr></thead>'
        + f'<tbody>{lit_rows_sum}</tbody></table></div>'
        + "".join(f"<p>{_esc(note)}</p>" for note in hearing_notes)
        + '</div>'
        + '</div>'
        + '<div class="filter-bar">'
        + '<input id="litQ" type="search" placeholder="筛选案由 / 案号 / 法院 / 当事人..." oninput="filterTbl(\'litQ\',\'litBody\',\'litEnt\',0)">'
        + f'<select id="litEnt" onchange="filterTbl(\'litQ\',\'litBody\',\'litEnt\',0)"><option value="">全部对标主体</option>{ent_opts}</select>'
        + f'<span class="badge">当前显示 <span id="litBody_cnt">{min(20, len(hear_samples))}</span> / {len(hear_samples)} 条</span>'
        + h_fold
        + f'<button class="btn-sm" onclick="exportTblCsv(\'litTbl\',\'{_esc(_safe_filename(cmp_m.get("compare_title", "对标")))}_商标侵权开庭.csv\')">导出 CSV</button>'
        + '</div>'
        + '<div class="tbl-wrap"><table id="litTbl"><thead><tr><th>主体</th><th>时效分层</th><th>案由</th><th>案号</th><th>日期/年份</th><th>开庭法院</th><th>相关当事人</th></tr></thead>'
        + f'<tbody id="litBody">{h_tbody}</tbody></table></div></section>'
    )

    body_inner = "\n".join([
        _render_exec_strip(payload, "各企业商标类别与权利状态对比"),
        f'<div class="kpi-grid">{kpi_html}</div>',
        _render_caliber_section(payload, "01"),
        _render_hygiene_section(payload, "02"),
        sec03,
        sec04,
        sec05,
        sec06,
        sec07,
        _render_glossary_section("compare", cmp_m.get("compare_title", "多企对标"), gen_at, meta["cover_tag"]),
    ])
    nav_links = [
        ("#v2-exec", "主要发现"),
        ("#v2-caliber", "口径边界"),
        ("#v2-issues", "数据核查"),
        ("#sec-overview", "资产对标"),
        ("#sec-trends", "十年趋势"),
        ("#sec-matrix45", "45类矩阵"),
        ("#sec-radar", "子品牌雷达"),
        ("#v2-risk-dual", "侵权案件时间分布"),
        ("#v2-glossary", "术语注释"),
    ]
    return _wrap_html_doc(
        title=title,
        cover_tag=meta["cover_tag"],
        hero_h1=f"{cmp_m.get('compare_title', '多企商标')} · 商标防线与 45 类布局横向对标看板",
        hero_sub=f"对标主体：{'、'.join(e['enterprise'] for e in ents)} ｜ 生成日期：{gen_at[:10]} ｜ 离线自包含矢量图表",
        nav_links=nav_links,
        body_inner=body_inner,
    )


def render_lifecycle_html(payload: Mapping[str, Any]) -> str:
    core = payload.get("core_analysis") or {}
    lc = core.get("tm_lifecycle") or {}
    port = lc.get("portfolio") or {}
    ren = lc.get("renewal_audit") or {}
    drills = list(lc.get("procedure_drilldowns") or [])
    cont = lc.get("contested_marks") or {}
    lit = lc.get("litigation_audit") or {}
    meta = get_scenario_meta("lifecycle")

    ent = str(lc.get("enterprise") or (payload.get("subject") or {}).get("enterprise") or "目标企业")
    gen_at = str(lc.get("generated_at") or (payload.get("data_source") or {}).get("generated_at") or "-")
    title = str(payload.get("title") or f"{ent} · 商标全生命周期续展预警与侵权维权审计看板")

    kpi_html = "".join(
        f'<div class="kpi"><div class="kl">{_esc(m.get("label"))}</div>'
        f'<div class="kv">{_esc(m.get("value"))}</div>'
        f'<div class="kh">{_esc(m.get("hint"))}</div></div>'
        for m in (payload.get("metrics") or [])
    )

    # Section 03: Statutory 10-year Renewal Countdown Stratification
    b_rows = list(ren.get("bucket_rows") or [])
    exp_yr_rows = list(ren.get("expiry_year_rows") or [])
    bucket_chart = _chart_card(
        "已注册商标法定 10 年续展紧急度分层（样本件数）",
        str(ren.get("sampling_note") or ""),
        {
            "type": "bar",
            "orient": "v",
            "names": [b["bucket"] for b in b_rows] or ["安全在期"],
            "values": [int(b["count"]) for b in b_rows] or [0],
        },
    )
    expiry_chart = _chart_card(
        "专有权届满年份悬崖分布（样本件数）",
        "按公告专有权截止日（或专有权起算日 +10 年推算）统计年度到期分布",
        {
            "type": "bar",
            "orient": "v",
            "names": [f"{r['year']}年" for r in exp_yr_rows] or ["未披露"],
            "values": [int(r["count"]) for r in exp_yr_rows] or [0],
        },
    )

    ren_records = list(ren.get("records") or [])
    ren_tr_parts: List[str] = []
    for idx, r in enumerate(ren_records):
        extra_cls = ' class="row-extra"' if idx >= 25 else ""
        urg = str(r.get("续展预警分级") or "")
        b_cls = "b-red" if urg in ("已届满/超期", "1年内急需续展") else ("b-amber" if "2年内" in urg else "b-green")
        ren_tr_parts.append(
            f'<tr{extra_cls}>'
            f'<td><span class="badge {b_cls}">{_esc(urg)}</span></td>'
            f'<td><strong>{_esc(r.get("商标名称"))}</strong></td>'
            f'<td><code>{_esc(r.get("注册号"))}</code></td>'
            f'<td>{_esc(r.get("国际分类"))}</td>'
            f'<td>{_esc(r.get("专有权起算日"))}</td>'
            f'<td><strong>{_esc(r.get("续展届满日"))}</strong></td>'
            f'<td>{_esc(r.get("剩余期说明"))}</td>'
            f'<td>{_esc(r.get("法定续展窗开启日"))}</td>'
            f'<td>{_esc(r.get("代理机构"))}</td></tr>'
        )
    ren_tbody = "".join(ren_tr_parts) or '<tr><td colspan="9">当前样本未检出已注册商标续展记录。</td></tr>'
    ren_fold = (
        f'<button class="btn-sm" data-open="0" data-total="{len(ren_records)}" data-limit="25" onclick="toggleRows(\'renBody\',this)">展开全部 {len(ren_records)} 条</button>'
        if len(ren_records) > 25 else ""
    )

    sec03 = (
        '<section class="v2-sec" id="sec-renewal">'
        + _sec_head("03", "法定 10 年续展倒计时分层审计", f"审计基准日：{lc.get('ref_date', '-')}；按《商标法》第 40 条法定 10 年专有权与期满前 12 个月续展窗口分级预警。", "续展倒计时 · 到期悬崖")
        + '<div class="stat-strip">'
        + f'<div class="stat-box red"><div class="sl">已届满 / 超期（立即核验）</div><div class="sv">{int(ren.get("expired_count") or 0)} 件</div><div class="sh">需核实续展证明或宽展状态</div></div>'
        + f'<div class="stat-box red"><div class="sl">1 年内急需续展（法定续展期）</div><div class="sv">{int(ren.get("urgent_1y_count") or 0)} 件</div><div class="sh">已进入期满前 12 个月窗口</div></div>'
        + f'<div class="stat-box amber"><div class="sl">2 年内续展预警</div><div class="sv">{int(ren.get("warn_2y_count") or 0)} 件</div><div class="sh">建议纳入次年续展预算排期</div></div>'
        + f'<div class="stat-box green"><div class="sl">安全在期（> 2 年）</div><div class="sv">{int(ren.get("safe_count") or 0)} 件</div><div class="sh">专有权存续稳定</div></div>'
        + '</div>'
        + f'<div class="chart-grid" style="margin-bottom:14px;">{bucket_chart}{expiry_chart}</div>'
        + '<div class="filter-bar">'
        + '<input id="renQ" type="search" placeholder="筛选商标名 / 注册号 / 分类 / 代理机构..." oninput="filterTbl(\'renQ\',\'renBody\',\'renUrg\',0)">'
        + '<select id="renUrg" onchange="filterTbl(\'renQ\',\'renBody\',\'renUrg\',0)"><option value="">全部续展分级</option><option value="已届满/超期">已届满/超期</option><option value="1年内急需续展">1年内急需续展</option><option value="2年内续展预警">2年内续展预警</option><option value="安全在期">安全在期</option></select>'
        + f'<span class="badge">当前显示 <span id="renBody_cnt">{min(25, len(ren_records))}</span> / {len(ren_records)} 条</span>'
        + ren_fold
        + f'<button class="btn-sm" onclick="exportTblCsv(\'renTbl\',\'{_esc(_safe_filename(ent))}_续展倒计时清单.csv\')">导出 CSV</button>'
        + '</div>'
        + '<div class="tbl-wrap"><table id="renTbl"><thead><tr><th>预警分级</th><th>商标名称</th><th>注册号</th><th>国际分类</th><th>专有权起算日</th><th>续展届满日</th><th>剩余期</th><th>续展窗开启日</th><th>代理机构</th></tr></thead>'
        + f'<tbody id="renBody">{ren_tbody}</tbody></table></div></section>'
    )

    # Section 04: Top Trademark Detail Procedure Drilldown
    drill_rows = "".join(
        f'<tr><td><strong>{_esc(d.get("商标名称"))}</strong></td>'
        f'<td><code>{_esc(d.get("注册号"))}</code></td>'
        f'<td>{_esc(d.get("国际分类"))}</td>'
        f'<td><span class="badge {"b-red" if d.get("续展预警分级") in ("已届满/超期", "1年内急需续展") else ("b-amber" if "2年内" in str(d.get("续展预警分级")) else "b-green")}">{_esc(d.get("续展预警分级"))}</span></td>'
        f'<td>{_esc(d.get("专有权起算日"))} 至 {_esc(d.get("续展届满日"))}</td>'
        f'<td>{int(d.get("流程节点数") or 0)} 步（续展公告 {int(d.get("续展公告次数") or 0)} 次）</td>'
        f'<td>{_esc(d.get("最新流程日期"))} · {_esc(d.get("最新流程节点"))}</td>'
        f'<td>{_esc(d.get("核心商品服务"))}</td></tr>'
        for d in drills
    ) or '<tr><td colspan="8">本次未获取到单标全流程穿透记录。</td></tr>'

    drill_cards_html = ""
    if drills:
        cards_list = []
        for d in drills[:6]:
            steps_li = "".join(
                f'<li><code>{_esc(p.get("date"))}</code> · <strong>{_esc(p.get("business"))}</strong> — {_esc(p.get("segment"))}（{_esc(p.get("conclusion"))}）</li>'
                for p in (d.get("procedures") or [])[:5]
            ) or "<li>暂无公开流程步骤记录</li>"
            cards_list.append(
                '<div class="drill-card">'
                f'<div class="drill-head"><strong>{_esc(d.get("商标名称"))}（注册号 {_esc(d.get("注册号"))}）</strong>'
                f'<span class="badge">{_esc(d.get("续展预警分级"))} · {_esc(d.get("剩余期说明"))}</span></div>'
                f'<div class="drill-meta">分类：{_esc(d.get("国际分类"))} ｜ 专有权：{_esc(d.get("专有权起算日"))} ~ {_esc(d.get("续展届满日"))} ｜ 类似群组：{_esc(d.get("类似群组"))}</div>'
                f'<div class="drill-meta">代理机构：{_esc(d.get("代理机构"))} ｜ 历史续展公告：{int(d.get("续展公告次数") or 0)} 次</div>'
                f'<ul class="drill-steps">{steps_li}</ul>'
                '</div>'
            )
        drill_cards_html = f'<div class="drill-grid">{"".join(cards_list)}</div>'

    sec04 = (
        '<section class="v2-sec" id="sec-procedures">'
        + _sec_head("04", "重点临期商标的审查及续展公告", f"对优先级最高的 {len(drills)} 件临期/代表商标调取完整官方审查流程与公告期次，核验续展与群组覆盖。", "官方流程 · 续展公告")
        + '<div class="tbl-wrap"><table><thead><tr><th>商标名称</th><th>注册号</th><th>国际分类</th><th>预警分级</th><th>专有权起止日</th><th>全流程节点</th><th>最新官方流程</th><th>核心商品/服务项</th></tr></thead>'
        + f'<tbody>{drill_rows}</tbody></table></div>'
        + drill_cards_html
        + '</section>'
    )

    # Section 05: Portfolio Legal Status & Contested Marks (Cancellation / Refusal Review)
    st_rows = list(port.get("status_rows") or [])
    yr_rows = list(port.get("year_rows") or [])
    status_pie = _chart_card(
        "全库商标法律状态构成（全量件数）",
        f"有效商标 {int(port.get('tm_valid') or 0):,} 件（{float(port.get('valid_rate_pct') or 0):.1f}%）vs 无效 {int(port.get('tm_invalid') or 0):,} 件",
        {"type": "pie", "donut": True, "data": [{"name": s["status"], "value": int(s["count"])} for s in st_rows[:8]] or [{"name": "暂无", "value": 1}]},
    )
    lifecycle_line = _chart_card(
        "十年申请量与注册量生命周期走势（独立队列）",
        "观察近十年新标申请扩张与核准注册沉淀周期",
        {
            "type": "line",
            "x": [r["year"] for r in yr_rows],
            "series": [
                {"name": "年度申请", "data": [int(r["apply"]) for r in yr_rows]},
                {"name": "年度注册", "data": [int(r["reg"]) for r in yr_rows]},
            ],
            "showLabel": False,
        },
    )

    cont_recs = list(cont.get("records") or [])
    cont_tr_parts: List[str] = []
    for idx, c in enumerate(cont_recs):
        extra_cls = ' class="row-extra"' if idx >= 20 else ""
        st_cls = "b-red" if "撤销" in str(c.get("当前风险状态")) else "b-amber"
        cont_tr_parts.append(
            f'<tr{extra_cls}>'
            f'<td><span class="badge {st_cls}">{_esc(c.get("当前风险状态"))}</span></td>'
            f'<td><strong>{_esc(c.get("商标名称"))}</strong></td>'
            f'<td><code>{_esc(c.get("注册/申请号"))}</code></td>'
            f'<td>{_esc(c.get("国际分类"))}</td>'
            f'<td>{_esc(c.get("申请日期"))}</td>'
            f'<td>{_esc(c.get("代理机构"))}</td></tr>'
        )
    cont_tbody = "".join(cont_tr_parts) or '<tr><td colspan="6">当前样本未检出撤销/无效宣告或驳回复审中商标。</td></tr>'
    cont_fold = (
        f'<button class="btn-sm" data-open="0" data-total="{len(cont_recs)}" data-limit="20" onclick="toggleRows(\'contBody\',this)">展开全部 {len(cont_recs)} 条</button>'
        if len(cont_recs) > 20 else ""
    )

    sec05 = (
        '<section class="v2-sec" id="sec-contested">'
        + _sec_head("05", "法律状态健康度与撤三/异议/驳回复审风险快照", f"全库撤销/无效宣告审查中 {int(cont.get('cancel_review_total') or 0):,} 件、驳回复审中 {int(cont.get('refusal_review_total') or 0):,} 件、异议中 {int(cont.get('objection_total') or 0):,} 件。", "撤三防守 · 复审跟踪")
        + f'<div class="chart-grid" style="margin-bottom:14px;">{status_pie}{lifecycle_line}</div>'
        + '<div class="filter-bar">'
        + '<input id="contQ" type="search" placeholder="筛选争议商标名 / 分类 / 代理机构..." oninput="filterTbl(\'contQ\',\'contBody\',\'contSt\',0)">'
        + '<select id="contSt" onchange="filterTbl(\'contQ\',\'contBody\',\'contSt\',0)"><option value="">全部争议状态</option><option value="撤销/无效宣告">撤销/无效宣告申请审查中</option><option value="驳回复审">驳回复审中</option></select>'
        + f'<span class="badge">当前显示 <span id="contBody_cnt">{min(20, len(cont_recs))}</span> / {len(cont_recs)} 条</span>'
        + cont_fold
        + '</div>'
        + '<div class="tbl-wrap"><table><thead><tr><th>当前风险状态</th><th>商标名称</th><th>注册/申请号</th><th>国际分类</th><th>申请日期</th><th>代理机构</th></tr></thead>'
        + f'<tbody id="contBody">{cont_tbody}</tbody></table></div></section>'
    )

    # Section 06: Trademark Infringement Defense Audit (Current vs Historical)
    dual = payload.get("risk_dual_track") or {}
    dual_html = rts.render_risk_dual_track_html(dual) if dual else ""
    all_reasons = list(lit.get("all_reason_dist") or [])[:8]
    courts = list(lit.get("top_courts") or [])[:8][::-1]

    reason_chart = _chart_card(
        "开庭公告案由结构分布（隔离侵害商标权与不正当竞争）",
        f"核查样本 {int(lit.get('sample_hearings') or 0)} 条中涉商标侵权/不正当竞争 {int(lit.get('tm_dispute_count') or 0)} 条（约 {float(lit.get('tm_share_pct') or 0):.1f}%）",
        {"type": "pie", "donut": True, "data": [{"name": r["reason"][:14], "value": int(r["count"])} for r in all_reasons] or [{"name": "暂无", "value": 1}]},
    )
    court_chart = _chart_card(
        "商标侵权/不正当竞争高频开庭法院 TOP8（件次）",
        "辅助定位商标侵权维权开庭公告较集中的地区与管辖法院分布",
        {
            "type": "bar",
            "orient": "h",
            "gridLeft": 168,
            "names": [c["court"][:16] for c in courts] or ["暂无"],
            "values": [int(c["count"]) for c in courts] or [0],
        },
    )

    tm_cases = list(lit.get("tm_dispute_records") or [])
    tc_tr_parts: List[str] = []
    for idx, hr in enumerate(tm_cases):
        extra_cls = ' class="row-extra"' if idx >= 25 else ""
        b_cls = "b-red" if hr.get("时效分层") == "当年/近期" else "b-slate"
        tc_tr_parts.append(
            f'<tr{extra_cls}>'
            f'<td><span class="badge {b_cls}">{_esc(hr.get("时效分层"))}</span></td>'
            f'<td><strong>{_esc(hr.get("案由"))}</strong></td>'
            f'<td><code>{_esc(hr.get("案号"))}</code></td>'
            f'<td>{_esc(hr.get("公告日期"))}</td>'
            f'<td>{_esc(hr.get("开庭法院"))}</td>'
            f'<td>{_esc(hr.get("公告类型"))}</td>'
            f'<td>{_esc(hr.get("相关当事人"))}</td></tr>'
        )
    tc_tbody = "".join(tc_tr_parts) or '<tr><td colspan="7">当前开庭样本未检出商标侵权或不正当竞争记录。</td></tr>'
    tc_fold = (
        f'<button class="btn-sm" data-open="0" data-total="{len(tm_cases)}" data-limit="25" onclick="toggleRows(\'tcBody\',this)">展开全部 {len(tm_cases)} 条</button>'
        if len(tm_cases) > 25 else ""
    )

    sec06 = (
        '<section class="v2-sec" id="v2-risk-dual">'
        + _sec_head(
            "06",
            "商标侵权维权开庭审计与风险时效分层（当年/近期 vs 历史）",
            f"公开开庭公告{hearing_disclosure(lit)}；核查样本 {int(lit.get('sample_hearings') or 0)} 条中隔离商标侵权/不正当竞争 {int(lit.get('tm_dispute_count') or 0)} 条（当年/近期 {int(lit.get('tm_current_count') or 0)} 条、历史年份 {int(lit.get('tm_historical_count') or 0)} 条）。",
            "侵权案件按期统计",
        )
        + dual_html
        + f'<div class="chart-grid" style="margin:14px 0;">{reason_chart}{court_chart}</div>'
        + '<div class="filter-bar">'
        + '<input id="tcQ" type="search" placeholder="筛选案由 / 案号 / 法院 / 当事人..." oninput="filterTbl(\'tcQ\',\'tcBody\',\'tcBucket\',0)">'
        + '<select id="tcBucket" onchange="filterTbl(\'tcQ\',\'tcBody\',\'tcBucket\',0)"><option value="">全部时效分层</option><option value="当年/近期">当年/近期</option><option value="历史年份">历史年份</option></select>'
        + f'<span class="badge">当前显示 <span id="tcBody_cnt">{min(25, len(tm_cases))}</span> / {len(tm_cases)} 条</span>'
        + tc_fold
        + f'<button class="btn-sm" onclick="exportTblCsv(\'tcTbl\',\'{_esc(_safe_filename(ent))}_商标侵权开庭台账.csv\')">导出 CSV</button>'
        + '</div>'
        + '<div class="tbl-wrap"><table id="tcTbl"><thead><tr><th>时效分层</th><th>案由</th><th>案号</th><th>日期/年份</th><th>开庭法院</th><th>公告类型</th><th>相关当事人</th></tr></thead>'
        + f'<tbody id="tcBody">{tc_tbody}</tbody></table></div></section>'
    )

    body_inner = "\n".join([
        _render_exec_strip(payload, "商标续展与权利维护"),
        f'<div class="kpi-grid">{kpi_html}</div>',
        _render_caliber_section(payload, "01"),
        _render_hygiene_section(payload, "02"),
        sec03,
        sec04,
        sec05,
        sec06,
        _render_glossary_section("lifecycle", ent, gen_at, meta["cover_tag"]),
    ])
    nav_links = [
        ("#v2-exec", "主要发现"),
        ("#v2-caliber", "口径边界"),
        ("#v2-issues", "数据核查"),
        ("#sec-renewal", "续展倒计时"),
        ("#sec-procedures", "流程穿透"),
        ("#sec-contested", "撤三与复审"),
        ("#v2-risk-dual", "侵权开庭记录"),
        ("#v2-glossary", "术语注释"),
    ]
    return _wrap_html_doc(
        title=title,
        cover_tag=meta["cover_tag"],
        hero_h1=f"{ent} · 商标全生命周期续展预警与侵权维权审计看板",
        hero_sub=f"审计基准日：{lc.get('ref_date', '-')} ｜ 已注册分层抽样：{len(ren_records)}/{int(ren.get('total_registered') or 0):,} 件 ｜ 单标流程穿透：{len(drills)} 件 ｜ 离线自包含矢量图表",
        nav_links=nav_links,
        body_inner=body_inner,
    )


# --------------------------------------------------------------------------- #
# Excel Workbook Builders (Multi-Sheet Institutional Styling)
# --------------------------------------------------------------------------- #

def _vw(text: str) -> float:
    return sum(2.05 if unicodedata.east_asian_width(ch) in ("W", "F") else 1.0 for ch in text)


def _xl_lines(text: str, width: float) -> int:
    if not text:
        return 1
    usable = max(8.0, width - 2.5)
    return max(1, sum(max(1, math.ceil((_vw(ln) * 1.08) / usable)) for ln in str(text).split("\n")))


def _xl_banner(ws, max_col: int, title: str, subtitle: str) -> int:
    ws.views.sheetView[0].showGridLines = True
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    ws.cell(1, 1, _clean_text(title)).font = _XL_TFONT
    ws.cell(2, 1, _clean_text(subtitle)).font = _XL_MFONT
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 24
    return 4


def _xl_table(
    ws,
    start_row: int,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    widths: Sequence[float],
    *,
    wrap_cols: set[int] | None = None,
    center_cols: set[int] | None = None,
    empty_msg: str = "当前样本无对应明细记录。",
) -> int:
    wrap_cols = wrap_cols or set()
    center_cols = center_cols or set()
    ws.row_dimensions[start_row].height = 26
    for idx, (h, w) in enumerate(zip(headers, widths), start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w
        c = ws.cell(start_row, idx, _clean_text(h))
        c.fill = _XL_NAVY
        c.font = _XL_HFONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _XL_BORDER
    if not rows:
        ws.merge_cells(start_row=start_row + 1, start_column=1, end_row=start_row + 1, end_column=len(headers))
        c = ws.cell(start_row + 1, 1, empty_msg)
        c.fill = _XL_ZEBRA
        c.font = _XL_MFONT
        for idx in range(1, len(headers) + 1):
            ws.cell(start_row + 1, idx).border = _XL_BORDER
        ws.row_dimensions[start_row + 1].height = 24
        return start_row + 3
    cur = start_row + 1
    for r_i, row in enumerate(rows):
        zebra = r_i % 2 == 1
        max_ln = 1
        for c_i, val in enumerate(row, start=1):
            clean_v = val if isinstance(val, (int, float)) else _clean_text(val)
            cell = ws.cell(cur, c_i, clean_v)
            sval = str(clean_v)
            if sval in ("已届满/超期", "1年内急需续展", "当年/近期") or "撤销/无效" in sval:
                cell.fill = _XL_RED
                cell.font = _XL_RFONT
            elif sval in ("2年内续展预警", "差异防御缺口", "驳回复审中"):
                cell.fill = _XL_AMBER
                cell.font = _XL_AFONT
            elif sval in ("安全在期", "两家或以上企业共同列入前五", "各企业均覆盖") or "前五类别" in sval:
                cell.fill = _XL_GREEN if "安全" in sval or "全员" in sval else _XL_BLUE
                cell.font = _XL_GFONT if "安全" in sval or "全员" in sval else _XL_BOLDFONT
            else:
                cell.fill = _XL_ZEBRA if zebra else _XL_WHITE
                cell.font = _XL_BOLDFONT if c_i == 1 else _XL_BFONT
            horiz = "center" if c_i in center_cols else ("right" if isinstance(val, (int, float)) else "left")
            cell.alignment = Alignment(horizontal=horiz, vertical="top" if c_i in wrap_cols else "center", wrap_text=(c_i in wrap_cols))
            cell.border = _XL_BORDER
            if c_i in wrap_cols:
                max_ln = max(max_ln, _xl_lines(sval, widths[c_i - 1]))
        ws.row_dimensions[cur].height = max(22, min(110, max_ln * 15 + 8))
        cur += 1
    return cur + 1


def _append_caliber_sheet(wb: openpyxl.Workbook, payload: Mapping[str, Any], mode: str) -> None:
    cal = _extract_caliber(payload)
    hyg = _extract_hygiene_summary(payload)
    ws = wb.create_sheet("覆盖范围与数据口径")
    r = _xl_banner(ws, 3, "数据覆盖范围、核查处理与术语注释", f"目标对象：{cal['target']}")
    ws.cell(r, 1, "一、口径与边界").font = _XL_SFONT
    r = _xl_table(
        ws, r + 1,
        ["口径项", "说明内容", "备注"],
        [
            ["数据范围", cal["data_scope"], "全量概况与分层样本明确区隔"],
            ["参考依据", cal["reference_basis"], "公开登记与司法公告口径"],
            ["需要注意的点", cal["attention_text"], "重大法务与签约请以官方原件复核"],
        ],
        [20, 68, 32], wrap_cols={2, 3},
    )
    ws.cell(r, 1, "二、数据问题发现以及处理方式").font = _XL_SFONT
    r = _xl_table(
        ws, r + 1,
        ["问题类型", "发现情况", "处理方式"],
        [[it.get("问题类型"), it.get("发现情况"), it.get("处理方式")] for it in hyg["findings"]],
        [22, 52, 52], wrap_cols={2, 3},
    )
    ws.cell(r, 1, "三、指标口径与专业术语注释").font = _XL_SFONT
    _xl_table(
        ws, r + 1,
        ["专业术语", "口径释义", "类别"],
        [[t, d, "术语注释"] for t, d in _SCENARIO_GLOSSARY.get(mode, _SCENARIO_GLOSSARY["compare"])],
        [26, 72, 16], wrap_cols={2},
    )
    ws.freeze_panes = "A5"


def build_compare_workbook(payload: Mapping[str, Any], out_path: pathlib.Path) -> pathlib.Path:
    cmp_m = (payload.get("core_analysis") or {}).get("tm_compare") or {}
    ents = list(cmp_m.get("enterprises") or [])
    wb = openpyxl.Workbook()

    # Sheet 1: 对标总览与核心指标
    ws1 = wb.active
    ws1.title = "对标总览与核心指标"
    r = _xl_banner(ws1, 8, f"{cmp_m.get('compare_title', '多企商标')} · 商标防线横向对标总览", f"生成时间：{str(cmp_m.get('generated_at') or '')[:19]}")
    ws1.cell(r, 1, "一、对标主体综合计分卡").font = _XL_SFONT
    r = _xl_table(
        ws1, r + 1,
        ["企业主体", "商标总量", "有效商标", "有效率(%)", "无效商标", "本年新申", "45类覆盖", "件数最多的三个类别"],
        [[e["enterprise"], e["tm_total"], e["tm_valid"], e["valid_rate_pct"], e["tm_invalid"], e["tm_this_year"], f"{e['covered_classes_45']}/45", e["top_classes_display"]] for e in ents],
        [28, 12, 12, 12, 12, 12, 12, 34], wrap_cols={1, 8}, center_cols={7},
    )
    ws1.cell(r, 1, "二、主要核查结果").font = _XL_SFONT
    _xl_table(
        ws1, r + 1,
        ["核查类别", "核心标题", "详细证据与建议", "", "", "", "", ""],
        [[c["tag"], c["title"], c["body"], "", "", "", "", ""] for c in _extract_exec_cards(payload)],
        [20, 32, 64, 10, 10, 10, 10, 10], wrap_cols={2, 3},
    )
    ws1.freeze_panes = "A6"

    # Sheet 2: 45类尼斯防线矩阵对比
    ws2 = wb.create_sheet("45类尼斯防线矩阵")
    headers2 = ["类号", "国际分类", "核心商品/服务群组"] + [f"{e['short_name']}布局" for e in ents] + ["类别覆盖情况"]
    widths2 = [8, 12, 20] + [22 for _ in ents] + [22]
    r2 = _xl_banner(ws2, len(headers2), f"{cmp_m.get('compare_title', '')} · 45 类尼斯国际分类防线对比", f"共同覆盖 {cmp_m.get('full_covered_classes', 0)}/45 类")
    mat_rows = [
        [m["class_no"], m["class_label"], m["name"]]
        + [_class_comparison_label(pe["display"]) for pe in (m.get("per_ent") or [])]
        + [_class_comparison_label(m["battle_tag"])]
        for m in (cmp_m.get("matrix_45_compare") or [])
    ]
    _xl_table(ws2, r2, headers2, mat_rows, widths2, center_cols={1, 2, len(headers2)})
    ws2.freeze_panes = "A5"

    # Sheet 3: 十年申请与注册趋势
    ws3 = wb.create_sheet("十年申请与注册趋势")
    t_years = list(cmp_m.get("trend_years") or [])
    h3 = ["年份"] + [f"{e['short_name']}·申请" for e in ents] + [f"{e['short_name']}·注册" for e in ents]
    w3 = [12] + [16 for _ in range(len(ents) * 2)]
    r3 = _xl_banner(ws3, len(h3), "十年年度申请量与注册量对照（独立队列）", "2026 年为年初至生成日累计，申请与注册非同一队列")
    rows3 = [
        [y] + [int(e["app_year_map"].get(y, 0)) for e in ents] + [int(e["reg_year_map"].get(y, 0)) for e in ents]
        for y in t_years
    ]
    _xl_table(ws3, r3, h3, rows3, w3, center_cols={1})
    ws3.freeze_panes = "A5"

    # Sheet 4: 近12月子品牌上新明细
    ws4 = wb.create_sheet("近12月子品牌上新雷达")
    r_rows = list(cmp_m.get("recent_brand_radar") or [])
    r4 = _xl_banner(ws4, 7, "近 12 个月新商标与子品牌上新明细", f"共捕获 {len(r_rows)} 条近期在审/初审/复审样本")
    _xl_table(
        ws4, r4,
        ["企业主体", "商标名称", "类型", "申请号", "国际分类", "申请日期", "当前状态"],
        [[x.get("企业主体"), x.get("商标名称"), x.get("是否命名子品牌"), x.get("申请号"), x.get("国际分类"), x.get("申请日期"), x.get("当前状态")] for x in r_rows],
        [26, 22, 14, 14, 18, 13, 18], wrap_cols={1, 2}, center_cols={3, 4, 6, 7},
    )
    ws4.freeze_panes = "A5"

    # Sheet 5: 商标侵权涉诉时效对比
    ws5 = wb.create_sheet("商标侵权涉诉时效对比")
    r5 = _xl_banner(ws5, 7, "近期及历史商标侵权与不正当竞争案件", "区分当年/近12个月案号与历史年份案号")
    ws5.cell(r5, 1, "一、主体涉诉维权汇总").font = _XL_SFONT
    r5 = _xl_table(
        ws5, r5 + 1,
        ["企业主体", "开庭总披露", "核查样本", "涉商标/不正当竞争", "商标纠纷占比", "当年/近期", "历史年份"],
        [[e["enterprise"], e["total_hearings"], e["sample_hearings"], e["tm_dispute_count"], f"{e['tm_share_pct']:.1f}%", e["tm_current_count"], e["tm_historical_count"]] for e in ents],
        [28, 14, 12, 18, 14, 12, 12], center_cols={5, 6, 7},
    )
    for e in ents:
        if e.get("scope_note"):
            note = f"{e['enterprise']}，{e['scope_note']}"
            ws5.merge_cells(start_row=r5, start_column=1, end_row=r5, end_column=7)
            cell = ws5.cell(r5, 1, _clean_text(note))
            cell.font = _XL_MFONT
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws5.row_dimensions[r5].height = _xl_lines(note, 100) * 15 + 6
            r5 += 1
    ws5.cell(r5, 1, "二、涉商标侵权/不正当竞争开庭样本明细").font = _XL_SFONT
    hear_rows = list(cmp_m.get("all_tm_hearings_samples") or [])
    _xl_table(
        ws5, r5 + 1,
        ["企业主体", "时效分层", "案由", "案号", "日期/年份", "开庭法院", "相关当事人"],
        [[h.get("企业主体"), h.get("时效分层"), h.get("案由"), h.get("案号"), h.get("公告日期"), h.get("开庭法院"), h.get("相关当事人")] for h in hear_rows],
        [24, 13, 22, 24, 13, 24, 38], wrap_cols={3, 6, 7}, center_cols={2, 5},
    )
    ws5.freeze_panes = "A5"

    _append_caliber_sheet(wb, payload, "compare")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def build_lifecycle_workbook(payload: Mapping[str, Any], out_path: pathlib.Path) -> pathlib.Path:
    lc = (payload.get("core_analysis") or {}).get("tm_lifecycle") or {}
    ren = lc.get("renewal_audit") or {}
    drills = list(lc.get("procedure_drilldowns") or [])
    cont = lc.get("contested_marks") or {}
    lit = lc.get("litigation_audit") or {}
    ent = str(lc.get("enterprise") or "目标企业")
    wb = openpyxl.Workbook()

    # Sheet 1: 审计总览与续展预警汇总
    ws1 = wb.active
    ws1.title = "审计总览与续展预警"
    r = _xl_banner(ws1, 3, f"{ent} · 商标全生命周期续展预警与侵权维权审计总览", f"审计基准日：{lc.get('ref_date', '-')}")
    ws1.cell(r, 1, "一、核心审计指标").font = _XL_SFONT
    r = _xl_table(
        ws1, r + 1,
        ["指标名称", "当前值", "口径说明"],
        [[m.get("label"), m.get("value"), m.get("hint")] for m in (payload.get("metrics") or [])],
        [26, 22, 60], wrap_cols={3},
    )
    ws1.cell(r, 1, "二、法定10年续展倒计时分桶汇总").font = _XL_SFONT
    r = _xl_table(
        ws1, r + 1,
        ["续展预警分级", "样本件数", "实务处置建议"],
        [
            ["已届满/超期", int(ren.get("expired_count") or 0), "立即核验续展受理书或宽展期状态，确认是否存在公开库同步延迟"],
            ["1年内急需续展", int(ren.get("urgent_1y_count") or 0), "已进入《商标法》第40条法定12个月续展窗口，优先排期递交续展"],
            ["2年内续展预警", int(ren.get("warn_2y_count") or 0), "纳入下一财年知产续展预算清单，提前复核使用状态与代理机构"],
            ["安全在期", int(ren.get("safe_count") or 0), "专有权剩余超过2年，保持常态监测"],
        ],
        [24, 14, 68], wrap_cols={3}, center_cols={1},
    )
    ws1.cell(r, 1, "三、主要核查结果").font = _XL_SFONT
    _xl_table(
        ws1, r + 1,
        ["核查类别", "核心标题", "详细证据与行动建议"],
        [[c["tag"], c["title"], c["body"]] for c in _extract_exec_cards(payload)],
        [22, 34, 64], wrap_cols={2, 3},
    )
    ws1.freeze_panes = "A6"

    # Sheet 2: 法定10年续展倒计时清单
    ws2 = wb.create_sheet("法定10年续展倒计时清单")
    ren_recs = list(ren.get("records") or [])
    r2 = _xl_banner(ws2, 10, f"{ent} · 已注册商标法定 10 年续展倒计时明细", str(ren.get("sampling_note") or ""))
    _xl_table(
        ws2, r2,
        ["续展预警分级", "商标名称", "注册号", "国际分类", "专有权起算日", "续展届满日", "剩余期说明", "续展窗开启日", "宽展截止日", "代理机构"],
        [[x.get("续展预警分级"), x.get("商标名称"), x.get("注册号"), x.get("国际分类"), x.get("专有权起算日"), x.get("续展届满日"), x.get("剩余期说明"), x.get("法定续展窗开启日"), x.get("宽展截止日"), x.get("代理机构")] for x in ren_recs],
        [16, 20, 14, 18, 13, 13, 18, 13, 13, 28], wrap_cols={2, 10}, center_cols={1, 3, 5, 6, 8, 9},
    )
    ws2.freeze_panes = "A5"

    # Sheet 3: 重点商标流程穿透台账
    ws3 = wb.create_sheet("重点商标流程穿透台账")
    r3 = _xl_banner(ws3, 9, f"{ent} · 重点临期商标官方全流程穿透明细", f"共穿透 {len(drills)} 件高优先级商标详情")
    _xl_table(
        ws3, r3,
        ["商标名称", "注册号", "国际分类", "预警分级", "专有权起止日", "流程节点数", "续展公告次", "最新官方流程", "核心商品/服务与群组"],
        [[d.get("商标名称"), d.get("注册号"), d.get("国际分类"), d.get("续展预警分级"), f"{d.get('专有权起算日')} ~ {d.get('续展届满日')}", d.get("流程节点数"), d.get("续展公告次数"), f"{d.get('最新流程日期')} {d.get('最新流程节点')}", f"{d.get('核心商品服务')}（群组：{d.get('类似群组')}）"] for d in drills],
        [20, 14, 16, 15, 24, 12, 12, 28, 38], wrap_cols={1, 8, 9}, center_cols={2, 4, 6, 7},
    )
    ws3.freeze_panes = "A5"

    # Sheet 4: 撤三异议与驳回复审台账
    ws4 = wb.create_sheet("撤三异议与驳回复审台账")
    cont_recs = list(cont.get("records") or [])
    r4 = _xl_banner(ws4, 6, f"{ent} · 撤销/无效宣告审查与驳回复审风险样本", f"全库撤三/无效审查 {int(cont.get('cancel_review_total') or 0):,} 件 | 驳回复审 {int(cont.get('refusal_review_total') or 0):,} 件 | 异议 {int(cont.get('objection_total') or 0):,} 件")
    _xl_table(
        ws4, r4,
        ["当前风险状态", "商标名称", "注册/申请号", "国际分类", "申请日期", "代理机构"],
        [[c.get("当前风险状态"), c.get("商标名称"), c.get("注册/申请号"), c.get("国际分类"), c.get("申请日期"), c.get("代理机构")] for c in cont_recs],
        [24, 22, 16, 18, 13, 30], wrap_cols={2, 6}, center_cols={1, 3, 5},
    )
    ws4.freeze_panes = "A5"

    # Sheet 5: 商标侵权维权开庭清单
    ws5 = wb.create_sheet("商标侵权维权开庭清单")
    tm_cases = list(lit.get("tm_dispute_records") or [])
    r5 = _xl_banner(ws5, 7, f"{ent} · 商标侵权与不正当竞争开庭台账", f"开庭{hearing_disclosure(lit)} | 样本涉商标/不正当竞争 {int(lit.get('tm_dispute_count') or 0)} 条（当年/近期 {int(lit.get('tm_current_count') or 0)} 条 / 历史 {int(lit.get('tm_historical_count') or 0)} 条）")
    _xl_table(
        ws5, r5,
        ["时效分层", "案由", "案号", "日期/年份", "开庭法院", "公告类型", "相关当事人"],
        [[h.get("时效分层"), h.get("案由"), h.get("案号"), h.get("公告日期"), h.get("开庭法院"), h.get("公告类型"), h.get("相关当事人")] for h in tm_cases],
        [14, 22, 24, 14, 26, 18, 40], wrap_cols={2, 5, 7}, center_cols={1, 4},
    )
    ws5.freeze_panes = "A5"

    _append_caliber_sheet(wb, payload, "lifecycle")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


# --------------------------------------------------------------------------- #
# Word DOCX Builder (Navy Executive Cover + 2x Retina In-Memory SVG Charts)
# --------------------------------------------------------------------------- #

def _extract_labeled_svgs(html_str: str) -> List[Tuple[str, str]]:
    """Extract (chart_title, svg_markup) pairs from in-memory rendered HTML."""
    out: List[Tuple[str, str]] = []
    card_re = re.compile(
        r'<div class="chart-card">.*?<div class="panel-title">(?:<span>(.*?)</span>|([^<]+)).*?<div class="chart-static">(<svg\b.*?</svg>)</div>',
        flags=re.S | re.I,
    )
    for m in card_re.finditer(html_str):
        raw_t = m.group(1) if m.group(1) is not None else (m.group(2) or "")
        t = _html.unescape(re.sub(r"<[^>]+>", "", raw_t)).strip()
        svg = m.group(3)
        if svg and "<svg" in svg:
            out.append((t or f"图 {len(out) + 1}", svg))
    return out


from chart_evidence import bind_chart_sources, launch_chart_browser


@bind_chart_sources
def _rasterize_svgs_to_pngs(svgs: Sequence[Tuple[str, str]]) -> List[Tuple[str, bytes]]:
    """Render SVGs to crisp 2x Retina PNG bytes via a single in-memory Playwright Chromium session."""
    if not svgs:
        return []
    rendered: List[Tuple[str, bytes]] = []
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = launch_chart_browser(p)
        try:
            page = browser.new_page(viewport={"width": 1080, "height": 420}, device_scale_factor=2)
            for title, svg in svgs:
                doc_html = (
                    "<!doctype html><html><head><meta charset='utf-8'>"
                    "<style>body{margin:0;padding:8px;background:#fff;display:inline-block;}"
                    "svg{display:block;width:960px;height:auto;}</style></head>"
                    f"<body><div id='box'>{svg}</div></body></html>"
                )
                page.set_content(doc_html, wait_until="load")
                loc = page.locator("#box")
                png_bytes = loc.screenshot(type="png")
                if png_bytes:
                    rendered.append((title, png_bytes))
        finally:
            browser.close()
    if len(rendered) < len(svgs):
        raise RuntimeError(f"Word 图表 PNG 光栅化不完整（预期 {len(svgs)} 张，实得 {len(rendered)} 张）")
    return rendered


def _render_chart_specs_to_pngs(chart_specs: Sequence[Tuple[str, Mapping[str, Any]]]) -> List[Tuple[str, bytes]]:
    """Render ECharts specs strictly in memory (Node SSR SVG -> 2x Retina PNG), writing zero HTML to disk."""
    if not chart_specs:
        return []
    vendor_path = pathlib.Path(__file__).resolve().parents[1] / "assets" / "vendor" / "echarts.min.js"
    cards_html = "".join(_chart_card(title, "", spec) for title, spec in chart_specs)
    mini_doc = f"<!doctype html><html><head><meta charset='utf-8'></head><body>{cards_html}</body></html>"
    embedded_html = embed_static_charts(mini_doc, vendor_path)
    svg_pairs = _extract_labeled_svgs(embedded_html)
    if len(svg_pairs) != len(chart_specs):
        raise RuntimeError(f"离线图表 SVG 预渲染数量异常（预期 {len(chart_specs)}，实得 {len(svg_pairs)}）")
    return _rasterize_svgs_to_pngs(svg_pairs)


def _clip(text: Any, max_len: int) -> str:
    s = _clean_text(text, "-")
    if len(s) <= max(max_len, 110):
        return s
    from docx_report_kit import _fit_complete_clauses

    return _fit_complete_clauses(s, max_chars=max(max_len, 110), end_period=False)


def _docx_set_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(old)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def _docx_set_cell_width(cell, width_cm: float) -> None:
    cell.width = Cm(width_cm)
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcW")):
        tc_pr.remove(old)
    dxa = max(120, int(round(width_cm * 566.93)))
    tc_w = OxmlElement("w:tcW")
    tc_w.set(qn("w:w"), str(dxa))
    tc_w.set(qn("w:type"), "dxa")
    tc_pr.append(tc_w)


def _docx_set_margins(cell, top: int = 70, bottom: int = 70, left: int = 90, right: int = 90) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for old in tc_pr.findall(qn("w:tcMar")):
        tc_pr.remove(old)
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _docx_set_row_repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))


def _docx_set_row_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def _docx_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    tbl_pr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="8" w:space="0" w:color="{_NAVY}"/>'
        '<w:left w:val="none"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{_NAVY}"/>'
        '<w:right w:val="none"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '</w:tblBorders>'
    ))


def _docx_run(p, text: str, *, size: float = 9.5, bold: bool = False, color: str = _INK) -> None:
    r = p.add_run(_clean_text(text, ""))
    r.font.name = "PingFang SC"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "PingFang SC")
    r.font.size = Pt(size)
    r.bold = bold
    r.font.color.rgb = RGBColor.from_string(color)


def _docx_para(doc: docx.Document, text: str, *, size: float = 9.5, bold: bool = False, color: str = _INK, space_before: float = 2, space_after: float = 5) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.32
    _docx_run(p, text, size=size, bold=bold, color=color)


def _docx_sec_heading(doc: docx.Document, idx: int, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(13)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    cn = _CN_NUMS[idx] if idx < len(_CN_NUMS) else str(idx + 1)
    _docx_run(p, f"{cn}、{title}", size=13, bold=True, color=_NAVY)


def _docx_sub_heading(doc: docx.Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    _docx_run(p, title, size=10.5, bold=True, color=_ACCENT)


def _docx_callout_box(
    doc: docx.Document,
    title: str,
    body: str,
    *,
    fill_hex: str = "F0F9FF",
    border_hex: str = _ACCENT,
    title_color: str = _NAVY,
) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tbl_pr = tbl._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    tbl_pr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '</w:tblBorders>'
    ))
    cell = tbl.cell(0, 0)
    _docx_set_cell_width(cell, 17.4)
    _docx_set_shading(cell, fill_hex)
    _docx_set_margins(cell, top=100, bottom=100, left=140, right=120)
    _docx_set_row_cant_split(tbl.rows[0])
    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(3)
    _docx_run(p0, title, size=10.0, bold=True, color=title_color)
    p1 = cell.add_paragraph()
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(0)
    p1.paragraph_format.line_spacing = 1.3
    _docx_run(p1, body, size=9.2, color=_INK)


def _docx_status_style(val_txt: str, col_idx: int) -> Tuple[str, bool]:
    """Subtle institutional semantic color coding for short status/risk badge cells."""
    s = val_txt.strip()
    if len(s) <= 22:
        if any(k in s for k in ("高冲突", "高关注", "已届满", "超期", "有效阻断", "当年/近期", "精确同名")):
            return _RISK, True
        if any(k in s for k in ("中冲突", "中关注", "1年内急需", "2年内续展", "审查异议", "驳回复审", "撤销/无效", "商标异议", "重兵对垒")):
            return _WARN, True
        if any(k in s for k in ("未见冲突", "安全在期", "低风险", "核心发现", "商标已注册")) or s.startswith("已布局"):
            return _UP, True
        if any(k in s for k in ("未布局", "历史年份", "已无效", "未披露")):
            return _MUTED, (col_idx == 0)
    return _INK, (col_idx == 0)


def _docx_add_table(
    doc: docx.Document,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    col_widths_cm: Sequence[float],
    *,
    font_size: float = 8.4,
) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    _docx_table_borders(t)
    hdr = t.rows[0]
    _docx_set_row_repeat_header(hdr)
    _docx_set_row_cant_split(hdr)
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        _docx_set_cell_width(cell, col_widths_cm[i])
        _docx_set_shading(cell, _NAVY)
        _docx_set_margins(cell, top=80, bottom=80, left=80, right=80)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        _docx_run(p, str(h), size=8.6, bold=True, color="FFFFFF")

    actual_rows = list(rows) if rows else [["暂无对应公开明细记录"] + ["-"] * (len(headers) - 1)]
    for r_idx, rvals in enumerate(actual_rows):
        row = t.add_row()
        _docx_set_row_cant_split(row)
        bg = _ZEBRA if r_idx % 2 == 1 else "FFFFFF"
        for i, v in enumerate(rvals):
            cell = row.cells[i]
            _docx_set_cell_width(cell, col_widths_cm[i])
            _docx_set_shading(cell, bg)
            _docx_set_margins(cell, top=55, bottom=55, left=80, right=80)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.2
            txt = _clean_text(v)
            color, is_bold = _docx_status_style(txt, i)
            _docx_run(p, txt, size=font_size, bold=is_bold, color=color)


def _docx_add_figure(doc: docx.Document, fig_no: int, title: str, png_bytes: bytes) -> None:
    p_cap = doc.add_paragraph()
    p_cap.paragraph_format.space_before = Pt(8)
    p_cap.paragraph_format.space_after = Pt(3)
    p_cap.paragraph_format.keep_with_next = True
    _docx_run(p_cap, f"图 {fig_no}  {title}", size=9.5, bold=True, color=_NAVY)
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(0)
    p_img.paragraph_format.space_after = Pt(6)
    p_img.add_run().add_picture(io.BytesIO(png_bytes), width=Cm(16.2))


def _docx_init_document(target: str, cover_tag: str, gen_date: str) -> docx.Document:
    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.8)
        sec.bottom_margin = Cm(1.8)
        sec.left_margin = Cm(1.8)
        sec.right_margin = Cm(1.8)
        sec.different_first_page_header_footer = True
        hdr_p = sec.header.paragraphs[0]
        hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _docx_run(hdr_p, f"{target}  ｜  {cover_tag}", size=8.0, color=_MUTED)
        ftr_p = sec.footer.paragraphs[0]
        ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _docx_run(ftr_p, f"{target} · 商标专项分析报告  ｜  分析基准日期：{gen_date}", size=8.0, color=_MUTED)
    return doc


def _docx_add_cover(
    doc: docx.Document,
    *,
    cover_tag: str,
    title: str,
    subtitle: str,
    metrics: Sequence[Mapping[str, Any]],
) -> None:
    cov_tbl = doc.add_table(rows=1, cols=1)
    cov_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cov_tbl.autofit = False
    c0 = cov_tbl.cell(0, 0)
    _docx_set_cell_width(c0, 17.4)
    _docx_set_shading(c0, _COVER_BG)
    _docx_set_margins(c0, top=280, bottom=280, left=240, right=240)
    p_tag = c0.paragraphs[0]
    p_tag.paragraph_format.space_after = Pt(6)
    _docx_run(p_tag, cover_tag, size=10, bold=True, color="93C5FD")
    p_title = c0.add_paragraph()
    p_title.paragraph_format.space_after = Pt(8)
    _docx_run(p_title, title, size=17.5, bold=True, color="FFFFFF")
    p_sub = c0.add_paragraph()
    p_sub.paragraph_format.space_after = Pt(0)
    _docx_run(p_sub, subtitle, size=9.2, color="CBD5E1")

    kpi_rows = [m for m in metrics if isinstance(m, Mapping)][:7]
    if kpi_rows:
        p_sp = doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(10)
        p_sp.paragraph_format.space_after = Pt(4)
        p_sp.paragraph_format.keep_with_next = True
        _docx_run(p_sp, "核心量化指标一览", size=11, bold=True, color=_NAVY)
        table_rows = []
        for m in kpi_rows:
            val = _clean_text(m.get("value"))
            delta = _clean_text(m.get("delta"), "")
            val_disp = f"{val}（{delta}）" if delta and delta != "-" and delta not in val else val
            table_rows.append([m.get("label"), val_disp, m.get("hint")])
        _docx_add_table(
            doc,
            ["核心指标", "当前值", "口径说明"],
            table_rows,
            [4.4, 3.8, 9.2],
        )

    doc.add_page_break()


def _docx_add_appendices(doc: docx.Document, payload: Mapping[str, Any], mode: str) -> None:
    """Append strictly ONLY 口径与边界 + 指标口径与专业术语注释 (zero 数据问题发现以及处理方式)."""
    cal = _extract_caliber(payload)
    p_a1 = doc.add_paragraph()
    p_a1.paragraph_format.space_before = Pt(13)
    p_a1.paragraph_format.space_after = Pt(5)
    p_a1.paragraph_format.keep_with_next = True
    _docx_run(p_a1, "附录一：口径与边界", size=13, bold=True, color=_NAVY)
    _docx_add_table(
        doc,
        ["口径项", "边界与参考依据说明"],
        [
            ["数据范围", cal["data_scope"]],
            ["参考依据", cal["reference_basis"]],
            ["需要注意的点", cal["attention_text"]],
        ],
        [3.4, 14.0],
    )

    p_a2 = doc.add_paragraph()
    p_a2.paragraph_format.space_before = Pt(13)
    p_a2.paragraph_format.space_after = Pt(5)
    p_a2.paragraph_format.keep_with_next = True
    _docx_run(p_a2, "附录二：指标口径与专业术语注释", size=13, bold=True, color=_NAVY)
    _docx_add_table(
        doc,
        ["专业术语", "口径释义"],
        [[t, d] for t, d in _SCENARIO_GLOSSARY.get(mode, _SCENARIO_GLOSSARY["enterprise"])],
        [4.2, 13.2],
    )


def _compute_enterprise_renewal_buckets(
    records: Sequence[Mapping[str, Any]],
    ref_date: dt.date,
) -> Dict[str, Any]:
    """Stratify enterprise sample trademarks by statutory 10-year expiry/renewal window."""
    bucket_order = [
        ("已届满/超期", "立即核验宽展期与续展受理状态，防止核心专有权脱保失效"),
        ("1年内急需续展", "已进入法定续展申请窗口，优先排期提交续展申请并确认代理机构"),
        ("2年内续展预警", "提前纳入下一年度知产续展预算清单，核查主标商业使用留痕"),
        ("安全在期(>2年)", "处于稳定专有权保护期内，保持常态化侵权监控与撤三证据留存"),
        ("在审/无效或未披露", "跟踪在审申请审查节点，或核查已无效历史标是否存在权属断档"),
    ]
    counts: Counter[str] = Counter()
    exp_years: Counter[str] = Counter()
    enriched: List[Dict[str, Any]] = []
    dated_count = 0

    for rec in records:
        st_txt = str(rec.get("商标状态") or "")
        is_invalid_st = any(k in st_txt for k in ("无效", "注销", "已驳回", "失效", "终止")) and (
            "审查中" not in st_txt and "复审中" not in st_txt
        )
        end_d = _parse_iso_date(rec.get("专有权截止日"))
        beg_d = _parse_iso_date(rec.get("专有权起算日"))
        reg_d = _parse_iso_date(rec.get("注册日期"))
        due_d = None
        if not is_invalid_st:
            if end_d is not None:
                due_d = end_d
            elif beg_d is not None:
                due_d = _add_years_safe(beg_d, 10, minus_one_day=True)
            elif reg_d is not None:
                due_d = _add_years_safe(reg_d, 10, minus_one_day=True)

        days_left: Optional[int] = None
        if due_d is not None:
            dated_count += 1
            days_left = (due_d - ref_date).days
            exp_years[str(due_d.year)] += 1
            if days_left < 0:
                bucket, rank = "已届满/超期", 0
            elif days_left <= 365:
                bucket, rank = "1年内急需续展", 1
            elif days_left <= 730:
                bucket, rank = "2年内续展预警", 2
            else:
                bucket, rank = "安全在期(>2年)", 3
        else:
            bucket, rank = "在审/无效或未披露", 4
        counts[bucket] += 1
        enriched.append({
            **dict(rec),
            "_due_date": (end_d.isoformat() if end_d else (due_d.isoformat() if due_d else "-")),
            "_days_left": days_left,
            "_bucket": bucket,
            "_rank": rank,
        })

    enriched.sort(
        key=lambda r: (
            r["_rank"],
            r["_days_left"] if r["_days_left"] is not None else 999999,
            str(r.get("商标名称") or ""),
        )
    )
    total_n = max(1, len(records))
    bucket_rows = [
        {
            "bucket": b_name,
            "count": counts[b_name],
            "pct": round(counts[b_name] / total_n * 100.0, 1) if records else 0.0,
            "action": b_act,
        }
        for b_name, b_act in bucket_order
        if counts[b_name] > 0 or b_name in ("已届满/超期", "1年内急需续展", "2年内续展预警", "安全在期(>2年)")
    ]
    return {
        "ref_date": ref_date.isoformat(),
        "total_sample": len(records),
        "dated_count": dated_count,
        "counts": dict(counts),
        "bucket_rows": bucket_rows,
        "expiry_years": sorted(exp_years.items()),
        "prioritized_records": enriched,
    }


def _status_governance_hint(status: str) -> str:
    s = str(status or "")
    if "已注册" in s:
        return "核心有效专有权，按法定 10 年周期跟踪续展与三年使用证据留存"
    if "实质审查" in s or "申请中" in s:
        return "在审排队批次，密切跟踪审查意见书或部分驳回通知"
    if "初审公告" in s:
        return "进入 3 个月公告异议期，重点防范第三方恶意异议"
    if "驳回复审" in s:
        return "初审受阻状态，需结合在先引证标评估复审胜率与撤三配合"
    if "撤销" in s or "无效宣告" in s:
        return "面临撤三或无效宣告挑战，须立即固定近三年商业使用证据链"
    if "异议" in s:
        return "初审公告期遭遇第三方异议，须在法定期限内组织答辩材料"
    if "无效" in s or "注销" in s:
        return "历史已失效资产，核查核心主品牌及重点类别是否出现权属断档"
    return "保持常态化官方状态监测与权属档案同步"


def build_enterprise_docx(payload: Mapping[str, Any], out_path: pathlib.Path) -> pathlib.Path:
    """Build institutional Word (.docx) report for single-enterprise trademark portfolio (`enterprise` mode)."""
    meta = get_scenario_meta("enterprise")
    subj = payload.get("subject") or {}
    ds = payload.get("data_source") or {}
    core = payload.get("core_analysis") or {}
    model = core.get("tm_matrix") or build_tm_matrix_model(payload, dry_run=bool(ds.get("dry_run")))
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    ch_sum = core.get("court_hearings_summary") if isinstance(core.get("court_hearings_summary"), Mapping) else {}
    dual = payload.get("risk_dual_track") if isinstance(payload.get("risk_dual_track"), Mapping) else {}

    target = str(subj.get("enterprise") or model.get("subject_name") or subj.get("match_raw") or "目标企业")
    gen_date = str(ds.get("generated_at") or model.get("generated_at") or "")[:10] or dt.date.today().isoformat()
    ref_date = _parse_iso_date(gen_date) or dt.date.today()

    year_rows = list(model.get("year_rows") or [])
    status_rows = list(model.get("status_rows") or [])
    type_rows = list(model.get("type_rows") or [])
    matrix_45 = list(model.get("matrix_45") or [])
    records = list(model.get("records") or core.get("search_records") or [])
    conflicts = list(model.get("conflicts") or [])
    covered_cnt = int(model.get("covered_count") or 0)
    missing_core = list(model.get("missing_core") or [])

    ren_info = _compute_enterprise_renewal_buckets(records, ref_date)

    # Assemble chart specs strictly in memory -> 2x Retina PNGs (guaranteed >= 2 charts)
    chart_specs: List[Tuple[str, Dict[str, Any]]] = []
    chart_keys: List[str] = []

    if year_rows:
        chart_specs.append((
            "年度商标申请量与注册量走势（独立队列）",
            {
                "type": "line",
                "area": False,
                "x": [str(r["year"]) for r in year_rows],
                "series": [
                    {"name": "年度申请", "data": [int(r["apply"]) for r in year_rows]},
                    {"name": "年度注册", "data": [int(r["reg"]) for r in year_rows]},
                ],
                "showLabel": len(year_rows) <= 6,
            },
        ))
        chart_keys.append("trend")

    if status_rows:
        sorted_st = sorted(status_rows, key=lambda x: -int(x.get("count") or 0))
        if len(sorted_st) > 6:
            pie_data = [{"name": s["status"], "value": int(s["count"])} for s in sorted_st[:5]]
            other_v = sum(int(s["count"]) for s in sorted_st[5:])
            if other_v > 0:
                pie_data.append({"name": "其他状态", "value": other_v})
        else:
            pie_data = [{"name": s["status"], "value": int(s["count"])} for s in sorted_st if int(s["count"]) > 0]
        if pie_data:
            chart_specs.append((
                "全库商标法律状态构成占比（件数）",
                {"type": "pie", "donut": True, "data": pie_data},
            ))
            chart_keys.append("status")

    if type_rows:
        top_t = sorted(type_rows, key=lambda x: -int(x.get("count") or 0))[:10][::-1]
        chart_specs.append((
            "重点尼斯国际分类商标布局件数分布（件数）",
            {
                "type": "bar",
                "orient": "h",
                "gridLeft": 125,
                "names": [_clip(t["tm_class"], 14) for t in top_t],
                "values": [int(t["count"]) for t in top_t],
            },
        ))
        chart_keys.append("types")

    if ren_info["dated_count"] > 0:
        b_chart_rows = [b for b in ren_info["bucket_rows"] if b["count"] > 0]
        chart_specs.append((
            "样本商标法定 10 年续展紧急度分层（件数）",
            {
                "type": "bar",
                "orient": "v",
                "names": [b["bucket"] for b in b_chart_rows],
                "values": [int(b["count"]) for b in b_chart_rows],
            },
        ))
        chart_keys.append("renewal")

    top_courts = [c for c in (ch_sum.get("top_courts") or []) if isinstance(c, Mapping) and int(c.get("count") or 0) > 0]
    if top_courts:
        tc_plot = top_courts[:8][::-1]
        chart_specs.append((
            "商标侵权与不正当竞争高频开庭法院分布（件次）",
            {
                "type": "bar",
                "orient": "h",
                "gridLeft": 195,
                "names": [_clip(c.get("court"), 18) for c in tc_plot],
                "values": [int(c.get("count") or 0) for c in tc_plot],
            },
        ))
        chart_keys.append("courts")

    # Guarantee >= 2 charts even on sparse/dry-run payloads
    if len(chart_specs) < 2:
        chart_specs.append((
            "第 1~45 类尼斯国际分类覆盖概况（类别数）",
            {
                "type": "pie",
                "donut": True,
                "data": [
                    {"name": "已覆盖类别", "value": covered_cnt},
                    {"name": "未覆盖空白类别", "value": max(0, 45 - covered_cnt)},
                ],
            },
        ))
        chart_keys.append("coverage_fallback")

    png_list = _render_chart_specs_to_pngs(chart_specs)
    png_map: Dict[str, Tuple[str, bytes]] = {
        k: png_list[i] for i, k in enumerate(chart_keys) if i < len(png_list)
    }

    doc = _docx_init_document(target, meta["cover_tag"], gen_date)
    _docx_add_cover(
        doc,
        cover_tag=meta["cover_tag"],
        title=f"{target} · {meta['report_title_suffix']}",
        subtitle=f"分析基准日期：{gen_date}  ｜  数据来源：公开商标登记、尼斯分类统计与司法开庭公告  ｜  结构化专项决策报告",
        metrics=payload.get("metrics") or model.get("kpis") or [],
    )

    sec_idx = 0
    fig_no = 1

    # Chapter 1: Portfolio Scale, Legal Status & 10-Year Evolution
    _docx_sec_heading(doc, sec_idx, "商标资产规模、法律状态构成与演进趋势")
    sec_idx += 1
    prof = core.get("profile_overview") if isinstance(core.get("profile_overview"), Mapping) else {}
    tot_tm = _clean_text(prof.get("商标总数"))
    val_tm = _clean_text(prof.get("有效商标数"))
    inv_tm = _clean_text(prof.get("无效商标数"))
    yr_tm = _clean_text(prof.get("近一年申请数"))
    _docx_para(
        doc,
        f"截至分析基准日（{gen_date}），「{target}」累计公开商标总量 {tot_tm} 件，其中当前有效商标 {val_tm} 件、历史无效商标 {inv_tm} 件，本年度新申请 {yr_tm} 件，国际分类覆盖 {covered_cnt}/45 类。"
        "年度申请量与注册量分属不同审查队列，下文结合全库状态分布与十年节奏对资产健康度与在审敞口作结构化拆解。",
    )
    if "trend" in png_map:
        _docx_add_figure(doc, fig_no, png_map["trend"][0], png_map["trend"][1])
        fig_no += 1
    if "status" in png_map:
        _docx_add_figure(doc, fig_no, png_map["status"][0], png_map["status"][1])
        fig_no += 1

    st_sum = sum(int(s.get("count") or 0) for s in status_rows) or 1
    st_tbl_rows = [
        [
            s.get("status"),
            f"{int(s.get('count') or 0):,} 件",
            f"约 {int(s.get('count') or 0) / st_sum * 100:.1f}%",
            _status_governance_hint(str(s.get("status") or "")),
        ]
        for s in sorted(status_rows, key=lambda x: -int(x.get("count") or 0))
    ]
    _docx_sub_heading(doc, "全库商标法律状态分层明细")
    _docx_add_table(
        doc,
        ["法律状态", "商标件数", "占比(约)", "知产治理关注要点"],
        st_tbl_rows,
        [3.8, 2.2, 2.0, 9.4],
    )

    # Chapter 2: 45-Class Nice Defense Matrix
    _docx_sec_heading(doc, sec_idx, "45 类尼斯国际分类防线矩阵与核心类目布局")
    sec_idx += 1
    def_summary = (
        f"核心数字与通用防御类（第9/35/42/7/41类）尚存未覆盖盲区：{', '.join(missing_core)}，建议结合业务拓展优先评估补注。"
        if missing_core
        else "第 9 类（科学仪器）、第 35 类（广告销售）、第 42 类（科技服务）、第 38 类（通讯服务）、第 41 类（教育娱乐）及第 45 类（社会服务）等常见核心防御类别均已覆盖。"
    )
    _docx_para(
        doc,
        f"企业当前在全部 45 个尼斯国际分类中已覆盖 {covered_cnt}/45 类（商品类 1–34 类与服务类 35–45 类）。{def_summary}",
    )
    if "types" in png_map:
        _docx_add_figure(doc, fig_no, png_map["types"][0], png_map["types"][1])
        fig_no += 1
    elif "coverage_fallback" in png_map:
        _docx_add_figure(doc, fig_no, png_map["coverage_fallback"][0], png_map["coverage_fallback"][1])
        fig_no += 1

    if type_rows:
        tp_sum = sum(int(t.get("count") or 0) for t in type_rows) or 1
        tp_tbl_rows = []
        for idx_t, t in enumerate(sorted(type_rows, key=lambda x: -int(x.get("count") or 0))):
            cnt = int(t.get("count") or 0)
            cls_nm = str(t.get("tm_class") or "-")
            role_txt = "归入其余多类汇总统计" if "其他" in cls_nm else ("商标件数较多的类别" if idx_t < 2 else "关联/防御核心类")
            tp_tbl_rows.append([cls_nm, f"{cnt:,} 件", f"约 {cnt / tp_sum * 100:.1f}%", role_txt])
        _docx_sub_heading(doc, "商标件数较多的尼斯分类统计汇总")
        _docx_add_table(
            doc,
            ["尼斯国际分类", "商标件数", "占比(约)", "防线角色定位"],
            tp_tbl_rows,
            [4.6, 2.6, 2.2, 8.0],
        )

    # Full 45-class matrix (compact 2-pair x 23 rows)
    def _fmt_ent_cell(c: Optional[Mapping[str, Any]]) -> List[str]:
        if not c:
            return ["", "", ""]
        if c.get("covered"):
            cnt = int(c.get("count") or 0)
            if c.get("count_exact", True) and cnt > 0:
                st_str = f"已布局（{cnt:,} 件）"
            elif cnt > 0:
                st_str = f"已布局（样本 {cnt} 件）"
            else:
                st_str = "已布局（含于其他统计）"
        else:
            st_str = "未布局（空白）"
        return [str(c.get("class_label") or ""), str(c.get("name") or ""), st_str]

    half = (len(matrix_45) + 1) // 2
    m45_rows = []
    for i in range(half):
        left = matrix_45[i]
        right = matrix_45[i + half] if (i + half) < len(matrix_45) else None
        m45_rows.append(_fmt_ent_cell(left) + _fmt_ent_cell(right))
    _docx_sub_heading(doc, "第 1~45 类尼斯国际分类全景防线矩阵")
    _docx_add_table(
        doc,
        ["分类", "类别名称", "布局状态", "分类", "类别名称", "布局状态"],
        m45_rows,
        [1.5, 2.3, 4.9, 1.5, 2.3, 4.9],
        font_size=8.0,
    )

    # Chapter 3: Statutory 10-Year Expiry/Renewal Buckets & Core Samples
    _docx_sec_heading(doc, sec_idx, "商标专有权到期续展分层与核心样本审计")
    sec_idx += 1
    agents = Counter(
        str(r.get("代理机构")).strip()
        for r in records
        if str(r.get("代理机构") or "").strip() not in ("", "-", "无")
    )
    ag_note = ""
    if agents and records:
        top_ag, top_ag_cnt = agents.most_common(1)[0]
        ag_note = f"样本识别合作代理机构 {len(agents)} 家，主力代理「{top_ag}」承办 {top_ag_cnt} 件（约 {top_ag_cnt / len(records) * 100:.1f}%），建议建立双通道续展预警机制避免单点漏续。"
    urgent_cnt = int(ren_info["counts"].get("已届满/超期", 0)) + int(ren_info["counts"].get("1年内急需续展", 0))
    _docx_para(
        doc,
        f"对本次采集的 {ren_info['total_sample']} 件商标明细样本（其中含专有权届满日/起算日记录 {ren_info['dated_count']} 件）按《商标法》10 年专有权周期与基准日（{gen_date}）分层测算：检出已届满/超期 {ren_info['counts'].get('已届满/超期', 0)} 件、1 年内急需续展 {ren_info['counts'].get('1年内急需续展', 0)} 件（合计近迫续展敞口 {urgent_cnt} 件）、2 年内续展预警 {ren_info['counts'].get('2年内续展预警', 0)} 件、安全在期 {ren_info['counts'].get('安全在期(>2年)', 0)} 件。{ag_note}",
    )
    if "renewal" in png_map:
        _docx_add_figure(doc, fig_no, png_map["renewal"][0], png_map["renewal"][1])
        fig_no += 1

    _docx_sub_heading(doc, "样本商标法定续展紧急度分层汇总")
    _docx_add_table(
        doc,
        ["续展紧急度分级", "样本件数", "占样本比", "续展与合规管控建议"],
        [
            [b["bucket"], f"{b['count']} 件", f"{b['pct']:.1f}%", b["action"]]
            for b in ren_info["bucket_rows"]
        ],
        [3.4, 2.0, 2.0, 10.0],
    )

    _docx_sub_heading(doc, "临期预警与核心代表性商标样本明细（按续展紧急度优先排序）")
    sample_top = ren_info["prioritized_records"][:20]
    _docx_add_table(
        doc,
        ["商标名称", "注册/申请号", "国际分类", "商标状态", "专有权截止日", "续展分级", "代理机构"],
        [
            [
                _clip(r.get("商标名称"), 16),
                r.get("申请号"),
                _clip(r.get("国际分类"), 12),
                _clip(r.get("商标状态"), 12),
                r.get("_due_date"),
                r.get("_bucket"),
                _clip(r.get("代理机构"), 16),
            ]
            for r in sample_top
        ],
        [2.6, 1.9, 2.2, 2.1, 2.1, 2.5, 4.0],
        font_size=8.0,
    )

    if conflicts:
        _docx_sub_heading(doc, "跨主体近似注册线索（扩展检索）")
        _docx_add_table(
            doc,
            ["商标名称", "注册/申请号", "国际分类", "当前状态", "申请人"],
            [
                [c.get("tm_name"), c.get("reg_no"), c.get("tm_class"), c.get("status"), c.get("applicant")]
                for c in conflicts[:12]
            ],
            [3.2, 2.4, 2.6, 2.8, 6.4],
        )

    # Chapter 4: Defense Findings & Governance Recommendations
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    if findings:
        _docx_sec_heading(doc, sec_idx, "商标核查结果和维护建议")
        sec_idx += 1
        _docx_add_table(
            doc,
            ["核查事项", "核心主题", "关注级别", "客观事实依据", "实务防护建议"],
            [
                [f.get("layer"), f.get("title"), f.get("risk_level"), f.get("evidence"), f.get("action")]
                for f in findings
            ],
            [2.2, 3.0, 1.8, 5.4, 5.0],
            font_size=8.2,
        )

    # Chapter 5: Litigation / Dispute Risk Dual-Track (if any)
    has_lit = bool(ch_sum.get("sample_hearings") or ch_sum.get("total_hearings") or dual.get("verdict"))
    if has_lit:
        _docx_sec_heading(doc, sec_idx, "商标侵权维权涉诉审计与风险时效分层（当年/近期 vs 历史）")
        sec_idx += 1
        verdict = str(dual.get("verdict") or "")
        cutoff = str(dual.get("cutoff_date") or ch_sum.get("cutoff_date") or "-")
        tm_cur = int(ch_sum.get("tm_current_count") or 0)
        tm_hist = int(ch_sum.get("tm_historical_count") or 0)
        tm_disp = int(ch_sum.get("tm_dispute_count") or 0)
        tot_h = int(ch_sum.get("total_hearings") or 0)
        samp_h = int(ch_sum.get("sample_hearings") or 0)
        hearing_counts = ch_sum.get("scope_note") or f"{tot_h:,} 条 / {samp_h} 条"
        tm_share = float(ch_sum.get("tm_share_pct") or 0.0)
        if verdict:
            fill_c = "FEF2F2" if tm_cur >= 5 else ("FFFBEB" if tm_disp >= 1 else "ECFDF5")
            bord_c = _RISK if tm_cur >= 5 else (_WARN if tm_disp >= 1 else _UP)
            _docx_callout_box(
                doc,
                f"近期及历史案件（切分基准：{cutoff} 起近 12 个月 / 当年案号）",
                f"{verdict}。公开开庭公告{hearing_disclosure(ch_sum)}，核查样本 {samp_h} 条中精准剥离涉商标侵权/不正当竞争 {tm_disp} 条（占比 {tm_share:.1f}%），其中当年/近 12 个月 {tm_cur} 条、历史年份 {tm_hist} 条。",
                fill_hex=fill_c,
                border_hex=bord_c,
                title_color=bord_c,
            )

        if "courts" in png_map:
            _docx_add_figure(doc, fig_no, png_map["courts"][0], png_map["courts"][1])
            fig_no += 1

        reason_txt = "、".join(
            f"{r.get('reason')}({r.get('count')}条)"
            for r in (ch_sum.get("tm_reason_dist") or [])[:4]
            if isinstance(r, Mapping)
        ) or "-"
        court_txt = "、".join(
            f"{c.get('court')}({c.get('count')}次)"
            for c in top_courts[:4]
        ) or "-"
        _docx_sub_heading(doc, "涉商标侵权与不正当竞争开庭统计概览")
        _docx_add_table(
            doc,
            ["核查指标", "统计结果", "结构说明"],
            [
                ["开庭公告总披露 / 核查样本", hearing_counts, "按公开开庭公告全量披露与近期抽样核查口径统计"],
                ["涉商标侵权与不正当竞争", f"{tm_disp} 条（约 {tm_share:.1f}%）", f"核心案由分布：{reason_txt}"],
                ["当年/近 12 个月活跃案件", f"{tm_cur} 条", f"时效切分点 {cutoff}（优先反映近期维权与侵权诉讼活跃度）"],
                ["历史年份参考案件", f"{tm_hist} 条", "早期年度历史开庭记录，用于观察长期维权惯性"],
                ["高频管辖法院 TOP4", f"{len(top_courts)} 家法院", court_txt],
            ],
            [4.2, 3.6, 9.6],
        )

        tm_cases = [r for r in (ch_sum.get("tm_dispute_records") or []) if isinstance(r, Mapping)]
        if tm_cases:
            tm_cases_sorted = sorted(
                tm_cases,
                key=lambda x: (0 if str(x.get("时效分层") or "") == "当年/近期" else 1, str(x.get("公告日期") or "")),
            )[:18]
            _docx_sub_heading(doc, "代表性商标侵权与不正当竞争开庭样本明细（当年/近期优先）")
            _docx_add_table(
                doc,
                ["时效分层", "案由", "案号", "日期/年份", "开庭法院", "相关当事人"],
                [
                    [
                        r.get("时效分层"),
                        _clip(r.get("案由"), 18),
                        _clip(r.get("案号"), 22),
                        r.get("公告日期"),
                        _clip(r.get("开庭法院"), 18),
                        _clip(r.get("相关当事人"), 24),
                    ]
                    for r in tm_cases_sorted
                ],
                [1.9, 2.9, 3.2, 2.0, 3.4, 4.0],
                font_size=8.0,
            )

    _docx_add_appendices(doc, payload, "enterprise")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def _extract_target_subclass_groups(
    records: Sequence[Mapping[str, Any]],
    target_classes: Sequence[int],
) -> Dict[int, List[Tuple[str, int]]]:
    """Extract 4-digit Nice similar-goods subclass group codes (e.g. 0901, 4220) per target class."""
    target_set = set(target_classes)
    per_cls: Dict[int, Counter[str]] = {c: Counter() for c in target_classes}
    for rec in records:
        cls_s = str(rec.get("国际分类") or "")
        m_cls = re.search(r"(?:第\s*)?0?(\d{1,2})(?:\s*[-类\s]|$)", cls_s)
        if not m_cls:
            continue
        cno = int(m_cls.group(1))
        if target_set and cno not in target_set:
            continue
        goods = str(rec.get("商品服务项") or "")
        if not goods or goods == "-":
            continue
        codes = set(re.findall(r"[（(](\d{4})[)）]", goods))
        if codes:
            per_cls.setdefault(cno, Counter()).update(codes)
    return {c: cnt.most_common(6) for c, cnt in per_cls.items() if cnt}


def build_brand_conflict_docx(payload: Mapping[str, Any], out_path: pathlib.Path) -> pathlib.Path:
    """Build institutional Word (.docx) report for pre-registration brand conflict screening (`brand_conflict` mode)."""
    meta = get_scenario_meta("brand_conflict")
    subj = payload.get("subject") or {}
    ds = payload.get("data_source") or {}
    core = payload.get("core_analysis") or {}
    model = core.get("tm_matrix") or build_tm_matrix_model(payload, dry_run=bool(ds.get("dry_run")))
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}

    brand_kw = str(model.get("brand_keyword") or subj.get("brand_keyword") or subj.get("matchKeyword") or "拟注册品牌")
    subject_name = str(model.get("subject_name") or subj.get("enterprise") or subj.get("keywords") or brand_kw)
    gen_date = str(ds.get("generated_at") or model.get("generated_at") or "")[:10] or dt.date.today().isoformat()
    ref_date = _parse_iso_date(gen_date) or dt.date.today()

    target_classes = [int(c) for c in (model.get("target_classes") or []) if isinstance(c, int)]
    target_set = set(target_classes)
    matrix_45 = list(model.get("matrix_45") or [])
    target_matrix = list(model.get("target_matrix") or [])
    density = list(model.get("class_density_rows") or [])
    buckets = list(model.get("bucket_rows") or [])
    holders = list(model.get("top_holders") or [])
    records = list(model.get("records") or core.get("search_records") or [])
    cstats = dict(model.get("conflict_stats") or {})
    high_cls = list(model.get("high_risk_classes") or [])
    clear_cls = list(model.get("clear_classes") or [])

    # Assemble chart specs strictly in memory -> 2x Retina PNGs (guaranteed >= 1 chart)
    chart_specs: List[Tuple[str, Dict[str, Any]]] = []
    chart_keys: List[str] = []

    if density:
        top_d = density[:12][::-1]
        chart_specs.append((
            "在先近似商标尼斯分类密度 TOP12（件数）",
            {
                "type": "bar",
                "orient": "h",
                "gridLeft": 140,
                "names": [_clip(d["tm_class"], 15) for d in top_d],
                "values": [int(d["count"]) for d in top_d],
            },
        ))
        chart_keys.append("density")

    if buckets:
        chart_specs.append((
            "在先商标冲突效力分布（有效阻断 vs 审查异议中 vs 已无效）",
            {
                "type": "pie",
                "donut": True,
                "data": [{"name": b["bucket"], "value": int(b["count"])} for b in buckets],
            },
        ))
        chart_keys.append("buckets")

    if holders:
        top_h = sorted(holders, key=lambda h: (-int(h["total"]), -int(h["valid"]), h["holder"]))[:10][::-1]
        chart_specs.append((
            "主要在先权利人持标排行 TOP10（按总件数排序）",
            {
                "type": "bar",
                "orient": "h",
                "gridLeft": 200,
                "names": [_clip(h["holder"], 17) for h in top_h],
                "values": [int(h["total"]) for h in top_h],
            },
        ))
        chart_keys.append("holders")

    if not chart_specs:
        chart_specs.append((
            "45 类商标冲突筛查结果概览",
            {"type": "gauge", "value": 100, "max": 100, "level": "当前样本未检出在先冲突记录"},
        ))
        chart_keys.append("fallback")

    png_list = _render_chart_specs_to_pngs(chart_specs)
    png_map: Dict[str, Tuple[str, bytes]] = {
        k: png_list[i] for i, k in enumerate(chart_keys) if i < len(png_list)
    }

    doc = _docx_init_document(subject_name, meta["cover_tag"], gen_date)
    _docx_add_cover(
        doc,
        cover_tag=meta["cover_tag"],
        title=f"{subject_name} · {meta['report_title_suffix']}",
        subtitle=f"分析基准日期：{gen_date}  ｜  拟申报字号：「{brand_kw}」 ｜  数据来源：公开商标检索库与注册近似风险接口",
        metrics=payload.get("metrics") or model.get("kpis") or [],
    )

    sec_idx = 0
    fig_no = 1

    # Chapter 1: Conflict Risk Verdict & Class-by-Class Passability Matrix
    _docx_sec_heading(doc, sec_idx, "冲突风险总判与拟申报类别通行性评估")
    sec_idx += 1

    hi_t = [m for m in target_matrix if "高冲突" in str(m.get("conflict_level") or "")]
    med_t = [m for m in target_matrix if "中冲突" in str(m.get("conflict_level") or "")]
    tot_m = int(cstats.get("total_matches") or model.get("total_matches") or len(records))
    val_n = int(cstats.get("valid_total") or 0)
    pend_n = int(cstats.get("pending_total") or 0)
    inv_n = int(cstats.get("invalid_total") or 0)
    ex_v = int(cstats.get("exact_valid_total") or 0)

    if hi_t:
        v_title = f"综合预检结论：高冲突阻断风险（重点评估类别中 {len(hi_t)}/{len(target_matrix)} 类处于高冲突区间）"
        v_fill, v_bord = "FEF2F2", _RISK
        t_desc = "、".join(
            f"{m['class_label']}({m['name']}，有效{m['valid_conflicts']}件/在审{m['pending_conflicts']}件/同名有效{m['exact_valid_hits']}件)"
            for m in hi_t[:5]
        )
        v_body = (
            f"字号「{brand_kw}」在公开商标检索库共匹配 {tot_m:,} 件近似记录（纳入分析样本 {len(records)} 件），"
            f"其中有效阻断 {val_n} 件（含精确同名有效 {ex_v} 件）、审查/异议中 {pend_n} 件、已无效 {inv_n} 件。"
            f"高冲突重点类：{t_desc}。直接以原字号硬报遭遇实质驳回或第三方异议的概率显著偏高，建议优先评估差异化改名、四位类似群组切分或针对老标启动撤三/受让评估。"
        )
    elif med_t:
        v_title = f"综合预检结论：中度近似冲突风险（重点类别中 {len(med_t)}/{len(target_matrix)} 类存在在先有效/在审近似标）"
        v_fill, v_bord = "FFFBEB", _WARN
        v_body = (
            f"字号「{brand_kw}」在公开库匹配 {tot_m:,} 件记录，样本检出有效阻断 {val_n} 件、在审 {pend_n} 件。"
            "重点类别存在中度近似阻断，正式申报前须逐项核查四位类似群组并补充显著图形/区分字素以提升核准概率。"
        )
    else:
        v_title = "综合预检结论：拟申报类别当前样本未见直接有效阻断（可优先复核占位）"
        v_fill, v_bord = "ECFDF5", _UP
        v_body = (
            f"字号「{brand_kw}」在拟申报核心类别样本中未检出在先有效同名或高密度近似冲突（全 45 类命中 {len(density)} 类、未见冲突 {len(clear_cls)} 类）。"
            "仍建议由专业代理机构完成同音、字形与图形要素全库复核后尽快提交申请占位。"
        )
    _docx_callout_box(doc, v_title, v_body, fill_hex=v_fill, border_hex=v_bord, title_color=v_bord)

    _docx_sub_heading(doc, "拟申报核心类别与重点命中类通行性评估矩阵")
    t_rows_data = [
        [
            f"{m['class_label']}({m['name']}){' ★' if m.get('is_target') else ''}",
            f"{m['count']} 件",
            f"{m['valid_conflicts']}（同名{m['exact_valid_hits']}）",
            f"{m['pending_conflicts']}",
            f"{m['invalid_hits']}",
            m["conflict_level"],
            m["register_risk_api"],
            _clip(m["top_holders"], 24),
        ]
        for m in target_matrix
    ]
    _docx_add_table(
        doc,
        ["尼斯分类", "样本数", "有效阻断", "在审", "无效", "综合冲突评级", "接口风险", "主要在先权利人"],
        t_rows_data,
        [2.7, 1.3, 2.2, 1.1, 1.1, 2.3, 1.6, 5.1],
        font_size=8.0,
    )

    # Full 45-class passability matrix (compact 2-pair x 23 rows)
    def _fmt_conf_cell(c: Optional[Mapping[str, Any]]) -> List[str]:
        if not c:
            return ["", "", ""]
        lbl = f"{c.get('class_label', '')}{'★' if c.get('is_target') else ''}"
        lvl = str(c.get("conflict_level") or "-")
        if int(c.get("count") or 0) > 0:
            ex = int(c.get("exact_valid_hits") or 0)
            ex_s = f"/同名{ex}" if ex > 0 else ""
            stat_s = f"{lvl}（有效{c['valid_conflicts']}/审{c['pending_conflicts']}/废{c['invalid_hits']}{ex_s}）"
        else:
            stat_s = "未见冲突（可优先评估）"
        return [lbl, str(c.get("name") or ""), stat_s]

    half = (len(matrix_45) + 1) // 2
    m45_rows = []
    for i in range(half):
        left = matrix_45[i]
        right = matrix_45[i + half] if (i + half) < len(matrix_45) else None
        m45_rows.append(_fmt_conf_cell(left) + _fmt_conf_cell(right))
    _docx_sub_heading(doc, "第 1~45 类尼斯国际分类冲突分级全景矩阵（★ 标注拟申报重点类别）")
    _docx_add_table(
        doc,
        ["分类", "类别名称", "冲突统计与通行评级", "分类", "类别名称", "冲突统计与通行评级"],
        m45_rows,
        [1.5, 2.1, 5.1, 1.5, 2.1, 5.1],
        font_size=7.9,
    )

    # Chapter 2: Density & Conflict Status Distribution
    _docx_sec_heading(doc, sec_idx, "在先近似商标分类密度与冲突效力结构")
    sec_idx += 1
    _docx_para(
        doc,
        f"从全 45 类分布看，在先近似商标已在 {int(cstats.get('hit_class_count') or len(density))}/45 类留存记录，其中高冲突风险类别 {len(high_cls)} 类、中冲突风险 {int(cstats.get('med_risk_class_count') or 0)} 类、样本未见冲突窗口 {len(clear_cls)} 类。下表与图表展示密度最高的前 12 个分类及样本效力结构。",
    )
    if "density" in png_map:
        _docx_add_figure(doc, fig_no, png_map["density"][0], png_map["density"][1])
        fig_no += 1
    if "buckets" in png_map:
        _docx_add_figure(doc, fig_no, png_map["buckets"][0], png_map["buckets"][1])
        fig_no += 1
    elif "fallback" in png_map:
        _docx_add_figure(doc, fig_no, png_map["fallback"][0], png_map["fallback"][1])
        fig_no += 1

    if density:
        _docx_sub_heading(doc, "在先近似商标高密度尼斯分类 TOP12 明细")
        _docx_add_table(
            doc,
            ["尼斯分类", "样本总数", "有效阻断", "审查/异议中", "已无效失效", "综合冲突评级"],
            [
                [
                    f"{d['tm_class']}{' ★' if d.get('class_no') in target_set else ''}",
                    f"{d['count']} 件",
                    f"{d['valid']} 件",
                    f"{d['pending']} 件",
                    f"{d['invalid']} 件",
                    d["conflict_level"],
                ]
                for d in density[:12]
            ],
            [4.8, 2.2, 2.4, 2.4, 2.4, 3.2],
        )

    # Chapter 3: Prior Rights Holder Concentration & High-Risk Marks Table
    _docx_sec_heading(doc, sec_idx, "主要在先权利人集中度与高危近似商标明细")
    sec_idx += 1
    if holders:
        h0 = holders[0]
        _docx_para(
            doc,
            f"样本共识别主要在先权利人 {len(holders)} 家，首位权利人「{h0['holder']}」持有 {h0['total']} 件相关商标（有效 {h0['valid']} 件、覆盖 {h0['class_count']} 个类别）。头部权利人跨类布局越集中，直接硬报遭遇异议与商标局实质驳回的风险越高。",
        )
    if "holders" in png_map:
        _docx_add_figure(doc, fig_no, png_map["holders"][0], png_map["holders"][1])
        fig_no += 1

    _docx_sub_heading(doc, "主要在先权利人持标集中度排行（TOP 12）")
    _docx_add_table(
        doc,
        ["在先权利人", "样本总数", "有效阻断", "在审", "无效", "覆盖类数", "涉及主要尼斯分类"],
        [
            [
                _clip(h["holder"], 24),
                f"{h['total']}",
                f"{h['valid']}",
                f"{h['pending']}",
                f"{h['invalid']}",
                f"{h['class_count']} 类",
                _clip(h["classes_display"], 24),
            ]
            for h in holders[:12]
        ],
        [4.8, 1.4, 1.5, 1.2, 1.2, 1.6, 5.7],
        font_size=8.1,
    )

    # Prioritize high-risk similar marks: exact valid -> exact pending -> target valid -> other valid -> target pending
    def _rec_priority(r: Mapping[str, Any]) -> Tuple[int, str]:
        is_ex = ("精确" in str(r.get("匹配度") or "")) or (str(r.get("商标名称") or "").strip().lower() == brand_kw.strip().lower())
        bk = str(r.get("冲突判定") or "")
        m_c = re.search(r"(?:第\s*)?0?(\d{1,2})(?:\s*[-类\s]|$)", str(r.get("国际分类") or ""))
        is_tgt = bool(m_c and int(m_c.group(1)) in target_set)
        if is_ex and bk == "有效阻断":
            p = 0
        elif is_ex and bk == "审查异议中":
            p = 1
        elif is_tgt and bk == "有效阻断":
            p = 2
        elif bk == "有效阻断":
            p = 3
        elif is_tgt and bk == "审查异议中":
            p = 4
        else:
            p = 5
        return (p, str(r.get("申请日期") or "9999"))

    hi_marks = sorted(records, key=_rec_priority)[:22]
    _docx_sub_heading(doc, "高危在先精确同名及拟申报类核心阻断商标明细（按阻断强度排序）")
    _docx_add_table(
        doc,
        ["商标名称(匹配)", "申请号", "国际分类", "申请日期", "状态", "冲突判定", "在先申请人", "商品/服务群组"],
        [
            [
                f"{_clip(r.get('商标名称'), 10)}（{r.get('匹配度', '-')}）",
                r.get("申请号"),
                _clip(r.get("国际分类"), 10),
                r.get("申请日期"),
                _clip(r.get("商标状态"), 9),
                r.get("冲突判定"),
                _clip(r.get("申请人"), 16),
                _clip(r.get("商品服务项"), 28),
            ]
            for r in hi_marks
        ],
        [2.5, 1.8, 1.9, 1.8, 1.7, 1.7, 2.8, 3.2],
        font_size=7.6,
    )

    # Chapter 4: Registration, Avoidance & Design-Around Playbook
    _docx_sec_heading(doc, sec_idx, "注册冲突核查与申请建议")
    sec_idx += 1

    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    if findings:
        _docx_sub_heading(doc, "近似商标核查结果")
        _docx_add_table(
            doc,
            ["核查事项", "核心结论", "关注级别", "客观依据", "实务建议"],
            [
                [f.get("layer"), f.get("title"), f.get("risk_level"), f.get("evidence"), f.get("action")]
                for f in findings
            ],
            [2.3, 3.0, 1.7, 5.4, 5.0],
            font_size=8.1,
        )

    # Dynamic subclass group & 3-year non-use cancellation (撤三) candidates
    grp_map = _extract_target_subclass_groups(records, target_classes or [d["class_no"] for d in density[:3]])
    grp_summary = "；".join(
        f"第{c}类高频已占群组：{'/'.join(f'{g}({n}件)' for g, n in gl[:4])}"
        for c, gl in sorted(grp_map.items())
    ) or "建议在目标大类下逐项比对《类似商品和服务区分表》四位群组号，避开已有有效标占据的核心群组"

    old_valid_marks = []
    for r in hi_marks:
        if r.get("冲突判定") == "有效阻断":
            rd = _parse_iso_date(r.get("注册日期"))
            if rd and (ref_date - rd).days >= 365 * 3:
                old_valid_marks.append(f"「{r.get('商标名称')}」({r.get('申请号')}/{r.get('国际分类')}，{r.get('注册日期')}注册)")
    che3_hint = (
        f"样本中识别注册满 3 年的高阻断在先有效标（如 {'、'.join(old_valid_marks[:3])}），可优先委托代理所核查其近三年公开商业使用证据，评估启动「撤三」清理或商洽转让/共存协议的可行性。"
        if old_valid_marks
        else "针对在先有效阻断标，核查其注册满 3 年后的实际商业使用状态，具备条件时同步评估「撤三」程序或定向受让/共存谈判。"
    )
    clear_desc = (
        "、".join(f"第{c}类({NICE_CLASSES.get(c, '')})" for c in clear_cls[:8])
        + (f" 等共 {len(clear_cls)} 类" if len(clear_cls) > 8 else "")
        if clear_cls
        else "全 45 类均有不同程度历史布局，需逐类精细排障"
    )

    playbook_rows = [
        [
            "路径一：字号差异化显著改造",
            "高冲突核心类首选",
            f"在拟申报类存在 {len(hi_t)} 类高冲突阻断背景下，建议为「{brand_kw}」叠加高显著区分前缀/后缀（三至四字独创词）或原创图形元素组合申报，从源头规避与在先标字面近似。",
        ],
        [
            "路径二：四位类似群组精细切分",
            "同大类精准避让",
            f"{grp_summary}。正式选品时优先锁定与主营业务强相关且未与有效在先标重叠的类似群组，避免在拥挤群组正面碰撞。",
        ],
        [
            "路径三：撤三清理 / 转让共存谈判",
            "必须保留原字号时",
            che3_hint,
        ],
        [
            "路径四：低冲突与空白类别外围占位",
            "品牌延伸防御规划",
            f"当前样本未见冲突类别包括：{clear_desc}；可在确定最终主字号后对业务延伸相关低冲突类目优先布局防御防线。",
        ],
        [
            "路径五：递交前全要素代理所复核",
            "正式申报前必经关口",
            "本初筛基于文字字号与分类密度，正式提交前须补充检索同音异字、字形近似、英文译义、图形要素及驰名商标跨类保护边界，并对已无效历史标回溯驳回原因。",
        ],
    ]
    _docx_sub_heading(doc, "商标申报、规避与设计绕行实操方案")
    _docx_add_table(
        doc,
        ["实操路径", "适用情形", "针对性执行建议"],
        playbook_rows,
        [3.6, 2.8, 11.0],
        font_size=8.3,
    )

    _docx_add_appendices(doc, payload, "brand_conflict")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def build_scenario_docx(
    payload: Mapping[str, Any],
    html_str: str,
    out_path: pathlib.Path,
) -> pathlib.Path:
    """Build institutional Word (.docx) across all 4 trademark scenarios."""
    mode = resolve_scenario_mode(payload)
    if mode == "enterprise":
        return build_enterprise_docx(payload, out_path)
    if mode == "brand_conflict":
        return build_brand_conflict_docx(payload, out_path)

    meta = get_scenario_meta(mode)
    subj = payload.get("subject") or {}
    ds = payload.get("data_source") or {}
    target = str(subj.get("enterprise") or subj.get("match_raw") or "目标主体")
    gen_date = str(ds.get("generated_at") or "")[:10] or "-"

    doc = _docx_init_document(target, meta["cover_tag"], gen_date)
    _docx_add_cover(
        doc,
        cover_tag=meta["cover_tag"],
        title=f"{target} · {meta['report_title_suffix']}",
        subtitle=f"分析基准日期：{gen_date}  ｜  数据来源：公开商标登记与司法开庭公告  ｜  结构化专项决策报告",
        metrics=payload.get("metrics") or [],
    )

    # Rasterize SVGs from in-memory HTML -> 2x Retina PNGs
    svg_pairs = _extract_labeled_svgs(html_str)
    png_pairs = _rasterize_svgs_to_pngs(svg_pairs)

    sec_idx = 0
    fig_no = 1
    if mode == "compare":
        cmp_m = (payload.get("core_analysis") or {}).get("tm_compare") or {}
        ents = list(cmp_m.get("enterprises") or [])

        _docx_sec_heading(doc, sec_idx, "商标资产规模、健康度与十年走势对标")
        sec_idx += 1
        _docx_add_table(
            doc,
            ["企业主体", "商标总量", "有效(有效率)", "无效(无效率)", "本年新申", "45类覆盖", "件数最多的三个类别"],
            [[e["enterprise"], f"{e['tm_total']:,}", f"{e['tm_valid']:,}({e['valid_rate_pct']:.1f}%)", f"{e['tm_invalid']:,}({e['invalid_rate_pct']:.1f}%)", f"{e['tm_this_year']:,}", f"{e['covered_classes_45']}/45", e["top_classes_display"]] for e in ents],
            [3.6, 1.8, 2.5, 2.5, 1.7, 1.5, 3.8],
        )
        for t, png in png_pairs[:4]:
            _docx_add_figure(doc, fig_no, t, png)
            fig_no += 1

        _docx_sec_heading(doc, sec_idx, "尼斯分类覆盖与近12个月新申请")
        sec_idx += 1
        if len(png_pairs) > 4:
            _docx_add_figure(doc, fig_no, png_pairs[4][0], png_pairs[4][1])
            fig_no += 1

        battle = list(cmp_m.get("core_class_battle") or [])
        m45_by_no = {
            int(m["class_no"]): m
            for m in (cmp_m.get("matrix_45_compare") or [])
            if isinstance(m, Mapping) and m.get("class_no")
        }
        if battle and ents:
            _docx_sub_heading(doc, "件数较多的尼斯分类布局正面对比")
            b_headers = ["尼斯分类"] + [e["short_name"] for e in ents] + ["类别覆盖情况"]
            ent_w = round(9.4 / max(1, len(ents)), 2)
            b_widths = [4.2] + [ent_w] * len(ents) + [round(17.4 - 4.2 - ent_w * len(ents), 2)]
            b_rows = []
            for b in battle[:10]:
                vals = b.get("values") or {}
                m_row = m45_by_no.get(int(b.get("class_no") or 0)) or {}
                per_disp = {
                    pe.get("short_name"): _class_comparison_label(pe.get("display"))
                    for pe in (m_row.get("per_ent") or [])
                    if isinstance(pe, Mapping)
                }
                row = [b.get("label")]
                for e in ents:
                    sn = e["short_name"]
                    v_int = int(vals.get(sn, 0))
                    row.append(f"{v_int:,} 件" if v_int > 0 else (per_disp.get(sn) or "未布局"))
                row.append(_class_comparison_label(m_row.get("battle_tag") or b.get("tag") or "件数较多的类别"))
                b_rows.append(row)
            _docx_add_table(doc, b_headers, b_rows, b_widths)

        _docx_sub_heading(doc, "近12个月新增商标样本")
        radar = list(cmp_m.get("recent_brand_radar") or [])[:16]
        _docx_add_table(
            doc,
            ["主体", "商标名称", "类型", "国际分类", "申请日期", "当前状态"],
            [[r.get("企业简称"), r.get("商标名称"), r.get("是否命名子品牌"), r.get("国际分类"), r.get("申请日期"), r.get("当前状态")] for r in radar],
            [2.0, 3.6, 2.2, 3.2, 2.4, 4.0],
        )

        _docx_sec_heading(doc, sec_idx, "商标侵权涉诉对比与风险时效分层（当年/近期 vs 历史）")
        sec_idx += 1
        dual = payload.get("risk_dual_track") or {}
        if dual.get("verdict"):
            _docx_callout_box(
                doc,
                f"各企业近期及历史案件（切分点：{dual.get('cutoff_date', '-')}）",
                str(dual.get("verdict")),
                fill_hex="FEF2F2",
                border_hex=_RISK,
                title_color=_RISK,
            )
        if len(png_pairs) > 5:
            _docx_add_figure(doc, fig_no, png_pairs[5][0], png_pairs[5][1])
            fig_no += 1
        _docx_add_table(
            doc,
            ["企业主体", "开庭总披露", "样本条数", "涉商标/不正当竞争", "当年/近期", "历史年份", "高频管辖法院"],
            [[e["enterprise"], f"{e['total_hearings']:,}", e["sample_hearings"], f"{e['tm_dispute_count']}({e['tm_share_pct']:.1f}%)", f"{e['tm_current_count']} 条", f"{e['tm_historical_count']} 条", "、".join(f"{c['court']}({c['count']})" for c in e["top_courts"][:2]) or "-"] for e in ents],
            [3.5, 1.8, 1.5, 2.6, 1.8, 1.8, 4.4],
        )
        for e in ents:
            if e.get("scope_note"):
                _docx_para(doc, f"{e['enterprise']}，{e['scope_note']}")
    else:
        lc = (payload.get("core_analysis") or {}).get("tm_lifecycle") or {}
        ren = lc.get("renewal_audit") or {}
        drills = list(lc.get("procedure_drilldowns") or [])
        cont = lc.get("contested_marks") or {}
        lit = lc.get("litigation_audit") or {}

        _docx_sec_heading(doc, sec_idx, "法定 10 年续展倒计时分层审计")
        sec_idx += 1
        _docx_para(doc, str(ren.get("sampling_note") or ""))
        for t, png in png_pairs[:2]:
            _docx_add_figure(doc, fig_no, t, png)
            fig_no += 1
        ren_top = list(ren.get("records") or [])[:18]
        _docx_add_table(
            doc,
            ["预警分级", "商标名称", "注册号", "国际分类", "续展届满日", "剩余期", "代理机构"],
            [[r.get("续展预警分级"), r.get("商标名称"), r.get("注册号"), r.get("国际分类"), r.get("续展届满日"), r.get("剩余期说明"), r.get("代理机构")] for r in ren_top],
            [2.4, 2.8, 2.0, 2.4, 2.2, 2.4, 3.2],
        )

        _docx_sec_heading(doc, sec_idx, "重点临期商标的审查及续展公告")
        sec_idx += 1
        _docx_add_table(
            doc,
            ["商标名称", "注册号", "预警分级", "专有权起止日", "流程步数/续展次", "最新官方流程"],
            [[d.get("商标名称"), d.get("注册号"), d.get("续展预警分级"), f"{d.get('专有权起算日')} ~ {d.get('续展届满日')}", f"{d.get('流程节点数')}步 / 续展{d.get('续展公告次数')}次", f"{d.get('最新流程日期')} {d.get('最新流程节点')}"] for d in drills[:10]],
            [2.6, 2.0, 2.2, 3.4, 2.4, 4.8],
        )

        _docx_sec_heading(doc, sec_idx, "法律状态健康度与撤三/异议/驳回复审风险")
        sec_idx += 1
        for t, png in png_pairs[2:4]:
            _docx_add_figure(doc, fig_no, t, png)
            fig_no += 1
        cont_top = list(cont.get("records") or [])[:14]
        _docx_add_table(
            doc,
            ["当前风险状态", "商标名称", "注册/申请号", "国际分类", "申请日期", "代理机构"],
            [[c.get("当前风险状态"), c.get("商标名称"), c.get("注册/申请号"), c.get("国际分类"), c.get("申请日期"), c.get("代理机构")] for c in cont_top],
            [3.2, 2.8, 2.2, 2.6, 2.2, 4.4],
        )

        _docx_sec_heading(doc, sec_idx, "商标侵权维权开庭审计与风险时效分层（当年/近期 vs 历史）")
        sec_idx += 1
        dual = payload.get("risk_dual_track") or {}
        if dual.get("verdict"):
            _docx_callout_box(
                doc,
                f"近期及历史案件（切分点：{dual.get('cutoff_date', '-')}）",
                str(dual.get("verdict")),
                fill_hex="FEF2F2",
                border_hex=_RISK,
                title_color=_RISK,
            )
        for t, png in png_pairs[4:6]:
            _docx_add_figure(doc, fig_no, t, png)
            fig_no += 1
        cases_top = list(lit.get("tm_dispute_records") or [])[:18]
        _docx_add_table(
            doc,
            ["时效分层", "案由", "案号", "日期/年份", "开庭法院", "相关当事人"],
            [[h.get("时效分层"), h.get("案由"), h.get("案号"), h.get("公告日期"), h.get("开庭法院"), h.get("相关当事人")] for h in cases_top],
            [1.9, 3.0, 3.2, 2.0, 3.3, 4.0],
        )

    _docx_add_appendices(doc, payload, mode)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


# --------------------------------------------------------------------------- #
# Unified V3 Scenario Deliverable Entrypoint (Word .docx ONLY; charts in-memory)
# --------------------------------------------------------------------------- #

def generate_scenario_deliverables(payload: Mapping[str, Any], out_dir: pathlib.Path) -> List[Dict[str, str]]:
    """Emit V3 institutional Word (.docx) report for ALL 4 trademark scenarios (zero HTML/XLSX/MD/PDF on disk)."""
    out_dir = pathlib.Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mode = resolve_scenario_mode(payload)
    meta = get_scenario_meta(mode)
    subj = payload.get("subject") or {}
    safe_name = _safe_filename(
        str(subj.get("enterprise") or subj.get("keywords") or subj.get("matchKeyword") or subj.get("match_raw") or mode)
    )
    docx_path = out_dir / f"{meta['docx_prefix']}_{safe_name}.docx"

    # Purge any retired or stale files in out_dir
    for pat in ("*.html", "*.xlsx", "*.md", "*.pdf", "*.pptx"):
        for old_f in out_dir.glob(pat):
            if old_f.is_file():
                old_f.unlink()
    for old_dx in out_dir.glob("*.docx"):
        if old_dx.is_file() and old_dx.resolve() != docx_path.resolve():
            old_dx.unlink()

    if mode == "compare":
        html_str = render_compare_html(payload)
        build_scenario_docx(payload, html_str, docx_path)
    elif mode == "lifecycle":
        html_str = render_lifecycle_html(payload)
        build_scenario_docx(payload, html_str, docx_path)
    elif mode == "brand_conflict":
        build_brand_conflict_docx(payload, docx_path)
    else:
        build_enterprise_docx(payload, docx_path)

    return [
        {"kind": "docx", "title": f"{meta['docx_prefix']}（Word 专报）", "path": str(docx_path)},
    ]
