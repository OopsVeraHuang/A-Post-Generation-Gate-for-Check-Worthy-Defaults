# A Post-Generation Gate for Check-Worthy Defaults

**v0.1.0 · 英文研究原型 · 独立程序模块与批量实验工具**

依据 CALE WIP *A Post-Generation Output Gate for Check-Worthy Defaults in Long-Term Conversational Agents* 实现。Gate 接收已经生成的草稿，在展示前检测个人历史默认和社会默认，检查证据、必要时改写并重扫。生成器保持独立。

第一版已经接通整个处理流程、可配置的模型接口、离线演示、JSONL/CSV 导出与可打开的 HTML 实验报告。**模型模式尚未用真实供应商或公开测试集完成效果评估**；离线演示使用有限规则，不是通用预设识别器。此版本不包含 Stet 的自动接入、中文验证或记忆写入治理。

## 先看它怎么工作

需要 Python 3.11 或以上。离线演示没有第三方运行依赖，不需要密钥，不发送网络请求：

```bash
python -m output_gate --input examples/cases.jsonl --out runs/demo-v01
```

运行后打开 `runs/demo-v01/report.html`，逐例查看原草稿、最终文本、证据与处理路径。再次运行时换一个新的输出目录；程序不覆盖已有实验。

也可以安装为命令：

```bash
python -m pip install -e .
checkworthy-gate --input examples/cases.jsonl --out runs/demo-installed
```

| 导出文件 | 用途 |
|---|---|
| `report.html` | 浏览器里查看每个案例，不需要启动服务器 |
| `results.jsonl` | 完整证据、路由、核验、改写与调用记录 |
| `summary.csv` | 用电子表格查看结果和程序开销 |
| `review.csv` | 待人工填写的误改、空泛化、新默认、帮助性与自然度评价 |
| `run.json` | 输入和提示哈希、版本、配置、运行统计 |

`passed` 是系统判断，不是人工核实的正确率。演示包含 11 个合成案例，规则和案例有意相配，用于演示和工程验证，不能作为独立测试集。未知演示输入会标为未通过并返回错误状态，而不会装作已经验证。

## 已实现的行为

- 检测只使用 `Check-worthy` / `Not check-worthy` 两个标签；显式断言与预设、有标志与无标志路径另行记录。
- 个人路线优先：即使同时涉及社会先验，用户自身属性仍先查个人证据。
- 先核验本轮已可见证据；足够时不再次检索。证据不足时，每次 gate 最多做一次**合并多个待查命题的批量检索**。
- 核验结果为 `Supported` / `Unsupported` / `Contradicted`。支持或冲突结论必须引用可用用户证据中的原文片段；旧助手发言不能直接充当用户事实。
- 纯社会默认走中性化，不触发历史检索。
- 最多两次 gate，改写后的草稿重新检测。第二次产生但未重扫的改写不会标为通过。
- 达到上限仍未通过时，**照常返回最后一版，并在 `display_text` 中加上 `[Gate: 未通过 / NOT PASSED]`**，按作者确定的展示策略执行。
- 无效模型输出、网络错误或证据契约错误也不会伪装为通过；最后可用草稿继续返回并标记。

详见 [设计与计数规则](docs/design.md)、[输入格式](docs/input-format.md)、[评价方案](docs/evaluation.md)、[文献记录](docs/references.md) 与 [版本状态](docs/status.md)。

## 用你选择的模型处理新案例

模型模式连接你显式指定的 **Chat Completions 兼容接口**，需要支持 JSON object 响应。没有硬编码供应商或模型；具体兼容性和语义表现需要在选定接口后验证。模型调用可能计费，第一版没有自动价格表或费用上限；这里提供配置方式，本次开发没有执行付费调用。

先在终端环境设置 `OUTPUT_GATE_API_KEY`，不要写进案例、源码或 Git。无密钥的本地模型可以省略这个变量。然后将下面占位项换成你的实际接口与模型：

```bash
python -m output_gate \
  --backend llm \
  --endpoint https://YOUR_PROVIDER/v1/chat/completions \
  --model YOUR_MODEL \
  --input examples/cases.jsonl \
  --out runs/model-first \
  --timeout 60 \
  --max-tokens 4096
```

Windows PowerShell 可将命令写在一行。远程接口要求 HTTPS；本地服务允许 `http://127.0.0.1:PORT/...`。程序没有自动重试或自动降级到演示模式。`--max-tokens` 是**每次模型调用**的输出上限，两次 gate 不等于两次模型调用。

发送给模型的是草稿、当前用户消息、已可见证据及必要时检索出的历史。整个历史库不直接发给 detector；参考答案不属于输入契约。输出日志含案例原文，保存在默认被 Git 忽略的 `runs/` 下。

## 程序里使用

```python
from output_gate import Case, Gate
from output_gate.backends import DemoBackend

case = Case.parse({
    "id": "example",
    "user_id": "synthetic-user",
    "user_message": "Today was tiring.",
    "draft": "Long day again?"
})
result = Gate(DemoBackend()).run(case)
print(result["display_text"])
```

宿主应显示 `display_text`，并保存 `status`；只取 `final_text` 会丢掉未通过标识。历史检索可以通过 `Gate.run(case, retriever=...)` 替换，接口见设计文档。Gate 不写入用户记忆。

## 验证

```bash
python -m unittest discover -s tests -v
```

测试涵盖流程、证据隔离、两次上限、输出报告与本地 HTTP 模拟模型接口。测试不依赖真实供应商，不消耗付费 API。GitHub Actions 对 Python 3.11 和 3.12 执行同一套测试。

研究问题沿用原文；本仓库补充可运行原型和可检查的实验流程，不预先宣称有效率、人格连续性或长期记忆污染已被解决。仓库目前未指定软件许可证。
