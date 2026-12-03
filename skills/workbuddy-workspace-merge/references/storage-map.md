# WorkBuddy 工作空间存储地图

面向"合并工作空间"这一个动作的底层存储说明。基于本机（2026-09-14）实测核对，**已修正旧版本文档的两处关键过时信息**。

## 一、八个层面

| # | 层面 | 位置 | 键 | 必须改什么 |
|---|---|---|---|---|
| 1 | 任务归属 | `~/.workbuddy/workbuddy.db` → `sessions.cwd` | sessionId | 指向保留方路径 |
| 2 | 可见性 | `~/.workbuddy/workbuddy.db` → `sessions.is_playground` | sessionId | **必须置 0** |
| 3 | 侧边栏清单 | `~/.workbuddy/workbuddy.db` → `workspaces` 表 | path | 删源条目 / 改指保留方 |
| 4 | 对话历史 | `~/.workbuddy/projects/<cwd转义>/` | sessionId | 搬运 `<sid>.jsonl`、`<sid>.meta.json`、`<sid>.file-rollback.ndjson`、裸 `<sid>` |
| 5 | 工作空间文件 | `<工作空间>/.workbuddy/memory/*.md`、`.workbuddy/workspace/*`、根级条目 | 文件名 | 合并 / 重名改名 |
| 6 | 产物索引 | `~/.workbuddy/artifact-index/<sid>.json`、`changes-index/<sid>.json`、`changes-detail/<sid>/*.json` | sessionId | 重定向路径字符串 |
| 7 | 文件树 | `~/.workbuddy/file-tree-manifests/<sid>.json` | sessionId | 重定向路径字符串 |
| 8 | 定时任务 | `~/.workbuddy/workbuddy.db` → `automations.cwds`（JSON 数组） | automationId | 元素替换 |
| 附 | 运行历史 | `automation_runs.source_cwd` | runId | 可选重定向 |
| 附 | 部署历史 | `~/.workbuddy/cloudstudio-deploy-history/*.json`（`workspacePath`/`absolutePath`） | deployTargetId | 内容扫描重定向 |
| 附 | 显示名清单 | `~/.workbuddy/workspace-display-names.json` | cwd 小写化 | 删源条目（本机为空） |
| 附 | 运行时心跳 | `~/.workbuddy/sessions/<pid>.json`（含 `cwd`、`lastHeartbeat`） | pid | **只读，用于判断"是否正在运行"** |

不动的：`traces/`（遥测）、`blobs/`（内容寻址，与路径无关）、`logs/`。

## 二、旧版文档的两处过时（照抄会出事）

1. **漏了 `workspaces` 表。** 旧文档把 `workspace-display-names.json` 当作侧边栏清单的唯一来源；本机该文件的 `workspaces` 是空的，真正的清单表是 `workbuddy.db.workspaces(path, last_opened_at)`。合并时若不动这张表，会留下指向已归档路径的孤儿条目。
2. **漏了 `automations.cwds`。** 旧文档只说改 `sessions.cwd`。定时任务的工作目录是独立存的，不改的话——**任务搬完了，每天早上 8 点的自动化还在旧目录里翻文件**，而且不报错，属于静默失灵。

## 三、路径的 5 种写法（必须全覆盖）

同一条路径在不同文件里的形态：

| 形态 | 例子 |
|---|---|
| 原始反斜杠 | `C:\Users\x\WorkBuddy\A` |
| 单次转义 | `C:\\Users\\x\\WorkBuddy\\A` |
| **二次转义** | `C:\\\\Users\\\\x\\\\WorkBuddy\\\\A`（实测 `artifact-index` 里存在） |
| 正斜杠 | `C:/Users/x/WorkBuddy/A` |
| file URI | `file:///C:/Users/x/WorkBuddy/A` |

**必须单次正则替换、长形态优先。** 链式 `replace` 会二次污染：把 `esc2` 换成新值时会产生新的 `esc1` 子串，后面的替换又把它改一遍，结果路径错乱。

## 四、`is_playground` 为什么是最大的坑

侧边栏分组视图内部逻辑（app.asar 逆向）：

```js
const visibleMembers = group.conversations
    .filter(m => !isHiddenLocalAssistantSession(m, ...))
    .filter(m => !m.isPlayground);   // ← 无条件剔除
```

**结论**：`is_playground != 0` 的会话，不论 `cwd` 是否正确，都不会出现在侧边栏。

- 判断"任务是否真的可见"必须同时看 `cwd` **和** `is_playground`
- 本机现状：180 条会话中 **46 条 `is_playground = 1`**（侧边栏不可见），134 条可见
- 一旦被应用置为 0 就不会自行变回 1（upsert 里有 `CASE WHEN old = 0 THEN 0 ELSE new END`）

## 五、其他踩过的坑

1. **bash 会吃掉 Windows 路径里的反斜杠** —— 三个变体都踩过：
   - `python -c "... r'C:\Users\..."`：双引号内联会被吃掉
   - `python - <<'EOF'` 里的反斜杠同样被吃掉（引号 heredoc 也救不了），
     表现为"精确匹配查不到、LIKE 模糊匹配却查得到"这种诡异现象
   - **`$HOME` 不能传给 python**：Git Bash 里它是 `/c/Users/demo-user`，
     python 会解释成 `c:\c\Users\demo-user\...`
   → 结论：路径一律写死成 `C:/Users/...` 正斜杠形式；要嵌入反斜杠时写成 `.py` 文件再执行。
2. **只改 DB 不搬 `projects/<dir>/<sid>.jsonl` → 对话历史丢失**，且不可重建。
3. **只改 `workspace-display-names.json` 会制造孤儿任务** → 该文件只是清单，不同步改 `sessions.cwd` 任务就挂空了。
4. **备份必须用 sqlite backup API**：应用运行中直接 `cp workbuddy.db` 可能拿到不一致快照；`-wal`/`-shm` 要一并带上。
5. **必须完全重启 WorkBuddy**：改的是应用自身的 sqlite + JSON，关窗口不够。
6. **不要在有会话运行时合并**：应用会把行内缓存回写，覆盖你的改动。
   拦截必须同时看两个条件——`sessions/<pid>.json` 的 `lastHeartbeat` 在 10 分钟内 **且** 该 pid 进程仍存活。
   **心跳文件在进程退出后不会自动清理**，实测遇到过"心跳 4 分钟前、但 PID 早已不存在"的残留文件；
   只看心跳会把已结束的会话误判成运行中，凭空拦住合并。
7. **`cwds` 匹配不能用 SQL LIKE**：它存的是转义后的 JSON 字符串，拿原始路径 `LIKE '%C:\Users\...%'` 永远匹配不到。要先 `json.loads` 再逐元素比。
8. **项目目录名规则别写错**：`\` → `-`、丢 `:`、**只**小写盘符首字母。若把 `:` 也换成 `-`，会推出 `projects/c-/...` 这类垃圾空目录（用 `rmdir` 由深到浅删，天然安全）。
9. **归档（`shutil.move`）会因目录被应用占用失败** —— `WinError 32 另一个程序正在使用此文件`。
   这是**正常的**：合并的 DB／文件／索引早已改完，只有"把空壳目录挪走"这一步做不了。
   两个附带现象要注意：
   - sandbox 的 `sitecustomize.py` 会把 `shutil.rmtree` 劫持到 trash 机制，trash 失败时抛
     `[safe-delete] SAFE_DELETE_FAIL_CLOSED`，错误信息具有误导性（看着像删不掉数据，其实是空目录）
   - `shutil.move` 回退到"复制 + 删除"时，若复制成功而删除失败，会在目标留下**嵌套空副本**
     （`retired/<名字>/<名字>/`）；对已存在的目标目录再 move 也会嵌套
   → 结论：归档失败就停手，先跑 `--verify-only` 确认数据项，重启后再清理空目录。

10. **重名不要覆盖**：合并时根级同名文件改名保留双方（`README__from_<源目录名>.md`），记忆日志同一天则追加合并（带 `<!-- merged from ... -->` 分隔），绝不丢数据。

## 六、验证过程

本 skill 的脚本在仿真环境（临时目录里造的完整存储：DB 四张表 + 53 风格的项目目录 + 索引 5 种写法 + 中文空格路径 + 运行中心跳）上跑过 44 项断言，包含：

- 预览模式对文件树做全量 MD5 前后比对，确认零改动
- 自动化的 `cwds` 重定向且仍是合法 JSON；**无关自动化不被误改**
- 索引 5 种写法全部命中改写、改写后仍是合法 JSON
- 同日记忆追加合并且原内容保留；重名文件改名为双份
- 运行中会话拦截、父/子目录拦截、自己合并自己拦截、不存在目录拦截
- 中文与空格路径、按名称解析工作空间

其中前 3 轮测试暴露了 3 个真实缺陷（二次转义漏改、`cwds` 匹配失效、显示名误覆盖），已修复并回归。
后续在真实合并中又暴露 3 个：心跳残留误拦截（已改为按 PID 存活复核）、
SKILL.md 示例命令用 `$HOME` 在本机不可用（已改为写死全路径）、
归档步骤失败会中断整个脚本导致校验与账本不生成（已改为容错并新增 `--verify-only`）。
