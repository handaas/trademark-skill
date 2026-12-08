# 商标资产布局与新品牌注册冲突筛查（`trademark-skill`）

面向法务、知产与品牌管理团队，支持单企商标资产全量盘点与 45 类布局核查，以及新品牌上市前按拟注册名称开展在先相同/近似商标冲突筛查，产出交互网页看板、A4 PDF 报告、45 类矩阵 Excel 台账、文字速报与 `data.json`。

## 一句话安装

```bash
pip install -r trademark-skill/requirements.txt

# （可选）配置远端商标 MCP 服务地址与令牌；未配置时自动连接本地 handaas-mcp-server
export TRADEMARK_MCP_URL="https://mcp.handaas.com/trademark/trademark_bigdata"
export TRADEMARK_MCP_TOKEN="<你的专属令牌>"
```

> **令牌安全提示**：专属 `TRADEMARK_MCP_TOKEN` 由你妥善保管，仅通过受控环境变量或客户端密钥设置注入，请勿写入 URL、代码仓库、日志或对话记录中，如发生泄露请立即轮换。

## 使用方法

### 1. 离线样例快速验证

```bash
python3 trademark-skill/scripts/collect_data.py \
  --enterprise "示例电器股份有限公司" --dry-run \
  --output-dir trademark-skill/output/v2/dry_demo --build
```

### 2. 单企业商标资产与 45 类矩阵分析

```bash
python3 trademark-skill/scripts/collect_data.py \
  --enterprise "珠海格力电器股份有限公司" \
  --output-dir trademark-skill/output/v2/tm_case \
  --build --pdf
```

### 3. 新品牌上市前注册冲突筛查

```bash
python3 trademark-skill/scripts/collect_data.py \
  --brand-keyword "星途" --nice-class "9,35,42" \
  --output-dir trademark-skill/output/v2/tm_conflict_xingtu \
  --build --pdf
```

### 4. 交付质量检查

```bash
python3 trademark-skill/scripts/verify_gate.py --dir trademark-skill/output/v2/tm_case
```
