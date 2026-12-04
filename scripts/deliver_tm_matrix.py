#!/usr/bin/env python3
"""Offline interactive Trademark 45-Class Matrix & Trends Board HTML generator."""
from __future__ import annotations

import html
import json
import pathlib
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


def render_tm_matrix_html(payload: Mapping[str, Any]) -> str:
    """Render standalone offline 45-Class Trademark Matrix & Conflict Board HTML."""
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
        f'<div class="cls-ct">{"布局 " + str(c["count"]) + " 件" if c["covered"] else "未布局"}</div>'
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
        f'<strong>MCP 回数质检与清洗：</strong>{_esc(hygiene.get("summary_text"))}</div>'
        if hygiene.get("summary_text") else ""
    )
    findings = [f for f in (forensics.get("findings") or []) if isinstance(f, Mapping)]
    cross_rows = [c for c in (forensics.get("cross_verifications") or []) if isinstance(c, Mapping)] if deep_on else []
    forensics_card_html = ""
    if findings or cross_rows:
        f_tr = "".join(
            f'<tr><td><span class="badge">{_esc(f.get("layer"))}</span></td><td><strong>{_esc(f.get("title"))}</strong></td>'
            f'<td>{_esc(f.get("risk_level"))}</td><td>{_esc(f.get("evidence"))}</td><td>{_esc(f.get("action"))}</td></tr>'
            for f in findings
        )
        c_tbl = ""
        if deep_on and cross_rows:
            c_tr = "".join(
                f'<tr><td><strong>{_esc(c.get("核验维度"))}</strong></td><td><code>{_esc(c.get("来源MCP"))}</code></td><td>{_esc(c.get("核查结果"))}</td><td><span class="badge">{_esc(c.get("关注级别"))}</span></td></tr>'
                for c in cross_rows
            )
            c_tbl = f'<div class="panel-title" style="margin-top:14px;">跨 MCP 商标维权涉诉与经营品牌对齐</div><table><thead><tr><th>核验维度</th><th>来源 MCP</th><th>核查结果</th><th>关注级别</th></tr></thead><tbody>{c_tr}</tbody></table>'
        forensics_card_html = (
            '<div class="card"><div class="panel-title">商标深度防御缺口与风险研判</div>'
            f'<table><thead><tr><th>层级</th><th>研判主题</th><th>关注级别</th><th>客观事实依据</th><th>防护建议</th></tr></thead><tbody>{f_tr}</tbody></table>'
            f'{c_tbl}</div>'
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
