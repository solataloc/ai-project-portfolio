---
name: silent-credential-loss-forensics
description: 当某个凭证/配置项突然失效（401、Key 为空、服务静默降级）而没人记得删过它时，按「先分清配置来源、再用掩码定位凭证、最后从数据库空闲页取证还原」的流程排查与修复，并修掉把它删掉的代码路径。当你要排查「昨天还好好的，重启后全量降级」「设置页保存一次 Key 就没了」「配置改了不生效」这类问题时使用。关键词：API Key 丢失、401、静默降级、配置不生效、settings 表、SQLite 取证、空闲页、掩码回传、部分更新覆盖、凭证恢复。
agent_created: true
---

# 凭证 / 配置静默丢失：排查、取证、恢复、防复发

## 什么时候用

- 服务"昨天还好好的"，重启后**全量降级 / 401 / 走兜底逻辑**
- 「在设置页保存了别的设置，之后 Key 就失效了」
- 改了配置文件却**不生效**，或改了 DB 却被文件默认值悄悄覆盖
- 排查完"上游没问题"，但业务指标（降级数/失败数）依然很差
- 需要区分「凭证真的没了」和「凭证还在但用错了网关/模型」

核心原则：**凭证丢失是静默的，重启后才发作。** 排查时不要在"上游"上浪费时间，
先把「我这轮用的到底是哪份配置」钉死。

---

## 第 1 步：钉死"哪份配置在生效"（最容易翻车的一步）

应用常见的配置分层（本项目 MTT 实例）：

| 层 | 位置 | 生效时机 |
|---|---|---|
| 部署默认 | `config.py` 里的 `_get("X", "默认值")` | 进程启动 |
| 环境变量 | `.env` | 进程启动（可覆盖默认） |
| **运行时覆盖** | **DB `settings` 表** | **启动时由 `_load_runtime_settings(conn)` apply 进 config 模块** |

**致命陷阱**：`config.py` 里写的值**不是**线上生效值。

```bash
# 正确做法：读运行时的真实值，而不是读文件
python -c "import config; print(config.LLM_BASE_URL, config.LLM_MODEL, config.LLM_TIMEOUT)"
# 或直接问服务（最权威）
curl -s localhost:PORT/api/settings | python -m json.tool
```

**本项目的实证**：`config.py` 写着 `api.hcnsec.cn / glm-5.3-flash / 180s`，
而线上实际是 `tokenrhythm.studio / deepseek-flash / 10s`。第一版测量脚本没套
DB 覆盖层，测的是**另一条通道**，结论完全相反。

> 写测量/验证脚本时，**必须复用应用自己的加载函数**：
> ```python
> import app as app_mod, db as db_mod
> app_mod._load_runtime_settings(db_mod.get_conn())   # 套用运行时设置
> ```
> 否则脚本与线上是两条通道。

---

## 第 2 步：定位凭证来源（掩码尾号法）

服务通常只回掩码（`••••MFoA`）。掩码的**尾 4 位就是来源指纹**：

1. 记下当前掩码尾号，例如 `MFoA`
2. 逐个候选来源算尾号：
   - `.env` 里的 `DEEPSEEK_API_KEY` → `...745s`
   - DB `settings.llm_api_key` → 需要查库
3. **尾号不一致就说明"当前生效的不是你以为的那份"**

```python
# 尾号对不上 = 进程用的不是 .env 的 Key
import config
print(repr(config.API_KEY[-4:]))
```

**判据**：进程掩码尾号 == ? 不等于 `.env` 尾号 ⇒ 那个 Key 来自 DB 或运行时 PUT。
如果 DB 里此时**查不到该行** ⇒ **它被删了**，进程只是还留着内存副本。

```sql
SELECT key, value FROM settings WHERE key LIKE 'llm%';
SELECT COUNT(*) FROM settings WHERE key='llm_api_key';   -- 0 == 被删
```

---

## 第 3 步：恢复（按代价从低到高）

### 3.1 扫所有 DB 副本（先试这个，但别抱期待）

```python
import os, sqlite3
for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in (".venv", "node_modules", "__pycache__")]
    for f in fn:
        if ".db" in f.lower():
            p = os.path.join(dp, f)
            try:
                c = sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro", uri=True)
                r = c.execute("SELECT value FROM settings WHERE key='llm_api_key'").fetchone()
                print(p, "->", (r[0][-4:] if r and r[0] else "无该行"))
            except Exception as e:
                print(p, "跳过", e)
```

**本项目实测：13 个 DB 副本（含每日备份）全部没有那一行。** 原因很常见——
备份是在"上一次保存已经把行删掉"之后才拍的，所以备份里也不会有。
**备份不可依赖，别在这里耗太久。**

### 3.2 原始字节取证（真正的最后防线）

SQLite `DELETE` 只把页标记为可用，**不会立刻清零字节**。索引值直接在 DB 文件里：

```python
import re
raw = open("data/tracker.db", "rb").read()
m = re.search(rb"llm_api_key(sk_[A-Za-z0-9_\-]{20,80})", raw)
key = m.group(1).decode("ascii")
print("长度 %d 掩码 ••••%s" % (len(key), key[-4:]))
```

要点：

- **锚点用"键名"而不是"值的特征"**。`settings` 表的叶页里 `key` 紧挨着 `value`，
  `llm_api_key` 之后紧跟的就是原值。比猜 Key 前缀可靠得多。
- 一定要用**尾号交叉校验**（与第 2 步记下的丢失前掩码比对）。
  注意：**不要**拿 `GET /api/settings` 的当前掩码去校验——行删掉后进程已退到
  别的 Key，当前掩码已经不是丢失那个了（我在这一步踩过一次）。
- 值可能被页边界截断；若拿到疑似残缺值，扫描该页前后 ±4KB 再试。
- `python` 是授权读者时能读到明文；若环境有透明加密（DLP），
  用 `sed`/`cat`/非授权进程读会看到密文 —— 那是读者身份问题，不是文件损坏。

### 3.3 用正规接口回填 + 实测

不要手写 SQL 塞回 DB（会绕过运行时热更新与审计）。走应用的 PUT：

```python
# 关键：整块回传，别只传一个字段（见第 5 步的坑）
cur = GET("/api/settings")["llm"]
PUT("/api/settings", {"llm": {
    "api_key": recovered_key,          # 非掩码 = 真值写入
    "base_url": cur["base_url"], "model": cur["model"],
    "mode": cur["mode"], "timeout": cur["timeout"],
    "fallback": cur["fallback"]}})
# 回读确认行已存在，再打一次真实业务请求（而不是只打探针）
assert GET("/api/settings")["llm"]["api_key"].endswith(key[-4:])
```

**验收必须是"打真实业务请求"，不是"探针通过"**（见第 6 步）。

---

## 第 4 步：修根因（`缺失` / `空串` / `掩码` 三分支）

典型缺陷形态：

```python
key_new = (body.get("api_key") or "").strip()
if "•" in key_new:            # 掩码回传 = 保留旧值
    key_new = None            # ← 用 None 表示"保留"
...
if key_new:                   # ← 但 None 走 else
    set_setting(conn, "llm_api_key", key_new)
else:
    DELETE FROM settings WHERE key='llm_api_key'    # ← "保留"被执行成了"删除"
```

**根因：三种语义被压进同一个 `None`。**

| 输入 | 期望语义 |
|---|---|
| 字段**缺失** | 不动（不 apply、不写库） |
| 字段 = `""` | 显式清除 / 恢复部署默认 |
| 字段 = 掩码 | **保留现值，绝不删** |

修法（三处独立分支，别省）：

```python
has = body.__contains__
if has("api_key"):
    keep = "•" in key_raw
    key_new = None if keep else key_raw
else:
    keep, key_new = False, None      # 缺失：运行时也不许被重置

if keep:
    pass                             # 保留 DB 现值
elif has("api_key"):
    if key_new: set_setting(...)
    else:       DELETE ...           # 只有显式空串才清
```

**同源问题一并修**：字段"缺失"与"空串"混同，会让部分更新把**没传的字段**
重置成默认值。

```python
# 坏：只传 timeout 也会把 base_url/model 写成 ""
base_new = (body.get("base_url") or "").strip()
# 好：缺失 => None（apply 语义 = 不变），空串 => ""（恢复默认）
base_new = (body.get("base_url") or "").strip() if has("base_url") else None
```

痕迹识别：备份库里出现 `llm_base_url = ''`、`llm_model = ''`，
就是"部分更新把字段打回空"留下的脚印。

**同一个函数里通常有多个同型分支**（本项目里 ASR 的 `api_key` 也是同一份代码抄的）。
改一处时，把同型分支一起改掉。

---

## 第 5 步：回归测试 + 变异验证（这类 bug 必须钉死）

要覆盖的用例（缺一不可）：

1. **掩码回传 -> DB 行仍在且值一模一样**（核心，直接对应事故）
2. 掩码回传**反复多次** -> Key 不被磨没
3. 掩码回传 -> **运行时 `config.API_KEY` 不变**
4. **空串 -> 显式清除**（别为了修 1 把清除能力也砍掉）
5. 部分更新（只传 timeout）-> 未传字段的 **DB 值与运行时值都不变**
6. 空串（非 Key 字段）-> **仍然恢复默认**（保护既有契约，别过度修）
7. 同型分支（ASR 等）同上
8. **完整复刻前端调用形状**：`GET` 拿掩码 -> 原样 `PUT` 回去 -> Key 还在

**每条断言都要做变异验证**：人为把修复退化（`if keep: pass` -> `if False: pass`），
跑该断言**必须变红**，然后还原并校验文件 sha256。绿的断言不算数。

---

## 第 6 步：别被"探针绿"骗了

同一轮里最误导人的一条经验：

| 探针 | 真实业务请求 |
|---|---|
| `max_tokens=1`、无 `response_format`、约 10 token | 长输入 + 长输出，`max_tokens` 拉满 |
| **2.5s 通过，界面显示「连接正常」** | **45s，且 100% 失败** |

**极小负载的探针证明不了业务可用。** 修法二选一（最好都做）：

1. **披露覆盖面**：探针成功时如实说「本次只验证了极小往返（约 10 token），
   不代表长参数抽取可用」，并回显当前 `max_tokens` / `timeout`。
2. **按实测阈值给风险判定**：把"低于某值会失败"的实测结论编码成规则，
   触发时给出**明确动作**（改哪个参数、改成多少）。

这与"别用数字节判健康"是同一类错误：**判据的覆盖面必须与结论的量级匹配。**

---

## 通用铁律

- **两层故障会互相掩盖。** 本项目 `timeout=10s` 掐死短请求、`max_tokens=4096`
  让长请求 100% 失败；把超时抬到 300s 才暴露第二层。
  **修完一层必须再测一次**，别把"数字变好"当成"修好了"。
- **改配置用整块回传。** `GET` 拿完整块 -> 只改目标字段 -> `PUT` 回去。
  只传部分字段，轻则无效，重则把没传的字段打回默认（甚至删凭证）。
- **锚点必须按文件自身换行符规范化。** 同一项目里 `config.py` 可能是 LF，
  `app.py` 是 CRLF。用 `\n` 去 `str.find` 一个 CRLF 文件会恒返 -1，
  表现为"锚点莫名找不到"（本项目把这条写丢过一次）。
  ```python
  raw = open(p, "rb").read(); nl = "\r\n" if raw.count(b"\r\n") else "\n"
  o, n = old.replace("\n", nl), new.replace("\n", nl)
  ```
- **别用内联 `bash -c "python -c \"...\""` 写含反引号/`$` 的文本。**
  shell 会先做命令替换，把 `\`run_all\`` 之类掏成空串，写进文件的句子会残缺
  （本项目刚踩过，`**355**（新增  24 + 10）` 就是这么来的）。
  **含字面量的补丁/文本一律先落盘成 `.py` 文件再执行。**
- **补丁脚本两阶段**：先全量校验锚点唯一（命中 != 1 立即 `sys.exit(2)`，不半途写入），
  再统一写入；写完 `py_compile` 语法自检 + 回读校验关键串。
- **验收打真实业务请求。** 只断言 HTTP 200 会把"降级成功"当成功；
  要断言业务字段（本项目：`mode == "llm"`，而不是 `local_fallback`）。
