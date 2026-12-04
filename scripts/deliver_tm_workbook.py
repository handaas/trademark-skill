#!/usr/bin/env python3
"""Generate 4-Sheet Trademark Portfolio & 45-Class Matrix Workbook (.xlsx) for trademark-skill."""
from __future__ import annotations

import math
import pathlib
import unicodedata
from typing import Any, Mapping, Sequence

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from tm_matrix_model import build_tm_matrix_model


_NAVY_FILL = PatternFill("solid", fgColor="FF0B3768")
_WHITE_FILL = PatternFill("solid", fgColor="FFFFFFFF")
_ZEBRA_FILL = PatternFill("solid", fgColor="FFF8FBFF")
_GREEN_FILL = PatternFill("solid", fgColor="FFDCFCE7")

_HEADER_FONT = Font(name="PingFang SC", size=10, bold=True, color="FFFFFFFF")
_TITLE_FONT = Font(name="PingFang SC", size=13, bold=True, color="FF0B3768")
_SEC_FONT = Font(name="PingFang SC", size=11, bold=True, color="FF0B3768")
_BODY_FONT = Font(name="PingFang SC", size=10, color="FF1E293B")
_BOLD_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF0F172A")
_MUTED_FONT = Font(name="PingFang SC", size=9, color="FF64748B")
_GREEN_FONT = Font(name="PingFang SC", size=10, bold=True, color="FF166534")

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
            cell.fill = _GREEN_FILL if (str(val) == "已布局") else (_ZEBRA_FILL if zebra else _WHITE_FILL)
            cell.font = _GREEN_FONT if (str(val) == "已布局") else (_BOLD_FONT if c_i == 1 else _BODY_FONT)
            horiz = "center" if c_i in center_cols else ("right" if isinstance(val, (int, float)) else "left")
            cell.alignment = Alignment(horizontal=horiz, vertical="top" if c_i in wrap_cols else "center", wrap_text=(c_i in wrap_cols))
            cell.border = _BORDER
            if c_i in wrap_cols:
                max_ln = max(max_ln, _lines(str(cell.value), widths[c_i - 1]))
        ws.row_dimensions[cur].height = max(22, min(110, max_ln * 15 + 8))
        cur += 1
    return cur + 1


def build_tm_workbook(payload: Mapping[str, Any], output_path: str | pathlib.Path) -> pathlib.Path:
    """Write Trademark 45-Class Portfolio & Forensic Verification Workbook (.xlsx)."""
    core = payload.get("core_analysis") or {}
    ds = payload.get("data_source") or {}
    enabled = ds.get("enabled_modules") if isinstance(ds.get("enabled_modules"), Mapping) else {}
    ext_on = bool(enabled.get("extended_enabled", True))
    deep_on = bool(enabled.get("deep_probe_enabled", False))
    hygiene = ds.get("data_hygiene") if isinstance(ds.get("data_hygiene"), Mapping) else {}
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    model = core.get("tm_matrix") or build_tm_matrix_model(
        payload, dry_run=bool(ds.get("dry_run"))
    )
    wb = openpyxl.Workbook()

    # Sheet 1: 商标资产总览
    ws1 = wb.active
    ws1.title = "商标资产总览"
    hyg_txt = f" | 数据清洗：{hygiene.get('summary_text')}" if hygiene.get("summary_text") else ""
    r = _banner(ws1, 3, f"{model['subject_name']} · 商标资产布局与防御总览", f"生成时间：{model['generated_at']} | 申请量与注册量分属不同队列，不作成功率解读{hyg_txt}")
    ws1.cell(r, 1, "核心指标 KPI").font = _SEC_FONT
    r = _table(ws1, r + 1, ["指标名称", "当前值", "口径说明"], [[k["label"], k["value"], k["hint"]] for k in model["kpis"]], [24, 22, 54], wrap_cols={3})
    ws1.cell(r, 1, "口径披露与品牌矩阵研判").font = _SEC_FONT
    disc_rows = [["口径提示", d, "严格遵循商标统计边界"] for d in model["disclosures"]]
    ins_rows = [[i.get("feature"), i.get("evidence"), i.get("interpretation")] for i in model["insights"]]
    _table(ws1, r + 1, ["主题", "事实依据", "品牌防护建议"], disc_rows + ins_rows, [22, 44, 50], wrap_cols={2, 3})
    ws1.freeze_panes = "A6"

    # Sheet 2: 45类国际分类矩阵
    ws2 = wb.create_sheet("45类国际分类矩阵")
    r2 = _banner(ws2, 5, f"{model['subject_name']} · 第 1-45 类尼斯国际分类覆盘矩阵", f"已覆盖类别：{model['covered_count']} / 45 类 | 其他/未分类桶单列：{model['unclassified_count']} 件")
    mat_rows = [[c["class_no"], c["class_label"], c["name"], c["count"], c["status"]] for c in model["matrix_45"]]
    if model["unclassified_count"]:
        mat_rows.append(["-", "其他/未分类", "上游未映射具体分类桶", model["unclassified_count"], "未归类桶"])
    _table(ws2, r2, ["类号", "国际分类", "核心商品/服务群组", "已布局件数", "覆盖状态"], mat_rows, [10, 14, 34, 16, 18], center_cols={1, 2, 5})
    ws2.freeze_panes = "A5"

    # Sheet 3: 状态与申请注册趋势
    ws3 = wb.create_sheet("状态与申请注册趋势")
    r3 = _banner(ws3, 3, f"{model['subject_name']} · 商标状态构成与年度申请/注册对照", "年度申请与注册独立列示")
    ws3.cell(r3, 1, "年度申请量 vs 年度注册量").font = _SEC_FONT
    r3 = _table(ws3, r3 + 1, ["年份", "年度申请量", "年度注册量"], [[y["year"], y["apply"], y["reg"]] for y in model["year_rows"]], [18, 18, 18], center_cols={1})
    ws3.cell(r3, 1, "当前商标状态分布").font = _SEC_FONT
    _table(ws3, r3 + 1, ["商标状态", "数量", "说明"], [[s["status"], s["count"], "商标统计状态分布"] for s in model["status_rows"]], [26, 16, 40])
    ws3.freeze_panes = "A5"

    # Sheet 4: 商标明细（启用扩展时展示近似冲突，关闭 --basic-only 时彻底隐藏扩展板块）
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

    # Sheet 5: 商标深度防御研判（L4 仅在 deep_probe_enabled=True 时呈现，关闭则零空壳隐藏）
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    cross_rows = [c for c in (forensics.get("cross_verifications") or []) if isinstance(c, Mapping)] if deep_on else []
    if findings or cross_rows:
        ws5 = wb.create_sheet("商标深度防御与核验" if deep_on else "商标深度防御研判")
        r5 = _banner(ws5, 5, f"{model['subject_name']} · 商标防御缺口与风险穿透", "基于清洗后明细计算防御类别缺口与失效结构" + ("，并联动风控/经营核验" if deep_on else ""))
        ws5.cell(r5, 1, "核心防御与风险研判信号").font = _SEC_FONT
        r5 = _table(
            ws5, r5 + 1,
            ["层级", "研判主题", "关注级别", "客观事实依据", "排查与防护建议"],
            [[f.get("layer"), f.get("title"), f.get("risk_level"), f.get("evidence"), f.get("action")] for f in findings],
            [16, 26, 12, 46, 44],
            wrap_cols={2, 4, 5}, center_cols={1, 3},
        )
        if deep_on and cross_rows:
            ws5.cell(r5, 1, "跨 MCP 维权涉诉与经营品牌对齐").font = _SEC_FONT
            _table(
                ws5, r5 + 1,
                ["核验维度", "来源 MCP", "核查结果", "关注级别"],
                [[c.get("核验维度"), c.get("来源MCP"), c.get("核查结果"), c.get("关注级别")] for c in cross_rows],
                [28, 28, 52, 14],
                wrap_cols={1, 3}, center_cols={4},
            )
        ws5.freeze_panes = "A5"

    out = pathlib.Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
