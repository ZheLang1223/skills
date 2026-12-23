---
name: zotero-dual-fetch
description: 按 DOI、完整标题或论文链接获取 PDF 并导入本机 Zotero 指定分类。API 优先，仅在未取得合格全文时回退 Codex 内置浏览器。适用于下载论文入库、查重并获取全文，不用于一般文献检索或只导出引文。
---

# 论文获取与 Zotero 导入

## 调度入口

直接使用本技能时，由宿主按下面步骤派发一个独立的经济模型子代理处理整批。已被指定为执行代理时只读 [执行说明](references/worker.md)，不得递归派发。脚本直接调用保持兼容，不经过模型路由。

1. 在本技能根目录执行 `python -B -X utf8 scripts/route.py get`。命中 ready 直接使用返回的 model、reasoning_effort、fork_turns，不查询目录、不比较型号、不按时间刷新。宿主明确要求刷新过期目录时优先遵守。
2. 仅在返回 refresh 或宿主明确拒绝该型号（已下线、无权使用或不支持该推理档位，且任务未启动）时调用 list_agent_models。将当前目录按原顺序整理成 JSON 数组，每行含 id、description、efforts（字符串数组），经标准输入交给 `python -B -X utf8 scripts/route.py choose`。型号拒绝时追加 `--rejected <旧型号>`。仅尝试一次替代，禁止无界换型。未找到明确经济型号时不自动升级。
3. 使用宿主 spawn_agent，传返回的三个字段、任务名及最小消息。只传本技能绝对路径、执行说明位置、论文清单、分类、允许版本、用户授权的 commit 布尔值。用户未明确要求入库则 false。子代理不继承主对话。新选型号被宿主成功接受后才运行 `python -B -X utf8 scripts/route.py confirm <型号>`，命中缓存时不重复写。候选再次被拒绝时不缓存。
4. 下载失败、认证页面、超时、代理配额、Zotero 错误均不换型。派发结果不明时先核查原任务，禁止重复提交。无法委派时按执行说明直接运行 Python，说明降级原因。仅返回摘要和必要的论文标识、分类及失败原因。保留未验证状态，不将试取当作入库。

缓存仅归本技能所有，位置为 `~/.zotero-dual-fetch/runtime.json`。不存论文、用户输入或密钥。路由脚本只处理本地缓存，宿主负责查询模型和实际派发。
