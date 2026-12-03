---
name: dlp-safe-source-patch
description: 在 DLP 透明加密（或任何"文件被加密、部分进程读到密文"）的 Windows 机器上安全修改源码与前端文件，并验证到"真机跑通"。当出现「Edit/Read 工具报成功但磁盘没变」「文件显示为二进制/读到 %TSD-Header」「改完要跑全量回归还要真机验证」「改了源码后一致性测试红了一片分不清是不是自己搞坏的」时使用。关键词：DLP、透明加密、TSD-Header、Edit 静默失效、锚点补丁、CRLF、部署漂移、CDP 无头探针、无 node_modules。
agent_created: true
---

# DLP 环境下的源码锚点补丁与真机验证

适用场景：企业机装了 DLP 透明加密（或类似机制），文件对**部分进程**呈密文；
你要改的是 Python / JS / HTML，并且必须拿出「没打坏既有基线 + 真机能跑」的证据。

## 一、先判读者身份，再决定用什么工具改

**核心事实：不同进程读同一个文件，看到的字节可能不同。**

- 授权进程（本机实测：`python`、git-bash 的 `head`/`od`）→ 任何时刻读到**明文**。
- 非授权进程（agent 的 node 工具链：Read / Edit / Grep / 上传器）→ 读到
  `%TSD-Header...` 密文，或直接判定为二进制。

于是：

| 现象 | 含义 | 动作 |
|---|---|---|
| `Read` 报 "Cannot display content of binary file" | node 读到密文 | **不要**以为是文件损坏；用 python 读 |
| `Edit` 报成功但磁盘未变 | node 写入被加密层吞掉 | 改用 python 锚点补丁脚本 |
| `sed`/`cat` 看到乱码 | shell 是非授权读者 | 同上；先确认文件本身完好 |
| `grep`/`Grep` 工具搜不到明明存在的内容 | 同上 | 用 python 搜 |

**判定口诀：先用 python 读一次（拿到明文 + 长度 + 换行符），再决定后续一切。**
读到密文 ≠ 文件损坏；`python` 能读 = 文件完好。

## 二、补丁三件套：锚点 + 唯一命中 + 回读校验

**永远不要**用「按行号插入」或「正则替换第 N 处」。用**唯一文本锚点**，命中数不为 1 就拒绝写盘。

模板（可直接抄）：

```python
import io, os, ast, subprocess

P = os.path.abspath("core/xxx.py")

def load(p):
    with open(p, "rb") as f:
        raw = f.read()
    # 关键：探测真实换行符，别让整文件被改成 LF
    nl = "\r\n" if raw.count(b"\r\n") > raw.count(b"\n") / 2 else "\n"
    return raw.decode("utf-8"), nl

src, NL = load(P)

def J(*lines):
    """多行锚点/替换文本按文件真实换行拼接。"""
    return NL.join(lines)

OLD = J("    if any(k in head for k in _NOISE_PHRASES):",
        "        continue")
NEW = J("    ...", "    ...")

assert src.count(OLD) == 1, "锚点命中 %d 次，拒绝修改" % src.count(OLD)
out = src.replace(OLD, NEW)
with open(P, "wb") as f:
    f.write(out.encode("utf-8"))

back = open(P, "rb").read().decode("utf-8")
assert NEW in back and OLD not in back, "写回后校验失败"
ast.parse(back)                     # .py 必过；.js 用 node --check
print("OK nl=%r lines %d -> %d" % (NL, src.count(NL) + 1, back.count(NL) + 1))
```

要点：

1. **保留换行符**。同一个项目里各文件可能不一致（实测：`core/*.py` 是 CRLF，
   `app.py` / `app.js` / `index.html` 是 LF）。用 `io.open(..., newline="")` 或二进制读写，
   否则一次编辑就把 CRLF 文件整体改成 LF，diff 炸成几万行。
2. **回读校验**，不要信任写入的返回值。回读必须确认「新内容在、旧内容不在」。
3. **语法门**：`.py` → `ast.parse`；`.js` → `node --check`。语法不过不给回执。
4. **关键语义断言**：如果这次改动引入了某个必须出现的标记（如 `force_rules: true`），
   补丁末尾直接断言 `js.count(...) == 1`。防止"补丁跑成功但关键行没进去"的静默失败。
5. 补丁脚本放 `scripts/` 下并长期保留 —— 它同时是**改动说明书**。

## 三、两个真实踩过的锚点陷阱

1. **互为前缀的锚点**：两处代码的**首行相同**（如两个函数里都是
   `['#a', '#b'].forEach(sel => {`），第二个锚点只是更长。
   若先替换短的 → 一次性命中两处，`!= 1` 断言失败；若强行 `replace` 全部 →
   只改了想改的第一处，另一处被顺手改错。
   **正解：长锚点（更特定的那个）先打，短锚点后打，并在每一步断言命中数。**
2. **锚点里的缩进必须从磁盘实测取**，不要凭印象写 16 空格 / 4 空格 ——
   实际可能是 15 空格、55 空格。用 `print(repr(line))` 打印真实缩进。

## 四、验证链：单测 → 全量回归 → 区分"预期红"与"真回归"

```
1) 先写针对性的契约测试，跑单文件
2) 跑全量回归
3) 逐条给失败分类（这一步不能省）
4) 真机/真浏览器探针
```

**第 3 步是重点：全量回归里有些红是"预期信号"，不是回归。**

- 「部署目录与源码逐字节一致」这类测试，在你改了源码但**还没同步部署副本**时**必然红**
  → 跑项目的同步脚本（如 `scripts/sync_deploy_v8.py`，先 `--dry` 预演）→ 再跑即全绿。
  把它当回归去改代码，会改坏真正正确的东西。
- **先跑一次 `--dry`/预演，确认"待同步文件"正好等于你这次改的文件集合。**
  多于这个集合 = 有人在你之前改过没同步；少了 = 你的改动没落到预期文件。
- 偶发失败：重复单跑 3 次。单独跑全过、整批偶发 1 次红 = 端口/进程竞态抖动，记档但不追。

**千万别用改期望值来让测试变绿。** 除非确认期望值本身错了，并说明理由。

## 五、unittest 的输出陷阱

`unittest.TextTestRunner` **默认写 stderr**。若你的 shell stderr 被 wrapper 噪音污染
（如 Windows 上 `dirname: command not found`），用 `2>/dev/null` 会把**所有结果一起丢掉**，
表现为"跑完了但没有任何输出"。

正解：写一个薄 runner，显式 `stream=sys.stdout`，并复用项目既有的用例隔离逻辑：

```python
import importlib.util, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT); sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("_run_all", os.path.join(ROOT, "tests", "run_all.py"))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)   # __name__ != "__main__"，不自跑
suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), pattern="test_*.py")
mod._isolate(suite)                                     # 复用项目自己的隔离逻辑
res = unittest.TextTestRunner(verbosity=1, stream=sys.stdout).run(suite)
for tc, tb in list(res.failures) + list(res.errors):
    print("\n#### FAIL/ERR:", tc); print(tb)
print("总数 %d | 失败 %d" % (res.testsRun, len(res.failures) + len(res.errors)))
sys.exit(1 if (res.failures or res.errors) else 0)
```

## 六、真机探针：没有 node_modules 也能开真浏览器

`playwright-core` 装不上（无 `node_modules`、离线）时，用 **CDP + node 原生 WebSocket**
（node ≥ 22 自带 `WebSocket` 与 `fetch`）：

```js
// 1) 起隔离服务（独立端口 + 独立库 + MOCK 模式），2) 起 headless Chrome，3) 驱动，4) 收尾杀进程
const srv = spawn(PY, ["app.py"], { env: { ...process.env, PORT: "8791", DB_PATH: dbPath, MOCK_MODE: "1" } });
const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=9223",
  `--user-data-dir=${udd}`, "--window-size=1440,1000", "about:blank"]);
const target = await fetch("http://127.0.0.1:9223/json/list").then(r => r.json()).then(l => l.find(t => t.type === "page"));
const ws = new WebSocket(target.webSocketDebuggerUrl);
// send("Runtime.enable") / send("Log.enable") / send("Page.enable") 再 navigate
// send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })
// send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true })
// 收 console error / Runtime.exceptionThrown / Log.entryAdded，断言 problems.length === 0
```

要点：

- **断言"点下去真有反应"**，不要只断言 DOM 里存在某个元素 —— 那证明不了事件绑定生效。
- 用 `waitFor(() => evalJs(条件), 超时, 标签)` 轮询，别用固定 `sleep`。
- 截图留档：`--window-size=1440,1000` 拿桌面布局；窄窗口会渲染成移动端底部 tab 形态，容易误判。
- **PNG 不会被 DLP 加密**（实测：Read 工具能正常读、能 present），所以截图是可靠交付物；
  而文本文件（.md/.py/.js）写入后数分钟内会被异步加密。

## 七、收尾清单

- [ ] 补丁脚本可重跑（幂等：命中数断言保证第二次拒绝执行而不是重复插入）
- [ ] 单测 + 全量回归，失败已逐条分类
- [ ] 部署副本已同步（预演 → 写入 → 复验逐字节一致）
- [ ] 真机探针通过（含"无 JS 报错"这一项）
- [ ] 期望值一个都没改（除非有明确理由）
- [ ] 截图/日志路径写进交付说明
