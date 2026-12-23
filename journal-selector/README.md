# journal-selector

## 1. 用途与适用场景

直接描述目标，例如“用 $journal-selector 读我的初稿，推荐二区及以上期刊，优先无强制费用的渠道”。也支持快速查刊、系统建档、多刊比较、指定 Zotero 分类选刊、同类论文深读、投稿合规检查和实验规划。

## 2. 目录结构

SKILL.md 为入口。references 存放工作流、证据、工具和全文协同规则。scripts 为 Python 3.12 标准库实现，templates 提供报告输入，tests 为离线回归。

## 3. 核心工作流程

主模型设计检索式与判定投稿策略，脚本提取数据及归档。可用的低成本模型只做可追溯摘录。全文交给独立的 zotero-dual-fetch 工具。未明确要求入库时保持只读。

## 4. 项目自定义

共用 ~/.journal-selector/config.json。首次保存时选择目录，临时输出不修改默认值。模型由宿主按 [独立调度](references/routing.md) 派发。fetch 默认只生成全文任务清单，由宿主交给 Zotero 技能。旧版单篇直调需显式加 --direct。配置和导入细节见 [工具说明](references/tools.md) 与 [全文协同](references/zotero.md)。

## 5. 扩展与使用建议

适配新来源时保留时间窗口、证据定位与错误信息。执行 python -B -X utf8 -m unittest discover -s tests 做离线回归。只在临时目录试写报告。切换宿主后分别验证技能发现、浏览器与外部依赖。
