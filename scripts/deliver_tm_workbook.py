#!/usr/bin/env python3
"""Generate Trademark 45-Class Portfolio & Pre-Registration Conflict Matrix Workbook (.xlsx)."""
from __future__ import annotations

import math
import pathlib
import unicodedata
from tm_scenarios import hearing_disclosure
from typing import Any, Mapping, Sequence

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from tm_matrix_model import build_tm_matrix_model


_NAVY_FILL = PatternFill("solid", fgColor="FF0B3768")
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFFFF")
_ZEBRA_FILL = PatternFill("solid", fgColor="FFF8FBFF")
_GREEN_FILL = PatternFill("solid", fgColor="FFDCFCE7")
_RED_FILL = PatternFill("solid", fgColor="FFFEE2E2")
_AMBER_FILL = PatternFill("solid", fgColor="FFFEF3C7")

_HEADER_FONT = Font(name="PingFang SC", size=10, bold=True, color="FFFFFFFF")
_TITLE_FONT = Font(name="PingFang SC", size=13, bold=True, color="FF0B3768")
_SEC_FONT = Font(name="PingFang SC", size=11, bold=True, color="FF0B3768")
_BODY_FONT = Font(name="PingFang SC", size=10, color="FF1E293B")
_BOLD_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF0F172A")
_MUTED_FONT = Font(name="PingFang SC", size=9, color="FF64748B")
_GREEN_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF166534")
_RED_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF991B1B")
_AMBER_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF92400E")

_THIN = Side(style="thin", color="FFCBD5E1")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _vw(text: str) -> float:
    return sum(2.05 if unicodedata.east_asian_width(ch) in ("W", "F") else 1.0 for ch in text)


def _lines(text: str, width: float) -> int:
    if not text:
        return 1
    usable = max(8.0, width - 2.5)
    return max(1, sum(max(1, math.ceil((_vw(ln) * 1.08) / usable)) for ln in str(text).split("\n")))


def _banner(ws, max_col: int, title: str, subtitle: str) -> int:
    ws.views.sheetView[0].showGridLines = True
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    ws.cell(1, 1, title).font = _TITLE_FONT
    ws.cell(2, 1, subtitle).font = _MUTED_FONT
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 24
    return 4


def _table(ws, start_row: int, headers: Sequence[str], rows: Sequence[Sequence[Any]], widths: Sequence[float], *, wrap_cols: set[int] | None = None, center_cols: set[int] | None = None, empty_msg: str = "当前未返回对应商标维度明细。") -> int:
    wrap_cols = wrap_cols or set()
    center_cols = center_cols or set()
    ws.row_dimensions[start_row].height = 26
    for idx, (h, w) in enumerate(zip(headers, widths), start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w
        c = ws.cell(start_row, idx, h)
        c.fill = _NAVY_FILL
        c.font = _HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = _BORDER
    if not rows:
        ws.merge_cells(start_row=start_row + 1, start_column=1, end_row=start_row + 1, end_column=len(headers))
        c = ws.cell(start_row + 1, 1, empty_msg)
        c.fill = _ZEBRA_FILL
        c.font = _MUTED_FONT
        for idx in range(1, len(headers) + 1):
            ws.cell(start_row + 1, idx).border = _BORDER
        ws.row_dimensions[start_row + 1].height = 24
        return start_row + 3
    cur = start_row + 1
    for r_i, row in enumerate(rows):
        zebra = r_i % 2 == 1
        max_ln = 1
        for c_i, val in enumerate(row, start=1):
            cell = ws.cell(cur, c_i, val if val not in (None, "") else "-")
            sval = str(val)
            if sval.startswith("已布局") or sval.startswith("未见冲突") or sval.startswith("安全在期"):
                cell.fill = _GREEN_FILL
                cell.font = _GREEN_FONT
            elif sval in ("高冲突风险", "有效阻断", "已届满/超期", "1年内急需续展", "当年/近期"):
                cell.fill = _RED_FILL
                cell.font = _RED_FONT
            elif sval in ("中冲突风险", "审查异议中", "2年内续展预警"):
                cell.fill = _AMBER_FILL
                cell.font = _AMBER_FONT
            else:
                cell.fill = _ZEBRA_FILL if zebra else _WHITE_FILL
                cell.font = _BOLD_FONT if c_i == 1 else _BODY_FONT
            horiz = "center" if c_i in center_cols else ("right" if isinstance(val, (int, float)) else "left")
            cell.alignment = Alignment(horizontal=horiz, vertical="top" if c_i in wrap_cols else "center", wrap_text=(c_i in wrap_cols))
            cell.border = _BORDER
            if c_i in wrap_cols:
                max_ln = max(max_ln, _lines(str(cell.value), widths[c_i - 1]))
        ws.row_dimensions[cur].height = max(22, min(110, max_ln * 15 + 8))
        cur += 1
    return cur + 1


def _build_brand_conflict_workbook(payload: Mapping[str, Any], model: Mapping[str, Any], output_path: pathlib.Path) -> pathlib.Path:
    ds = payload.get("data_source") or {}
    hygiene = ds.get("data_hygiene") if isinstance(ds.get("data_hygiene"), Mapping) else {}
    forensics = (payload.get("core_analysis") or {}).get("tm_forensics") or {}
    wb = openpyxl.Workbook()

    # Sheet 1: 品牌预注册冲突总览
    ws1 = wb.active
    ws1.title = "品牌预注册冲突总览"
    hyg_txt = f" | 数据清洗：{hygiene.get('summary_text')}" if hygiene.get("summary_text") else ""
    r = _banner(
        ws1, 3,
        f"「{model.get('brand_keyword')}」· 商标注册前近似冲突筛查总览",
        f"生成时间：{model['generated_at']} | 高冲突风险类别：{len(model.get('high_risk_classes') or [])}/45{hyg_txt}",
    )
    ws1.cell(r, 1, "一、预注册冲突核心指标").font = _SEC_FONT
    r = _table(ws1, r + 1, ["指标名称", "当前值", "口径说明"], [[k["label"], k["value"], k["hint"]] for k in (model.get("kpis") or [])], [24, 24, 54], wrap_cols={3})
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    if findings:
        ws1.cell(r, 1, "二、近似商标核查与申请建议").font = _SEC_FONT
        r = _table(
            ws1, r + 1,
            ["维度", "核查结果及依据", "申报应对建议"],
            [[f"[{f.get('risk_level')}] {f.get('layer')}", f"{f.get('title')}；{f.get('evidence')}", f.get("action")] for f in findings],
            [24, 48, 48],
            wrap_cols={2, 3},
        )
    ws1.cell(r, 1, "三、筛查口径与边界说明").font = _SEC_FONT
    disc_rows = [["口径边界", d, "正式申报前需做类似群组与图形近似复核"] for d in (model.get("disclosures") or [])]
    _table(ws1, r + 1, ["维度", "说明内容", "提示"], disc_rows, [20, 56, 36], wrap_cols={2, 3})
    ws1.freeze_panes = "A6"

    # Sheet 2: 45类冲突风险矩阵
    ws2 = wb.create_sheet("45类冲突风险矩阵")
    r2 = _banner(
        ws2, 11,
        f"「{model.get('brand_keyword')}」· 第 1–45 类尼斯国际分类冲突风险矩阵",
        f"命中类别 {model.get('covered_count', 0)}/45 类 | 高冲突风险 {len(model.get('high_risk_classes') or [])} 类 | 样本未见冲突 {len(model.get('clear_classes') or [])} 类",
    )
    mat_rows = [
        [
            m["class_no"],
            m["class_label"],
            m["name"],
            "★拟申报" if m.get("is_target") else "-",
            m["count"],
            m["valid_conflicts"],
            m["pending_conflicts"],
            m["invalid_hits"],
            m["exact_valid_hits"],
            m["conflict_level"],
            f"参考:{m['register_risk_api']} | {m['top_holders']}",
        ]
        for m in (model.get("matrix_45") or [])
    ]
    _table(
        ws2, r2,
        ["类号", "国际分类", "核心商品/服务群组", "拟申报标记", "样本在先数", "有效阻断", "在审/异议", "已无效", "同名有效", "综合冲突等级", "注册风险参考与主要权利人"],
        mat_rows,
        [8, 12, 22, 12, 12, 12, 12, 10, 10, 18, 40],
        wrap_cols={11},
        center_cols={1, 2, 4, 5, 6, 7, 8, 9, 10},
    )
    ws2.freeze_panes = "A5"

    # Sheet 3: 在先权利人与状态分布
    ws3 = wb.create_sheet("在先权利人与状态分布")
    r3 = _banner(ws3, 7, f"「{model.get('brand_keyword')}」· 主要在先权利人排行与法律状态构成", "按有效阻断件数降序排列")
    ws3.cell(r3, 1, "一、主要在先权利人排行").font = _SEC_FONT
    r3 = _table(
        ws3, r3 + 1,
        ["在先权利人", "样本总数", "有效阻断", "在审/异议", "已无效", "覆盖类别数", "涉及尼斯分类"],
        [[h["holder"], h["total"], h["valid"], h["pending"], h["invalid"], h["class_count"], h["classes_display"]] for h in (model.get("top_holders") or [])],
        [34, 12, 12, 12, 12, 12, 28],
        wrap_cols={1, 7},
        center_cols={2, 3, 4, 5, 6},
        empty_msg="当前样本未识别在先权利人。",
    )
    ws3.cell(r3, 1, "二、冲突效力分桶与原始法律状态分布").font = _SEC_FONT
    st_rows = [[s["status"], s["count"], "商标法律状态样本统计", "", "", "", ""] for s in (model.get("status_rows") or [])]
    _table(ws3, r3 + 1, ["商标状态", "样本件数", "说明", "", "", "", ""], st_rows, [28, 14, 34, 10, 10, 10, 10], center_cols={2})
    ws3.freeze_panes = "A5"

    # Sheet 4: 在先近似商标明细
    ws4 = wb.create_sheet("在先近似商标明细")
    records = list(model.get("records") or [])
    r4 = _banner(ws4, 10, f"「{model.get('brand_keyword')}」· 在先相同/近似商标冲突明细", f"共落盘 {len(records)} 件在先商标样本")
    _table(
        ws4, r4,
        ["商标名称", "匹配度", "申请号", "国际分类", "申请日期", "注册日期", "商标状态", "冲突判定", "在先申请人", "商品/服务项"],
        [
            [
                rec.get("商标名称"), rec.get("匹配度"), rec.get("申请号"), rec.get("国际分类"),
                rec.get("申请日期"), rec.get("注册日期"), rec.get("商标状态"), rec.get("冲突判定"),
                rec.get("申请人"), rec.get("商品服务项"),
            ]
            for rec in records
        ],
        [20, 12, 14, 10, 13, 13, 16, 13, 28, 34],
        wrap_cols={1, 9, 10},
        center_cols={2, 3, 4, 5, 6, 7, 8},
        empty_msg="当前检索条件未返回在先相同/近似商标记录。",
    )
    ws4.freeze_panes = "A5"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def build_tm_workbook(payload: Mapping[str, Any], output_path: str | pathlib.Path) -> pathlib.Path:
    """Write Trademark 45-Class Portfolio or Pre-Registration Conflict Matrix Workbook (.xlsx)."""
    out = pathlib.Path(output_path)
    core = payload.get("core_analysis") or {}
    ds = payload.get("data_source") or {}
    model = core.get("tm_matrix") or build_tm_matrix_model(
        payload, dry_run=bool(ds.get("dry_run"))
    )
    if model.get("mode") == "brand_conflict":
        return _build_brand_conflict_workbook(payload, model, out)

    enabled = ds.get("enabled_modules") if isinstance(ds.get("enabled_modules"), Mapping) else {}
    ext_on = bool(enabled.get("extended_enabled", True))
    deep_on = bool(enabled.get("deep_probe_enabled", False))
    hygiene = ds.get("data_hygiene") if isinstance(ds.get("data_hygiene"), Mapping) else {}
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    wb = openpyxl.Workbook()

    # Sheet 1: 商标资产总览
    ws1 = wb.active
    ws1.title = "商标资产总览"
    hyg_txt = f" | 数据清洗：{hygiene.get('summary_text')}" if hygiene.get("summary_text") else ""
    r = _banner(ws1, 3, f"{model['subject_name']} · 商标资产布局与防御总览", f"生成时间：{model['generated_at']} | 申请量与注册量分属不同队列，不作成功率解读{hyg_txt}")
    ws1.cell(r, 1, "核心指标 KPI").font = _SEC_FONT
    r = _table(ws1, r + 1, ["指标名称", "当前值", "口径说明"], [[k["label"], k["value"], k["hint"]] for k in model["kpis"]], [24, 22, 54], wrap_cols={3})
    ws1.cell(r, 1, "统计范围与品牌分布").font = _SEC_FONT
    disc_rows = [["口径提示", d, "严格遵循商标统计边界"] for d in model["disclosures"]]
    ins_rows = [[i.get("feature"), i.get("evidence"), i.get("interpretation")] for i in model["insights"]]
    _table(ws1, r + 1, ["主题", "事实依据", "品牌防护建议"], disc_rows + ins_rows, [22, 44, 50], wrap_cols={2, 3})
    ws1.freeze_panes = "A6"

    # Sheet 2: 45类国际分类矩阵
    ws2 = wb.create_sheet("45类国际分类矩阵")
    r2 = _banner(ws2, 5, f"{model['subject_name']} · 第 1-45 类尼斯国际分类覆盘矩阵", f"已覆盖类别：{model['covered_count']} / 45 类 | 其他/未分类桶单列：{model['unclassified_count']} 件")
    mat_rows = [
        [
            c["class_no"],
            c["class_label"],
            c["name"],
            c["count"] if c.get("count_exact", True) else (f"样本{c['count']}件(归入其他)" if c["count"] else "含于其他桶"),
            c["status"],
        ]
        for c in model["matrix_45"]
    ]
    if model["unclassified_count"]:
        mat_rows.append(["-", "其他/未分类", "未细分归类聚合桶", model["unclassified_count"], "未细分聚合桶"])
    _table(ws2, r2, ["类号", "国际分类", "核心商品/服务群组", "已布局件数", "覆盖状态"], mat_rows, [10, 14, 34, 20, 20], center_cols={1, 2, 5})
    ws2.freeze_panes = "A5"

    # Sheet 3: 状态与申请注册趋势
    ws3 = wb.create_sheet("状态与申请注册趋势")
    r3 = _banner(ws3, 3, f"{model['subject_name']} · 商标状态构成与年度申请/注册对照", "年度申请与注册独立列示")
    ws3.cell(r3, 1, "年度申请量 vs 年度注册量").font = _SEC_FONT
    r3 = _table(ws3, r3 + 1, ["年份", "年度申请量", "年度注册量"], [[y["year"], y["apply"], y["reg"]] for y in model["year_rows"]], [18, 18, 18], center_cols={1})
    ws3.cell(r3, 1, "当前商标状态分布").font = _SEC_FONT
    _table(ws3, r3 + 1, ["商标状态", "数量", "说明"], [[s["status"], s["count"], "商标统计状态分布"] for s in model["status_rows"]], [26, 16, 40])
    ws3.freeze_panes = "A5"

    # Sheet 4: 商标明细
    ws4 = wb.create_sheet("商标明细与近似检索" if ext_on else "商标申请明细")
    sub4 = (
        f"样本明细 {len(model['records'])} 条 | 扩展近似冲突 {len(model['conflicts'])} 条"
        if ext_on else f"样本明细 {len(model['records'])} 条"
    )
    r4 = _banner(ws4, 7, f"{model['subject_name']} · 商标申请明细" + ("与注册近似冲突线索" if ext_on else ""), sub4)
    ws4.cell(r4, 1, "企业商标检索样本明细").font = _SEC_FONT
    r4 = _table(
        ws4, r4 + 1,
        ["商标名称", "申请号", "国际分类", "申请日期", "注册日期", "商标状态", "代理机构"],
        [[r.get("商标名称"), r.get("申请号"), r.get("国际分类"), r.get("申请日期"), r.get("注册日期"), r.get("商标状态"), r.get("代理机构")] for r in model["records"]],
        [22, 16, 12, 14, 14, 16, 30],
        wrap_cols={1, 7}, center_cols={2, 3, 4, 5, 6},
    )
    if ext_on:
        ws4.cell(r4, 1, "跨主体近似/同业注册商标线索（扩展检索）").font = _SEC_FONT
        _table(
            ws4, r4 + 1,
            ["商标名称", "注册/申请号", "国际分类", "商标状态", "申请人", "申请日期"],
            [[c["tm_name"], c["reg_no"], c["tm_class"], c["status"], c["applicant"], c["app_date"]] for c in model["conflicts"]],
            [22, 16, 12, 14, 32, 14],
            wrap_cols={1, 5}, center_cols={2, 3, 4, 6},
            empty_msg="本次扩展检索未返回冲突样本。",
        )
    ws4.freeze_panes = "A5"

    # Sheet 5: 商标注册情况核查
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    cross_rows = [c for c in (forensics.get("cross_verifications") or []) if isinstance(c, Mapping)] if deep_on else []
    if findings or cross_rows:
        ws5 = wb.create_sheet("商标注册和维权记录" if deep_on else "商标注册情况核查")
        r5 = _banner(ws5, 5, f"{model['subject_name']} · 商标防御缺口与风险穿透", "基于清洗后明细计算防御类别缺口与失效结构" + ("，并联动涉诉/经营核验" if deep_on else ""))
        ws5.cell(r5, 1, "注册和争议信息").font = _SEC_FONT
        r5 = _table(
            ws5, r5 + 1,
            ["维度", "核查事项", "关注级别", "客观事实依据", "排查与防护建议"],
            [[f.get("layer"), f.get("title"), f.get("risk_level"), f.get("evidence"), f.get("action")] for f in findings],
            [16, 26, 12, 46, 44],
            wrap_cols={2, 4, 5}, center_cols={1, 3},
        )
        if deep_on and cross_rows:
            ws5.cell(r5, 1, "维权涉诉与时效核对").font = _SEC_FONT
            r5 = _table(
                ws5, r5 + 1,
                ["核验维度", "数据来源", "核查结果", "关注级别"],
                [[c.get("核验维度"), c.get("来源") or c.get("来源MCP"), c.get("核查结果"), c.get("关注级别")] for c in cross_rows],
                [28, 28, 52, 14],
                wrap_cols={1, 3}, center_cols={4},
            )
        ws5.freeze_panes = "A5"

    ch_sum = core.get("court_hearings_summary") if isinstance(core.get("court_hearings_summary"), Mapping) else {}
    ch_disputes = [r for r in (ch_sum.get("tm_dispute_records") or []) if isinstance(r, Mapping)]
    if ch_disputes:
        ws6 = wb.create_sheet("商标侵权开庭台账")
        r6 = _banner(
            ws6, 6,
            f"{model['subject_name']} · 商标侵权与不正当竞争开庭台账",
            f"开庭{hearing_disclosure(ch_sum)} | 样本 {int(ch_sum.get('sample_hearings') or 0)} 条 | 涉商标/不正当竞争 {int(ch_sum.get('tm_dispute_count') or 0)} 条（当年/近期 {int(ch_sum.get('tm_current_count') or 0)} / 历史 {int(ch_sum.get('tm_historical_count') or 0)}）",
        )
        _table(
            ws6, r6,
            ["时效分层", "案由", "案号", "日期/年份", "开庭法院", "相关当事人"],
            [[r.get("时效分层"), r.get("案由"), r.get("案号"), r.get("公告日期"), r.get("开庭法院"), r.get("相关当事人")] for r in ch_disputes],
            [14, 24, 24, 14, 26, 40],
            wrap_cols={2, 5, 6}, center_cols={1, 4},
        )
        ws6.freeze_panes = "A5"

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
