---
name: single-file-demo-prototype
description: 用「单文件零外链 HTML + hash 路由」交付可点击走通的高保真前端演示稿（无后端），并用 Chrome 无头出图 + Playwright/无头探针断言「每个入口都有去处、每个按钮都有反应」。含从零重写的**分片源 + 组装器 + 五道闸门**工作流，以及**交付包归档清单的写入-回读-对账 + 闸门故障注入阴性测试**（第 17 节）。当用户要求「做一个能演示的前端页面 / 所有按钮都能点 / 出图片或原型 / 别加后端 / 单文件交付 / 从零重写一个界面应用」，或需要「归档一次性脚本 / 校验清单与产物一致 / 证明闸门真的会报错」时使用。
agent_created: true
---

# 单文件可演示原型（无后端）

面向「结构完整、链路可点通、能出图交付」的界面稿。核心不是把页面画漂亮，而是让**每个入口都有去处、每个按钮都有反应**，并可被脚本自动证明。

## 0. 铁律

1. **改前必备份**：`cp` 成 `xxx_备份_before_<本轮主题>.html`。用户会要求对比与回退。
2. **一次只改一个文件**：并行 Edit 同一文件会撞车（第二个 `old_string` 报 not found），必须串行 + 回读。
3. **交付前必须逐张看图**：低分辨率整图预览会把正常文字误判成"截断"，必须用 PIL 裁剪局部放大再下结论。
4. **禁止「看起来能点但点了没反应」**：任何可点元素必须落到 跳转 / 弹窗 / 抽屉 / 状态变化 / toast 之一。

## 1. 骨架约定

```html
<section class="screen shell" data-screen="mod" id="modsec">…</section>
```
- 路由：`location.hash` → 切换 `.screen.active`（`data-screen` 匹配）；`document.title='shot:'+h` 便于断言。
- **直达截图协议**：`?shot=1` 隐藏演示切换器；`?shot=1&role=<角色>&mod=<URL编码的页面名>#mod`；`?shot=1&p36=<角色>&pt=<ID>#u360`。
- 解析 query 用 `[?&]k=([^&#]+)` + `decodeURIComponent`——`\w+` 匹配不到中文页面名（会静默取不到参数）。
- **直达参数必须在 `route()` 之前写入状态**（如 `modRole/modName`），否则 route 用默认值先渲染一次。

## 2. 事件必须委托到 document

页面内容大量靠 `innerHTML` 重建（换角色、换页、重建弹窗），**直接绑定必然失效**。统一：

```js
document.addEventListener('click', function(e){
  var g = e.target.closest('[data-go],[data-jump]'); if(!g) return;
  e.preventDefault(); e.stopImmediatePropagation();   // 必须 immediate，否则后注册的统一 toast 处理器还会再弹一次
  goJump(g.getAttribute('data-go')||g.getAttribute('data-jump'));
});
```
- `stopPropagation()` 不够：同节点上的其它 document 监听器仍会执行 → 双 toast。
- 跳转协议统一成字符串：`screen:x` / `mod:x` / `list` / `np` / `360:姓名`。
- **跳转函数里先关浮层**（`closePops(); closeSearch();`），否则面板挡在目标页上不消失。

## 3. 「二级页」模式（把抽屉升级为整页）

侧栏每一项都应落到一张**整页**，而不是抽屉里的一张表。数据分两处放：
- `MODULES[name].h`：主内容（已有表格/清单 HTML）；
- `MODMETA[name]`：`brief / k / td / nt / rule / link` —— KPI 数组、待我处理、本页口径、规则行、相关入口。

`renderMod(name, role)` 组合成：`page-head → brief → KPI×4 → [主内容卡 + 口径与规则卡] + [待我处理 + 本页口径 + 相关入口]`，侧栏克隆后 `markSidebarActive()` 重设高亮。

**口径 MUST 与数据同源**：KPI 数字、列表行数尽量由同一份数据现算，不要写死两份。

## 4. 浮层（通知 / 用户菜单 / 全局搜索）

- `position:fixed` + `right:calc(右侧常驻栏宽 + 间距)` 定位，比 `left:calc(100% - Npx)` 更抗窗口宽度变化。
- 点外部关闭：在同一个委托里判断 `if(e.target.closest('.pop')) return;` 再 `closePops()`。
- 搜索浮层要给 Esc 与遮罩关闭，并支持 `/` 唤起。

## 5. 出图（Chrome 无头）

```python
cmd=[CHROME,"--headless=new","--disable-gpu",f"--window-size={w},{h}",
     "--force-device-scale-factor=2","--hide-scrollbars",
     "--virtual-time-budget=8000",f"--screenshot={dst}",url]
```
- 长页用**两遍渲染**：先用虚高度出图，PIL 自底向上找最后一行非纸底色像素 → 贴合高度重出，留白恒定 28px。
- **经典静默失败**：扫描列若包含右侧 280px 常驻栏（白底通栏），"白底被当成内容"，永远测不出内容底边、不缩高度、且不报错。→ 扫描范围必须收在主内容列内（如 `x1 = W - 700`）。
- 需要 PIL → 用 venv python（`envs/default/Scripts/python.exe`），系统 python 无 PIL。
- 交互态截图（浮层/抽屉/已推进状态）必须用 Playwright 真实点击；**不能 `goto` 重载**（内存态会复位），改用 `pg.evaluate("location.hash='#x'")`。

## 6. 验证（可演示性的证明，不是嘴上说）

`e2e_usability.py` 应包含：
1. **遍历全部侧栏项**：抓取每个角色侧栏的项名，逐项点击，断言落到 `#mod/#ulist/工作台` 且正文长度 > 300 —— 这条能抓住所有死链。
2. **无死按钮**：抽样点击页内所有 `button`，断言出现 toast / hash 变化 / 抽屉或弹窗打开。
3. 浮层：开、关、行点击后确实跳转。
4. 流程页：进度推进后 `location.hash` 必须变化。
5. `Z 全程零控制台错误`。

坑：
- `:nth-child(n)` 在兄弟节点混排（page-head/kpis/cards 并列）时选不中 → 用 Playwright 的 `>> nth=n`。
- `inner_text()` 读不到 `<input>` 的 placeholder → `get_attribute('placeholder')`。
- 断言计数别用 `log.count('FAIL')`（会把 "PASS x / FAIL 0" 汇总行也数进去）→ 只看 `startswith('FAIL')`。
- **断言必须能「分节对账」，只报全局总数是不够的**（实测于一个 32 节、411 条断言的多角色后台演示稿）：
  探针里放 `var SEC='', SECN={}`，每个分节注释后插 `SEC='<节名>';`，`ok()` 里累加
  `SECN[SEC]=(SECN[SEC]||0)+1`，末尾加一行 `'=== SEC=' + JSON.stringify(SECN)`；
  **验收判据 = 分节合计恒等于全局 PASS+FAIL**（实测 32 节相加 = 411）。
  为什么必须做：某节整段被异常跳过时，全局只少几十条，只看 `FAIL=0` 根本看不出来 ——
  这是「断言数做加法交叉验证」（新 = 旧 + 增 − 删）的机器化落地。
  注意分节注释若紧邻 `function` 声明（如 `phase1` / `phase2`），赋值要插进**函数体内部**，
  否则会在脚本加载期执行、归节错位；被判据在 phase2 里执行的分节，计数本来就归 phase2。
- **在 `page.evaluate` 里改 SPA 状态时不要用 `%r` 拼字符串**（中文会被转义成 `\uXXXX` 导致语法错），改用 `page.evaluate('S.role="consultant";S.key="home";render();')` 直接传字面量。
- 多角色应用要跑**三端逐页巡检**：每个页面断言 `cards >= 2`（或 >=3，按页面类型放宽）、`clickable >= 8`、`正文长度 > 400`。太薄的页面（低于下限）要显式列进报告，不能静默放过——这是"铺满了页面但其实半空"的唯一防线。

## 6.1 交付前必跑的 5 条总校验

```
1. 零外链          → 正则抓 src/href，非 # 开头的一律报错
2. 标记清零        → @@ 占位符全部替换完毕
3. HTML 配平       → HTMLParser 栈式校验（void 元素白名单）
4. JS 语法         → node --check（先抽出 <script> 内容）
5. 三端逐页 + 溢出 + console → Playwright，errors 必须为空列表
```

只有 5 条全绿才交给用户；有任一未过就继续修，不要"先交付再说"。

### 6.1.1 改名 / 全局替换：必须全目录扫描，凭记忆列清单**必漏** ⚠️

一次实录：产物 Rev3 → Rev4 改名时，只改了「我记得的」7 个活跃文件，
结果 `_dbg_*` / `_shot*` / `_s6_audit.py` 等 **11 个脚本仍去读已删除的旧产物**。
因为总校验不调用它们，**五条闸门照样全绿** —— 缺陷藏在**闸门覆盖范围之外**，
要等到真去用才炸（直接 `FileNotFoundError`）。
**做法**：写一个 `_pXX_stale.py` 全目录 `glob('*.py')` + 字符串判据扫描，逐个替换并打出清单。
**这与「写补丁锚点不要转写文本、要复制原始字节」是同一类错误** —— 凡是靠记忆复现的，都会出错。

### 6.1.2 交付后整理：归档用「具名白名单」，不用黑名单

补丁脚本与派生物会迅速堆积（实测顶层 93 个文件）。清理时：

- **用白名单列「留什么 + 为什么留」，不在名单上的才归档**。
  黑名单式「删掉 `_p*.py`」会因为命名猜错而漏掉 `_insp3.py` / `_r4_chk_pt.py` 这类文件。
- **move 到 `_archive_<日期>/`，不要 delete**；写 `MANIFEST.txt`（逐文件 大小 + md5），
  一条命令即可还原。
- **先解析脚本依赖再动手**：正则把「哪个脚本引用了哪些本地文件」列出来，
  才知道哪些文件是活依赖、不能归档。注意补丁脚本按 `__file__` 找同级 `src/`，
  搬走后就不能重放了（要么留原位，要么在 MANIFEST 里写明）。
- **必须加安全闸**：断言产物与交付说明在保留列表内；断言归档列表里不含 `.html`。
- **归档后立即复跑闸门**：实测 5/5 仍绿且产物 md5 未变（装载器确定性），才算收尾完成。

## 7. 结构自检（改完立刻跑）

```python
i=s.find('<script>'); sp,js = s[:i], s[i:]
# 静态区 div 配平
assert sp.count('<div')==sp.count('</div>')
# JS 串里的 div 必须按出现顺序跟踪深度（逐行比较会误报跨行闭合）
depth=0
for m in re.finditer(r'<div|</div>', js):
    depth += 1 if m.group(0)=='<div' else -1
    assert depth>=0
assert depth==0
```
JS 字符串里多余的 `</div>` 浏览器会静默忽略，但会渲染出空块 —— 只能靠这个脚本抓。

### 7.1 渲染级布局自检（能抓「flex 静默塌陷」）

§7 只证明标签配平，**证明不了渲染结果**。最阴的一类缺陷是：标签甚至配平了，但某个容器高度/宽度被 flex 吃掉。

**真实事故**：主内容容器 `.main` 少写一个 `</div>` → 后续兄弟（AI 列）被浏览器并入 `.main` → `.main` 是 `flex-direction:column; overflow:hidden`，**多出来的子元素触发 flex-shrink，把主区 3 张卡片静默压成 0 高**。溢出类检测（`scrollHeight > clientHeight`）完全无感——因为子元素是"缩小"而非"溢出"；整图上只表现为「几张卡凭空消失」。逐张看 PNG 也极易当成设计留白放过。

**解法**：页面内嵌一个 `diag()`，把布局不变量写进 `document.body`，再用 `--dump-dom` 抓出来正则解析。

```js
// 页面内（放脚本末尾，route() 之后）
function diag(){
  var app=document.querySelector('.app'); if(!app) return;
  var b=app.querySelector('.body'), main=app.querySelector('.main'), ai=app.querySelector('.ai');
  var kids=[].map.call(main.children,function(c){
    var n=(c.className||'').split(' ')[0]||c.tagName.toLowerCase();
    return n+':'+Math.round(c.getBoundingClientRect().height);   // ← 关键：逐子节点实测高
  }).join(',');
  document.body.setAttribute('data-diag',[
    'bodyChildren='+b.children.length,
    'mainParentOk='+(main.parentElement===b),   // 兄弟被并进来时这里就 false
    'aiParentOk='+(ai.parentElement===b),
    'mainW='+main.clientWidth, 'aiW='+ai.clientWidth,
    'mainKids='+kids,
    'mainScroll='+main.scrollHeight, 'mainClient='+main.clientHeight
  ].join(' | '));
}
```

```python
r = subprocess.run([CHROME,"--headless=new","--disable-gpu",
      "--window-size=1440,1080","--force-device-scale-factor=2",
      "--virtual-time-budget=4000","--dump-dom",url], capture_output=True, text=True)
m = re.search(r'data-diag="([^"]*)"', r.stdout)
parts = dict(p.split("=",1) for p in m.group(1).split(" | ") if "=" in p)
kids  = [x for x in parts["mainKids"].split(",") if ":" in x]
assert not [x for x in kids if float(x.split(":")[1]) < 40]   # ← 无子节点塌陷
assert parts["mainParentOk"] == "true" and parts["aiParentOk"] == "true"
```

### 7.2 三条补充（2026-09-20 全流程原型实战）

1. **预防性 CSS（先于检测）**：`overflow-y:auto` 的 column flex 滚动容器，**直接子项同样会被 flex-shrink 压扁**——不需要 div 配平错误，只要内容自然高度超出容器就会触发（症状：卡片被压成 50~150px、内容互叠、`mainScroll==mainClient` 假装没事，因为"缩小"吞掉了溢出）。一刀修：
   ```css
   .main>*{flex-shrink:0}.two .card{flex-shrink:0}
   ```
2. **死按钮机器审计（deadIn 模式）**：定义交互选择面 `INTER_SEL='.btn,.lk,.nitem,.subrow,.tbl tbody tr,…'`，渲染后遍历：命中选择面却无 `[data-go]/[data-act]` 祖先持有者 → 记死。结果写 `body[data-dead="n:classes"]`，冒烟脚本逐路由断言 `data-dead` 以 `0` 开头。注意：纯展示元素（KPI 卡、信息时间线节点）要么从 INTER_SEL 剔除、要么必须接线——"每个可点元素都有去处"的机器证明。**盲区：act 短路**——点击分发器若"优先处理 `[data-act]` 并 return"，同节点带 `data-go + data-act` 的元素在 ACT switch 无该分支时会落入 default（如 toast）而**跳转被短路**；deadIn 只查属性存在性测不出。对策：①分发器 default 前兜底"无分支但有 data-go → 导航"，或保证每个 act 都有注册分支；②用 Playwright **真实点击**抽样断言 `location.hash` 真的变了。
3. **运行时崩坏用 Playwright 抓栈**：`--dump-dom` 只能看到 diag MISSING，真报错用 `page.on('pageerror', lambda e: print(e.stack))` 一次定位（如 `r.cells.forEach` 收到裸数组行 → 助手层做 `r.cells||r` 容错）。
4. **深度筛查断言面（bugscan 模式，每路由 7 类）**：pageerror/console.error、data-dead!=0、脏文本 undefined·NaN·[object、重复 DOM id、叶子水平溢出（`scrollWidth>clientWidth+2` 且无子元素，排除 overflow-x:auto/scroll 设计内滚动容器）、data-act 值不在注册表、侧栏 `.nitem.on` 数量≠1（设计内入口如底部业绩卡/全局视图页需豁免名单）。比 deadIn 多抓 4 类，一次写好长期复用。**窄列陷阱**：右侧 330px 固定列里 6 字结论也会溢出 ~10px，表格单元格文案按 4 字设计。
5. **移植参考稿功能的标准姿势**：①先读参考稿的函数行区间与组件契约（哪些助手要 `__go`/`go`，否则死按钮审计拦）；②新页面写成**独立分片**（如 `_p9_xxx.txt`），用断言补丁脚本接入 PARTS + NAVS（禁止直接改分片拼接逻辑）；③校验脚本若按 MODS 键动态推导路由则零改动自动覆盖新页；④导航加项后检查左栏密度——`overflow:hidden` 的侧栏会静默裁掉底部卡片，须同时压行高并改纵向滚动。

### 7.3 多路由冒烟脚本骨架

枚举全部 hash 路由（含 `#mod/<role>/<name>` 全集），逐条 `--dump-dom`，断言 `data-dead==0`、无 `>undefined`/`>NaN`、diag 存在。42 路由 × ~2s，两分钟跑完，改一处跑一遍。


要点与坑：
- **`mainKids` 是这套方法的灵魂**：把每个直接子节点的 `class:实测高` 打出来，塌陷立刻现形；只看 scrollHeight 永远看不出。
- **`--dump-dom` 必须带与截图完全一致的 `--window-size` 与 `--force-device-scale-factor`**，否则探测视口与出图视口不同，会误报宽度类断言（曾因此把正确的 220/300 判成失败）。
- 宽度断言按 border-box 放宽 ±1~2px（`border-right` 含在 `width` 内，`clientWidth` 会少 1）。
- 断言写成**清单打印**（`FAIL <项>`），不要只抛异常——一次跑完能看到所有问题。
- 这套自检与截图可合成一个脚本：先 `--dump-dom` 跑断言，再 `--screenshot` 出图。


## 8. 超大单文件（>150KB / 30+ 页）的写法：脚手架 + 占位槽

**不要一次性 `Write` 整个文件**——长内容会在中途被截断或超时，且失败后无从回退。正确做法：

```html
<script>
/* @@ICONS@@ */  /* @@DATA@@ */  /* @@NAV@@ */  /* @@UI@@ */
/* @@PAGES_CONSULTANT@@ */  /* @@PAGES_DOCTOR@@ */  /* @@PAGES_DIRECTOR@@ */  /* @@APP@@ */
</script>
```

1. 先 `Write` 一个只含 `<style>` 骨架 + 全部占位注释的小文件（几 KB）。
2. 然后**逐个 Edit 把 `@@X@@` 替换成对应模块**，每次只填一块，串行执行。
3. 填完立刻跑一次结构自检（见 §7），再填下一块——错误定位在 10 行内，而不是 5000 行里。
4. 全部填完后断言 `@@` 标记已全部消失：
   ```python
   for mk in MARKERS: assert mk not in s, 'LEFTOVER ' + mk
   ```

**分块边界按"层"切**，不要按行数切：图标 / 数据 / 导航 / 组件 / 各角色页面 / 外壳与路由。层与层之间只通过全局名（`ICO`、`DB`、`NAV`、`PAGES`、`render`）耦合，所以任何一块都能单独重写。

## 括号深度扫描（定位 "Unexpected token"）

`node --check` 只报行号，不报原因。JS 里最常见的静默错误是**函数实参里对象字面量漏写闭合 `}`**（如 `openDrawer({a:1, b:2)`），配平时会误指向后面几百行。

不要用 `str.count('(')` 逐行数——字符串字面量里的括号会污染计数。写一个**词法级扫描器**，跳过注释 / 字符串 / 模板串 / 正则，再跟踪 `([{}])` 深度，报出**第一个变负的位置**：

```python
# 关键点：遇到 '"' "'" '`'  → 整段跳过；遇到 '/' 需判断是注释、正则还是除号
# 用 prev_sig（'' / 'op' / 'kw' / 'str'）推断当前 '/' 的语义
```

配合"逐调用配平"扫描：正则抓出所有 `openDrawer(` / `openModal(` 调用，各自从 `(` 开始走括号，遇到净深度回到 0 之前的 `\n` 即判为缺 `}`。这比全局扫描精确得多。

### 9.17 单文件页面的「多条入口路径」必须分别验（否则假绿）

同一屏往往有多条进入路径：**① URL 深链（hash / query）② 侧栏点击 ③ 同页函数切换**。实测同一份页面里，这三条路可能渲染出**不同内容**，而且**深链那条常常是最简陋的**。

实测数据（41 个模块键逐个比对「深链进」vs「同页切换进」的渲染指纹）：
- **6/41 分叉**，两类：
  - **整块换页** —— `受理与建档` 深链是标准模块页，切换进变成 `#recPanel` 采集面板（h2 消失、标题换成记录名）；`结案回访` 深链 h2=「结案回访」，切换进 h2=「回访与话术」（**连标题都是两套名**）。
  - **同题缩水** —— h2 相同，但主内容区更短：`系统设置` 的 `#mod-grid` 437→568、`治疗方案` 464→569、卡片数 5→6。**切换路径内容更完整。**
- **必须先证「不是累加」**：同一路径连切 2 次，若 body 长度不变 → 是「两路内容本来不同」；若递增 → 是重复渲染。两者是不同缺陷，别混为一谈。

**纪律**：枚举/审计时**每条路径各记一行**。只验一条路就宣布「N/N 可达」= 假绿，且这种假绿**结构检查抓不到**（`data-screen` 全对、几何全对、页错误 0）。

**顺带**：若某模块会被渲染成自定义面板，则「标题文本 === 模块名」这类判据会失效 —— 判据要么退到结构选择器，要么换成「闭包里的状态变量」，两者取交集更稳。

### 9.18 「取首行文本」是最脆的判据

`element.textContent.split('\n')[0]` 这种「取首行」写法**几乎必错**：模板里 `<h2>` 与正文之间通常**没有换行符**，`textContent` 会拼成一个长串，首行 = 整段开头。

实测：把「主内容区首行 === 模块名」当判据 → **0/12 命中**；换成「主内容区 `h2` 文本 === 模块名」→ **7/12 命中**（剩下 5 个是本来就不在该模块表里的词，正确回退）。

**纪律**：判「渲染的是不是指定对象」用**结构选择器**（`h2` / 特定 class / id），不要用 `textContent` 切片。想更稳就取**两个互相独立的信号求交**（结构选择器 + 闭包状态变量一致才算过）。

### 9.19 `reconfirm()` 有盲区：它管「两种测法」，不管「测法本身无效」

给测试底座加「同一事实用第二手段复核」能抓出很多假阳性（本项目抓到过 3 次）。但实测还有第 4 类假阳性它抓不到：**被测动作根本没发生**。

实例：想验证「按下 A 是否触发 B」，写了 `window.modTx()` 去手动补调 —— 而 `modTx` 根本不在全局（`typeof === 'undefined'`），**调用静默什么都没做**，前后读数相同，于是被读成「深链路径没漏调」。真相是这一步压根没执行。

**纪律**：任何「主动调用 / 点击 / 改状态」的探针，**先断言前置条件成立**再下结论：
```js
if (typeof window.fn !== 'function') return {invalid: 'fn 不在全局，本步无效'};
```
返回 `invalid` 的步骤**判为无结论**，不得计入 PASS/FAIL，也不得写进结论。

### 9.20 多格枚举的运行开销与写码卫生

- **每格建独立 context 必须配对回收**：70 格 = 70 个 context 会吃光内存。在「开新 context」前显式关闭上一个（本项目加 `recycle()`）。
- **改完 `.py` 先 `ast.parse` 再跑**：单引号嵌套（`P('期望 ['a','b']')`）会直接 SyntaxError，整轮无产出还难发现。养成 `python -c "import ast,io; ast.parse(io.open(f,encoding='utf-8').read())"` 的习惯。
- **判换行必须用 `'rb'`**：`io.open(..., encoding=)` 的 universal newlines 会把 CRLF 读成 LF，据此判断会得出「文件是 LF」的错误结论（本项目被这个假象骗过一次）。
- **重定向会改编码**：把脚本输出 `>` 到文件再用文本方式读，中文可能变乱码。结论**由脚本自己以 UTF-8 落盘**，再读文件，别信控制台。
- **枚举脚本必须能报「未通过项明细」**：汇总只打 `PASS n / FAIL m`，不列 FAIL 的 name+detail，排查时等于没有输出。
- **别用 `cmd | tail` 收尾长输出**：本机 `tail`/`head`/`ls`/`dirname` 都不存在。管道里任一命令失败，会**同时遮蔽退出码和全部 stdout/stderr** —— 实测本轮因此误判「脚本失败」，重跑才发现它其实已成功写入，导致同一段内容被写两遍（还需手工去重）。要么直连输出，要么 `> file` 后读文件，**永远不要靠管道尾部工具收尾**。

### 9.21 逐格审计的状态隔离：同 URL 的 `goto`/`reload` 都不够

「每格点一个新元素」的审计脚本，必须保证**每一格都在干净且目标正确的页面上测**。这里有两个独立的坑，都会把结果污染成假阴性：

- **`goto` 到「同一个 URL」= 同文档导航，不会重载。** 上一格点开的弹窗/抽屉会一直挂着。实测症状：`document.body` 节点数从 1841 涨到 3937，之后所有「零反应」判定都不可信 —— 一个真正能开弹窗的按钮被判成死按钮。
- **`reload()` 用的是「当前」URL，而你已经在上一格点过了。** 上一格如果是「登录」这类会改 hash 的按钮，reload 之后停在**新屏**，后续格子全在错的屏幕上测。实测症状：死按钮数从 2 暴增到 48（连「登 录」都变死）。

**唯一稳妥解 —— 带唯一查询参数强导航**：

```python
url_i = base_url_with_role_and_hash + '&_t=%d' % element_index   # 查询变了 → 真导航
page.goto(url_i); wait(520)
snap_before = snap(); click(); wait(550); snap_after = snap()
```

查询参数一变就是全新文档加载，同时 hash 由 URL 重建，两个坑一次解决。代价是每格一次导航（约 0.3–0.6s），1278 格约 27 分钟，值。

**配套**：判「有反馈」的 DOM 签名不能只数节点：
- 只数 `getElementsByTagName('*').length` → 漏掉**纯文本变更**（改一个文案、加一行提示都不增节点）。
- 只比 `innerHTML` → 又会把「仅 class 变化」算成反馈（规格里明确不算）。
- 正确做法 = `节点数 + 去空白后的文本长度 + 去掉 class="…" 的 HTML 长度` 三元组。

**还有一个致命盲区：class 驱动的浮层。** 弹窗/遮罩/浮层普遍是 `.show` 切 class，`display:none → flex`，**节点数和文本都不变**，三元组也抓不到。必须单独探测「当前可见浮层清单」：

```js
var shown=[];
document.querySelectorAll('#modal,#mask,#drawer,[class~="show"],[class~="open"]').forEach(function(el){
  var cs=getComputedStyle(el), r=el.getBoundingClientRect();
  if(cs.display!=='none'&&cs.visibility!=='hidden'&&cs.opacity!=='0'&&r.width>0&&r.height>0){
    shown.push((el.id||'')+'.'+String(el.className||'').replace(/\s+/g,'.'));
  }
});
return shown.sort();
```

`shown` 变了就算「UI 可见变化」（合法反馈，且对纯 UI 动作**禁止**留痕）。

**判定优先级**（否则会把导航/弹窗误报成缺陷）：
`jump / drawer` → 导航动作（不要求留痕）；`仅 UI` → 纯 UI 动作（禁止留痕）；`写回且留痕` → 真功能；`只 toast 或只 DOM` → 假功能；`零变化` → 死按钮。
另需单列一类：**点击「当前已激活的导航项」本来就无变化**，属预期，不算死按钮。


## 10. 整行可点 + 行内按钮优先（捕获阶段）

表格行整行跳转与行内小按钮会互相打架：点小按钮时，行的 handler 也会触发，导致"抽屉刚开就被覆盖"。

解法是在 **capture 阶段**先判断目标是否落在行内某个"打开类"入口里：

```js
document.addEventListener('click', function(e){
  var g = e.target.closest('[data-go]');
  if(g){
    var inner = g.querySelector('[data-act^="open"],[data-go]');
    if(inner && inner !== g && g.contains(e.target)) return;  // 让内层自己处理
    closeOverlays(); go(g.dataset.go);
  }
}, true);
```

行的空白处点击 → `e.target.closest('tbody tr')` 找到行，再 `.click()` 行内首个入口，保证整行可点。

**筛选 Tab 不要触发重渲染**：渲染每一行时写入 `data-fv="<字段值>"`，配一张 `TABF = {'role:page':[null,/新/,/方案/]}` 正则表，Tab 点击只做 `tr.hidden = !re.test(fv)`。断言：`rows 12 → 1`。

## 11. 分栏里的固定宽块必溢出

`display:grid` 两栏中各放一个"固定 px 宽"的可视化块（漏斗、时间轴、进度条组），半栏宽度一窄就横向溢出——**而且 console 不报错**，只有 `scrollWidth > clientWidth` 巡检能抓到。

改法：外层不改宽度，内层把固定 px 换成**百分比 + flex 嵌套**，数值列用 `flex:none` 而不是固定 px：

```css
.fn .fnb{flex:0 0 var(--w);}   /* 不再写 width:120px */
.fn .fnn{flex:none;width:56px;} /* 计数列不参与伸缩，也不撑破 */
```

验证必须做**全页横向溢出巡检**（每个页面 `documentElement.scrollWidth <= clientWidth + 1`），否则这类 bug 会一路带到交付。

## 12. CSS 类名污染（计数/统计类取样）

复用通用类（如 `.kpi`）给**装饰性**元素做底，会污染任何按类名统计的逻辑（"卡片数"、截图工具的区块识别）。

规则：**统计/脚本会按类名取样的类，不得用于装饰**。图标底、小药丸各自用独立类（`.li-ic` / `.kpi-ic`）。同理 `.card{padding:15px}` 派生出的 `.card.p0{padding:0}` 必须给子元素补内边距，否则卡头与表格贴边。

## 13. 流程闭环（让"流程可查看"成立）

不要靠伪造状态。做法：
- 建一个**流程总览页**，列出跨角色链路，每步标注「跳到该页面」，点「走下一步」→ 推进内存计数 + 跳转 + toast。
- 页面显式写明「状态存于浏览器内存，刷新即复位；落库/推送/权限校验需要后端」——**诚实标注比假装有后端更可信**。
- 需要"真实状态变化"的链路，用 DOM 副作用实现（如派单后把审核台待办 KPI +1、把工单任务 append 到协作者 SOP 时间轴），并用 `id` 防重复插入。


## 9. 定点修补：先取证，再打补丁，再复测

用户拿着一张截图说「这里丑 / 有 bug」时，**先复现再动手**。截图能定位到文件，但定位不到根因——
同一个视觉症状背后可能是 CSS 死代码、JS 抛异常被吞、或数据形状不符。

**⚠️ 反过来也要记住：agent 自己也不能用截图读文案。** 一次实录：把 1440 宽的
`--screenshot` 图缩到 1080 显示后，13px 中文已不可辨，把 `周予 · 客户端` 读成了
「协作者工作端」，差点去改一个**不存在**的 bug。

判据分层，各管各的：

| 要判的东西 | 信什么 | 不要信什么 |
|---|---|---|
| 尺寸 / 位置 / 塌陷 / 溢出 | `getBoundingClientRect()` 实测 | 截图目测（「像是一片空白」可能是父级高度 0） |
| 文案 / 禁词 / 数值内容 | `--dump-dom` + **锚定渲染元素** 后取 `textContent` | 截图（分辨率不够）；`count()` 字符串（会数到注释） |
| 整体形态 / 有没有崩 | 截图 | 用它做任何断言 |

截图只用于「看整体形态」，**不用于任何文案断言**。本机若还有 `--hide-scrollbars` 更会骗人。

### 9.1 用补丁脚本，不要手改大文件

单文件原型动辄 400KB / 50 万字符，手改必然漏改且无法回滚。做法：

```python
s = open(SRC, encoding='utf-8').read(); orig = len(s)
def rep_once(s, old, new, tag):
    assert s.count(old) == 1, '[%s] 命中 %d 次' % (tag, s.count(old))
    return s.replace(old, new)
# …逐条 rep_once…
assert len(re.findall(r'<div\b', s)) - balance 与改前一致   # div 配平
open(DST, 'w', encoding='utf-8').write(s)
```

- **源文件零改动**，产物 = 源 + 补丁，随时重生成、随时对比。
- 每处替换都要 `assert` 命中次数；某次重构后 old 串变了会立刻炸，不会静默漏改。
- 顺便校验 `<div>` 配平、`<style>` 开闭配平（见 §0.3）。补丁里注入的 JS 字符串先算好 div 净增量，跟被替换掉的块比。

### 9.2 真实浏览器取证（改前 / 改后跑同一个探针）

```python
pg.on('pageerror', lambda e: errs.append(str(e)))
pg.on('console',  lambda m: (errs if m.type=='error' else warns).append(m.text))
```

改前记下**量化基线**，改后重跑同一探针，用数字说话（不要写「看起来好多了」）：
- 节点数：`document.querySelectorAll('.x').length`
- 状态机：`V8.REC.state`、徽标文本、按钮可见性
- 留白：内容填充率（见 §9.4）
- 环境事实：`typeof MODMETA`、`JSON.stringify(MOCKDB.patients[0])` —— **改前先看清真实数据形状，别照着自己想象的字段名写代码**

### 9.3 五个真踩过的坑

1. **闭包里的函数不在 window 上。** `typeof openAudit === 'undefined'` 不代表这个函数不存在——它可能定义在某个 IIFE 里（`(function(){ … function openAudit(){…} … })()`）。要让新入口复用它，**必须复用同一委托分支（改选择器）**，不能在别处另挂监听，否则 `ReferenceError`。
2. **`innerHTML=''` 之后拼接抛异常 = 整块静默空白。** `c.innerHTML=''; var html='…'+f()+'…'; c.innerHTML=html;` 这种写法，若调用方用 `try/catch` 包住（很常见），异常被吞掉，页面就只剩白。**数据取值一律类型无关**：mock 数据里 `demands` 可能是字符串不是数组，别直接 `.join()`；写个 `_S(v)` 统一处理。
3. **多列 CSS 死代码。** CSS 里写了 `.x-panel{display:grid;grid-template-columns:1fr 360px}`，但 JS 渲染**不产出这个 wrapper** → 双列永远是死的，页面全宽稀疏、不报错。改布局 CSS 时要顺手验证 wrapper 真在 DOM 里：`getComputedStyle(el).gridTemplateColumns`。
4. **同一容器的委托监听器会累积。** 渲染函数被多处调用（路由钩子 / 侧栏绑定 / 页面初始化）时，每次都 `addEventListener('click')` → 一次点击被处理 N 次（录音连开 3 次）。用**事件对象打标记**去重，跨节点冒泡也有效：
   ```js
   c.addEventListener('click', function(e){ if(e.__x) return; e.__x = true; … });
   ```
   顺带 `e.stopPropagation()` 阻断上层的「操作：xxx」假 toast。
5. **初始就重复渲染 = 自动初始化被写了两遍。** 文件末尾常有 `if(document.readyState==='loading'){…}else{ setTimeout(init,100) }` 且出现两次（一次直接传 `init`、一次包了匿名函数）→ `init` 跑两遍，DOM 里从一开始就多一份。改成单次守卫：`var _inited=false; function _once(){ if(_inited)return; _inited=true; init(); }`。

### 9.4 验收「大留白」用填充率，别用眼睛

```js
var m=document.getElementById('main'), top=m.getBoundingClientRect().top, bottom=0;
[].forEach.call(m.querySelectorAll('*'), function(e){ var r=e.getBoundingClientRect();
  if(r.width>0 && r.height>0) bottom=Math.max(bottom, r.bottom-top); });
fill = 100*bottom/m.clientHeight;     // <65% 就是稀疏，要补信息区块
```
配套：区域内 `.card/.kpis/table/h4` 计数 ≥3（首屏至少 3 个信息区块）。

### 9.5 审计类脚本的五类**假阴性**（测试比被测代码更容易错）

| 症状 | 真因 | 处理 |
|---|---|---|
| 明明界面上没有某文案，断言却失败 | `TreeWalker(SHOW_TEXT)` 会走进 `<script>/<style>`，注释里的关键字被当成界面文本 | 按 `parentElement.tagName` 滤掉 SCRIPT/STYLE |
| 抽屉/浮层明明开着，`offsetParent` 判为不可见 | `position:fixed` 元素的后代 `offsetParent===null` | 用 class 判可见（如 `.drawer.show`），别用 offsetParent |
| 同一 page 连续 `goto` 后 `click('.role-opt')` 超时 | sessionStorage 残留，直接进了工作台，登录页不可见 | 每例 `browser.new_page()`；或先 `sessionStorage.clear()` |
| 报「点击无反应」，其实有反应 | 浮层/滚动状态污染了后续样本；`elementFromPoint` 未命中 ≠ 没处理 | 先做**隔离复测**（独立页面、只点这一个）再定论 |

| **交付时报全绿，复跑却红了** | 闸门里**硬编码的字面量**随产物被修正而过期：改了产物的文案/参数，却没同步改断言 | 断言与产物**同步演进**；报「全绿」前必须用「**最终产物 + 最终版闸门**」再跑一遍（2026-09-22 实录：产物 `'超声炮'`→`'MFUS 超声炮'` 后闸门标记未改，交付后复跑 `PASS 43/FAIL 1` 假红，产物其实无缺陷） |

**结论纪律**：审计脚本报的死链，必须隔离复测后才写进报告。隔离复测证明是真反馈（具体文案的 toast / 确认浮层）的，要在交付说明里写明「这是工具假阴性，不是产品缺陷」。

### 9.6 注入代码的「插入位置」是有语义顺序的（一次全站白屏）

往单文件 HTML 里插一段 IIFE / 初始化代码时，**锚点不能只看「这段代码在文件里唯一」**，还要看它**依赖的变量是否已经定义**。

真实事故：把 `LINK_UP`（给模块页补「相关入口」链接表的 IIFE）锚在 `MODULES['用户全生命周期']=…` 之后——看着很合理（紧跟模块表）。但 `var MODMETA = {…}` 在那个位置**之后**才定义，而 `var` 会**提升为 `undefined`**，于是 IIFE 里 `MODMETA['任务排程']` 抛 `Cannot read properties of undefined`，被上层 `try/catch` 吞掉 → `route()` 整体失效 → **三个工作台主区全白，控制台却被吞得干干净净**。

**做法**：
1. 锚点选在**被依赖的最后一块定义之后**（本例改成挂到「二级页渲染」注释块之前）。
2. 插入后跑**整页导航冒烟**，不是只跑语法检查——语法合法 ≠ 顺序正确。
3. 症状「三台主区同时空白 + console 无报错」≈ 路由函数在早期抛错，优先怀疑注入顺序。

### 9.7 对象字面量后紧跟 IIFE：ASI 陷阱（第二次全站白屏）

```js
MODMETA['系统 / 权限 / 设备'] = {
  brief: '…'
}                       // ← 没有分号
/* 补丁：别名映射 */
(function(){ … })();    // ← 被解析成 上一条表达式的「函数调用」
```
解析结果：`{(intermediate value)(...)...} is not a function`，**整个 script 块从这条起全废**。注意**注释夹在中间也照样触发**——ASI 只看「`}` 后面下一个有效 token 是不是 `(`/`[`/`` ` ``」。

**补丁脚本里一律补分号**，且前瞻字符集必须包含 `/`（注释也算语句首），否则「注释夹在中间」的变体会漏掉：

```python
def _semi(t):
    # 对象字面量收尾 } 后，若下一个有效 token 以这些字符开头 → 补分号
    t = re.sub(r'\}(\s*\n\s*/\*[^\n]*\*/\s*\n\s*)(?=[A-Za-z_$(\[/])', r'};\1', t)
    t = re.sub(r'\}(\s*\n\s*)(?=[A-Za-z_$(\[/])', r'};\1', t)
    return t
```
（第一版前瞻漏了 `/`，补丁「跑了但没修上」，第二次才通。）

### 9.8 校验器按「真实数据形状」写，不按需求文档想象的形状写

给 mock 数据写一致性校验（引用完整性 / 生命周期一致 / 无孤儿对象…）时，**先打印真实结构，再写断言**。

真实事故（同一类错踩了两次）：按文档想当然写成 `patients[].treatments` 是**数组**、`users[]` 有 `id` 外键——实际是 `patients[].treatment` **嵌套对象或 `null`**、`users[]` **只有 `name`**。结果校验器 `skip` 掉一半项，报告里看着「全绿」其实是没跑。

**做法**：
- 动手前先 `console.log` / `p.evaluate` 打印每条记录的**键集合与值类型**，贴进脚本注释。
- **派生而非重复维护**：`treatments` 表从 `patients[].treatment` 现算，避免两份数据对不上（也守住「单一事实源」）。
- **区分 `warnings` 与 `notes`**：能自动判定的硬冲突进 `warnings`；「疑似但可能是正常业务差异」的进 `notes`，不阻断渲染——否则校验器会因为假阳性把好页面判死。
- 校验器返回 `{ok, warnings, ran, notes}`，`ran` 必须列出**实际跑过的项**，用它反证「不是跳过」。
- **一切计数以运行时为准，静态正则只作辅助**（2026-09-22 实测，同一件事被骗两次）：`grep`/正则给 `MODULES` **27 键**、`<button>` **178 个**；页面里 `Object.keys(MODULES)` 给 **41 键**、`querySelectorAll('button')` 给 **186 个**。原因：正则抓不全——键名可能用不同引号/跨行、模板串里拼接的标签会被截断、表字面量嵌套后首个配平 `}` 就截断了。**做法**：凡是要写进断言或报告的「数量」，一律 `p.evaluate` 从运行中的页面取，静态扫描只用来定位行号。

### 9.9 需求文档里的「数字指标」和「逐项清单」经常互相打架

真实事故：一份规范在同一节里，**标题写「8 项」、红线写「严格 8/7/8」，但下面的逐项清单列了 9 条**；另一个角色清单 8 条里有一条与上一台**重复占位**，去重后是 7 条。**在数学上「8/7/8」与「逐项清单」不可能同时成立。**

**做法**：落地前把矛盾**摆到台面上让需求方裁决**，不要默默挑一个；同时说明按哪个口径做的、为什么。**不要为了凑数字删掉清单里真实存在的项**（对应本项目「红线 0：信息不删除，优先降级为二级信息」）。

**降级的省力解 = 别名映射**：把被降级的旧模块名 `MODULES[新名] = MODULES[旧名]` 映射到新页，比逐页重写便宜得多，且不破坏既有引用；再配一张 `addLink(模块, 标签, 目标)` 的「相关入口」表，让降级掉的功能仍然可达、可点、无死链。

### 9.10 多实例组件：先数实例，再做「唯一渲染出口」（本轮漏掉 6/9 块）

**事故**：一套原型里有 **9 块同名面板**（3 块静态写在 HTML 里，6 块由 `lingxiHTML(role)` 动态注入到 `ullingxi / modlingxi / lflingxi / fulingxi / rplingxi / fllingxi`）。按规格重做这个面板的结构时，只手工替换了 2 块静态面板，剩下 **1 块静态 + 6 块动态全是旧结构**——工作台首屏看着对，一进二级页（比如录音页）就露馅，而**只测当前激活屏的 e2e 全绿**。

**做法**：
1. 改任何「组件级」结构前**先数实例**：`s.count('<div class="组件名"')` + `s.count('渲染函数名(')`，把「静态实例」与「渲染函数出口」分开列清楚。
2. 静态实例只留**空壳 + id**，内容一律由同一个渲染函数产出（单一事实源）。空壳的填充放在**初始化函数**里，不要放在「脚本中部就地执行」的 IIFE 里——那时它依赖的命名空间对象（`V8.xxx`）还没定义，调用会**静默失效**。
3. 动态注入必须走**统一入口**：`V8.X_FILL(elId, role)` = 注入内容 **+ 同步附属状态**（头像 / 角标 / 计数）。只写 `el.innerHTML = 渲染函数(...)` 会得到「有的实例有状态、有的没有」的半成品。

**断言**：`静态实例数 + 动态容器数 == s.count('class="组件名"')`；每个容器都必须由统一入口填充，入口内用 `try/catch` 打 `console.error`（失败不静默）。

### 9.11 e2e 要遍历「同类实例」，不能只测激活的那一个

同源多实例的检查必须**逐实例跑**：把每个宿主屏逐一激活（静态屏切 hash；动态屏调用它自己的 `open*` 函数），每次都断言同一组结构约束，再把失败汇总成**一条** `ck`。断言信息里必须带**是哪一屏**失败（`'%s sec=%d works=%d ...' % (scr, ...)`），否则一个笼统的 FAIL 没有信息量。

本轮据此新增的 D2 段一次抓出「医生端 + 6 块动态面板仍是旧结构」，而只测首屏的 D 段此前 11/11 全绿。

### 9.12 补丁脚本本身的三个坑（本轮各踩一次）

1. **锚点换行必须与文件一致**。文件是 CRLF 时，`io.open(..., newline='')` 读进来的字符串里就是 `\r\n`；锚点里的多行文本若写成 `\n`，一律 `MISS`（`assert count==1` 直接抛）。
   **做法**：读入后先 `.replace('\r\n', '\n')` 折成 LF 编辑，写出前 `.replace('\n', '\r\n')` 折回，末尾断言 `out.count('\n') == out.count('\r\n')`。
2. **写完要数 lone LF**。混行不致命，但会让行数、锚点、diff 全部失真（本项目曾因混行让行数翻倍）。自检里固定加一行：`lone LF = s.count('\n') - s.count('\r\n')`，必须为 0。
3. **补丁要幂等**。`rep(old, new, 1)` 里若 `new` **包含了 `old`**（「插入到某行之前」这种写法很常见），脚本被重跑（工具重试、手滑跑两次）就会**再插一遍**，而且 `assert count==1` 依然通过——本轮就把一段 e2e 检查插了两遍，多出一个假 PASS。
   **做法**：脚本开头加幂等守卫 `assert '本次插入的唯一标识' not in src`，或让 `new` 不再包含 `old`（把锚点行同时写进 `new` 的尾部以外）。

### 9.13 判断「作用域边界」必须埋探针，grep 计数会给出错误答案（本轮最大误判）

**症状**：新增代码明明写进文件了、`node --check` 也过，但运行时**毫无变化**——因为它是跨作用域引用了一个不存在的标识符，抛出的 `ReferenceError` 被外层 `try{}catch{}` 吞掉了，控制台干净、界面不动，看起来像「没生效」而不是「报错」。

**我上一轮的错误做法**：数 `function foo(` 的出现次数、看缩进层级，得出「全站代码在一个闭包内」。结论是错的，随后所有依赖「直接引用同名标识符」的写法**全部哑火**，排查方向被带偏一整轮。

**正确做法——临时插桩，逐个 `typeof` 出来**：

```js
window.__P = {};
['nowHM','lxlog','LXLOG','curRole','toast','role','uname','F7'].forEach(function(k){
  try{ window.__P[k] = eval(k); }catch(e){ window.__P[k] = 'THROW'; }
});
```

关键点：
1. **插桩位置要分别放进每一个候选作用域内部**。同一个名字在不同闭包里可见性完全不同，只插一处得到的是局部真相。
2. **读回 `window.__P` 才是事实**，别拿「源码里有没有出现过这个名字」当证据。
3. 探针脚本自己要先验证：早期版本我把 `eval` 抛出的 `THROW` 误当成「可见」（只判了 `!== undefined`），结论反了。**逐项原样 dump，不要做有损的可见/不可见二值分类。**

**本轮实测结论（550KB 单文件）**：存在**三个互不相通的闭包**，各自可见的绑定集合完全不同（A 有 `nowHM/lxlog/LXLOG/curRole/toast`，B 有 `role/uname/F7/SM_*`，C 是补丁层）。因此：

> **跨区域一律 `window.*` 显式搭桥；而且要在两侧都插桥**——只在读侧写入，会漏掉那些「写在另一侧、被本侧调用」的函数。

**判据（记住这条就够）**：出现「改对了但不生效」，先怀疑**跨作用域**，不要先怀疑 CSS/DOM。

### 9.14 另外两个「改完不生效」的环境级原因（本轮实测）

1. **审计/探针脚本的相对 URL 依赖 cwd**。用 `os.path.join('v5_mockups', name)` 之类相对路径拼 `file://`，一旦 `cd` 进子目录就 `ERR_FILE_NOT_FOUND`，而报错长得像「文件丢了」，很容易误判成产物被删。
   **做法**：审计脚本一律**从项目根目录执行**，或改用 `os.path.dirname(os.path.abspath(__file__))` 锚定路径。
2. **启动期写数据后必须补一次延迟刷新**。持久化/水合（`PERSIST.boot()` 之类）常在脚本解析期同步执行，而首屏渲染可能**比它更早**，于是会观察到「刷新后状态没保持」——其实数据存对也水合对了，只是视图读到了水合**之前**的镜像。
   **做法**：在 boot 末尾挂一次 `setTimeout(refreshViews, 60)`，再断言「刷新后保持」。别急着去改存储层。

### 9.15 断言「页面真的打开了」：三个坑，两个是假阳性

在 hash 路由 + 单容器渲染的单文件 demo 里，判「导航到了目标页」不能只看 `#modmain` 有没有内容——内容注入了不等于**屏幕可见**。

**可用的充要条件**（三个都满足才算打开）：
```js
const a = document.querySelector('.screen.active');
const ok = a && a.dataset.screen === 期望值
        && getComputedStyle(a).display !== 'none'
        && a.getBoundingClientRect().width > 0;
```

**两个必须避开的判法**（本轮各踩一次，都是**假阴性**——明明正常却报错）：
1. **不能用「`.screen.active` 存在与否」判**：全站 N 个 `.screen` 共用同一个 `active` class 机制，**永远只有 1 个 active**，但它完全可能是**另一个屏**。
2. **不能用 `active.id` 判**：外壳类屏（工作台这种）通常**没有 id**，`(el||{}).id || null` 会把空串 `''` 折成 `null`，看起来像「没有激活屏」。用 `dataset.screen` 判，那是路由真正 toggle 的键。

**配套**：目标容器 `innerHTML.length > 0` 只能证明「渲染过」，不能证明「看得见」——两者都要断言。

**另一条**：确认「某功能未生效」之前，先确认它**曾被实现过**。本轮开工前提里被告知「`&mod=` 深链未生效、需修」，实测深链**完全正常**（`?shot=1&role=X&mod=Y#mod` 直达目标屏，赋值链与渲染链都在，且相关变量在全局作用域）。若照着错误前提动手，会白改一通甚至把好代码改坏。**接任务时把每个「已知缺陷」当成待验证假设。**
### 9.16 深链 / 路由 / 角色的三类「看起来测了、其实没测」

某次多角色后台演示稿实测（6 个探针 / 约 280 次加载 / 页错误 0）。四条都是**断言能过、但覆盖是假的**的形态，比断言失败更危险。

**① `id` 选择器 ≠ 屏幕标识。** 本例 12 个 `.screen` 里 **5 个 `id` 为空**（`login`/`roleA`/`roleB`/`roleC`/`register`），另 7 个 **`id` ≠ `data-screen`**（`p360→u360sec`、`ulist→ulistsec`、`mod→modsec`、`flow→flowsec`、`lifecycle→lfsec`、`followup→fusec`、`report→rpsec`）。于是 `#u360`/`#flow`/`#ulist`/`#login` 这些**看起来天经地义的选择器全部选不中**（`!!querySelector("#u360") === false`），基于它们写的断言会静默变成 `null` 比较。
→ **判「哪一屏」永远只用 `el.dataset.screen`**；写脚本前先 dump 一张 `data-screen ↔ id ↔ 初始 display` 映射表。

**② 路由函数的分支要逐 hash 数一遍。** 本例 `route()` 对 7 个需要渲染的 hash 只写了 **6 个分支**（`ulist`/`mod`/`flow`/`lifecycle`/`followup`/`report`），**唯独漏了 `u360`**。后果不是报错，而是：该屏靠 HTML 里的静态预渲染活着，**深链恒显示默认那条数据，参数（`uid`/`id`）被完全忽略**——4 种入参（无参 / `uid=u001` / `id=p001` / `uid=__nope__`）结果**字节级全等**。断「screen 已打开」会 PASS，断「打开的是指定对象」才会 FAIL。
→ **深链用例上线前先读路由函数**，把 hash 白名单与分支列表做一次差集；差集里的 hash 一律按「静态内容 + 参数无效」写期望值，并登记为已知缺陷。

**③ `role` 类参数要先实测敏感性，再决定用例数。** 本例 12 hash × 3 角色，实测：**5 个 hash 三角色 `innerHTML` 字节全等**（`login`/`register`/`roleA`/`roleB`/`roleC`）→ 那 15 格里 10 格是纯冗余；**6 个 hash 敏感**（长度如 16844/15836/15639）。用例从 36 格收到 **24 格**。
进一步：**角色差分可能只在页头**。本例同模块跨角色 `innerHTML` 只差 8~11 字节，行级 diff 仅 5 行，实质是页头两个按钮（`导出名单 / ＋新建记录` ↔ `导出明细 / 开始今日处理`），主体区一字不差。
→ **别拿「每个角色点一遍」当成「内容差分已验证」**；差分断言要写**具体特征**（页头按钮文案 / 侧栏台名），不要只比长度。

**④ 「打开的是哪个模块」需要第二判据。** `data-screen === "mod"` 只能证明到了 mod 屏；41 个模块**共用同一屏**，非法键会**静默回退到默认模块**（本例回退「任务排程」，且把全局变量 `modName` **改写**成默认名，从变量侧也看不出异常）。可用的第二判据实测为 **主内容区首行文本 === 期望键**（41/41 吻合）。
→ 模块类枚举一律双判据：`screen 正确` + **`主内容区首行 === 期望名`**，并加一条反向断言「首行 ≠ 默认模块名」。

**附带两条工具坑（本轮各踩一次）：**
- **判换行符必须用 `rb` 读**。`io.open(p, encoding="utf-8")` 的 universal newlines 会把 `\r\n` 转成 `\n`，于是把一份 CRLF 文件报成「CRLF=0」——我自己被这个假象骗了一次，差点按 LF 规则去改它。**要 `open(p, "rb").read().count(b"\r\n")`。**
- **推翻前提的结论必须用第二个独立实验复核**。本轮得出「同页重进 `#mod` 变回默认模块」并准备报缺陷，实为探针自己 `goto` 时**丢了 URL 参数**的假阳性；换一种纯切 hash 的干净实验后不成立。→ 底座里加 `reconfirm()`：同一结论换选择器 / 换时机 / 换断言形态再测一次，两次不一致即报 `UNSTABLE`。


### 9.22 给闸门加断言时，假红的大多不是产物，是我自己写的那几行

本轮闸门从 45（R1–R4）扩到 61（R1–R6），4 次假红里 **3 次与被测代码无关**，全出在断言侧。按发生频率：

1. **锚点字面量靠人工「补回」必错一个字符。** 症状：`锚点命中 0 次（期望 1）`，肉眼比两遍都「看着一样」。真因是还原真实文本时**多写了一个右括号**：真实是 `replace('● ','')` + `:`，我写成 `replace('● ',''))` + `:`。
   **做法（别再用眼睛）**：写只读诊断脚本，把**补丁脚本里的锚点字面量程序化提取**（正则取三引号内内容），与源文件里 KEY 所在行的真实文本做 `difflib.unified_diff`，只打印差异行 —— 一次定位到「第 3 行第 47 字符」。**提取，不要转写。**
2. **注释里逐字引用旧字面量 → 反向断言假红。** 我把「原写法是 `if(...||true)`」抄进注释解释动机，而 `absent` 断言查的正是这个字面量 → `residual=1`。
   **做法**：注释描述旧写法时**改动字符**（`-1 || true` 带空格），或只写「旧写法短路恒真」不带字面量。适用于任何「解释它为什么错」的场合。
3. **标记表里的文本要连引号一起想清楚。** 产物里是 `>已完成 · 已登记台账</span>`，我在 JSON 里写成 `'已完成 · 已登记台账'`（把 JS 引号一起带上）→ `count=0 期望 1`。
   **做法**：`count` 类标记只写**裸文本**；带引号的片段只在断言「这行代码长这样」时才写。
4. **产物字面量改了却不同步改标记表 → 复跑假红**（批 2A 已录，本轮再验）。改注释/文案后必须**重跑生成器再跑闸门**，否则闸门查的是上一版产物。

### 9.23 「把假功能改成真功能」：先证明「它真的是假的」，也先证明「你以为的坑不是坑」

改「看起来在做、其实什么都没写」的路径，证据靠**同一探针在基线产物与新版产物上各跑一次**，三类证据齐上：`toast 文案` + `MOCKDB 计数` + `DOM 状态`。基线那一行最有价值：

```
[基线] 点「去核对」→ toast「AI 任务完成：… · 结果已回写来源页面」；aiActions/timeline/auditLog = 0/0/0
[新版] 点「去核对」→ 瞬间 +1/+1（run），0.9s 后 +2/+2（done）；toast「…已写入 AI 动作台账（tl_3_…）」
```

即：旧版不是「少个功能」，是**说了假话**（声称产物已回写，实际一条记录都没写）。这句话只有在跑过基线之后才敢写。

**顺手得到的两条纪律：**

- **写「为什么不改会怎样」之前，先跑一次基线。** 我一度准备把两个「听起来很专业」的原因写进注释与交付：①`||true` 让清单失效（真因，但**当前文案恰好全在清单内，行为零差异**，所以它是隐患不是 bug）②取姓名写法会抛错被空 catch 吞掉（**假因**——实测旧写在今天的 DOM 下能正常取到姓名且不抛错）。证伪后**把该处改动整体还原**，只留真写回与文案。→ 注释里的每个「原因」都要能指向一次实测，否则就是编的。
- **`phase` 别一律记 `done`。** 点一下并不会真的产出话术，记「完成」等于**声称存在一个并不存在的交付物** —— 与正在修的错同类。记 `run`（已受理），文案同步改「已受理：…已写入台账」。**验收里补一条 `recordId === null` 断言**：拿不到可靠对象关系时宁可留 null（校验器对 null 跳过），也不要编造关联。

### 9.24 两个「用户点了明确同意，程序却推翻」的路径，都要留放行标记

同一批里两个独立的护栏同向叠加时，会**互相打架**：校验门在「已存在同名记录」时弹确认框，用户点「仍要创建」→ 门置一次性放行标记后重投 `click()`；而写回层自己也会查重 → **再拦一次并跳走**，用户白点。现象是「确认了却什么都没发生，还跳到别的页」。

**做法**：确认框的 `onOk` 除了置「门的一次性放行」，再置一个**业务语义**标记（如 `dataset.npDupOk='1'`）；写回层读该标记决定 `allowDup`，读完立即 `delete`。配套两条断言：**「同名 + 已授权 → 真的写」**与**「同名 + 未授权 → 坚决不写」**（后者防的是把放行做成永久后门）。

### 9.25 「数据回灌」不等于「界面回灌」：双写 + 切读后必须显式重渲染

症状：刷新或首屏看到的状态与真源脱节；**点一下筛选 chip 状态立刻就对了**。

根因：这类演示稿的表体常是**解析期预生成的静态 HTML 串**（在桥 / 收尾 IIFE 之前就算好了），
`hydrate()` 这类"以真源回灌展示"的函数只改数组 → DOM 不跟着动 → **切读是空转的**。

三行探针即可定位（顺序不能反）：
1. 读真源对象字段（`window.FU_TASKS` 里那一行的值）；
2. 读 DOM 文本；
3. **强制重渲染后**再读 DOM（点一次筛选 chip，或直接调渲染函数）。
   若 ② ≠ ① 而 ③ = ① → 就是"缺重渲染"，不是数据错。

修法：
- 把 `repaint()`（重渲染表体 + KPI/chips）**收进 hydrate 末尾**；渲染函数若已在全局可复用，
  就复用既有那一个，**别自建第二套模板**（否则又会出双源）。
- 补挂载点：`hashchange` 监听 + **有限次幂等重试**（如 0 / 250 / 500ms），
  覆盖"刷新后停在同一个路由、根本不会有 hashchange"的场景。
- 重试必须在 E2E 的 `wait`（通常 900ms）之前收敛，否则断言会与重绘赛跑，出现假红。

### 9.26 空转断言（vacuous assertion）：先证前提非平凡，再断言结果

反例：拿一行"种子值本来就是 `completed`"的数据，去断言"点击后变为 `completed`" → **恒真**，
测试永远绿，但什么都没验证。

规范：一条断言拆成两段 ——
1. **前置断言**：存在非平凡目标（如"有模型行且 `st ≠ completed` 的行"）；
2. 结果断言。

筛不出非平凡目标时，**显式判本组无效**（打印 `nonVacuous=0` 并 return），
让它变成"显式失效"，而不是静默通过。

自查口诀：**这条断言在"我什么都不做"的情况下会不会也过？会 → 它是空转的。**

### 9.27 「真回归」还是「断言过时」：基线对照 + 行为实测

套件从 34/34 掉到 31/34 时，不要先改断言。顺序是：
1. **基线对照**：把同一套件跑在**上一版产物**上。基线仍 34/34 → 是本批产物回归，不是套件过时。
2. **逐按钮行为实测**：对失败项涉及的每个按钮逐个点，记录点前点后的数据/留痕差值，
   区分"能力丢了"（真的没写）与"入口挪了"（换了挂载点）。
3. 禁用"改断言改绿"这条捷径 —— 它会把真缺陷洗成假绿。

### 9.28 DLP / 加密环境下：别用同一个文件名二次写

现象：`Write` 报 `File has been modified since read`，紧接着 `Read` 报
`Cannot display content of binary file`，但用 python 读同一个文件**完全正常且 UTF-8 合法**。

处置：
- **换新文件名**（`xxx2.py`）重写，别在原地硬顶；
- 写完用 python 回读断言内容一致（`assert back == s2`）；
- 先判断是不是真被 GBK 化：python 里 `try: b.decode('utf-8') except: b.decode('gbk')`，
  再决定是"编码坏了"还是"只是那一个工具读不了"。

> 同源的坑：被 python 写过一遍的文件名，再用通用写工具覆盖，可能写出 GBK；
> **判断依据永远是 python 侧的解码结果，不是工具报错文案。**


## 9. 组装式单文件（多分片 → 单产物）与五道闸门（2026-09-24 实战）

§8 是「一个手写文件 + 占位槽」；当你需要**从零重写**一个 30+ 模块的应用，更好的是
**分片源 + 组装器**：`src/10_const.js`、`src/20_data.js`、`src/30_core.js`、
`src/40_consult.js`… 由 `build.py` 按 PARTS 顺序拼成一个 HTML。好处是每个分片单独语法合法、
可单独改、行号可映射回源文件。代价是多了三类「组装特有」的缺陷，必须用对应闸门兜住。

### 9.1 五道闸门（照抄即可用）

| # | 闸门 | 抓什么 |
|---|---|---|
| 1 | **结构闸门**（组装器内） | `<script>` 数必须=1；**外壳**外链=0；体积上限；CRLF 纯度 |
| 2 | **语法闸门** | 把 `<script>` 内容经**管道**送 node `new vm.Script(s)` 编译 |
| 3 | **静态引用闸门** | `V.*` 被使用但从未定义（整族函数漏写） |
| 4 | **单文件审计** | 工具类跨语义族撞车；自绘 SVG 是否 inline 上色 |
| 5 | **运行时探针** | 无头 Chrome 真实执行全链路，回读断言 |

**闸门 1 的坑**：外链检查**必须先剥掉 `<script>` 内容再数**。否则 JS 里动态拼的
`'<img src="…">'` 模板会被当成静态外链（本项目实测误报 3 处）。并加一条：全文除
`http://www.w3.org/` 命名空间外不得出现任何外部 URL。

**闸门 2 为什么必须走管道**：`--check` 要落盘文件，而在装了 **DLP 透明加密**的机器上，
python 写出的文件数分钟内会被加密，node（非授权读者）再读就是密文。管道传输同时绕开
加密与编码问题：

```python
CHECKER = ("const fs=require('fs'),vm=require('vm');const s=fs.readFileSync(0,'utf8');"
           "try{new vm.Script(s,{filename:'app.js'});console.log('SYNTAX_OK')}"
           "catch(e){console.log('SYNTAX_ERR');console.log(e.message);console.log(e.stack)}")
subprocess.run([NODE,"-e",CHECKER], input=js.encode("utf-8"), capture_output=True)
```
比「改一次 → 跑一遍无头浏览器」快两个数量级，且**一次报一个错也能秒级迭代**。

**闸门 3 为什么必须有**：单 `<script>` 内多个 IIFE 拼装时，A 模块调用 B 模块本该提供、
却漏写的函数，**语法检查完全看不出来**，只有点到那个界面才炸。规则是正则求差集：
定义 `\bV\.([A-Za-z_$][\w$]*)\s*=(?!=)`，使用 `\bV\.([A-Za-z_$][\w$]*)`，输出「使用 − 定义」。
本项目靠它扫出**整族 6 个查询函数从未实现**。

**闸门 5 回读结果的致命坑**：`--dump-dom` 会把 `<script>` 的**源码文本**一并序列化，
所以若在探针源码里写 `pre.textContent = '\n<<<PROBE>>>\n' + …`，再 `dom.split("<<<PROBE>>>")`
会切到**源码里的那个字面量**，症状是"探针好像没跑，输出是一段没执行的模板字面量"。
正解：锚定渲染出来的元素本身 `re.search(r'<pre[^>]*id="__probe"[^>]*>(.*?)</pre>', dom, re.S)`，
并记得反转义 `&lt; &amp;`。

### 9.2 跨 IIFE 的加载顺序陷阱（最隐蔽的一类）

**症状**：`window.__V9` 存在，但 `V.selfCheck`/`V.ACTS.switchUser` 是 undefined；
控制台只有一条 `TypeError: Cannot read properties of undefined (reading 'xxx')`，
整个脚本从该行起**后续所有 IIFE 一律不执行**。

**根因**：40/50/60/70 这些排在 80_ui.js **之前**的模块，在**加载期**（不是调用期）就往
`V.ACTS` / `V.BADGE` / `V.VIEWS` 上挂方法，而这些容器是 80_ui.js 才创建的。

**正解**：所有共享容器在**最早的模块**（如 30_core.js）一次性预置，下游只能挂载：

```js
V.ACTS = V.ACTS || {}; V.BADGE = V.BADGE || {}; V.VIEWS = V.VIEWS || {};
V.f = V.f || {}; V.IMG = V.IMG || {}; V.AFTERRENDER = V.AFTERRENDER || [];
```
同时把 80_ui.js 里的 `V.ACTS = {}` 之类**整体覆盖写法删掉**——它会静默清空前面所有注册。

**定位手法**：页面末尾注入的 error 监听注册太晚，抓不到解析期/执行期错误。
把监听注入到 **`<head>` 里最早的位置**，再跑：

```
chrome --headless=new --virtual-time-budget=8000 --enable-logging=stderr --log-level=0 --dump-dom
```
从 stderr 的 `CONSOLE` 行里捞 `Uncaught`。注意**行号会被你注入的那几行顶偏**，
映射回原始文件时要减掉注入行数（本次偏了 8 行，差点定位错位置）。

### 9.3 CSS 工具类跨语义族撞车（结构检查抓不到）

**真实事故**：`.gr{display:grid;gap:12px}` 配 `.g4{grid-template-columns:repeat(4,…)}`，
另有一条 `.g4{gap:4px}` 属于「间距族」。同一个 `.g4` 被两套语义共用 → 后定义的
`gap:4px` **静默覆盖** `.gr` 的 `12px`，于是所有 `class="gr g4"` 的四列卡片行间距
与二列/三列行不一致。肉眼很容易当成"设计如此"放过。

**审计判据的关键**（否则误报会让闸门失去意义）：必须区分
- 同一条规则里既写 `grid-template-columns` 又写 `gap`（`.bar-r{display:grid;grid-template-columns:…;gap:8px}`）→ **正常，放过**；
- 列数与间距来自**两条不同规则** → **报错**。

实现上用规则下标集合求交：`if cols_idx & gap_idx: continue`（同规则），否则记 FAIL。
写完务必**回放验证**：拿旧写法（该报）与新写法（不该报）各喂一次，确认判据不空转。

### 9.4 手写控件的 id 约定：静默 no-op 的源头

项目约定表单控件由 `V.f.text/select/area` 生成，统一带 `id="f_<name>"`。
一旦某个弹窗**手写** `<textarea name="gap">` 而漏了 id，任何按约定寻址的代码
（`document.getElementById('f_gap').value=''`）会**静默返回 false、什么都不做**，
于是"缺项校验"看起来通过了——测试失败但代码"没错"。

**做法**：交付前扫一遍全部手写控件，凡 `<(input|select|textarea)` 带 `name=` 而无
`id="f_` 一律补齐。本次共 2 处。

### 9.5 断言要量、不要看

**条形图比例**：截图里几根条肉眼看着"都对"，实测可能全是同一长度。用
`getBoundingClientRect().width` 打出来再判（本次实测 175/698=25%、349/698=50%，确认无误——
**是我的肉眼判错了，不是代码错**）。

**模块"有没有内容"别用字符数阈值**：合法为空的模块（首次进入的会诊记录）标题+描述+空态
合计只有 40 余字，60 字的阈值会误报。改成**语义判据**：`#main .mn-hd h1` 有非空标题
且 `#main` 子元素数 ≥ 2（= 有 body）。同时，导航入口**合法为空**本身是产品缺陷——
演示稿应保证「每个入口都有去处」，补种子数据比放宽阈值更对。

### 9.6 一次性交付的编排

把闸门串成一个入口脚本 `_verify_all.py`（构建 → 语法 → 静态引用 → 审计 → 探针），
末尾打印汇总表与总耗时。虚拟时间预算让探针只需 1~2 秒，**全跑完 2.6 秒**，
所以「每次改完都全跑一遍」是可行且应该的，不要挑着跑。

## 14. 组装式单文件的四个补充陷阱（2026-09-24 第 2 轮：UI 美化 + 灵犀悬浮 + 术语通俗化）

> 承接「## 9. 组装式单文件与五道闸门」。这一轮改的是**已有产物**（而非从零重写），
> 四个坑都属于「闸门当时是绿的、缺陷却真实存在」的类型。

### 14.1 `bindActs(root)` 的 root 盲区 = 死按钮工厂

**症状**：新加的悬浮按钮「看着能点、点了没反应」，控制台干净。直接违反本技能第 0 条铁律
「每个按钮都有反应」，而结构检查 / 语法检查 / 静态引用闸门**全部抓不到**。

**根因**：`V.bindActs(root)` 内部是 `root.querySelectorAll('[data-act]')`——
**`querySelectorAll` 不包含 root 自身**。而调用方传的偏偏就是那个**自带 `data-act` 的元素本体**：

```js
// 骨架：data-act 写在按钮它自己身上
<button class="lx-fab" id="lxFab" data-act="lxPanel" data-pp="1">…</button>
// 渲染：传的就是按钮自己 → #lxFab.querySelectorAll('[data-act]') === 0 个元素 → 从未绑定
V.bindActs(document.getElementById('lxFab'));
```

**修法（幂等，对其它调用点零影响）**：

```js
V.bindActs = function (root) {
  var actEls = $$('[data-act]', root);
  if (root && root.nodeType === 1 && root.matches('[data-act]')) actEls.unshift(root);
  actEls.forEach(function (el) { if (el.__b) return; el.__b = 1; /* … */ });
};
```

**口诀**：看到任何 `bindActs(某元素)`，先问
**「`data-act` 写在容器内部的子元素上，还是写在容器它自己身上？」** 后者必须走 root-inclusion。

**配套**：这类控件在探针里要用**真实 `.click()`**（而不是直接调 `V.ACTS.xxx()`），
否则测的是动作函数，漏掉的正是「绑定没挂上」这一环。

### 14.2 文案 / 术语类改造：按「渲染文本」验收，并把它固化成闸门

**事故**：一轮「把术语改成大白话」的任务，按**源码字符串**替换、自查「已替换 N 处」就交付。
实际漏掉 11 处 `lifecycle`、4 处 `台账`、18 处 `闭环`、1 处 `下钻`——它们不是独立字面量，
而是**嵌在模板串里**（`'<span>资质台账</span>'`、`'受理：标记处理中（lifecycle 不变…）'`）。
用带引号的 `'已闭环'` 去 `count` 会命中 0，脚本静默跳过（只在 `c > 1` 时打印），看起来"跑过了"。

**四条纪律**：

1. **替换用裸串**（`已闭环`→`已办结`），不要用带引号的字面量，裸串才能穿进模板串内部。
   注释里的同类词（如注释块前缀 `闭环：M-1 通过…`）因不含「已/未/申请」前缀而**不会**被误伤
   —— **这条"不会被误伤"要写进脚本注释**，否则下一个人不敢用裸串。
2. **验收必须扫 DOM 渲染文本**，不是扫源码：

```js
/* 遍历全部 N 屏，对 #main.innerText 扫黑名单 —— 只查 DOM，所以代码标识符天然不误报 */
var BANNED = ['下钻','环比','存量','增量','转化率','置信度','台账','闭环','SOP','ROI','模态','lifecycle','KPI','todoDone'];
var resid = [];
V.ROLES.forEach(function (role) { V.NAV[role].forEach(function (g) { g.items.forEach(function (it) {
  V.renderMain(role, it.k, null);
  var txt = q('#main').innerText || '';
  BANNED.forEach(function (k) { if (txt.indexOf(k) >= 0) resid.push(role + '/' + it.k + ':' + k); });
});});});
ok('N 屏渲染文本无术语残留', resid.length === 0, resid.slice(0, 8));
```

3. **「有意排除项」必须在禁词表里写明理由**。本例 `inConsult` 只在「审计留痕」页以
   **操作日志原文**出现——日志要逐字精确，不属于给用户看的解释词，故**故意不入表**。
   不写这句注释，下一个人会把它加进去，然后为了变绿去改审计日志。
4. **判定标准要显式到可执行**。本轮标准 =「家中长辈第一次用电脑能否看懂」。
   按此标准，**超出给定对照表**的词（`台账`/`闭环`/`下钻`）也得改，否则同页新旧混用
   （实测：同一张卡片 desc 已写「资质记录」、标题仍写「资质台账」）。
   超表改动**逐个登记进交付的「偏差清单」让用户可否决**，别默默扩大范围；
   反过来，医学专业词（咬合 / 术式 / 客单）要显式声明"保留不动"。

### 14.3 断言数做加法交叉验证：防「新断言静默没跑」的假绿

结构改造会让一批旧断言失效（本例 5 条灵犀断言绑在已删除的常驻面板上）。
把断言改完、看到 `FAIL=0`，**并不等于新断言真的执行了**——它可能被外层 `try/catch`
吞掉、或被提前 `return` 跳过，于是「新断言数 = 0」也报全绿。

**做法（一行算术）**：改前记下 `PASS` 总数，改后核对

```
新 PASS = 旧 PASS + 新增断言数 − 删除断言数
```

本例 143 → 157，净 +14，恰好等于「结构段 +6、灵犀段 +8」→ 证明 13 条新断言
全部执行且通过。**等式对不上（哪怕 FAIL=0）就必须先查清，不能交付。**

配套：新断言要能**证伪**——量 `getBoundingClientRect()` 而不是判断元素存在；
只判「存在」的断言在绑定失效时照样绿（见 14.1）。

### 14.4 结构改造后的几何断言：先量 viewport，再用它推算

`chrome --headless=new --window-size=1440,900` 的**实际视口是 1424×749**
（外框含窗口装饰 + 滚动条）。拿 900 去推算 `position:fixed` 元素的 `top`，
会得出「面板没底对齐」的错误结论，然后去改本来正确的代码。

**做法**：几何断言一律基于实测的 `document.documentElement.clientWidth / clientHeight`，
并**把未被 clamp 的原始关系一起断言**（如 `pp.right === fab.left − 12`），
而不是只断言「落在视口内」——后者在 `Math.max(EDGE, …)` 生效时会掩盖定位公式的错误。

```js
var vw = document.documentElement.clientWidth, vh = document.documentElement.clientHeight;
ok('贴右下 24/24', Math.abs(vw - fr.right - 24) <= 1 && Math.abs(vh - fr.bottom - 24) <= 1);
```

**另一个共享元素的老坑（复用）**：面板与通用 popover 共用同一个 `#popover` 容器时，
必须靠 `data-lx="1"` 这类标记区分样式；**开通用浮层前先 `removeAttribute`，关闭时一并清**，
否则通用浮层会套上 400×560 的面板样式。

**顺带两条环境坑（本轮再犯）**：
- 本机 bash 的 `ls` / `head` / `cat` / `dirname` 会随机 `command not found`（PATH 抖动）。
  **一律用绝对路径调 python，不要用管道**（`… | head` 必挂）。
- 中文 / 特殊字符表达式传给取证脚本时，用 `subprocess.run([py, script] + exprs)`
  **以 argv 传**，别在 shell 里拼字符串——省掉全部引号与编码问题。

---

## 15. 设计令牌收敛 + 逻辑修复那一轮的五个坑（2026-09-24 第 3 轮）

前面 14 节讲「怎么把功能做真」，本节讲「怎么把**丑和乱**变成可回归的数字」，
以及修复轮里最容易白干的三件事。

### 15.1 闸门判据优先「具名白名单」，不要「数量 ≤ 上限」

想收敛散装样式（色值 / 字号 / 圆角 / 阴影）时，直觉是数种类然后卡上限：

```python
if len(free_shadows) > 4: bad.append(...)      # ❌ 上限式
```

**上限式会放走「再加一种但总数没超」的情况。** 本项目原意是「只允许 2 条散装阴影
（两个焦点环）」，实际写成了 `> 4`，于是第 3、4 条永远合法 —— 一条真的漏改
（`.lx-fab:hover` 的 `0 8px 24px rgba(16,24,40,.26)`）就这么逃过去了。

改成**具名白名单**后立刻抓出：

```python
SHADOW_FREE_OK = {
    "0 0 0 3px rgba(43,108,176,.18)",   # 蓝焦点环
    "0 0 0 3px rgba(197,48,48,.18)",    # 红焦点环
    "0 0 6px rgba(16,24,40,.30)",       # 对比视图竖向发光分隔线
}
extra = sorted(set(free) - SHADOW_FREE_OK)   # ✅ 白名单外一律失败，新增即评审
```

**口诀：阈值是给人看的，白名单是给机器看的。** 每个白名单条目都要写清「为什么它不能令牌化」，
否则下一个人会把它当垃圾删掉。

配套：**把令牌还原成原子再比对**（`var(--r10)` → `10px`），否则 `--r10` 换个值你也不会发现。

### 15.2 emoji 范围字符类在 Chrome 里是**非法正则**，且失败形态是「探针没跑」

想断言「按钮文案不含 emoji」时写过：

```javascript
!/[🌀-🧿☀-➿]/.test(txt)      // ❌ 字符类里混了 BMP 区间与代理对区间
```

Chrome 直接抛语法错 → **整段注入脚本不执行 → 不产出 `<pre id="__probe">`**。
表现不是「断言 FAIL」，而是**「探针一个结果都没有」**，极容易被误判成
「选择器写错」或「脚本没注入」，然后去改完全正确的地方。

**正解**：用语义等价、无需 emoji 字面的写法。

```javascript
!/[^\u4e00-\u9fa5]/.test(textContent.trim())    // 只允许中文，等价于「无 emoji / 无符号」
// 或
Array.from(txt).every(function(c){ return /[\u4e00-\u9fa5]/.test(c); })
```

**必须配套的可观测性**：探针运行器带 `--enable-logging=stderr` + 回显
`SyntaxError` / `Uncaught` / `Unexpected` 这几行。否则「为什么没有结果」永远是猜。
（见 9.25 / 15.5：**闸门自己失败时，要能区分「产物坏了」和「测试脚本坏了」**。）

### 15.3 Python 字符串里的 `\b` 是退格符（chr(8)），不是正则词边界

把 `/\btint\b/` 写进 Python 字符串、再塞进 JS，落盘实际字节是 `\x08tint\x08`
—— 一个永远匹配不上的断言（**假失败**，最浪费时间的失败）。

```python
BS = chr(92)                     # 要构造正则时显式定义
pat = BS + "btint" + BS + "b"    # 或者干脆别用词边界
```

**更省事的正解：别用正则判 class。** `el.classList.contains('tint')` 一句话解决，
不受任何转义影响。**凡是能用 DOM API 表达的断言，都不要用正则。**

### 15.4 审计脚本必须打印自己的汇总行，否则闸门等于没上锁

`_css_audit.py` 原来没有汇总输出，`_verify_all.py` 只能拿它某一节的 `[PASS] 无`
当成功标记 —— 措辞一改，闸门就静默失效（**变绿是假的，是没匹配上**）。

```python
if bad:
    print("[FAIL] 单文件审计未通过：%s" % "；".join(bad)); return 1
print("[PASS] 单文件审计全绿"); return 0
```

**规则**：每个被编排器调用的脚本，都要有**唯一的、显式的**汇总行；
编排器匹配这一行，不要匹配中间某节。同时 `main()` 的返回值要与该行一致。

### 15.5 改配对代码只改一边 = 语法错；逐分片语法检查要在补丁阶段就跑

补丁脚本里改 `old` 却漏改配对的 `new`，产出的 JS 多处一对引号：

```python
OLD  = "'…数据冲突时不允许通过。'…'"     # 改了
NEW  = "'…数据冲突时不允许通过，只能挂起或驳回。'…'"   # ❌ 引号没配对
```

整体语法闸门只报**第一个**错误，「Unexpected identifier 数据冲突时不允许通过」这种
中文字符串报错信息很难一眼定位。**做法**：补丁脚本里就把 10 个分片逐个送
node `vm.Script` 编译 —— 这次正是它抓到问题在 `60_director.js`。

同时：**替换片段要幂等**（命中 0 次就跳过，别 `assert` 死），
正则分支用 `assert got in (0, want)`；每次替换都打印 `命中 N 次`。

### 15.6 「看起来被裁掉」先量 `scrollHeight vs clientHeight`，别急着改布局

截图里浮层第三张卡像是被切了一半。第一反应是「面板高度不够，改布局」。

**先测**（`_dbg_layout.py` 的取证模型）：

```
.lx-body  clientHeight = 369（恒定，面板 400×560 减头 64 减脚 125）
三个角色内容高 = 369 / 388 / 414
→ 只有第三角色台需滚 45px，且 .lx-body 本就 overflow-y:auto
```

**可滚动 ≠ 坏掉。** 截图用的是 `--hide-scrollbars`，滚动条不显示 → **看起来**像裁切。
真正的问题只有一个：默认滚动条占 15px 且「需要滚动时才出现」，
导致同一张卡在第一角色台宽 344、在第三角色台宽 329 —— **跨台观感不一致**。

**正解**：让滚动可见且宽度恒定，不动已签字的尺寸契约。

```css
.lx-body{scrollbar-width:thin;scrollbar-gutter:stable}
.lx-body::-webkit-scrollbar{width:6px}
.lx-body::-webkit-scrollbar-thumb{background:var(--bd);border-radius:999px}
```

**沉淀成通用判据**：
1. 任何「疑似溢出 / 裁切 / 塌陷」先量 `scrollHeight / clientHeight / getBoundingClientRect`；
2. 尺寸契约（如「400×560」）若已被用户签字，**发现不适合也不要擅改** ——
   把「改成自适应能解决什么、代价是什么」写进偏差清单让人拍板；
3. 只看 `FAIL=0` 就交付 = 没验（见 14.3 的断言数加法交叉验证）。

### 15.7 把表达式内置进取证脚本，别过 shell

第 2 轮的结论是「用 `subprocess.run([py, script] + exprs)` 以 argv 传」（14.4）。
本轮进一步：**一次性要测十几条表达式、还要跨 5 条路由时，直接把表达式写进 `.py` 字面量**，
一个脚本跑完并汇总成表（`_dbg_multi.py`）。收益：

- 零 shell 引号风险（中文表达式、单引号、`$` 全不用管）；
- 多路由一次跑完，**横向对比结论直接可读**（同一指标在三角色下的值并排）；
- 输出里能内置判定（如「实心主色 > 2 打标记」「非 0 打标记」），不用人眼比对。

配对的三个取证脚本（可直接抄）：
`_dbg_multi.py`（多路由 DOM 指标汇总）／`_dbg_layout.py`（浮层几何体检）／`_shot_lx.py`（含浮层展开态的实拍）。


## 16. 批量扩种子 + 浮层内新增交互区那一轮的三个坑（2026-09-24 第 4 轮）

前三轮都是「改逻辑 / 改样式 / 改文案」，本轮第一次做**批量往数据数组里塞元素**
（17 张种子表从 10/15/8 扩到 15/20/12）+ **往一个已有浮层里加一个新交互区**（可折叠任务列表）。
两类改动各撞一个新坑，且**都不是靠肉眼能发现的**。

### 16.1 往 JS 数组增量 append 元素：必须先给「原末元素」补尾逗号 ⚠️

这是本轮最贵的一个坑，也是**唯一只有语法闸门能抓到的类型**。

**现象**：批量扩表脚本跑完、结构闸门全绿，语法闸门报
`Unexpected token '{'` @ app.js:239。

**根因**：原数组的**最后一个元素后面没有逗号**（合法写法）：

```js
var TASKS = [
  { id:'t01', … },
  { id:'t15', … }     // ← 没有尾逗号
];
```

append 脚本按「在 `];` 之前插入新行」的朴素做法做，插进去第一行就变成：

```js
  { id:'t15', … }     // ← 没有逗号
  { id:'t16', … }     // ← 语法错：「} {」相邻
```

**为什么危害特别大**：语法错误让**整段 `<script>` 完全不执行**，
但产物字节数、行数、CRLF、外链数、锚点全部正常 —— **结构闸门 100% 全绿**；
`V.*` 静态引用闸门也查不出（引用关系没变）。**只有 node `vm.Script` 编译这一步会红。**

**修法**（一次性修全站同类问题）：

```python
# 凡是「}
   { id: '」相邻 = 缺分隔逗号；只在真的缺时补
src = re.sub(r'}
(\s*\{ id: ')', r'},
', src)
```

**沉淀成通用判据（写 append 脚本的前置动作）**：

1. 动手前先 `re.search` 目标数组的**最后一行**，确认有没有尾逗号；
2. **不要**假设「新元素插到 `];` 前面即可」，而是**先补原末元素的逗号，再插新元素**；
3. 更稳的写法：让 append 脚本统一产出**带逗号前缀**的行（`,  { id:'t16', … },` 风格），
   再在收尾处补最后一个元素的逗号 —— 或干脆**整表重写**而不是增量插入；
4. **多表批量操作后必须立刻跑语法闸门**，不要等全部改造做完再跑
   （一次报错会掩盖后面所有表的同类错误）。

> 配套洞察：**「结构检查全绿 + 语法闸门红」是一个明确信号 —— 问题在语法层，不在结构层。**
> 此时不要去查 DOM / CSS / 引用关系，直接上 8.9 节的括号深度扫描或逐分片 `vm.Script`。

### 16.2 浮层内新增交互区：点击处理只能「就地更新」，禁止整面板重画 ⚠️

**现象**：往浮层里加了可折叠分组 + 可勾选任务行后，探针中断在
`Cannot read properties of undefined (reading 'getAttribute')`，
且面板偶尔「点一下就自己关了」。

**根因**：这类原型通常有一个**文档级 click 监听**做「点浮层外部即关闭」，
判据是 `popover.contains(e.target)`：

```js
document.addEventListener('click', function(e){
  var pp = document.getElementById('popover');
  if (pp && pp.innerHTML && !pp.contains(e.target)) V.closePopover();  // 点外部 → 关
});
```

我的点击处理里为了刷新状态调了 `V.renderLxPanel()`（整面板 `innerHTML` 重建）——
**被点中的那个节点在这一刻从 DOM 里被换掉了**，
于是浏览器继续冒泡到 `document` 时，`pp.contains(e.target)` 判 `false`
→ 被认定为「点了外部」→ `closePopover()` → 面板清空。
后续任何 `dataset` / `getAttribute` 读取全部落空。

**关键点**：这是**事件冒泡时序 vs DOM 重建**的竞争，不是「关闭逻辑写错了」。
关掉自动关闭能修，但会破坏「点外部关闭」这个正常交互。

**正解：把交互改成对现有节点做原地修改，一次都不重建容器。**

| 交互 | ❌ 不要 | ✅ 应该 |
|---|---|---|
| 折叠/展开分组 | 重渲染整个面板 | 改分组节点的 `data-open` 属性 + 改 caret 文本 |
| 勾选任务 | 重渲染列表 | 给行加 `.done`、`appendChild` 把它**搬到**已完成组末尾、改两个组的计数 |
| 数字更新（计数/统计） | 重渲染 | 直接改 `textContent` |

```js
// ✅ 就地更新
V.ACTS.lxTg = function(el){
  var g = el.closest('.lx-grp'); var open = g.getAttribute('data-open') === '1';
  g.setAttribute('data-open', open ? '0' : '1');
  el.querySelector('.lx-caret').textContent = open ? '▸' : '▾';
  // 不调 renderLxPanel()
};
```

**排查口诀**：**看到「浮层里的按钮点一下就整个面板关掉 / 清空」，
先去看这个浮层的开关是不是靠文档级 `contains(e.target)` 判定的，
再看点击处理里有没有重新渲染容器。**

配对的另一半：如果一个浮层和通用 popover **共用同一个容器 id**（如 `#popover`），
要给它加 `data-lx="1"` 之类标记做区分，并在开通用浮层前清掉该标记，
否则通用浮层会套上专用浮层的尺寸样式（第 2 轮的结论，见 14 节）。

### 16.3 关键词匹配类函数：泛化分支必须下沉到兜底前 ⚠️

**现象**：断言「`今天有哪些待审批` 应走审批分支、取自 approvals 真实条数」失败。

**根因**：`answer(q)` 是按分支数组顺序**首次命中即返回**。
泛化分支 `/待办|任务|今天/` 被放在第 3 位，而「今天有哪些**待**审批」
同时命中「今天」和「审批」→ 泛化分支抢走。

**正解（两件事都要做）**：

1. **排序原则**：具体分支在前、泛化分支在后。
   本项目最终顺序：跟进回访 → 话术 → 复购 → 风险缺项 → **审批** → 经营 → 待办 → 合规
   → **（泛化）今天待办** → 兜底。
2. **加一条「顺序断言」防回归**——顺序错了这种 bug 不会让别的断言红，
   只让那一条红，很容易被当成「断言过时」删掉：

```js
// 断言：审批分支的位置必须早于泛化待办分支的位置
var s = V.__lxAnswerSrc;               // 或直接对源码做正则，取两个 index
check('审批分支位置 < 待办分支位置', s.indexOf('审批') < s.indexOf('待办'));
```

**沉淀成通用判据**：**凡「首次命中即返回」的分支表，都要为「具体 vs 泛化」的相对顺序写一条断言。**
这类 bug 的特征是：**功能看起来大部分正常，只有一两个组合词走进错误分支**，
靠人工点测极难覆盖（要刚好说到那个组合词）。

### 16.4 本轮附带的两条小经验

- **改禁用词/术语类改造要连「枚举值转中文」一起查**。
  本轮加了一个 `rmScene(k)` 把 `preop` / `booking` 这类**英文枚举**转成中文再渲染 ——
  这类泄漏和上一轮的「术语不白话」是同一类问题（都是「渲染文本里出现不该给用户看的词」），
  但来源不同：一个是文案选词，一个是**字段值直接输出**。渲染文本扫描能一次覆盖两者。
- **锚点写归写，别按记忆转写**。本轮的两次补丁锚点失败，
  都是因为「把源码里的 HTML 片段凭记忆转写进脚本」而不是复制原始字节
  （`esc(r.scene)` 那行实际带 `</td>` 拼接、模板串少一个 `</div>`）。
  规则：**锚点用「最小唯一子串」，宁可短；长锚点一律从文件里复制，不手打。**

## 17. 交付包硬化那一轮：清单写坏 + 闸门阴性测试（2026-09-24 第 5 轮）

### 17.1 写「清单 / 日志 / 索引」类文件后，必须回读校验 ⚠️

故事：`MANIFEST.txt` 的头部被写坏 —— 标题里的 `%d` 占位符**从未渲染**，且同一标题重复 **78 次**；
而 25 条明细行完好。**全程没有任何信号**，因为 stdout 一切正常。

- 「审计脚本必须有显式汇总行」（见 15.4）只管住了 **stdout**，**管不住落盘内容**。
- 回读要查三样：① 条数 == 预期 ② 无未渲染占位符 ③ md5 逐项对账。
- 更进一步：**清单里的自述数字要跨字段对账** —— 标题写「25 项」就必须 == 该区块下实际 25 条。
  **自述数字与实际不符，就是骗人的清单。**

### 17.2 归档脚本不得在写清单前就把自己搬走 ⚠️

出事那版把脚本**自己**也列为第 N 个 move 对象 → 归档后读到的那份**未必等于运行时那版** →
根因**无法复原**（按归档代码看只会产出 1 条标题，与实测 78 条对不上）。

正确顺序（照抄）：

① 算清单（文件都还在原位，随时可复核）→ ② 写清单 → ③ **回读校验** → ④ 最后才 move（**自己放最后**）
→ ⑤ 跑**独立复核**脚本（不复用自己的自检，避免自证）。

要归档自己时：**条目的 md5 在 move 之前从文件字节算出**，这样「自己」只是数据，不会递归。

### 17.3 闸门「绿一次」不算证明：给它做故障注入阴性测试 ⚠️

本项目 4 类注入（标题重复 / 未渲染占位符 / md5 篡改 / 在册文件缺失）**全部被咬住**，
且跑完**按字节还原**并核对 md5。这是「模拟故障演练」在单文件项目里的落地形态，
也是把 9.5「审计脚本的五类假阴性」变成常规动作。

```python
orig = open(MF, 'rb').read(); base = md5(orig)
assert run_check() == 0, '基线不绿，阴性测试无意义'      # 先证前提非平凡
try:
    for name, mutated in cases:
        write(mutated)
        assert run_check() != 0, '注入 %s 没被咬住 → 橡皮图章' % name
finally:
    open(MF, 'wb').write(orig)                          # 异常路径也要还原
assert md5(open(MF, 'rb').read()) == base
assert run_check() == 0
```

### 17.4 双向对账：清单 ↔ 实体、顶层 ↔ 白名单

- 清单要有「**实体 → 在册**」的反向对账，才防得住「东西丢了、清单不知道」。
- **顶层也要有反向对账**，且同样用**具名白名单**：数量上限式只在东西变多时报错，
  **东西被删错时反而静默通过**（同 15.1）。
- 顺手抓到的两类残留：自己的 `py_compile` 生成 `__pycache__/` 污染顶层；
  上一轮的归档脚本因为「归档不了自己」留在顶层 —— **同一类递归问题的前一次实例，当年没人发现**。

### 17.5 非阻断闸门：该单独报，不要混进成功率

守「交付包」的检查（归档完整性）不该卡住「产物」发布 —— 但也不能因此不跑。
落地：单独开一小节 + 汇总行带后缀，状态用 `WARN` 而不是 `FAIL`：

```
  [PASS] 运行时探针              2.4s   PASS=435 FAIL=0
  --------------------------------------------------------------------------
  交付包对账（守归档完整性与清单 md5，**不计入**上述 5 道产物闸门）
  [PASS] 归档清单对账             0.4s   [PASS] 归档对账全绿 · 109 条在册 / 110 个实体 / md5 全一致
------------------------------------------------------------------------------
  汇总：5/5 道闸门通过，总耗时 4.6s · 交付包对账 PASS
```

⚠️ 第一版把它平铺成 `[PASS]` 紧挨 5 道闸门 → 读者会数出 **6 行**却看到「5/5」；
第二版小节标题夹在静态闸门与探针之间 → 探针看着像它的一部分。
**报告本身也有口径 bug，交付前要读一遍自己打印出来的东西。**

### 17.6 判据误报自己：第三次了，处置已形成惯例

本轮 `_fix_manifest.py` 两次误报自己（注释里的 `%d` 当例子、注释行被当「混入的非预期内容」）；
`_manifest_check.py` 把标题总数**写死成 2**、实测只有 1 条（上一段的表头是另一种写法）。

**处置一律「修判据、不删证据」**：注释不删、例子不删；判据改成「只查非注释行 / 允许注释 / 用不变式」。
**判据误报时先怀疑判据，不要先怀疑被查对象。**

### 17.7 做差集下结论前先查语义

`src_备份_r4前/` 比 `src/` 少一个分片 → 第一反应是「那次备份是安慰剂」——**错的**：
少的那一个是**那一轮新增的分片**，`RevN前` 备份里本就不该有它。
**别把正常演进当缺陷。**（同 9.23：先证明「它真的是假的」。）
## 18. UI 视觉重构那一轮：跨栏高度失衡 + 六个实测坑（2026-09-24 第 6 轮）

### 18.1 「跨栏高度失衡」是独立的一类缺陷，结构检查与截图**都抓不到** ⚠️

两栏栅格里 **行高 = max(左栏, 右栏)**。两栏内容不等高时，矮的那栏底部会留**整块空洞** ——
不是 8px 级的小留白，是 **276px / 705px** 级的。它逃过全部五道既有闸门，且**看截图也看不出来**
（截图里那就是一片正常白色）：

| 闸门 | 为什么抓不到 |
|---|---|
| 构建 / 语法 / 静态引用 | 与 DOM 几何无关 |
| 单文件页面审计 | 只查选择器、色值、令牌，不查盒模型 |
| 运行时探针 | 断言的是「存在 / 文案 / 可达」，不是「高度关系」 |

**正解：加一道「几何实测」闸门** —— 在无头 Chrome 里量 `getBoundingClientRect`，
断言「每栏底部空洞 ≤ 阈值」。本项目落成 `_layout_measure.py`（32 条断言）。
**它是独立的一道，别混进既有的那几道**（主闸门脚本保持原样，只加一份可单独跑的）。

消洞的手法**不是塞模块充高度**，而是**按高度把卡片重新分配到矮栏** ——
先写脚本在浏览器里试排候选分配、量高选优，而不是拍脑袋挪。
（本项目实测：`阶段分布→左栏` grid 536→549 / void 276→0；`四要素→左栏` void 705→0。）

### 18.2 布局闸门的阴性测试要**两组、且方向不同** ⚠️

只注入「挤小」证明不了「空洞」类断言：

| 注入 | 复现的缺陷类 | 命中 |
|---|---|---|
| ① 挤半：把卡片重新裹进一层多余栅格 | **尺寸类** | 4 FAIL（宽度 66% · 行高 65） |
| ② 反向搬卡：把卡片搬回原栏 | **空洞类** | 1 FAIL（第 1 栏空洞 705px） |

**空洞不是尺寸错误，是分配错误** —— 只测尺寸的闸门对它是结构性无感的。
**每新增一类断言都要自问：这条判据红了会长什么样？没红过就不知道它有没有区分力。**

### 18.3 内层多余栅格会把卡片「切半」（同一轮的第二个真缺陷）

外层已经分栏了，内层**再包一层**分栏类名 → 卡片只占 66% 宽、表格被折行、行高 44px 抬到 65px。
截图看不出（像是有意设计成两列），**量宽才见**。改法：删掉多余的那层。

### 18.4 三种「点了没反应」的真根因（都在源码层，静态审查全绿）⚠️

| 症状 | 根因 | 修法 |
|---|---|---|
| 搜索框「过滤无效」 | `el.hidden=true`，但节点自带 `display:grid`，**优先级高于 UA 的 `hidden`** | 改 inline `display:none` |
| 抽屉「点开看不到正文」 | 正文塞进了默认 `display:none` 的折叠区，而展开开关只认另一种类名 | 改用该面板自己的折叠区 API |
| 浮层「点一下就自关」 | 全局「点外关闭」只看某标记属性，而触发入口没有它 | 给入口补标记；并补「再点同入口收起」 |

**共同点：三类都是「结构完全正确、静态检查全绿、点了没反应」** ——
只有**真的点一遍并断言状态变化**才抓得到。

### 18.5 同一组数字出现在多处 → 改完必须**全文搜旧值** ⚠️

交付说明 §3.1 的「在册数」与 §五 的同一数字各有一处，只改了一处 →
**同一份文档里两个数字互相打脸**。判据：`旧值字符串 not in 全文`。
**凡「一处数字被多处复述」的文档，改完先搜旧值，再谈交付。**

### 18.6 改**非产物**文件前，先量它的行尾 ⚠️

产物 HTML 有闸门盯 CRLF，但交付说明 `.md` / 归档清单 `txt` / 记忆 `.md` **各自行尾可能不同**
（本项目实测：交付说明 LF · 清单 LF · 长期记忆 CRLF · SKILL.md LF）。
伸手就写一种换行 → 一次性把 LF 文件写成 CRLF，**md5 对账全线漂移还找不出原因**。
**量了再写；写后断言「CRLF == 0」（LF 文件）或「裸 LF == 0」（CRLF 文件），按原样还原。**
⚠️ 别把两种判据套错：对 LF 文件断言 `bareLF == 0` 会**永远失败**，反之亦然。

### 18.7 「追加覆盖」写法会让重复定义数单调上涨

改样式时用「在后面再写一条同选择器规则覆盖」很省事，但**前一条的冲突属性成了死声明**，
**最终值要读两条规则才知道**。本项目重复定义数一轮里从 4 涨到 10。
代价可接受（后写者胜、行为正确），但**新写覆盖时应顺手删掉前一条的冲突属性**；
审计报的重复数若跳变，**要逐条打开确认是不是有意覆盖**，别一路 INFO 放过去。

## 19. 新增内容落点那一轮：真视口 + 落点专用闸门（2026-09-28 第 7 轮）

任务形态：成品已经 26 屏 / 700KB，要往里**加内容**（不是重做）。改动面只有 2 个分片。

### 19.1 往成品加内容，第一件事是查「落点有没有被闸门盖住」

先画一张**落点覆盖矩阵**再动手，否则加完就是假绿：

| 落点 | 探针 | 几何闸门 | 令牌审计 |
|---|---|---|---|
| 三台工作台首屏 | ✔ | ✔ | ✔ |
| **设置类屏（非首屏）** | ✘ 不遍历到 | ✘ 只量首屏 | ~ 只管源码令牌值 |
| **顶栏抽屉 / 浮层** | ~ 只验标题与高度 | ✘ | ✘ |

落点落在 ✘ 列 → **必须补一道专用闸门**，正控 + 负控都要有。
本轮两处落点**恰好全在盲区**，于是新建 `_r9_content_gate.py`：21 条正控 × 2 档 + 3 组负控。

### 19.2 Windows 无头 Chrome 的窗口宽度硬下限 = 500px

两族「工具悄悄改输入」，都会产出**看着像页面缺陷的假象**：

1. `--window-size` **只认逗号格式** `W,H`；写成 `WxH` 会被静默忽略、回落 800×600
   → 五个视口全在同一宽度下量测，断言全绿而 4 档没验。
2. 格式写对了也没用：**窗口宽度硬下限 500px**。请求 360/390 一律被钳到 500，
   而 `--screenshot` 的 PNG 像素宽**却按请求值写** → 截图看着像「正文被右侧裁掉」，
   其实是被切的 500px 布局。

**正解：iframe 真视口。** 媒体查询按 iframe 自身宽度求值，与外层窗口无关：
外层开 ≥500 的窗口 + 内嵌 `width:W` 的 iframe → 内层 `clientWidth` 精确等于 W。
需要 `--allow-file-access-from-files`（拿 `contentDocument`），
**不传该 flag 时要明确报错、不许静默通过**。内层高度给足（如 4000）避免纵向滚动条吃掉约 15px。

### 19.3 注入 harness 必须等 `load`

把量测脚本注入到 `</body>` 处**同步执行**，会抢在 `DOMContentLoaded → boot()` 之前：
此时顶栏还没 `bindActs`，点任何按钮都毫无反应 —— **会被误判成「按钮是死的」**。
必须 `load` 之后再 `setTimeout(..., 300~500)`。

同理：**改 hash 后要显式调一次 `onHash()`**，`location.hash = x` 触发的 `hashchange` 是异步的，
立刻读 DOM 会读到上一屏。

### 19.4 负控注入必须放在**被验断言之前**

先把注入做了、再算断言，才能单点归因。若断言先跑完再注入，DOM 改了它也不会变红 ——
那是「注入没生效」，不是「判据不灵」，会在报告里伪装成「负控通过」。

### 19.5 **直调 `ACTS.x()` ≠ 验过点击路径**

老探针写的是 `V.ACTS.tbGear()`，直接调函数 —— 于是「按钮有没有真的接上线」从来没被验过。
补一条 `el.click()` 断言（`A0/A1`），成本极低，覆盖的是 `bindActs` 漏绑这一整类缺陷。

### 19.6 `white-space:nowrap` 的表格装不了长文本

若既有 `.tbl` 是 nowrap，长中文表格会变成横向滚动条（`overflow-x:auto` 容器把它兜住，
所以**页面不报溢出**，闸门也看不出来，但用户读到的是要横滑）。
需要换行的说明类内容 → 改用**纵向堆叠的说明条**（如 `.fr` 天然换行）。
**顺带的好处**：不参与栅格 → 天然不存在「栅格行高 = max(左右) → 矮栏留空洞」那类问题（见 §18）。

### 19.7 加组件前先数一数站内已有多少同构实例

本轮新增的卡头 `<div class="cd-h"><span>标题</span><span class="cd-n">…</span></div>`
全站已有 **34 处**。照抄惯例就自动一致；自己另起一套才会引入「间距看着怪」这类没法自动发现的问题。
**判据：新写的结构能 grep 到 ≥5 个已有同构实例 → 安全；0 个 → 先找组件再动手。**

## 20. 统计类自述数字：先分清「标记次数」与「载荷数」（2026-09-28）

- **场景**：交付时要报「单文件里内嵌了 N 张图」这类自述数字。
  用 `data:image/[a-z]+;base64,` 这个**宽判据**去数，会把 JS 源码里的**
  字符串前缀**也算进去（本项目实测：**11 处标记 / 10 个真实 payload**）。
- **规矩**：统计类判据**必须捕获载荷本体再计数**——
  `data:image/([a-z]+);base64,([A-Za-z0-9+/=]+)`，并**逐处打印上下文**
  （字符偏移 / 行号 / 后续 30 字符 / payload 长度），
  确认每一处命中到底是不是真载荷。实例命中长得像
  `data:image/jpeg;base64,...', w`（payload 长度 = 0）就是源码字符串。
- **反向也成立**：判据**过宽**和**过窄**都是误报源。
  一旦「实测数字 ≠ 记忆/文档里的数字」，**第一步是复核判据，
  不是去改产物**。先把判据收窄重算，能自洽就结案；确实是产物错再动手。
- **自指数字的陷阱**：不要把「本次又写了几个脚本」这类**会被记录行为本身改变**的数字写死（本轮实测：52 → 60 → 61，因为修数字的脚本自己也落盘）。改写成**下界 + 现查命令**（如「60+ 项，`ls _r*_` 可查」），或干脆只记稳定的分项。
