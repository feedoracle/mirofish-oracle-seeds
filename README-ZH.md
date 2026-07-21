# 面向 MiroFish 的 FeedOracle 预摄入种子适配器

[![CI](https://github.com/feedoracle/mirofish-oracle-seeds/actions/workflows/ci.yml/badge.svg)](https://github.com/feedoracle/mirofish-oracle-seeds/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**English version: [README.md](README.md)**

> **非官方、独立第三方项目。** 本项目并非由 MiroFish 维护团队或盛大集团开发、审核、
> 验证或背书。它不是 MiroFish 官方服务，不是 MiroFish 原生集成，也不是实时 MCP 通道：
> MiroFish 的智能体不会通过本仓库获得任何 MCP 访问权限。本项目只生成一个文件，由使用者
> 自行上传。

## 本仓库做什么

它按照明确定义的少量调用，采集 FeedOracle MCP 的响应，使用公开的 FeedOracle JWKS
验证每条 grounding receipt 的签名，然后写出一个确定性的 Markdown 种子文件和一个
机器可读的溯源附属文件。种子文件的结构针对 MiroFish 自身的摄入流程设计：先是能够
在 MiroFish 的 500 字符切块中保持完整的叙述段落，随后是用于审计的完整原始响应。

## 本仓库不做什么

- 不为 MiroFish 智能体提供实时工具访问。
- 不运行、不调用、不扩展、不修改 MiroFish。
- 不支付、不结算、不签署交易、不调用付费路由。内置的五个场景只使用公开的免费
  FeedOracle 端点。
- 不做合规判定。证据指标是供审阅的输入，不是监管结论、认证、评级或投资建议。
- 不断言 FeedOracle 的响应内容正确。它只记录返回了什么、何时返回，以及随附的
  receipt 是否通过验证。

## 准确的数据流

```mermaid
flowchart LR
    A[FeedOracle 公开 MCP 端点] --> B[独立的本地适配器]
    B --> C[Schema 校验]
    C --> D[Receipt 签名验证]
    D --> E[确定性叙述种子]
    E --> F[原始 JSON 审计附录]
    F --> G[用户手动上传 .md 种子到 MiroFish]
    G --> H[MiroFish 自行完成摄入与仿真]
```

上传之前的每一步都在运行生成器的本地机器上完成。本代码不会向 MiroFish 发送任何数据。

## 支持的场景

| 场景 | 用途 |
|---|---|
| `usdt_mica_market_stress` | 以当前证据为初始状态的假设性市场反应 |
| `stablecoin_liquidity_shock` | 假设性的赎回与流动性传导 |
| `rlusd_integrity_review` | 基于 RLUSD 证据的运营采用场景 |
| `dora_provider_outage` | 针对演示实体的假设性 ICT 服务商中断 |
| `mica_evidence_comparison` | 证据信号对比，不给出法律判定 |

场景定义及其具体工具调用见 [`seeds/scenarios.py`](seeds/scenarios.py)。工具清单在
运行时发现；本仓库不发布 FeedOracle 或 OracleNet 的服务器数量或工具数量等静态数字，
因为这类数字会过时，也不构成可信度证明。

## 安装

MiroFish 后端固定 `requires-python = ">=3.11,<3.13"`，因此请使用 Python 3.11 或 3.12。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 确定性生成

```bash
python seeds/generate_seed.py --list
python seeds/generate_seed.py \
  --scenario rlusd_integrity_review \
  --output output/rlusd_integrity_review.md
```

相同输入产生逐字节相同的种子文件。排序、字段选择与数字格式都是固定的；没有任何内容
由模型改写、概括或取整。一次成功的运行写出两个文件；只要任一必需调用或验证失败，
就不会写出任何文件：

- `*.md` —— 种子文件：先叙述段落，后完整原始附录。
- `*.provenance.json` —— 输入、receipt、验证结果、哈希、适配器版本以及固定的
  MiroFish commit。

## 可选的鉴权

内置场景无需任何凭据即可运行。如果你的 FeedOracle 访问需要凭据，请设置
`FEEDORACLE_API_KEY`，适配器会通过 `X-API-Key` 请求头发送它。凭据绝不会进入工具参数：
公开的工具 schema 声明了 `additionalProperties: false`，而且多余的参数还会破坏 receipt
中已签名的 `input_hash`。凭据也不会出现在种子文件、溯源文件、错误信息或日志中，
测试用例对此做了强制检查。

## 签名验证能证明什么、不能证明什么

适配器使用公开的 FeedOracle JWKS 验证 receipt 签名：对规范化 receipt 的 ES256K 签名，
对 0.4 及以上版本还要求有效的 ML-DSA-65 签名。它同时重新计算请求参数的 `input_hash`，
因此一条 receipt 无法与另一次请求配对使用。

这能证明的是：receipt 中实际包含并被签名的字段是完整的——工具名、观测时间、请求哈希、
判定结果。它不能证明某个证据指标在法律上正确，不能证明某个假设情景为真，也不能证明
MiroFish 的仿真结果可靠。

它同样不能绑定返回的响应内容：服务端的 `output_hash` 字段目前并非由响应正文推导而来，
因此本仓库不做任何“输出绑定”的表述。详见
[`docs/FOLLOW_UP_RECEIPT_OUTPUT_BINDING.md`](docs/FOLLOW_UP_RECEIPT_OUTPUT_BINDING.md)。

## 本地内容哈希

适配器会对每条记录实际保存的内容单独计算 SHA-256，字段名为 `content_sha256`。
该哈希是本地自证的：它说明种子文件仍然携带适配器保存下来的载荷，但它本身并没有
被服务端 receipt 签名。

## 将种子导入 MiroFish

1. 生成种子，并在使用前阅读两个输出文件。
2. 在固定的 commit 上运行 MiroFish，或自行验证更新版本的兼容性。
3. 新建项目，把生成的 `.md` 文件作为种子材料上传。MiroFish 接受 `pdf`、`md`、`txt`、
   `markdown`（`backend/app/config.py` 中的 `ALLOWED_EXTENSIONS`）。
4. 把种子中的 **Simulation requirement** 段落粘贴到需求输入框。
5. 把生成的报告当作仿真结果来读。它不是证据，也不是监管结论。

MiroFish 只需要 `.md` 文件。溯源附属文件供你自己审阅与留痕。

## 固定的兼容性快照

基于 MiroFish commit
[`4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661`](https://github.com/666ghj/MiroFish/commit/4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661)
开发（developed against）。

在该 commit 上使用 MiroFish 自身的模块完成的本地验证：`.md` 属于允许的扩展名，
`FileParser.extract_text` 原样返回种子内容，`split_text_into_chunks`（500 字符、
50 重叠）使每一条叙述记录都完整落在单个切块内。

未验证的部分：完整的上传与项目创建流程。创建 MiroFish 项目还需要外部 LLM API 与
Zep Cloud 密钥，因此这一段刻意没有执行。该 commit 固定只是一个可复现的兼容性快照，
不是保证：更新的 MiroFish 版本不会自动受支持，适配器需要针对新版本重新测试。

## 限制

- 证据只反映某一时点。需要时效性时请重新生成种子；旧 receipt 仍可验证，但可能已经
  不再描述当前情况。
- 叙述段落只引用较短的标量值。过长的值以及包含句子分隔符的值会被整体省略而不是截断，
  因此任何陈述都不会被切半；完整响应始终保存在原始附录中。
- MiroFish 对原始 JSON 附录的切块不依赖句子边界，这是预期行为：附录用于审计，
  语义表达由叙述部分承担。
- 只会访问 `connectors/oracle_registry.py` 中列出的端点。

## 安全

- 只使用显式的 HTTPS 端点；MCP 与 JWKS 请求禁用重定向。
- 即使 receipt 中写了别的地址，验证器也只接受配置中的 FeedOracle JWKS。
- 生成的文件可能包含第三方数据——分享前请先审阅。
- 凭据放在环境变量里，不要提交进仓库；`.env` 已被忽略。

报告方式与运维建议见 [SECURITY.md](SECURITY.md)。

## 可复现性

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

测试完全离线运行，使用确定性的 MCP 模拟响应与本地生成的签名密钥，覆盖 MCP 生命周期
与 `tools/list` 分页、传输/协议/工具错误的 fail-closed 处理、签名与参数篡改、凭据位置、
逐字节一致的输出、审计数据不被截断、针对 MiroFish 切块函数逐字副本的切块安全性，
以及两份 README 的表述一致性。

## 不构成合规判定

本仓库、生成的种子文件，以及由此在 MiroFish 中产生的报告，都不构成法律、监管、财务或
投资结论。证据只是为人工或机器审阅而结构化的输入。涉及受监管或不可逆的决策，仍然需要
人工审阅。

## 独立性与商标

MiroFish 由其自身的作者维护。FeedOracle 与 OracleNet 是独立的第三方服务。本项目不声称
与 MiroFish 维护团队或盛大集团存在任何隶属关系，也不声称获得其验证或背书。各产品与项目
名称归各自所有者所有。

## 许可证

MIT，见 [LICENSE](LICENSE)。
