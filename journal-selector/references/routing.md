# 选刊专用经济模型调度

只用于可核验的摘要分类、官网或指南摘录、论文实验信息提取。先用脚本去重，固定字段能直接解析就不调用模型。研究贡献、硬条件、证据冲突、最终排名与补强决策保留给主模型。下载与写库遵循 [全文协同](zotero.md)，不经此路由。

1. 汇总本批独立材料数及筛选后正文字符数，执行 `python -B -X utf8 scripts/route.py plan --items 5 --chars 3200`，替换为实际计数。默认至少 5 条或 6000 字符即可委派，整批只查一次。worker=off 或两项均不足时返回 local，脚本筛选后主模型直接处理。宿主不允许指定经济模型时同样本地处理，禁止默认继承昂贵主模型。
2. ready 时直接使用 model、reasoning_effort 和 fork_turns，不按时间刷新，不查询模型目录。宿主强制更新目录的要求优先。refresh 时才查询 list_agent_models，按目录顺序把可用模型转成含 id、description、efforts 字符串数组的 JSON 对象数组，经标准输入传给 `python -B -X utf8 scripts/route.py choose`。只选明确经济且支持 low 的型号，local 表示本次无合适型号。
3. 由宿主调用 spawn_agent，显式传上一步三个参数及任务名。只发送字段定义、编号、必要片段或受限的本地证据文件位置，以及 [分工规范](evidence.md) 的摘录要求。禁止携带主对话、递归派发、写文件、网页操作与写库。按批次返回精简摘录，用 check 定位原文并由主模型复核。候选型号被宿主接受后才执行 `python -B -X utf8 scripts/route.py confirm <型号>`。ready 命中不重复写。
4. 仅当宿主明确拒绝型号或推理档位且任务尚未启动时，重新查询目录，执行 choose --rejected <原型号> 排除旧型号。每批最多换一次，失败回到 local，禁止静默升级。普通超时、任务错误、抽取失误或配额不足均不更换型号。派发结果不明时先检查任务，避免重复执行。

脚本只负责门槛和路由状态，无法自行启动模型。缓存默认位于 ~/.journal-selector/runtime.json，只有此技能读写，不保存稿件和用户信息。若其他宿主无法使用同一模型目录，使用 JOURNAL_SELECTOR_HOME 指定单独目录或本地处理。
