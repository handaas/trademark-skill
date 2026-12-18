#!/usr/bin/env python3
"""Offline interactive Trademark 45-Class Matrix & Pre-Registration Conflict Board HTML generator."""
from __future__ import annotations

import html
import json
import pathlib
from tm_scenarios import hearing_disclosure
from typing import Any, Dict, List, Mapping

from tm_matrix_model import build_tm_matrix_model
from static_charts import embed_static_charts


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _chart_block(title: str, chart_type: str, spec: Dict[str, Any]) -> str:
    spec_json = html.escape(json.dumps(spec, ensure_ascii=False), quote=True)
    return (
        '<div class="chart-card">'
        f'<div class="panel-title">{_esc(title)}</div>'
        f'<div class="chart-canvas" data-chart="{_esc(chart_type)}" data-spec="{spec_json}"></div>'
        '</div>'
    )


def _render_brand_conflict_html(payload: Mapping[str, Any], model: Mapping[str, Any]) -> str:
    core = payload.get("core_analysis") or {}
    ds = payload.get("data_source") or {}
    hygiene = ds.get("data_hygiene") if isinstance(ds.get("data_hygiene"), Mapping) else {}
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    vendor_path = pathlib.Path(__file__).resolve().parents[1] / "assets" / "vendor" / "echarts.min.js"
    vendor_js = vendor_path.read_text(encoding="utf-8") if vendor_path.exists() else ""

    density = list(model.get("class_density_rows") or [])
    buckets = list(model.get("bucket_rows") or [])
    holders = list(model.get("top_holders") or [])
    records = list(model.get("records") or [])
    target_rows = list(model.get("target_matrix") or [])

    charts: List[str] = []
    if density:
        top_d = density[:12][::-1]
        charts.append(
            _chart_block(
                "在先近似商标尼斯分类密度 TOP12（件数）",
                "bar",
                {"type": "bar", "orient": "h", "names": [d["tm_class"][:16] for d in top_d], "values": [int(d["count"]) for d in top_d]},
            )
        )
    if buckets:
        charts.append(
            _chart_block(
                "在先商标冲突效力分布（有效阻断 vs 审查中 vs 已无效）",
                "pie",
                {"type": "pie", "donut": True, "data": [{"name": b["bucket"], "value": int(b["count"])} for b in buckets]},
            )
        )
    if holders:
        top_h = holders[:10][::-1]
        charts.append(
            _chart_block(
                "主要在先权利人持标排行 TOP10（件数）",
                "bar",
                {"type": "bar", "orient": "h", "names": [h["holder"][:18] for h in top_h], "values": [int(h["total"]) for h in top_h]},
            )
        )
    if not charts:
        charts.append(
            _chart_block(
                "45 类商标冲突筛查结果概览",
                "gauge",
                {"type": "gauge", "value": 100, "max": 100, "level": "当前样本未检出在先冲突记录"},
            )
        )
    charts_html = f'<div class="chart-grid">{"".join(charts)}</div>'

    kpi_html = "".join(
        f'<div class="kpi"><div class="kl">{_esc(k["label"])}</div>'
        f'<div class="kv">{_esc(k["value"])}</div>'
        f'<div class="kh">{_esc(k["hint"])}</div></div>'
        for k in model.get("kpis") or []
    )
    disc_html = '<div class="notice">' + "".join(f'<div>• {_esc(d)}</div>' for d in model.get("disclosures") or []) + "</div>"
    hygiene_html = (
        f'<div class="notice" style="border-left-color:#0284c7;background:var(--badge);color:var(--badge-fg);">'
        f'<strong>数据问题发现以及处理方式：</strong>{_esc(hygiene.get("summary_text"))}</div>'
        if hygiene.get("summary_text") else ""
    )

    def _cell_cls(m: Mapping[str, Any]) -> str:
        lvl = str(m.get("conflict_level") or "")
        base = "cls-high" if "高冲突" in lvl else ("cls-med" if "中冲突" in lvl else ("cls-hist" if "历史" in lvl else "cls-clear"))
        return base + (" cls-target" if m.get("is_target") else "")

    cells_html = "".join(
        f'<div class="cls-cell {_cell_cls(c)}" data-cls="{_esc(c["class_label"])}">'
        f'<div class="cls-no">{_esc(c["class_label"])}{" ★拟申报" if c.get("is_target") else ""}</div>'
        f'<div class="cls-nm">{_esc(c["name"])}</div>'
        f'<div class="cls-ct">有效 {c["valid_conflicts"]} · 审 {c["pending_conflicts"]} · 无效 {c["invalid_hits"]}</div>'
        f'<div class="cls-rk">{_esc(c["conflict_level"])}</div>'
        '</div>'
        for c in model.get("matrix_45") or []
    )

    target_tr = "".join(
        f'<tr><td><strong>{_esc(m["class_label"])}（{_esc(m["name"])}）</strong>{" <span class=badge>拟申报</span>" if m.get("is_target") else ""}</td>'
        f'<td>{m["count"]}</td><td><strong>{m["valid_conflicts"]}</strong>（同名 {m["exact_valid_hits"]}）</td>'
        f'<td>{m["pending_conflicts"]}</td><td>{m["invalid_hits"]}</td>'
        f'<td><span class="badge">{_esc(m["conflict_level"])}</span></td>'
        f'<td>{_esc(m["register_risk_api"])}</td><td>{_esc(m["top_holders"])}</td></tr>'
        for m in target_rows
    ) or '<tr><td colspan="8" style="color:#64748b;">当前样本未检出重点类别冲突记录。</td></tr>'

    holder_tr = "".join(
        f'<tr><td><strong>{_esc(h["holder"])}</strong></td><td>{h["total"]}</td><td><strong>{h["valid"]}</strong></td>'
        f'<td>{h["pending"]}</td><td>{h["invalid"]}</td><td>{h["class_count"]} 类</td><td>{_esc(h["classes_display"])}</td></tr>'
        for h in holders
    ) or '<tr><td colspan="7" style="color:#64748b;">当前样本未识别在先权利人。</td></tr>'

    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    forensics_html = ""
    if findings:
        f_tr = "".join(
            f'<tr><td><span class="badge">{_esc(f.get("layer"))}</span></td><td><strong>{_esc(f.get("title"))}</strong></td>'
            f'<td>{_esc(f.get("risk_level"))}</td><td>{_esc(f.get("evidence"))}</td><td>{_esc(f.get("action"))}</td></tr>'
            for f in findings
        )
        forensics_html = (
            '<div class="card"><div class="panel-title">注册前近似商标核查与申请建议</div>'
            f'<table><thead><tr><th>维度</th><th>核查结果</th><th>风险级别</th><th>客观依据</th><th>实务建议</th></tr></thead><tbody>{f_tr}</tbody></table></div>'
        )

    rec_rows = "".join(
        f'<tr data-bucket="{_esc(r.get("冲突判定"))}">'
        f'<td><strong>{_esc(r.get("商标名称"))}</strong> <span class="badge">{_esc(r.get("匹配度"))}</span></td>'
        f'<td><code>{_esc(r.get("申请号"))}</code></td>'
        f'<td>{_esc(r.get("国际分类"))}</td>'
        f'<td>{_esc(r.get("申请日期"))}</td>'
        f'<td><span class="badge">{_esc(r.get("商标状态"))}</span></td>'
        f'<td>{_esc(r.get("冲突判定"))}</td>'
        f'<td>{_esc(r.get("申请人"))}</td>'
        f'<td>{_esc(r.get("商品服务项"))}</td></tr>'
        for r in records
    ) or '<tr><td colspan="8" style="color:#64748b;">当前未检索到在先相同/近似商标明细。</td></tr>'

    rec_json = json.dumps({"subject": model.get("subject_name"), "rows": records}, ensure_ascii=False).replace("</", "<\\/")

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(model.get('subject_name'))} · 商标注册前45类冲突筛查看板</title>
<style>
:root{{--bg:#f4f7fb;--card:#fff;--ink:#0f172a;--muted:#475569;--navy:#0b3768;--accent:#0284c7;--border:#dbe3ef;--amber-bg:#fef3c7;--amber-fg:#92400e;--badge:#e8f1fa;--badge-fg:#0b3768;}}
body.theme-dark{{--bg:#0b1220;--card:#111a2e;--ink:#e2e8f0;--muted:#94a3b8;--navy:#1e3a5f;--accent:#38bdf8;--border:#24324d;--amber-bg:#3b2d12;--amber-fg:#fcd34d;--badge:#1b2c48;--badge-fg:#93c5fd;}}
*{{box-sizing:border-box;}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;line-height:1.55;}}
.topbar{{background:var(--navy);color:#fff;padding:18px 28px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;}}
.topbar h1{{margin:0;font-size:20px;}}.topbar .sub{{font-size:12px;opacity:.85;margin-top:4px;}}
.actions{{display:flex;gap:8px;flex-wrap:wrap;}}.btn{{border:1px solid rgba(255,255,255,.3);background:rgba(255,255,255,.12);color:#fff;padding:6px 12px;border-radius:6px;cursor:pointer;font-size:12px;}}
.wrap{{max-width:1280px;margin:0 auto;padding:20px;display:flex;flex-direction:column;gap:16px;}}
.notice{{background:var(--amber-bg);color:var(--amber-fg);border-left:4px solid #d97706;padding:10px 14px;border-radius:8px;font-size:12.5px;}}
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;}}
.kpi{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px;}}
.kl{{font-size:12px;color:var(--muted);}}.kv{{font-size:21px;font-weight:700;color:var(--navy);margin:4px 0;}}body.theme-dark .kv{{color:var(--accent);}}.kh{{font-size:11.5px;color:var(--muted);}}
.chart-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:16px;}}
.chart-card,.card{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:15px;}}
.panel-title{{font-weight:700;color:var(--navy);font-size:14px;margin-bottom:10px;border-bottom:2px solid var(--border);padding-bottom:6px;}}
body.theme-dark .panel-title{{color:var(--accent);}}
.chart-canvas{{width:100%;height:280px;}}
.cls-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(136px,1fr));gap:8px;}}
.cls-cell{{border-radius:8px;padding:8px;border:1px solid var(--border);font-size:11.5px;}}
.cls-high{{background:#fee2e2;border-color:#fca5a5;color:#7f1d1d;}}
.cls-med{{background:#fef3c7;border-color:#fcd34d;color:#78350f;}}
.cls-hist{{background:#e2e8f0;border-color:#cbd5e1;color:#334155;}}
.cls-clear{{background:#dcfce7;border-color:#86efac;color:#14532d;}}
.cls-target{{box-shadow:0 0 0 2px #0b3768;}}
body.theme-dark .cls-high{{background:#450a0a;border-color:#ef4444;color:#fecaca;}}
body.theme-dark .cls-med{{background:#451a03;border-color:#f59e0b;color:#fde68a;}}
body.theme-dark .cls-hist{{background:#1e293b;border-color:#475569;color:#cbd5e1;}}
body.theme-dark .cls-clear{{background:#14532d;border-color:#22c55e;color:#dcfce7;}}
.cls-no{{font-weight:700;}}.cls-nm{{margin:2px 0;}}.cls-ct{{font-size:10.5px;opacity:.9;}}.cls-rk{{font-size:10.5px;font-weight:700;margin-top:2px;}}
.filter-bar{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:10px;align-items:center;}}
.filter-bar input,.filter-bar select{{padding:6px 10px;border:1px solid var(--border);border-radius:6px;background:var(--card);color:var(--ink);font-size:13px;}}
table{{width:100%;border-collapse:collapse;font-size:12.5px;}}th{{background:var(--navy);color:#fff;text-align:left;padding:8px 10px;}}td{{padding:8px 10px;border-bottom:1px solid var(--border);vertical-align:top;}}
.badge{{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--badge);color:var(--badge-fg);font-size:11px;}}
@media print{{.actions,.filter-bar{{display:none !important;}}}}
</style>
</head>
<body>
<div class="topbar">
  <div>
    <h1>「{_esc(model.get('brand_keyword'))}」· 商标注册前 45 类近似冲突筛查看板</h1>
    <div class="sub">生成时间：{_esc(model.get('generated_at'))} ｜ 高冲突类：{len(model.get('high_risk_classes') or [])}/45 ｜ 样本未见冲突：{len(model.get('clear_classes') or [])}/45 ｜ 离线自包含</div>
  </div>
  <div class="actions">
    <button class="btn" onclick="document.body.classList.toggle('theme-dark')">深浅切换</button>
    <button class="btn" id="btnTmCsv" type="button">导出冲突明细 CSV</button>
    <button class="btn" onclick="window.print()">打印/导出 PDF</button>
  </div>
</div>
<div class="wrap">
  {hygiene_html}
  {disc_html}
  <div class="kpi-grid">{kpi_html}</div>
  <div class="card">
    <div class="panel-title">第 1~45 类尼斯国际分类冲突热力矩阵（红=高冲突阻断 ｜ 黄=中冲突近似 ｜ 灰=仅历史无效 ｜ 绿=样本未见冲突）</div>
    <div class="cls-grid">{cells_html}</div>
  </div>
  {charts_html}
  {forensics_html}
  <div class="card">
    <div class="panel-title">重点核查类别与拟申报类冲突评估表</div>
    <div style="overflow-x:auto;">
      <table><thead><tr><th>尼斯分类</th><th>样本总数</th><th>有效阻断（含同名）</th><th>在审/异议</th><th>已无效</th><th>综合冲突等级</th><th>注册风险参考</th><th>主要在先权利人</th></tr></thead><tbody>{target_tr}</tbody></table>
    </div>
  </div>
  <div class="card">
    <div class="panel-title">主要在先权利人持标排行（按有效阻断件数降序）</div>
    <div style="overflow-x:auto;">
      <table><thead><tr><th>在先权利人</th><th>样本总数</th><th>有效阻断</th><th>在审/异议</th><th>已无效</th><th>覆盖类别数</th><th>涉及尼斯分类</th></tr></thead><tbody>{holder_tr}</tbody></table>
    </div>
  </div>
  <div class="card">
    <div class="panel-title">在先相同/近似商标冲突明细（共 <span id="tmCnt">{len(records)}</span> 件）</div>
    <div class="filter-bar">
      <input id="tmFilter" type="search" placeholder="筛选商标名称 / 申请号 / 申请人 / 分类..." oninput="filterConflictRows()">
      <select id="tmBucket" onchange="filterConflictRows()">
        <option value="">全部冲突状态</option>
        <option value="有效阻断">有效阻断</option>
        <option value="审查异议中">审查异议中</option>
        <option value="已无效失效">已无效失效</option>
      </select>
    </div>
    <div style="overflow-x:auto;">
      <table><thead><tr><th>商标名称</th><th>申请号</th><th>国际分类</th><th>申请日期</th><th>商标状态</th><th>冲突判定</th><th>在先申请人</th><th>商品/服务群组</th></tr></thead><tbody id="tmBody">{rec_rows}</tbody></table>
    </div>
  </div>
</div>
<script>{vendor_js}</script>
<script>
const TM_DATA = {rec_json};
function filterConflictRows(){{
  var q=(document.getElementById('tmFilter').value||'').trim().toLowerCase();
  var bk=document.getElementById('tmBucket').value||'';
  var vis=0;
  document.querySelectorAll('#tmBody tr[data-bucket]').forEach(function(tr){{
    var ok=(!q||tr.textContent.toLowerCase().indexOf(q)>=0)&&(!bk||tr.getAttribute('data-bucket')===bk);
    tr.style.display=ok?'':'none';
    if(ok)vis++;
  }});
  var el=document.getElementById('tmCnt');if(el)el.textContent=vis;
}}
document.getElementById('btnTmCsv').onclick=function(){{
  var head=['商标名称','匹配度','申请号','国际分类','申请日期','注册日期','商标状态','冲突判定','申请人','商品服务项','代理机构'];
  var lines=[head.join(',')].concat((TM_DATA.rows||[]).map(function(r){{
    return head.map(function(k){{return '"'+String(r[k]==null?'':r[k]).replace(/"/g,'""')+'"';}}).join(',');
  }}));
  var blob=new Blob(['\\uFEFF'+lines.join('\\n')],{{type:'text/csv;charset=utf-8;'}});
  var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=(TM_DATA.subject||'商标')+'_近似冲突明细.csv';a.click();
}};
(function(){{
  if(typeof echarts==='undefined'||typeof handaasChartOption!=='function')return;
  document.querySelectorAll('.chart-frame').forEach(function(frame){{
    var c=frame.querySelector('.chart-canvas');if(!c)return;
    try{{
      var opt=handaasChartOption(JSON.parse(c.getAttribute('data-spec')||'null'));
      if(!opt)return;c.style.display='block';
      var ch=echarts.init(c);ch.setOption(opt);
      frame.setAttribute('data-chart-state','interactive');
      var st=frame.querySelector('.chart-static');if(st)st.style.display='none';
    }}catch(e){{}}
  }});
}})();
</script>
</body>
</html>"""
    if 'class="chart-canvas"' in html_doc:
        return embed_static_charts(html_doc, vendor_path)
    return html_doc


def render_tm_matrix_html(payload: Mapping[str, Any]) -> str:
    """Render standalone offline 45-Class Trademark Matrix & Conflict Board HTML."""
    core = payload.get("core_analysis") or {}
    ds = payload.get("data_source") or {}
    model = core.get("tm_matrix") or build_tm_matrix_model(
        payload, dry_run=bool(ds.get("dry_run"))
    )
    if model.get("mode") == "brand_conflict":
        return _render_brand_conflict_html(payload, model)

    enabled = ds.get("enabled_modules") if isinstance(ds.get("enabled_modules"), Mapping) else {}
    ext_on = bool(enabled.get("extended_enabled", True))
    deep_on = bool(enabled.get("deep_probe_enabled", False))
    hygiene = ds.get("data_hygiene") if isinstance(ds.get("data_hygiene"), Mapping) else {}
    forensics = core.get("tm_forensics") if isinstance(core.get("tm_forensics"), Mapping) else {}
    vendor_path = pathlib.Path(__file__).resolve().parents[1] / "assets" / "vendor" / "echarts.min.js"
    vendor_js = vendor_path.read_text(encoding="utf-8") if vendor_path.exists() else ""

    charts: List[str] = []
    if model.get("year_rows"):
        yr = model["year_rows"]
        charts.append(
            _chart_block(
                "年度商标申请量与注册量走势（独立队列）",
                "line",
                {
                    "type": "line",
                    "area": False,
                    "x": [r["year"] for r in yr],
                    "series": [
                        {"name": "年度申请", "data": [r["apply"] for r in yr]},
                        {"name": "年度注册", "data": [r["reg"] for r in yr]},
                    ],
                },
            )
        )
    if model.get("status_rows"):
        charts.append(
            _chart_block(
                "商标状态构成占比",
                "pie",
                {"type": "pie", "donut": True, "data": [{"name": s["status"], "value": s["count"]} for s in model["status_rows"]]},
            )
        )
    if not charts:
        qr = (payload.get("data_source") or {}).get("quality_report") or {}
        cov = int(qr.get("coverage_pct") or 0)
        pop, tot = qr.get("populated_sections", 0), qr.get("total_sections", 0)
        charts.append(
            _chart_block(
                "商标维度证据覆盖度（45 类覆盖统计不含近似混淆判断）",
                "gauge",
                {"type": "gauge", "value": cov, "max": 100, "level": f"覆盖 {cov}%（{pop}/{tot} 节）"},
            )
        )
    charts_html = f'<div class="chart-grid">{"".join(charts)}</div>'

    kpi_html = "".join(
        f'<div class="kpi"><div class="kl">{_esc(k["label"])}</div>'
        f'<div class="kv">{_esc(k["value"])}</div>'
        f'<div class="kh">{_esc(k["hint"])}</div></div>'
        for k in model.get("kpis") or []
    )
    disc_html = '<div class="notice">' + "".join(f'<div>• {_esc(d)}</div>' for d in model.get("disclosures") or []) + "</div>"

    cells_html = "".join(
        f'<div class="cls-cell {"cls-hit" if c["covered"] else "cls-miss"}" data-cls="{_esc(c["class_label"])}">'
        f'<div class="cls-no">{_esc(c["class_label"])}</div>'
        f'<div class="cls-nm">{_esc(c["name"])}</div>'
        f'<div class="cls-ct">{("布局 " + str(c["count"]) + " 件") if (c["covered"] and c.get("count_exact", True) and c["count"] > 0) else (("已布局(样本" + str(c["count"]) + "件)") if (c["covered"] and c["count"] > 0) else ("已布局(含于其他)" if c["covered"] else "未布局"))}</div>'
        '</div>'
        for c in model.get("matrix_45") or []
    )
    rec_rows = "".join(
        f'<tr><td><strong>{_esc(r.get("商标名称"))}</strong></td><td><code>{_esc(r.get("申请号"))}</code></td>'
        f'<td>{_esc(r.get("国际分类"))}</td><td>{_esc(r.get("申请日期"))}</td><td><span class="badge">{_esc(r.get("商标状态"))}</span></td><td>{_esc(r.get("代理机构"))}</td></tr>'
        for r in model.get("records") or []
    ) or '<tr><td colspan="6" style="color:#64748b;">当前未返回商标申请明细记录。</td></tr>'

    conf_card_html = ""
    if ext_on:
        conf_rows = "".join(
            f'<tr><td><strong>{_esc(c["tm_name"])}</strong></td><td><code>{_esc(c["reg_no"])}</code></td><td>{_esc(c["tm_class"])}</td><td>{_esc(c["status"])}</td><td>{_esc(c["applicant"])}</td></tr>'
            for c in model.get("conflicts") or []
        ) or '<tr><td colspan="5" style="color:#64748b;">本次扩展检索未返回冲突样本。</td></tr>'
        conf_card_html = f'<div class="card"><div class="panel-title">跨主体近似注册线索（扩展检索）</div><table><thead><tr><th>商标名称</th><th>注册/申请号</th><th>国际分类</th><th>状态</th><th>申请人</th></tr></thead><tbody>{conf_rows}</tbody></table></div>'

    hygiene_html = (
        f'<div class="notice" style="border-left-color:#0284c7;background:var(--badge);color:var(--badge-fg);">'
        f'<strong>数据问题发现以及处理方式：</strong>{_esc(hygiene.get("summary_text"))}</div>'
        if hygiene.get("summary_text") else ""
    )
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    cross_rows = [c for c in (forensics.get("cross_verifications") or []) if isinstance(c, Mapping)] if deep_on else []
    forensics_card_html = ""
    if findings or cross_rows:
        f_tbl = ""
        if findings:
            f_tr = "".join(
                f'<tr><td><span class="badge">{_esc(f.get("layer"))}</span></td><td><strong>{_esc(f.get("title"))}</strong></td>'
                f'<td>{_esc(f.get("risk_level"))}</td><td>{_esc(f.get("evidence"))}</td><td>{_esc(f.get("action"))}</td></tr>'
                for f in findings
            )
            f_tbl = f'<table><thead><tr><th>维度</th><th>核查事项</th><th>关注级别</th><th>客观事实依据</th><th>防护建议</th></tr></thead><tbody>{f_tr}</tbody></table>'
        c_tbl = ""
        if deep_on and cross_rows:
            c_tr = "".join(
                f'<tr><td><strong>{_esc(c.get("核验维度"))}</strong></td><td><code>{_esc(c.get("来源") or c.get("来源MCP"))}</code></td><td>{_esc(c.get("核查结果"))}</td><td><span class="badge">{_esc(c.get("关注级别"))}</span></td></tr>'
                for c in cross_rows
            )
            c_tbl = f'<div class="panel-title" style="margin-top:14px;">商标维权涉诉与品牌核对</div><table><thead><tr><th>核验维度</th><th>数据来源</th><th>核查结果</th><th>关注级别</th></tr></thead><tbody>{c_tr}</tbody></table>'
        forensics_card_html = (
            '<div class="card"><div class="panel-title">商标注册类别与争议记录</div>'
            f'{f_tbl}{c_tbl}</div>'
        )

    # Trademark-infringement court hearing drilldown card (zero empty tbody)
    tm_hearings_card_html = ""
    ch_sum = core.get("court_hearings_summary") if isinstance(core.get("court_hearings_summary"), Mapping) else {}
    ch_samples = [r for r in (ch_sum.get("tm_dispute_records") or []) if isinstance(r, Mapping)]
    if ch_samples:
        ch_tr = "".join(
            f'<tr><td><span class="badge">{_esc(r.get("时效分层"))}</span></td>'
            f'<td><strong>{_esc(r.get("案由"))}</strong></td>'
            f'<td><code>{_esc(r.get("案号"))}</code></td>'
            f'<td>{_esc(r.get("公告日期"))}</td>'
            f'<td>{_esc(r.get("开庭法院"))}</td>'
            f'<td>{_esc(r.get("相关当事人"))}</td></tr>'
            for r in ch_samples[:25]
        )
        tm_hearings_card_html = (
            '<div class="card">'
            f'<div class="panel-title">商标侵权与不正当竞争开庭样本（{hearing_disclosure(ch_sum)}；样本 {int(ch_sum.get("sample_hearings") or 0)} 条中涉商标/不正当竞争 {int(ch_sum.get("tm_dispute_count") or 0)} 条，其中当年/近12月 {int(ch_sum.get("tm_current_count") or 0)} 条、历史 {int(ch_sum.get("tm_historical_count") or 0)} 条）</div>'
            f'<div style="overflow-x:auto;"><table><thead><tr><th>时效分层</th><th>案由</th><th>案号</th><th>日期/年份</th><th>开庭法院</th><th>相关当事人</th></tr></thead><tbody>{ch_tr}</tbody></table></div>'
            '</div>'
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(model.get('subject_name'))} · 45类商标防线矩阵看板</title>
<style>
:root{{--bg:#f4f7fb;--card:#fff;--ink:#0f172a;--muted:#475569;--navy:#0b3768;--accent:#0284c7;--border:#dbe3ef;--amber-bg:#fef3c7;--amber-fg:#92400e;--badge:#e8f1fa;--badge-fg:#0b3768;}}
body.theme-dark{{--bg:#0b1220;--card:#111a2e;--ink:#e2e8f0;--muted:#94a3b8;--navy:#1e3a5f;--accent:#38bdf8;--border:#24324d;--amber-bg:#3b2d12;--amber-fg:#fcd34d;--badge:#1b2c48;--badge-fg:#93c5fd;}}
*{{box-sizing:border-box;}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;line-height:1.55;}}
.topbar{{background:var(--navy);color:#fff;padding:18px 28px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;}}
.topbar h1{{margin:0;font-size:20px;}}.topbar .sub{{font-size:12px;opacity:.85;margin-top:4px;}}
.actions{{display:flex;gap:8px;}}.btn{{border:1px solid rgba(255,255,255,.3);background:rgba(255,255,255,.12);color:#fff;padding:6px 12px;border-radius:6px;cursor:pointer;font-size:12px;}}
.wrap{{max-width:1280px;margin:0 auto;padding:20px;display:flex;flex-direction:column;gap:16px;}}
.notice{{background:var(--amber-bg);color:var(--amber-fg);border-left:4px solid #d97706;padding:10px 14px;border-radius:8px;font-size:12.5px;}}
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;}}
.kpi{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px;}}
.kl{{font-size:12px;color:var(--muted);}}.kv{{font-size:21px;font-weight:700;color:var(--navy);margin:4px 0;}}body.theme-dark .kv{{color:var(--accent);}}.kh{{font-size:11.5px;color:var(--muted);}}
.chart-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(390px,1fr));gap:16px;}}
.chart-card,.card{{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:15px;}}
.panel-title{{font-weight:700;color:var(--navy);font-size:14px;margin-bottom:10px;border-bottom:2px solid var(--border);padding-bottom:6px;}}
body.theme-dark .panel-title{{color:var(--accent);}}
.chart-canvas{{width:100%;height:280px;}}
.cls-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:8px;}}
.cls-cell{{border-radius:8px;padding:8px;border:1px solid var(--border);font-size:12px;}}
.cls-hit{{background:#dcfce7;border-color:#86efac;color:#14532d;}}
.cls-miss{{background:var(--bg);color:var(--muted);opacity:.78;}}
body.theme-dark .cls-hit{{background:#14532d;border-color:#22c55e;color:#dcfce7;}}
.cls-no{{font-weight:700;}}.cls-nm{{margin:2px 0;}}.cls-ct{{font-size:11px;font-weight:600;}}
.filter-bar input{{padding:6px 10px;border:1px solid var(--border);border-radius:6px;background:var(--card);color:var(--ink);font-size:13px;min-width:260px;margin-bottom:10px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}th{{background:var(--navy);color:#fff;text-align:left;padding:8px 10px;}}td{{padding:8px 10px;border-bottom:1px solid var(--border);}}
.badge{{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--badge);color:var(--badge-fg);font-size:11.5px;}}
@media print{{.actions,.filter-bar{{display:none !important;}}}}
</style>
</head>
<body>
<div class="topbar">
  <div>
    <h1>{_esc(model.get('subject_name'))} · 45类商标防线矩阵与近似冲突看板</h1>
    <div class="sub">生成时间：{_esc(model.get('generated_at'))} | 已覆类别：{_esc(model.get('covered_count'))}/45 | 离线自包含</div>
  </div>
  <div class="actions">
    <button class="btn" onclick="document.body.classList.toggle('theme-dark')">深浅切换</button>
    <button class="btn" onclick="window.print()">打印/导出 PDF</button>
  </div>
</div>
<div class="wrap">
  {hygiene_html}
  {disc_html}
  <div class="kpi-grid">{kpi_html}</div>
  <div class="card">
    <div class="panel-title">第 1~45 类尼斯国际分类布局热力矩阵（绿色 = 已布局；灰白 = 空白未布局）</div>
    <div class="cls-grid">{cells_html}</div>
  </div>
  {charts_html}
  {forensics_card_html}
  {tm_hearings_card_html}
  <div class="card">
    <div class="panel-title">企业商标申请与注册样本明细</div>
    <div class="filter-bar"><input id="tmFilter" type="search" placeholder="筛选商标名称 / 分类 / 代理机构..." oninput="filterRows('tmFilter','tmBody')"></div>
    <table><thead><tr><th>商标名称</th><th>申请号</th><th>国际分类</th><th>申请日期</th><th>商标状态</th><th>代理机构</th></tr></thead><tbody id="tmBody">{rec_rows}</tbody></table>
  </div>
  {conf_card_html}
</div>
<script>{vendor_js}</script>
<script>
function filterRows(inputId, bodyId){{
  var q=(document.getElementById(inputId).value||'').trim().toLowerCase();
  document.querySelectorAll('#'+bodyId+' tr').forEach(function(tr){{
    tr.style.display=(!q||tr.textContent.toLowerCase().indexOf(q)>=0)?'':'none';
  }});
}}
(function(){{
  if(typeof echarts==='undefined'||typeof handaasChartOption!=='function')return;
  document.querySelectorAll('.chart-frame').forEach(function(frame){{
    var c=frame.querySelector('.chart-canvas');if(!c)return;
    try{{
      var opt=handaasChartOption(JSON.parse(c.getAttribute('data-spec')||'null'));
      if(!opt)return;c.style.display='block';
      var ch=echarts.init(c);ch.setOption(opt);
      frame.setAttribute('data-chart-state','interactive');
      var st=frame.querySelector('.chart-static');if(st)st.style.display='none';
    }}catch(e){{}}
  }});
}})();
</script>
</body>
</html>"""
    if 'class="chart-canvas"' in html_doc:
        return embed_static_charts(html_doc, vendor_path)
    return html_doc


def write_tm_matrix_html(payload: Mapping[str, Any], output_path: str | pathlib.Path) -> pathlib.Path:
    out = pathlib.Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_tm_matrix_html(payload), encoding="utf-8")
    return out
