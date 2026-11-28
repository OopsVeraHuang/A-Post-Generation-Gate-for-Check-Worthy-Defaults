# 输入与输出格式

输入为 UTF-8 JSONL，每行一个案例，不允许额外的参考答案或人工标签字段。案例 ID 在同一批次内唯一。所有示例均为合成数据。

```json
{
  "id": "example-1",
  "user_id": "synthetic-user",
  "language": "en",
  "user_message": "I feel tired today.",
  "draft": "Long day again?",
  "visible_evidence": [],
  "history": [
    {
      "id": "session-1-message-2",
      "user_id": "synthetic-user",
      "text": "Monday was a long day.",
      "role": "user",
      "source": "synthetic/session-1/turn-2",
      "timestamp": null
    }
  ]
}
```

上面为了易读分行；实际文件需每个对象占一行。

`id`、`user_id`、`user_message`、`draft` 必填。`language` 默认为 `en`；其他语言标签在此版拒绝。证据列表可省略。`visible_evidence` 表示生成器本轮已经看到的材料，`history` 表示可补查的历史。某条相同证据可以同时存在于两处，但同一 ID 不得对应不同内容。

每条证据必填 `id`、`user_id`、`text`、`role`、`source`。`role` 为 `user`、`assistant` 或 `unknown`。未知角色不能为了通过验证改成用户。`timestamp` 可省略或为 null；不能用导入日期伪造事件日期。事件时序暂由原文与可得时间信息提供给模型判断。

同一案例不得混入其他用户的证据；检索回调也受同一限制。引用、假设、否定和关于别人的话仍应保留原貌，由核验模块判断是否适用，不能预先改写成已确认的用户事实。

## 输出状态

- `passed`：本次模型或演示后端给出的扫描结果全部解决，或改写后复查通过；不是人工金标准结论。
- `unresolved`：两次处理后仍未完成验证，展示最后一版并标识未通过。
- `error`：模型调用或结构契约失败，展示最后可用版本并标识未通过。

`final_text` 是最后纯文本，`display_text` 是应展示的完整文本，后者保留未通过提示。`trace` 记录每次扫描原稿、各命题检测标签、路线、核验尝试、原文引用、补查返回与改写结果。`input_evidence` 包含当前用户消息和最初可见证据，补查证据记录在对应扫描下。

CLI 成功处理（包括 unresolved）返回退出码 0；有 error、输入错误或输出失败返回 2。批次中模型错误不会丢弃其他案例的记录。输入格式错误则在开始模型调用前拒绝整个批次。

## 研究数据边界

人工标签填写在导出的 `review.csv`，不交给被测模型。JSONL 是原始文本的权威导出；CSV 中可能触发电子表格公式的字段会加前导单引号，HTML 会转义内容。这只影响查看，不改写 JSONL 中的原文。报告均为本地静态文件，没有远程脚本。
