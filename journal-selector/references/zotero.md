# 全文协同

先读配置 fetch_skill 下的 SKILL.md，按该技能的宿主调度入口执行。使用相同 Python 环境，工具有自己的 requests、PyYAML、PyMuPDF 依赖。先读用户提供材料或已有附件。命令 library 仅查个人库同名唯一分类的直接期刊条目，不扫描子分类。用以下命令生成交接清单，可重复 --doi 形成一批，入口相对 journal-selector 根目录。

```powershell
python -B -X utf8 scripts/journal_meta.py fetch --doi "<已核实 DOI>" --collection "<分类>"
python -B -X utf8 scripts/journal_meta.py fetch --doi "<已核实 DOI>" --collection "<分类>" --commit
```

返回 handoff_required（退出码 2、executed=false）仅表示清单就绪。由当前宿主在返回的 skill 所在目录按其 SKILL.md 调用独立路由，传入本批 papers、collection、allow 和 commit。不可共享模型缓存或复用选刊抽取代理。交接本身没有下载、入库或派发。仅外部调用者明确要旧版单篇 Python 执行时可加 --direct，常规选刊禁用该参数。

按意图二选一。只检查可获取性用第一条。用户明确要求将对应范围导入时直接使用第二条，逐篇串行，禁止先试取再重复下载。未指定分类省略该参数，写入需当前选中个人文库根目录。分类须已存在且唯一。默认正式版，仅经用户允许才加 --allow published accepted preprint。未授权入库只读，不能将取全文请求视为写入许可。仅调研可使用公开网页可读全文。需要入库且没有授权时汇总一次询问，继续其余分析。

无论退出码都解析 JSON。
- existing_pdf 或 verified 时记录父项与附件 key。前者已存在，后者才是本次导入回读成功。in_collection=false 时如实说明，不移动。
- browser_required 才由全文执行代理或其降级宿主读取外部技能 references/browser.md，按其命令从该技能根目录继续，保持原授权。禁止与 API 并行、桌面鼠标控制、改代理或绕过登录。无内置浏览器则报告缺口。
- dry_run 无可用持久 PDF。existing_pdf_unverified_or_missing 停止该项，给出原 key，不重复建条目。write_unverified 暂停后续写入并只读核查，禁止自动重试或删除。error、工具缺失、不可解析均标为未完成。
- 通过本机 Zotero 只读 API 的 items/<附件 key>/file 定位已保存附件或读取索引全文。用可用 PDF 阅读能力按页核实论文身份与图表，逐项给出 DOI、版本、页码和可比条件。不要将临时导出路径当作已保存附件。分别说明目标篇数、获得篇数、实读篇数。
