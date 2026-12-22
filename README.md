# 商标资产防线、竞品对标、冲突筛查与续展维权审计（`trademark-skill`）

面向法务、知识产权管理与品牌团队，支持**单企商标资产与 45 类布局盘点**、**新品牌上市前近似冲突筛查**、**多企商标防线横向对标**以及**商标全生命周期续展预警与侵权维权审计**四大场景，全部场景统一产出**可编辑 Word 专报（`.docx`，含 2x 高清内嵌图表与彩色「数据洞察」）**与**结构化数据包（`data.json`）**。

## 一句话安装

### 给智能体的一句话安装指引（旷湖 SKILL 平台）

将下方整段复制给你的 AI 智能体，仅替换最后一行的 Token 即可完成安装、配置并按需正式执行真实查询：

```text
请帮我安装并配置 trademark-skill：
1. 阅读并遵循本 Skill 的 SKILL.md 与 README.md，仓库地址按网络环境二选一：
   国外环境：https://github.com/handaas/trademark-skill
   国内环境：https://gitee.com/handaas/trademark-skill
   按当前环境规范安装到实际包含 SKILL.md 的目录；保留已有配置，不默认全局注册。
2. 使用旷湖 SKILL 平台在线 MCP：配置 TRADEMARK_MCP_URL（默认地址 https://mcp.handaas.com/trademark/trademark_bigdata，平台返回地址优先）；不部署本地 MCP，不索要 INTEGRATOR_ID / SECRET_ID / SECRET_KEY。
3. 将下方提供的完整 TRADEMARK_MCP_TOKEN 仅作为本 Skill 专属环境变量 TRADEMARK_MCP_TOKEN 注入运行 Python 的进程，不要配置或复用其他共享或跨 Skill 令牌变量；环境变量必须真正到达该进程，原样保留逗号等字符，不拆分、不解码、不放进 URL、不手动加 Bearer，不写入仓库、README、SKILL.md、示例配置、报告或终端历史，也不回显 Token 或原始鉴权错误。
4. 按本指引正式执行真实查询：使用 collect_data.py --build 按业务场景生成 Word 专报（.docx）、结构化 data.json，并通过 verify_gate.py 完成交付质量验收。安装依赖后在 Skill 目录运行 scripts/install_charts.py 校验离线 ECharts（隔离网络可用 --from-dir 指定本地资源目录），生成离线图表需要 Node.js，Word 高清图谱嵌入需本机可用 Chromium / Chrome / Edge。
5. 仅返回脱敏结果：安装目录、服务连接与工具元数据状态、真实查询数据范围与交付文件路径；缺少地址或 Token 时明确指出缺失项。

TRADEMARK_MCP_TOKEN：<在此粘贴本人在旷湖 SKILL 平台获取的 trademark-skill 专属完整 Token>
```

### 命令行手动安装与环境变量配置

```bash
python3 -m pip install -r trademark-skill/requirements.txt
python3 trademark-skill/scripts/install_charts.py

# （可选）配置远程在线 MCP 服务地址与专属令牌；未配置时自动连接本地 handaas-mcp-server
export TRADEMARK_MCP_URL="https://mcp.handaas.com/trademark/trademark_bigdata"
export TRADEMARK_MCP_TOKEN="<你的专属令牌>"
```

独立检出时从 Skill 根目录运行同一组命令，路径去掉前面的 `trademark-skill/` 前缀即可。隔离网络可用 `python3 scripts/install_charts.py --from-dir <本地图表资源目录>` 校验并安装 ECharts 及许可证；图表生成和成品查看均支持离线。

> **令牌安全提示**：专属 `TRADEMARK_MCP_TOKEN` 由你妥善保管，仅通过受控环境变量或客户端密钥设置注入，**切勿提交到 Git 代码仓库、写入 URL、日志或对话记录中**；如发生泄露请立即轮换。

## 运行环境与接入说明

- **运行依赖**：Python 3.10+（核心依赖见 [requirements.txt](requirements.txt)）；Node.js（推荐当前 LTS，用于本地 ECharts 静态 SVG 预渲染及 HTML 内联脚本校验；查看已生成成品无需 Node.js）；Word 专报依赖 `python-docx` 与 `Pillow`（本地生成 A4 场景封面插图），2x 高清图表通过 Playwright Chromium 或本机 Chrome / Edge 确定性软件渲染；若尚未安装浏览器，可执行 `python3 -m playwright install chromium`。
- **远程在线接入（推荐）**：在运行 Python 的进程中注入 `TRADEMARK_MCP_URL` 与 `TRADEMARK_MCP_TOKEN`；客户端直接读取进程环境变量，不从 Skill 目录配置文件读取密钥。接入后可运行 `python3 scripts/validate_config.py --allow-placeholders` 与 `python3 scripts/mcp_client.py ping` 核验连通与工具元数据。
- **本地 STDIO 联调（可选）**：未配置远程 URL 时，通过 `scripts/mcp_server_wrapper.py` 自动拉起相邻仓库 `handaas-mcp-server` 下的专属服务；网关凭据保留在服务端 `.env` 中（可用 `HANDAAS_MCP_SERVER_ROOT` 与 `HANDAAS_UNIFIED_ENV` 指定路径），本 Skill 不读取、不复制、不打印密钥。
- **查询边界与质量口径**：传入 `--dry-run` 仅使用离线样例验证链路、不消耗接口额度；省略 `--dry-run` 且连接配置就绪时将发起真实业务查询。所有示例命令中的 `output/` 路径均为本机输出目录，不包含在远端 Git 仓库中；`data.json` 在 `data_source.quality_report` 中分列章节覆盖率（`section_coverage_pct`）、各范围明细覆盖（`detail_coverage`）与字段完整率（`field_completeness`），并在 `data_source.call_usage` 记录调用统计与 `BILLING_UNKNOWN` 保护状态；分页与断点环境变量支持 `HANDAAS_TAIL_PAGES`（0–10，调整满足条件时的尾页补采上限）、`HANDAAS_STRATIFIED_PAGES=1`（超百页大样本场景按位置分段抽样）、`HANDAAS_CHECKPOINT_BATCH`（同自然日同条件复用已校验分页断点，存放在本机 `output/.page-checkpoints/`）。
- **Word 跨平台版式与零截断门禁**：Word 专报采用场景化 A4 全出血封面、跨平台无衬线字体回退链（`微软雅黑` → `PingFang SC` / `Noto Sans CJK SC`，避免 macOS/Linux 字体变形）与分句完整性保护；每次构建由 `scripts/verify_gate.py` 自动核验文件组合、图文一致、括号闭合、无截断残尾与零内部工程术语泄露。

## 使用方法

### 1. 离线样例快速验证（支持四模式）

```bash
python3 trademark-skill/scripts/collect_data.py \
  --enterprise "示例电器股份有限公司" --dry-run \
  --output-dir trademark-skill/output/dry_demo --build
```

### 2. 单企业商标资产与 45 类防线盘点

```bash
python3 trademark-skill/scripts/collect_data.py \
  --enterprise "珠海格力电器股份有限公司" \
  --output-dir trademark-skill/output/tm_gree \
  --build
```

### 3. 新品牌上市前注册冲突筛查

```bash
python3 trademark-skill/scripts/collect_data.py \
  --brand-keyword "星途" --nice-class "9,35,42" \
  --output-dir trademark-skill/output/tm_conflict_xingtu \
  --build
```

### 4. 多企商标防线与 45 类布局横向对标（`--compare`）

```bash
python3 trademark-skill/scripts/collect_data.py \
  --compare "华为技术有限公司,美的集团股份有限公司" \
  --output-dir trademark-skill/output/tm_compare_huawei_midea \
  --build
```

### 5. 商标全生命周期续展倒计时预警与侵权维权审计（`--mode lifecycle`）

```bash
python3 trademark-skill/scripts/collect_data.py \
  --enterprise "华为技术有限公司" --mode lifecycle \
  --output-dir trademark-skill/output/tm_lifecycle_huawei \
  --build
```

需要扩展开庭公告明细时，可在单企业或续展审计场景使用 `--court-max-pages 90`。该设置接受 1 至 100 页，每页 50 条。对比场景可用 `--court-max-pages 90 --court-enterprise "华为技术有限公司"`，企业名称须与对比输入一致。其余对比企业的开庭公告沿用原页数预算。商标明细继续使用 `--max-pages`。

开庭公告按公告编号归并。同一案号下的不同公告会分别计入，缺少公告编号的记录会另行提示。来源披露量、取得条数和已核对公告编号存在差异时，报告分别列示，覆盖率留空。

续展审计可单独使用 `--registered-max-pages N` 扩展已注册商标采集，每页 50 条。预算覆盖披露总页数时顺序采集，核对逐页总量、返回条数和记录标识。预算较小时保留首段与续展关注位置的样本，报告列明实际采样页和核查条数，续展件数按样本统计。

### 6. 交付质量检查

```bash
python3 trademark-skill/scripts/verify_gate.py trademark-skill/output/tm_gree
```

## 四场景交付物清单

全部 4 个场景严格统一交付 **1 份精装可编辑 Word 专报（`.docx`）+ `data.json`**（不再产出 `.html` / `.xlsx` / `.md` / `.pdf`）：

| 场景模式 | Word 机构专报（`.docx`） | 结构化数据包 |
| --- | --- | --- |
| `enterprise`（单企资产盘点） | `商标资产与45类防线专报_<主体>.docx` | `data.json` |
| `brand_conflict`（注册前冲突筛查） | `商标预注册冲突筛查专报_<主体>.docx` | `data.json` |
| `compare`（多企防线对标） | `商标防线横向对标专报_<主体>.docx` | `data.json` |
| `lifecycle`（续展与维权审计） | `商标全生命周期续展与维权审计专报_<主体>.docx` | `data.json` |

> Word 专报严格执行机构级精装标准（独立 A4 场景封面与插图、全包 `微软雅黑` + `zh-CN`、「数据洞察」、内存预渲染 2x 高清图谱、文末两个附录）；每次编译自动通过 `verify_gate.py` 交付校验项校验。

### 快速查看示例交付物

全部业务场景示例成品已整理在 [examples/README.md](examples/README.md)，点击下方链接可直接快速查看：

| 示例场景 | 模式 | 快速查看 |
| --- | --- | --- |
| 华为 vs 美的 · 商标防线与45类布局横向对标报告 | `compare` | [Word](examples/tm_compare_huawei_midea/商标防线横向对标专报_华为_vs_美的.docx) · [JSON](examples/tm_compare_huawei_midea/data.json) · [说明](examples/tm_compare_huawei_midea/README.md) |
| 星途·第9/35/42类 · 商标注册前近似冲突筛查报告 | `brand_conflict` | [Word](examples/tm_conflict_xingtu/商标预注册冲突筛查专报_星途·第9_35_42类.docx) · [JSON](examples/tm_conflict_xingtu/data.json) · [说明](examples/tm_conflict_xingtu/README.md) |
| 珠海格力电器股份有限公司 商标大数据报告 | `enterprise` | [Word](examples/tm_gree/商标资产与45类防线专报_珠海格力电器股份有限公司.docx) · [JSON](examples/tm_gree/data.json) · [说明](examples/tm_gree/README.md) |
| 华为技术有限公司 · 商标全生命周期续展预警与侵权维权审计报告 | `lifecycle` | [Word](examples/tm_lifecycle_huawei/商标全生命周期续展与维权审计专报_华为技术有限公司.docx) · [JSON](examples/tm_lifecycle_huawei/data.json) · [说明](examples/tm_lifecycle_huawei/README.md) |

## 目录结构与延伸阅读

```text
trademark-skill/
├── README.md                      # 安装、配置与使用指南
├── PRODUCT_README.md              # 面向业务用户的产品介绍与场景说明
├── SKILL.md                       # 智能体使用契约、场景路由与写作规范
├── requirements.txt               # 本 Skill 独立运行依赖
├── agents/openai.yaml             # 智能体元数据定义
├── assets/config.example.json     # 脱敏示例配置
├── examples/                      # 业务场景示例交付物与说明（见 examples/README.md）
├── references/
│   ├── deliverable-spec.md        # 交付物规格说明
│   └── mcp-tools-reference.md     # MCP 工具参考 — trademark-mcp-server
└── scripts/
    ├── collect_data.py            # 数据采集、清洗、建模与 data.json 生成
    ├── build_deliverables.py      # 按场景清单离线编译交付物
    ├── verify_gate.py             # 交付物结构、图文、零截断与防泄露门禁
    ├── install_charts.py          # 离线 ECharts 校验与安装
    ├── mcp_client.py              # 专属单域 MCP 客户端
    ├── validate_config.py         # 环境与配置自检
    └── mcp_server_wrapper.py      # 本地 STDIO 服务安全启动器
```

- [使用流程、意图路由与执行契约（SKILL.md）](SKILL.md)
- [产品介绍与业务场景说明（PRODUCT_README.md）](PRODUCT_README.md)
- [业务场景示例交付物总览（examples/README.md）](examples/README.md)
- [交付物规格说明（`trademark-skill`）](references/deliverable-spec.md)
- [MCP 工具参考 — trademark-mcp-server](references/mcp-tools-reference.md)
