---
name: windows-detached-background-service
description: 让 Windows 上的本地服务（Web 应用、长驻守护进程）真正脱离终端与 AI 会话后台常驻，并支持开机自启、崩溃自愈。当用户说「网页/服务又失效了」「关掉窗口服务就停了」「AI 会话结束进程就没了」「让它后台运行，前台操作不影响后台」「想开机自动启动」时使用。
agent_created: true
---

# Windows 脱离式后台常驻服务

把本地服务从「挂在某个窗口 / 某个会话上」改成「与任何前台无关的常驻后台」。

## 一、先确认根因（别猜，查父链）

症状：服务昨天还能用，今天打不开；或命令一结束进程就消失。

**关键事实：从带 Job 对象的宿主**（终端、IDE 终端、自动化/Agent 会话）**里
`CreateProcess` 出来的子进程，会被 Job 连坐杀死。**
即使加了 `DETACHED_PROCESS | CREATE_BREAKAWAY_FROM_JOB` 也一样 ——
如果宿主所在的 Job 没开放 `JOB_OBJECT_LIMIT_BREAKAWAY_OK`，
`CREATE_BREAKAWAY_FROM_JOB` 会直接失败（ERROR_ACCESS_DENIED），
代码里的 try/except 一回退就退回普通创建，照样被连坐。

**特征：日志里连一行「退出」都留不下** —— 那是被强杀，不是自己退的。
若日志有正常退出记录，方向就错了，先去查应用自身。

诊断：打印进程祖先链（`CreateToolhelp32Snapshot` 遍历，
`th32ParentProcessID` 逐级向上）。链上出现 `bash.exe` / `cmd.exe` /
`conhost.exe` / `powershell.exe` 就是没脱离；若某级父 PID 已不存在，
说明链条已断、成了孤儿进程 = 脱离成功。

参考实现：`scripts/_check_proctree.py`（约 90 行，纯 ctypes，无依赖）。

## 二、解法：换宿主，不是加参数

**经 `explorer.exe` 拉起一个 `.vbs` 启动器。**
explorer 不在调用方的 Job 里，由它派生的整条链都逃得出去。

```vbs
' start_hidden.vbs —— 无窗口启动
Option Explicit
Dim fso, sh, base, py, dm, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)   ' 相对路径，项目可移动
py = base & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(py) Then py = "pythonw.exe"
dm = base & "\daemon.py"
sh.CurrentDirectory = base
cmd = """" & py & """ """ & dm & """"
sh.Run cmd, 0, False      ' 0 = 隐藏窗口
```

调用侧：`subprocess.Popen(["explorer.exe", vbs_path])` —— 立即返回，不阻塞。
启动后轮询健康端点等待就绪（VBS 链有 1–3s 延迟），不要用固定 sleep。

注意：VBS 里注释用英文，避免脚本宿主按 ANSI 读取时中文乱码。

## 三、守护进程要有的四件事

1. **单实例**：命名 Mutex。`GetLastError()==183`（ERROR_ALREADY_EXISTS）
   即已有实例。**前缀加不加，别照抄结论、当场实测**：

   ```python
   h1 = CreateMutexW(None, False, name); e1 = GetLastError()   # 期望 0
   h2 = CreateMutexW(None, False, name); e2 = GetLastError()   # 期望 183
   ```

   2026-09-18 实测（中文 Windows，普通用户）：**`Global\` 前缀与不带前缀
   都能正常互斥**，两次都拿到 183 —— 交互式登录用户默认持有
   `SeCreateGlobalPrivilege`，所以「Global 一定失败」是过度概括。
   但也不能假定它一定可用（服务账户、受限令牌下确实会失败）。
   选型：要**跨会话**防重复实例就用 `Global\`，只保证同一登录用户用不带前缀；
   无论选哪个，都靠上面两次调用验证，不靠记忆。
2. **崩溃自愈**：子进程退出后按退避重启（如 2/5/10/20/30/60s 封顶）；
   稳定运行超过阈值（如 300s）就重置退避计数，避免偶发崩溃被永久惩罚。
3. **假死探测**：进程还在但健康端点连续 N 次无响应（如 5 次 × 60s）→ 判定假死，
   强制重启。只看 `poll()` 抓不到这种情况。
   ⚠️ **这一条最容易反过来变成故障源** —— 判据写错就会变成「每 5 分钟杀掉
   一次完全正常的服务」。动手前先读第九节。
4. **日志轮转**：守护与应用各写一份日志，超过 N MB 就 `os.replace` 成 `.1`。

**不要主动杀 PID 文件里的「旧进程」**：PID 会被系统复用，误杀无关进程的代价
远大于收益。单实例交给 Mutex，只留痕不动手。

## 四、开机自启：优先注册表 Run 键

```bash
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" \
  /v "<ValueName>" /t REG_SZ /d "\"<pythonw.exe>\" \"<daemon.py>\"" /f
```

- **HKCU 不需要管理员权限**。
- 企业管控机器上 `schtasks /create` 常直接报「拒绝访问」（组策略），
  不要把它当主路径；可以「顺手试一次，失败不影响 Run 键」。
- Run 键由 explorer 在登录时执行 → 天然脱离调用方 Job，与第二节的机制一致。

## 五、验证清单（每次改完都要能复现）

| 检查 | 方法 | 期望 |
|---|---|---|
| 存活 | 读 PID 文件 + `OpenProcess` | 进程在 |
| 脱离 | 祖先链 | 无终端宿主，且存在已退出的祖先 |
| 幂等 | 连续两次 `start` | 守护 PID 不变 |
| 自愈 | 强杀应用进程 | 数秒内恢复健康，守护 PID 不变 |
| 自启 | 查 Run 键 | 值存在且路径正确 |

**存活检测用 `OpenProcess` + `GetExitCodeProcess`（==259 STILL_ACTIVE），
不要解析 `tasklist` 文本输出** —— 实测同一 PID 两次调用结果不一致，
会出现「提示已在运行」和「状态页显示未运行」自相矛盾。

## 六、踩坑记录

- **venv 的 `python.exe` / `pythonw.exe` 是 launcher stub**，
  它会再 spawn 真正的解释器。所以 `Popen` 返回的 pid 与实际干活、
  实际监听端口的 pid **不是同一个**。排查端口占用时要认准 netstat 的 PID，
  不要把 stub 当成服务进程杀掉。
- `CREATE_BREAKAWAY_FROM_JOB` 在不处于 Job 中时会抛 `OSError`，
  按顺序 try（带 breakaway → 不带）而不是只用一种。
- 守护进程被杀时子进程可能变孤儿继续占端口 → 重启前先探测端口，
  被占用就等待，别盲目拉起（会启动失败或抢端口）。
- 从终端/Agent 会话里直接 `Popen` 启动守护**只能用于临时调试**，
  正式启动一律走 explorer + VBS。
- **代理会让 `127.0.0.1` 的健康探测说谎。** 企业机/沙箱常设
  `HTTP_PROXY`/`HTTPS_PROXY` 指向 `http://127.0.0.1:<随机端口>`，而
  **`requests` 与 `urllib` 都会把回环地址也走代理，没有内置 bypass**
  （实测 `requests.utils.get_environ_proxies('http://127.0.0.1:8765/')`
  仍返回代理）。后果有两条，都会误导排查：
  ① 代理转发回环，所以「请求能到达」**无法区分**直连与经代理；
  ② 服务一死，代理回 `502 upstream connect failed ... os error 10061`，
  看起来像「代理劫持了回环」，实际只是代理如实转述「上游没人听」。
  **做法**：守护进程里设 `NO_PROXY=127.0.0.1,localhost`（或在探测代码里
  显式 `proxies={'http':None,'https':None}`），否则代理自己挂掉时，
  正常服务会被判成不健康 —— 又是一个「保护机制变成故障源」。
  另外代理端口每次会话可能变，别把它写死进配置。
- **启动器里硬编码的路径 = 改配置静默失效。** 若 VBS/BAT 直接写死了
  模型/脚本路径，守护再读配置文件也没用 —— 实测出现过「改配置后重启，
  实际跑的仍是旧参数」，并据此产出了一轮**无效结论**。
  启动器只负责拉起守护，一切可变参数交给守护读单一配置文件。
  同理，**校验「到底加载了什么」要看进程/日志的实证**，
  不能假设配置生效了。校验时也别用 `os.path.getsize()` 的**字节数**
  去切 `read()` 返回的 **str** —— 内容含中文时字节数≠字符数，
  切出来是空串，会误报校验失败。

## 七、交付给用户的东西

- `daemon.py`（守护本体）、`start_hidden.vbs`（脱离启动器）、
  `service.py` + `service.bat`（start/stop/restart/status/install/logs 入口）
- 一个 `verify_*.py` 把上表 5 项做成 12 条断言，退出码 0/1 —— 用户能自己一键复检
- 文档里**删掉**「这个窗口不能关」这类旧说法，改成「正常运行你什么都不用做」，
  并给出「换网络后局域网 IP 会变，以状态页为准」的提示

## 八、配套脚本的坑（都是实测踩到的）

- **`.bat` 必须纯 ASCII**。cmd.exe 按 OEM 代码页（zh-CN 下是 GBK）解析 .bat，
  UTF-8 的中文注释会让 `chcp 65001` 之后的解析错位，紧随的 `if exist ...(`
  块报 `'exist' 不是内部或外部命令` —— **双击毫无反应**，而报错信息和真正
  出问题的地方（几行之外的中文注释）看起来毫无关系，极易误判成路径问题。
  修法：注释也写英文，或把文件存成 GBK。同一个项目里往往一半 bat 好、
  一半坏，差别就在有没有中文。
- **不要用命令的输出文本判断成败**。中文 Windows 下 `reg` / `schtasks` /
  `tasklist` 的输出是 GBK；若 subprocess 写死 `encoding="utf-8"` 就会乱码，
  把「操作成功完成」读成失败。正确做法：执行后**回读复核**
  （`reg add` 之后用 `reg query` 验键值），或别指定 encoding、
  交给 Python 按系统 ANSI 代码页解码。
- 同理，**端口的 PID 要认 netstat 里的那一个**，不是 `Popen` 返回的 pid
  （见第六节 venv launcher stub 的双层进程）。

## 九、假死误杀：自愈逻辑如何变成故障源（实测事故）

**症状**：守护进程每 5 分钟把**完全正常**的应用强杀一次，无限循环。
而此刻手动 `curl http://127.0.0.1:<PORT>/api/health` 返回 200。日志长这样：

```text
14:36:52 | app.py 已启动 pid=40792
14:37:52 | 健康检查失败 1/5
14:38:52 | 健康检查失败 2/5
14:39:52 | 健康检查失败 3/5
14:40:52 | 健康检查失败 4/5
14:41:52 | 连续 5 次健康检查失败，判定假死，强制重启 app.py
14:41:55 | app.py 已启动 pid=26884      ← 新进程，同样命运
```

用户侧看到的是「网页隔一会儿就失效」。**自愈机制成了唯一的故障源。**

**根因**：健康判据用了「读固定字节数 + 字符串匹配」：

```python
body = r.read(400).decode("utf-8", "replace")
return '"ok"' in body and "true" in body
```

而 `/api/health` 是按 key 排序输出的 JSON，`"ok"` 排在 `"model"` 之后。
响应原本 387 字节，`"ok"` 勉强落在 400 以内；后来给响应新增了约 120 字节的
字段，`"ok"` 被推到第 448 字节 —— 判据恒为 `False`，误杀随即开始。
**判据能不能活，取决于一个跟它毫不相干的字段有多长。**
（而且它原本就只剩 13 字节余量，属于迟早要炸的定时炸弹。）

### 三条铁律

1. **判据要结构化，不要数字节。** 读**全量**响应体再 `json.loads`，按字段判定。
   任何字段的增删都不该改变结论。
2. **判据不确定时，代价必须是「漏报」而不是「误杀」。** 健康探测返回三态：
   `True` 健康 / `False` 确实不健康 / `None` HTTP 通了但响应读不懂。
   `None` 只告警、不计数、不重启 —— 应用能回 HTTP 就说明它活着，
   读不懂响应是判据或格式的问题，不是「假死」。
3. **失败日志必须带原因。** 只写「健康检查失败 1/5」的话，事后无法区分
   「真的卡死」和「判据写错了」。把 reason（HTTP 状态、异常类型、响应前 200 字节）
   一起打出来。

第 2 条尤其重要：它把这类缺陷的**爆炸半径限制在「监控失灵」**，
而不是「服务被反复杀掉」。**保护机制的错误方向必须是保守的 ——
宁可晚发现，不可误杀。**

### 排查入口：看「启动后多久开始失败」

- **启动后第一个检查周期就失败，且重启后重复同样的节奏** →
  几乎肯定是判据或格式问题，不是应用假死。真卡死不会每次都恰好在
  第一个周期整齐地失败。
- 手动 `curl` 同一个健康端点，若正常返回 → 判据与应用行为不一致，
  查判据（尤其是有没有截断、有没有假设字段顺序/位置）。
- 判据本身改完要**自证**：对当前运行中的实例跑一次判据函数，
  确认返回健康。别只看日志里不再报错 —— 那可能只是检查周期还没到。


## 十、修好之后怎么证明修好了（以及一个会互相干扰的坑）

### 三个判据，缺一不可

1. **静默期**：新守护启动后，连续 N 个健康检查周期**零失败记录**
   （本例取 N≥20，约 20 分钟）。旧版是「启动后 60s 必现失败」，对比非常明显。
   注意：若旧实现只在**失败**时写日志，那「零记录」就等于「零失败」；
   若实现是每周期都写日志，判据要改成「失败计数为 0」——先看清日志的写入策略再下结论。
2. **两类路径能分开**：修好后，「应用真的挂了」与「判据读不懂」应当产生
   **不同的日志措辞**。这样下次出问题，看一行日志就能归类，不用重新推演。
3. **主动制造一次真实重启**，确认它被识别为「退出后重启」而不是「判定假死」：

   ```text
   15:24:34 | app.py 已退出 code=1（本次存活 294s）
   15:24:34 | 第 1 次连续重启，等待 2s          ← 正确
   （而不是「连续 5 次健康检查失败，判定假死」）  ← 错误
   ```

### ⚠️ 坑：自愈验证脚本会主动杀掉你的应用

「崩溃自愈」这类用例的实现方式通常是**直接强杀应用进程**，再看守护能否拉起。
因此它必须**串行**跑 —— 与任何连本机服务的脚本并发时，后者会报：

```text
[WinError 10061] 由于目标计算机积极拒绝，无法连接
```

看着像服务崩了，其实是**你自己的另一个测试脚本刚把它杀了**。
本项目实测踩过一次，白排查了十分钟。
**跑验证前先扫一眼：哪些脚本会写数据、哪些会杀进程，别让它们互相踩。**

## 十一、「网页又失效了」的另一个根因：端口被别人的进程占了

症状与第一节（Job 连坐）**长得几乎一样** —— 网页打不开。但根因完全不同，
不先分诊就会往错误方向查一整天。

### 一句话分辨：看响应头，别只看「打不开」

```bash
curl -I http://127.0.0.1:8765/
```

| `Server:` | 含义 |
|---|---|
| 你的框架（`waitress` / `Werkzeug` 等） | 应用在跑，问题在应用内部 |
| `SimpleHTTP/0.6 Python/x.y.z` | **别人的 `python -m http.server` 占了你的端口** |
| 连不上 / 积极拒绝 | 应用没跑，或真的挂了 |

### 为什么会「本机坏、别人好」

**`127.0.0.1:P` 与 `0.0.0.0:P` 在 Windows 上可以同时绑定成功，且回环地址上
的请求归更精确的那个。** 于是：

- 别人起的 `python -m http.server` 绑 `127.0.0.1:8765`
- 你的应用绑 `0.0.0.0:8765`
- 两者共存、都不报错
- 但**你本机访问看到的是别人的服务**（2026-09-18 事故里是一串设计稿文件名），
  而局域网 `http://<你的IP>:8765/` 那条路才是你的应用

所以「网页坏了」必须**分本机 / 局域网 / 公网三条路分别探** —— 它们可能给出
完全不同的答案。本次事故里公网一直是好的，只有本机坏，这一点是定位的关键。

### 找出占用者

PID：只解析 netstat 的**数字列**。中文 Windows 下列名是本地化的，但
LISTENING 行的字段顺序固定，末列恒为十进制 PID，与编码无关：

```python
out = subprocess.run(["netstat", "-ano"], capture_output=True).stdout.decode("ascii", "replace")
for line in out.splitlines():
    p = line.split()
    if len(p) >= 5 and p[3] == "LISTENING" and p[1].endswith(":" + str(port)) and p[-1].isdigit():
        pid = int(p[-1])
```

进程路径：**用 Win32 API，不要用 `tasklist`**（后者输出 GBK、列宽随进程名
长度变化，解析出来的常是错的）：

```python
h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
buf = ctypes.create_unicode_buffer(1024)
size = ctypes.wintypes.DWORD(1024)
ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
```

### 守护该怎么做（本次事故真正的教训）

守护「不误杀别人的进程」是对的 —— PID 会被复用，误杀无关进程的代价更大。
**但它把这件事做成了静默失败**：每 20 秒写一行**完全相同**的 INFO 日志，
实测连写 **2860 行 / 15.9 小时**，且不含占用者是谁 ——
用户是自己发现「网页坏了」才知道的。

正确做法三条：

1. **首轮立即告警**，带占用者的 `pid` + `exe` 路径（用户据此才能动手）
2. **之后降频**（如每 30 轮 ≈ 10 分钟），并报出已持续多久
3. **告警文本抽成纯函数**（如 `port_busy_alert(rounds, port)`）——
   否则它没法测：验证守护行为要起第二个实例，而第二个实例会撞上单实例
   Mutex。配套开放 `MTT_LOG_DIR` / `MTT_MUTEX_NAME` / `MTT_PORT_WAIT`
   环境变量，把测试实例与生产彻底隔离（实测隔离后生产日志零污染）。

**通用教训：凡是「等外部条件好转」的循环，都必须有升级告警，不能只有无限
重试。** 「端口被占」「锁未释放」「上游不可用」都属此类 —— 无限重试 + 恒定
INFO 等于把故障藏起来。

## 十二、清理类操作不要吞异常（实测）

删临时目录的常见写法：

```python
atexit.register(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
```

**`ignore_errors=True` 会让失败彻底消失。** 2026-09-18 实测：跑一轮测试仍
残留一个新目录，改成不吞异常才看到真因：

```text
PermissionError [WinError 32] 另一个程序正在使用此文件，进程无法访问
```

`tearDownClass` 只还原了配置、**没关 sqlite 连接**；Windows 下被占据的文件
不允许删除，而 atexit 执行时连接还没被 GC 回收 —— 静默攒下 28 个残骸。

**做法**：清理前先显式关句柄（`conn.close()`）；`ignore_errors` 只留给兜底
路径，正常路径上要让失败可见。
