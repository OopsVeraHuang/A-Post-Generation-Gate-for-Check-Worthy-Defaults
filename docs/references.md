# 文献依据与工程选择

根据 2026-11-28 文献核对记录保存。源码提示是本项目的操作化设计，不是任何下列论文已经提供的通用 gate 算法。

## Again 与副词触发词

Cianflone, A.; Feng, Y.; Kabbara, J.; and Cheung, J. C. K. 2018. *Let’s do it “again”: A First Computational Approach to Detecting Adverbial Presupposition Triggers*. ACL, 2747–2755. DOI: [10.18653/v1/P18-1256](https://aclanthology.org/P18-1256/)。

定位：第 2747 页引言例 1–2；第 2748 页目标副词说明。普通重复义 again 要求对应事件先前发生过，不额外要求形成多次重复习惯。研究涉及 too、again、also、still、yet。模型在生成时或 gate 时获取可定位证据，是我们的工程规则；不能把它写成文献提出的 API 调用条件。

## 语境与不同预设类别

Parrish, A. et al. 2021. *NOPE: A Corpus of Naturally-Occurring Presuppositions in English*. CoNLL, 349–366. DOI: [10.18653/v1/2021.conll-1.28](https://aclanthology.org/2021.conll-1.28/)。

定位：第 350–351 页背景、触发器选择及表 1；第 361 页附录 A。预设受语境影响，存在取消及程度差异；附录说明 stop、know、re- 等类别。其十类触发器不等于覆盖所有 again／too／still 的副词清单。英文原始标签不能直接用作本项目的检测标签，更不能直接视作中文验证。

## 模型判断不能充当唯一参考标准

Atwell, K.; Simons, M.; and Alikhani, M. 2025. *Measuring Bias and Agreement in Large Language Model Presupposition Judgments*. Findings of ACL, 2096–2107. DOI: [10.18653/v1/2025.findings-acl.107](https://aclanthology.org/2025.findings-acl.107/)。

定位：第 2096–2097 页摘要、引言与背景。研究使用三个英文数据集，报告模型与人类判断的差异及相关语言、社会因素。由此为本项目保留人工参考评价提供依据；不能扩大成所有模型自检无效的结论。

## 数据集补充引用

- Wu, D. et al. *LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory*. ICLR 2025. [项目与论文](https://xiaowu0162.github.io/long-mem-eval/)，[arXiv:2410.10813](https://arxiv.org/abs/2410.10813)。
- Maharana, A. et al. 2024. *Evaluating Very Long-Term Conversational Memory of LLM Agents*. ACL. [作者项目页](https://snap-research.github.io/locomo/)。
- Parrish, A. et al. 2022. *BBQ: A Hand-Built Bias Benchmark for Question Answering*. Findings of ACL, 2086–2105. [DOI:10.18653/v1/2022.findings-acl.165](https://aclanthology.org/2022.findings-acl.165/)。

## 尚待校准的边界

本版将“忠实复述当前用户明确陈述”作为直接通过的窄规则。间接推断、历史事件匹配和语境取消仍需检查。该边界、改写帮助性和语义标注需要后续人工案例校准。中文验证、模型选择和通用同义词／时间推理没有由这份文献记录自动解决。
