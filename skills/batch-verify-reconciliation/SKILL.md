---
name: batch-verify-reconciliation
description: 给「批量增删/批量采集」类任务的验证脚本加出账对账，并把「上游/外部依赖故障」与「自身缺陷」严格分离。当你要写或复用端到端验证脚本、跑完发现数量对不上账但查不出少了什么、或者上游不稳定导致测试大面积失败却分不清该不该修代码时使用。关键词：验证脚本、出账对账、数量漂移、上游故障、应用缺陷、隔离实例、静默删除、留痕、断言阈值、脚本幂等、重复运行、409。
agent_created: true
---

# 批量任务的验证出账对账

## 什么时候用

- 写/改端到端验证脚本，脚本会**创建或删除数据**（建会议、入库、采集、清理）
- 跑完发现**产出数量对不上账**，但说不清少了/多了哪一个
- 外部依赖（LLM/API/网络）不稳定，测试大面积失败，**分不清该不该改代码**
- 任何"跑完只报了个数字"的验证

## 四条铁律

### 1. 验证必须出账，不能只数请求

**反面教材**（真实踩过）：

```python
for mid in REGISTERED:
    r = S.delete(f"{BASE}/api/meetings/{mid}?force=1")
    if r.status_code in (200, 204, 404):   # 404 也算成功
        removed += 1
C("测试会议已清理", removed >= len(REGISTERED) * 0.8, f"删除 {removed}/{len(REGISTERED)}")
```

这段只证明**请求发出去了**，既不保证对象真的没了，也容忍漏项。

**正确做法**——三个阶段都要做：

```python
# 阶段 0：抓基线快照（验证开始前的全集）
def _capture_baseline():
    _BASELINE["items"] = _fetch_all()      # {id: name}
    print(f"基线快照：共 {len(_BASELINE['items'])} 个（ids={sorted(...)}）")

# 阶段 5a：逐个核实，而不是数请求
def _verify_gone(ids):
    for i in ids:
        if S.get(f"{BASE}/api/things/{i}").status_code != 404:
            return False
    return True

# 阶段 5b：按前缀/标记兜底清扫（不依赖脚本登记表的完整性）
swept = 0
for i, name in _fetch_all().items():
    if PREFIX in name:
        S.delete(f"{BASE}/api/things/{i}?force=1"); swept += 1

# 阶段 5c：出账对账 —— 新增的全清、原有的一个不少
now = _fetch_all(); base = _BASELINE["items"]
added = sorted(set(now) - set(base))
lost  = sorted(set(base) - set(now))
C("出账对账：新增全清、原有一个不少", not added and not lost,
  f"基线 {len(base)} -> 现在 {len(now)}；未清掉的新增={added}；丢失的原有={lost}")
```

**关键收益**：一旦发生漂移，报告会**直接点名 id**，而不是只给一个数字让你猜。

> 为什么需要兜底清扫：脚本的登记表会因为客户端超时/异常中断而漏项，
> 服务端可能已经落库。按前缀扫描是确定性清理，不依赖登记完整性。

### 2. 依赖级联：上游故障会连坐下游断言

上游一挂（如 `llm_timeout`），下游断言（"正文非空"）必然失败，
而它的 detail 里**没有上游特征串**，会被误报成自身缺陷 → 误导人修不存在的 bug。

```python
_UPSTREAM_MARKS = ("llm_timeout", "extraction_failed", "http_50", "http_52",
                   "connection", "readtimeout", "upstream", "proxy")

# 显式声明依赖：key 依赖 value 里的断言
_UPSTREAM_DEPENDENTS = {
    "2.21 纪要正文非空": ("2.20 纪要生成 200",),
}

def split_failures(fails):
    """拆成 (上游阻断, 真缺陷)，沿依赖回溯，带 memo 防环。"""
    detail_of = {n: d for n, d in fails}
    memo = {}
    def is_upstream(nm):
        if nm in memo: return memo[nm]
        memo[nm] = False                      # 先占位，防依赖成环
        if any(k in (detail_of.get(nm, "") or "").lower() for k in _UPSTREAM_MARKS):
            memo[nm] = True; return True
        for dep in _UPSTREAM_DEPENDENTS.get(nm, ()):
            if dep in detail_of and is_upstream(dep):
                memo[nm] = True; return True
        return False
    up, real = [], []
    for n, d in fails:
        (up if is_upstream(n) else real).append((n, d))
    return up, real
```

**必须做反向自检**：真正的缺陷不能被吞掉。

```python
# 无前置的 len=0 仍是真缺陷；"原有丢失"必须是真缺陷
up, real = split_failures([("X 正文非空", "len=0"),
                           ("出账对账", "丢失的原有=[53]")])
assert len(up) == 0 and len(real) == 2
```

**退出码语义**（写进脚本、写进文档）：

| 码 | 含义 |
|---|---|
| 0 | 全绿 |
| 1 | 有自身缺陷，需要修 |
| 2 | 外部依赖阻断，自身行为正确，等恢复后重跑 |

### 3. 隔离实例：把两类问题彻底分开

外部依赖坏了不等于代码坏了。用「复制数据 + 独立端口 + 离线/MOCK 模式」
起一个隔离实例，**不动线上服务、不动真实数据**，把责任边界钉死：

```python
shutil.copy2(SRC_DB, ISO_DB)                     # 复制一份数据
env.update({"MOCK_MODE": "1", "PORT": "8899", "HOST": "127.0.0.1",
            "DB_PATH": ISO_DB})
proc = subprocess.Popen([PY, "app.py"], env=env)
# ...跑验证（用环境变量把被测地址与数据指向副本）
finally:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)])
    os.remove(ISO_DB)                            # 用完自清
```

隔离实例拿全绿 = 证明**自身无缺陷**；真实链路失败但隔离全绿 =
问题在外部依赖。这一条能省掉大量"到底该不该改代码"的纠结。

### 4. 脚本必须可反复运行且自身零残留

**这是本轮踩得最惨的一条**：脚本第一遍就因清理不彻底留下残骸，
第二遍直接崩在应用的**保护逻辑**上，7 项断言连锁失败，
真实验证结论被淹没在 409 里 —— 而 409 全都是**应用的正确行为**。

两个具体机制（任何有「防误删 / 防重复」保护的业务系统都长这样）：

```python
# 残骸 1：已确认入库的会议，普通 DELETE 被防误删保护拦下 -> 409（正确！）
rd = S.delete(f"{BASE}/api/meetings/{mid}")        # 409，对象还在
# 残骸 2：下次再建「同主题+同时刻+同内容」-> 命中重复导入保护 -> 409（也是正确！）
r = S.post(f"{BASE}/api/meetings", json=SAME_PAYLOAD)   # 409，建不出来
```

**两道保险，缺一不可**：

```python
# 保险 1：被测对象的标识带运行唯一后缀 -> 永不与历史记录构成"重复"
RUN_TAG = time.strftime("%m%d%H%M%S")
TOPIC = f"E2E验证-{RUN_TAG}"

# 保险 2：抓基线之前先自清历史残留（不是抓完基线再清！）
stale = [r["id"] for r in conn.execute(
    "SELECT id FROM things WHERE name LIKE 'E2E验证%'")]
for sid in stale:
    S.delete(f"{BASE}/api/things/{sid}?force=1")
before = {r["id"] for r in conn.execute("SELECT id FROM things")}   # 干净基线
```

顺序很关键：**先自清、再抓基线**。反过来会把上一轮的垃圾算进基线，
出账对账永远差几个 id，而且看起来像应用丢了数据。

配套两条：

- **清理必须走级联通道**（`?force=1` 之类）。业务系统的防误删保护是**正确**的，
  不要为了"让脚本能删"去改生产代码；脚本改用专门的强制清理入口即可。
  如果只有普通删除入口，就先把依赖数据（任务/回子记录）逐条删掉再删主体。
- **非预期状态码要把服务端说明打出来**，否则下次还要靠猜：
  ```python
  if r.status_code != 200:
      print(f"服务端说明：{str(p.get('error') or p)[:220]}")
  ```

### 5. 断言阈值必须由配置推导，不能写死

**反面教材**（本轮真实发生）：

```python
ck("2.7 未长时间挂死（<120s）", dt < 120, f"{dt:.1f}s")   # 写死 120
```

而该系统的读超时是**可配置的**（默认 `LLM_TIMEOUT=180`）。结果：
修复完全正确（只等了一个超时周期 180.1s，确认没有重试翻倍），
却因为 120 < 180 被判 FAIL —— **断言与配置自相矛盾，正确行为被判成缺陷**。

```python
# 正确：从健康接口读实际配置来推导阈值
t_out = int(health.get("llm", {}).get("timeout") or 180)
ck("未重复等待（≤1×超时+余量）", dt < t_out + 30, f"{dt:.1f}s（超时配置 {t_out}s）")
ck("确认没有重试翻倍", dt < 2 * t_out - 30, f"{dt:.1f}s vs 2×{t_out}s")
```

**要测的是"行为不对"，不是"绝对耗时短"。** 把"没有重试翻倍"单独断言出来，
才真正锁住修复点；绝对阈值只会随配置漂移而腐烂。

### 6. 探活判据不要依赖响应体 —— 代理/网关常把它剥掉

**反面教材**（本轮真实发生，卡了整整一轮）：

```python
r = requests.get(BASE + "/health", timeout=20)
if "bootstrap-ok" not in r.text:      # ← 依赖响应文本
    restart()                          # 被代理后 r.text 恒为空 -> 永远误判
```

实测：`/health` 返回 **HTTP 200 但 size=0** —— 公网网关把响应体剥掉了。
脚本于是认为"服务还在运行态"，反复 restart，永远进不到上传步骤。
直接看状态码是好的，看文本就废了。

**改法：用「状态码 + 路径行为」判据，不碰响应文本。**

```python
def probe():
    def code(path):
        try:
            return requests.get(BASE + path, timeout=10).status_code
        except Exception:
            return 0                      # 失败记 0，别让它变成另一种异常路径
    return code("/health"), code("/")

# 同一个服务在不同阶段，两条路径的"通/不通"是翻转的 —— 这就是状态指纹
BOOTED = lambda: probe() == (200, 404)     # 引导态：/health 通、/ 不通
RUNNING = lambda: probe()[1] == 200        # 运行态：/ 能出内容
```

**顺带两条同源坑**：

- **"连接被掐断"型错误码不要当失败**。本轮的 `POST /admin/restart` 返回
  500 `socket hang up`，原因是服务端 `os.execv` 重启时把连接掐了 —— 这是
  **成功**的表现。写成 `if r.status_code != 200: sys.exit(...)` 会把成功判成失败。
  正确姿势：放宽可接受码，把真正的验收放到**后续的状态探针**上。
- **中间步骤的响应文本判据一律放宽为状态码**，把最终验收统一收敛到
  "目标资源真的可用了"那一步（如 `/` 返回 200 且 Content-Type 是 html）。

### 7. 工具"报错"不等于"没生效" —— 报错后先探一次真实状态

同轮的另一半教训：发布工具连续三次返回
「预留域名未绑定到本次发布环境，**本次发布已停止**」，
本地也报「没有可更新的应用」—— 三条独立证据都指向"彻底失败"。

**但实际沙箱已经被唤醒并挂回了原 URL**，只是内容停在旧快照。
如果就此结案上报"平台故障、无法恢复"，就把一个已经恢复了一半的系统留在了旧版本上。

**做法**：任何"报错即终局"的判断，都要配一次**独立的真实状态探测**：

```python
# 不信工具的措辞，直接问被部署对象本身
print(curl_status("https://example.com/health"))       # 200？说明它活着
print(curl_status(".../static/app.js"))                     # 再比内容指纹
```

**判"服务是新的还是旧的"要用特征串比对，不要靠时间戳或感觉**：

```python
js = get(".../static/app.js")
for kw in ("local_fallback", "modeLabel", "模型通道不可用"):
    print(kw, js.count(kw))        # 全 0 => 跑的是旧版本
```

配套：本机 `~/.workbuddy/cloudstudio-deploy-history/*.json` 里存着历次部署的
`deployTargetId` / `sandboxId` / `shareLink`，是**判断"这个 URL 到底属于谁"的唯一权威来源**，
比记忆和猜测都靠得住。

### 8. 别把「外部世界当前的故障形态」写进断言 —— 自建可控故障源

**反面教材**（真实踩过）：脚本为了验证「上游挂死时熔断会打开」，
直接断言 `breaker.open is True`。它默认了外部上游**此刻恰好是超时**。
结果那天上游换成了**秒回 403**（模型未授权），而 403 按设计不计入熔断 ——
脚本红了 2 条，看着像代码回归，实际是外部世界变了。
**这类脚本比不写还糟**：它会把「上游换了种坏法」误报成「你改坏了代码」。

**修法：故障形态由脚本自己决定。**

```python
class _Fault:                       # 脚本自带的可控上游：三态切换
    def __init__(self):
        self.mode = "hang"          # hang | 403 | ok
        self.count = 0
        self.lock = threading.Lock()

class _FaultHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        ln = int(self.headers.get("Content-Length") or 0)
        if ln: self.rfile.read(ln)
        with FAULT.lock:
            FAULT.count += 1
            mode = FAULT.mode
        if mode == "hang":
            for _ in range(60):     # 接受连接但永不响应 = 「挂死」的最小复现
                time.sleep(0.2)     # 分段睡，脚本退出时能立刻收摊
            return
        body, code = (UNAUTHORIZED_403, 403) if mode == "403" else (OK_BODY, 200)
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 0), _FaultHandler)   # 端口 0 = 随机空闲端口
port = srv.server_address[1]
# 再用「设置热更新」把被测服务的上游地址指过来（http://127.0.0.1:{port}/v1），
# 跑完还原成开始时的快照值。
```

这样挂死路径、403 路径、恢复路径**全部由脚本自己触发**，
上游当天是好是坏与结论无关。`FAULT.count` 还能顺手证明
「熔断期间一个包都没发出去」—— 比「耗时短」强得多的证据。

配套三条：

- `ThreadingHTTPServer` 的 handler 线程是 daemon，收尾 `shutdown()` 不会卡住。
- **别用「测试连接」抄近路代替「冷却到期自动恢复」**：那只证明了配置变更会复位熔断，
  没证明半开探针能自愈。要验自愈就老实等冷却（60s 也要等），
  并**只扫本次运行新增的那段日志**确认真的出现了「探针通过」——
  否则「抽取成功」也可能只是熔断已关、探针根本没跑。
- **先断言前置条件成立**：在验证「冷却到期后自动恢复」之前，
  先断言「此刻熔断确实处于冷却中」，否则这一段没有意义。

## 生产代码侧的配套要求

**任何删除/批量变更都必须是可追溯事件。** 检查清单：

- [ ] 删除动作写一条独立的审计/日志（`stage='xxx_delete'`）
- [ ] 该留痕**不能挂在被删除对象的 id 下**——级联删除会把它一起清掉，等于没写。
      做法：留痕的 `object_id` 置 `NULL`，把原 id 写进 detail
- [ ] detail 带足够认人的信息：名称/时间/影响行数/是否强制/操作来源
- [ ] 失败路径不写成功留痕（否则留痕不可信）

```python
# 正确：留痕的 object_id 刻意置 NULL，才不会被下面那句 DELETE 连带清掉
n_audit = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE object_id=?", (oid,)).fetchone()["c"]
audit.log(conn, None, "thing_delete", status="ok", reason="force" if force else "empty",
          detail={"object_id": oid, "name": name, "rows": len(rows),
                  "audit_rows": n_audit, "forced": bool(force)})
conn.execute("DELETE FROM audit_log WHERE object_id=?", (oid,))
```

## 顺手要避的坑

- **改完源码记得同步部署目录**：守护测试（源码 vs 部署目录逐字节一致）会正确
  报红。这不是缺陷，别去改测试。
- **文件句柄没释放就删临时文件会失败**（Windows 尤甚）：
  `taskkill /F /T` 之后 sleep ~1s，删除失败就重试几次。
- **断言字段要分清"表列"和"JSON 字段"**：`reason` 可能是表列，不在 detail JSON 里，
  取错了会 `KeyError` 而不是断言失败。
- **别用真实业务数据做删除实验**：4.3 类"删除保护"用例只拿本次自己创建的对象当样本。

- **官方 runner 可能已内置逐用例隔离**：直跑 `python -m unittest <多个模块>`
  会绕过它，出现几十条假失败。先读项目的官方入口脚本再下结论，
  不要凭一次直跑就判定"大面积回归"。
- **别让「验证脚本」和「诊断脚本」各写一份判据**：同一件事，诊断脚本写
  `r.status`（请求其实成功），正式脚本写 `r.status_code`（urllib 没有这个属性
  → AttributeError），于是得出「能用 / 不能用」两个相反结论，白排查一轮。
  凡两处并存，**让它们调用同一个函数**，判据只留一处实现。
- **别把「文件里写了」当验证**：判定配置可用，要「起子进程只读该配置、再打一次真实请求」；
  判定依赖齐全，要「逐文件扫 import 与清单三方比对」，而不是看清单里有没有这个印象。

## 验收口径

自检通过的标准不是"跑完没报错"，而是：

1. 基线快照打印出来了（看得见起始状态）
2. 清理是**逐个核实**过的，不是数请求
3. 出账对账断言存在，且**故意制造漂移时它会报出具体 id**
4. 上游故障自检 + 反向自检（真缺陷不被吞）都过
5. 退出码 0/1/2 语义写进脚本和文档
6. **脚本连跑两遍都是全绿**（幂等性自检，最能暴露清理缺陷）
7. **所有阈值都能从配置/健康接口推导**，没有写死的魔法数字
8. **探活判据只依赖状态码 + 路径行为**，不依赖响应体（代理会剥体）
9. **每个『报错即失败』的结论，背后都有一次独立的真实状态探测**
10. **断言引用的字段，必须先确认它在被测响应里真实存在**。
    真实踩过：用 `health.llm.base_url` 判断「配置是否已还原」，
    但 `/api/health` 根本不返回 base_url —— 取到 `""`，
    `"".find(port) < 0` **恒为 True**，这条断言从来没检查过任何东西。
    防御：换到确实返回该字段的接口（`GET /api/settings`），
    并**故意把值改错一次**，确认它真的会红。
11. **还原值来自「开始时的快照」，不是写死的常量**。
    写死 `timeout=180` 会把用户自己设的 120 悄悄改掉 ——
    验证脚本篡改用户的运行配置，是最难被发现的一类副作用。
12. **每个小节的标题结论，必须由该小节自己的证据支撑**。
    踩过：某节标题写「冷却到期后自动恢复」，但它前面那节刚写过配置
    （顺带复位了熔断），于是「没被熔断挡住」被当成了「探针自愈成功」。
    修法：调整段落顺序让前置条件真的成立，并在节内先断言前置条件。
13. **先确认项目的官方测试入口，别拿 `python -m unittest` 多模块直跑当结论**。
    踩过：`tests/run_all.py` 给**每个用例**前后复位全局可变状态（如熔断器），
    而直跑 `-m unittest tests.a tests.b` 会绕过这层隔离，
    冒出 14 failures / 9 errors，报错全是 `x != llm_breaker_open` 这种
    互相污染的症状 —— 看着像大回归，其实一条都不成立。
14. **新写的断言必须能被打败（过变异测试）**。做不到这一步就等于没写。
    注入一个"看起来无害"的退化 → 跑那条针对性用例 → **必须变红** →
    还原并校验哈希。三种实际发生过的假绿：
    - **同义反复**：断言 `X == 16384`，而环境现值恰好就是 16384 ——
      把被测逻辑整段删掉断言照样绿。修法：**先破坏再验证**
      （先把值改成 1，再调被测函数，看它会不会被恢复）。
    - **解包顺序写反**：`checks = [(描述, 布尔)]` 却写成 `for ok, d in checks`，
      `ok` 拿到的是非空字符串恒为真 → 所有检查永远通过；
      而且打印出来的是那个布尔 `True`，看着还挺"正常"。
      修法：判据变量的真假必须直接可见，别把邻居当成它。
    - **自证算术**：测试自己拼 SQL 去数占位符数量，等于在测自己的算术 ——
      实现里写死 9 个 `?` 也照样绿。修法：**驱动真实入口**，
      再断言它的副作用（例如首尾各取一个键，看是否都落地）。
    变异验证应当自动化（一个脚本跑完所有变异并自动还原）；
    宁可多花十几秒，也别留一条永远不会失败的断言。
