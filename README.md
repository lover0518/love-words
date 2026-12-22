# 💌 单词小情书

情侣异地背单词 App：两个人用 6 位房间码进入同一个空间，一人备考四级、一人备考六级，隔着距离一起背「情话例句」、一起专注、互相抽查、打卡攒情书。

**零第三方依赖**：仅用 Python 标准库，手机端优先的原生 HTML/CSS/JS 前端，SSE 实时同步，JSON 文件持久化。

## 功能一览

### 💌 情话例句背单词
- 每个单词除普通释义与普通例句外，额外内置「情话例句」字段：**英文例句 + 中文翻译 + 助记提示**
- 例句围绕异地情侣、学习陪伴、想念、约定、未来等主题，句子简单，适合四/六级水平（如 `miss`：`I miss you when I memorize words.` / `我背单词的时候也想你。` / `背到 miss，就想到「我想你」。`）
- 背词流程：显示英文 → 点「认识 / 模糊·不认识」→ 展开普通释义、例句与情话例句 → 点「💌 发给 TA」可把情话例句实时寄给对方，对方立刻看到单词、释义、英文句子和中文翻译，并收藏在「情书」页；支持朗读单词与情话例句

### ⏱ 专注时间 & 一起专注
- 支持 15 / 25 / 45 分钟与自定义时长（1–180 分钟）
- 专注结束后自动记录本次时长，并统计今日累计、本周累计、累计总时长；倒计时结束自动提交记录
- 情侣房内双方可查看彼此今日专注时长、本周与累计专注时长，并显示「**我们一起专注了多少分钟**」
- 「一起专注」：一方发起，另一方加入，双方同时计时，结束后共同记录一次 `together` 类型专注
- 专注成就与情话奖励：单次专注达 10 分钟、30 分钟、1 小时，或两人累计达 10 小时（600 分钟），解锁情侣成就并给双方各发一封情话奖励
- 专注与背词关联：专注中实时显示「本阶段已背了多少个单词」，记录里也会保存该数字

### 📕 生词本与复习
- 点「模糊 / 不认识」的词自动进入生词本，按 **10 分钟、1 天、3 天、7 天** 的间隔复习，答对升级间隔，答错回到 10 分钟后，完成全部阶段即毕业
- 每天完成新词目标后解锁 **5 道选择题复习**（四选一中文释义，答完即时核对并回顾情话例句）
- 支持 **互相出题抽查**：一方给 TA 出 5 道题，对方实时收到提醒并作答，双方都能看到成绩记录

### 💗 原有情侣功能
- 房间码创建 / 加入（每房两人），浏览器本地记住身份，刷新不掉线
- 实时互相查看今日进度、总掌握进度、连续打卡天数与在线状态
- 完成每日目标弹出情话奖励；连续打卡 3 / 7 / 30 天解锁特别奖励，收藏在「情书」页
- 「给 TA 打气」按钮，对方实时收到暖心提示与打气墙记录
- 温暖奶油粉 / 浅紫配色，手机端优先（底部 5 个标签：背词 / 专注 / 复习 / 我们 / 情书）

## 本地运行

需要 **Python 3.8+**（无需 `pip install`）。

```bash
python server.py
```

默认端口 `8000`，也可指定端口：`python server.py 8080`；或设置环境变量 `PORT`。Windows 用户可直接双击 `run.bat`。

打开 <http://localhost:8000>，点击「创建小屋」拿到 6 位房间码；另一台设备选择「加入 TA 的小屋」输入房间码即可。

## 手机访问

服务端已监听 `0.0.0.0`、默认端口 `8000`（兼容 `PORT` 环境变量），前端所有 API 与 SSE 请求均使用相对路径、按当前页面 host 自动拼接，无需任何改动即可在手机浏览器使用。启动后命令行会自动打印本机所有可用的局域网地址。

按使用场景分三种情况：

| 情况 | 访问地址 | 说明 |
| --- | --- | --- |
| ① 电脑本机 | `http://localhost:8000` | 直接双击 `run.bat` |
| ② 同一 Wi-Fi 手机 | `http://电脑IP:8000`（如 `http://192.168.1.100:8000`） | 启动后窗口会自动列出可用地址，也可 `ipconfig` 查 IPv4 |
| ③ 异地 / 手机流量 | `https://xxxx.trycloudflare.com` | 双击 `手机访问.bat` 一键生成公网链接 |

### ① 电脑本机
双击 `run.bat`，浏览器打开 `http://localhost:8000`。

### ② 同一 Wi-Fi 下的手机
1. 双击 `run.bat` 启动服务，窗口会直接打印类似 `http://192.168.1.100:8000` 的地址（多网卡会列出多条，任选与手机同一网络的那个）。
2. 手动查 IP：Windows 命令行执行 `ipconfig`，找到「无线局域网适配器 WLAN」下的 `IPv4 地址`（如 `192.168.1.100`）；macOS/Linux 执行 `hostname -I` 或 `ifconfig`。
3. 手机连接**同一个 Wi-Fi**，浏览器输入 `http://192.168.1.100:8000`（注意是 `http` 不是 `https`）。
4. 一人「创建小屋」，另一人「加入 TA 的小屋」输入房间码；实时同步（SSE）在 iOS Safari、Android Chrome 均可正常连接。

### ③ 异地 / 不在同一网络
双击 `手机访问.bat`：它会自动启动服务并运行 `cloudflared tunnel --url http://localhost:8000`，把生成的 `https://xxxx.trycloudflare.com` 公网链接显示在窗口里，复制发给 TA 即可，两人打开同一个链接、用房间码进入同一小屋。若未安装 cloudflared，脚本会提示下载地址与手动命令（也可参见下方「方案 B」）。

### 手机打不开？常见排查
- **防火墙**：首次启动 Python 时 Windows 可能弹出「允许访问网络」提示，请勾选**专用网络允许**；或在「Windows 安全中心 → 防火墙 → 允许应用」中放行 `python.exe`。
- **端口 8000**：确认服务窗口没报错、端口未被占用；如被占用可改用 `python server.py 8080` 并相应改地址中的端口。
- **必须用 `http` 而非 `https`**：局域网地址只支持 `http://`；手动加 `https://` 会打不开（`cloudflared` 生成的链接才是 `https`）。
- **手机和电脑必须同一 Wi-Fi**：不要连访客网络/公司隔离网络；手机关掉 VPN 再试。
- **地址别写错**：用电脑实际打印的 IP，不要用 `localhost`（手机上的 `localhost` 指的是手机自己）。
- 若手机与电脑无法互通，改用 `手机访问.bat` 生成公网链接，绕过局域网限制。

## 异地部署（两人不在同一网络）

服务端需要公开可访问，推荐以下两种 MVP 方案：

### 方案 A：公共托管（推荐，24 小时在线）

以 [Render](https://render.com) 为例（Railway、Fly.io 步骤类似）：

1. 将本项目上传到 GitHub 仓库。
2. Render → New → Web Service → 绑定仓库，Runtime 选 `Python`。
3. Build Command 留空，Start Command 填 `python server.py`。
4. Render 会自动注入 `PORT` 环境变量，服务会自动监听，无需改动代码。
5. 部署完成后把分配的 `https://xxx.onrender.com` 发给两人，直接在手机浏览器打开即可（建议添加到主屏幕，像 App 一样全屏使用）。

> 注意：免费托管通常使用临时磁盘，服务重启后 `data/rooms.json` 会清空，打卡与专注数据会丢失。正式长期使用需挂载持久磁盘，或把存储换成 SQLite / 托管数据库（如 Supabase、PostgreSQL）。

### 方案 B：Cloudflare Tunnel（最快，电脑常开即可）

不想注册托管平台时，在本机执行：

```bash
cloudflared tunnel --url http://localhost:8000
```

会生成一个临时 `https://xxx.trycloudflare.com` 公网地址，两人异地都能访问；关闭命令行或电脑休眠后地址失效。

> 时区提示：「今日」「本周」按服务器本地日期计算。若部署在海外服务器，建议设置 `TZ=Asia/Shanghai` 环境变量以保证两人处在同一个「今天」。

## 装到手机主屏幕（像原生 App）

项目是 PWA（可安装网页 App）：有 `manifest.json`、192/512 图标，以及 iOS 全屏 meta；并通过 `sw.js` 缓存界面资源，断网也能打开界面（联网后自动同步数据）。

> PWA 安装与 Service Worker 需要 **https**（或 `localhost`）。用 `手机访问.bat` 的 cloudflared 链接、或部署后的永久 https 网址打开即可安装；局域网 `http://电脑IP:8000` 下能打开页面，但 iOS 不会显示「添加到主屏幕」的全屏安装选项。

- **iPhone（Safari）**：打开 https 网址 → 点底部「分享」→ 向下滑选「添加到主屏幕」→ 点「添加」。之后从主屏幕点「情书」图标全屏启动，无地址栏。
- **Android（Chrome）**：打开 https 网址 → 右上角「⋮」→「添加到主屏幕 / 安装应用」→ 确认。

## 永久部署（Render / Railway，推荐长期使用）

不想每次开电脑，可用容器一键部署，拿到永久 https 网址，两人打开后各自添加到主屏幕。

1. 把本项目上传到 GitHub 仓库（已含 `Dockerfile` 与 `render.yaml`）。
2. **Render**：New → Web Service → 绑定仓库（Render 会识别 `render.yaml` 自动配置；或选 Docker 运行时，Dockerfile 路径 `./Dockerfile`）。环境变量 `PORT` 由 Render 自动注入，`DATA_DIR=/app/data`、`TZ=Asia/Shanghai`。
3. **Railway**：New Project → Deploy from GitHub，自动识别 `Dockerfile`；同样注入 `PORT`，保持默认即可。
4. 部署成功后得到永久 `https://xxx.onrender.com`（或 Railway 域名），发给两人打开并添加到主屏幕即可。

### 数据持久化（SQLite）

- 服务端已由 JSON 改为 **SQLite 单文件** `data/app.db`（可用 `DATA_DIR` 环境变量指定目录，Docker 内为 `/app/data`）；启动自动建表，无需手动初始化。
- **重要**：Render / Railway 的免费方案 filesystem 是临时的，重启会清空。要重启不丢数据，请挂载持久化磁盘 / Volume 到 `/app/data`：
  - Render：付费方案在 Service → Disks 添加磁盘挂载到 `/app/data`。
  - Railway：Service → Variables/Volumes 添加 Volume 挂载到 `/app/data`。
- 挂载磁盘后，即使重新部署，房间、打卡、专注、情书、生词本数据都会保留。

### 从旧 rooms.json 迁移到 SQLite

- **自动迁移**：启动时若 `data/app.db` 为空且存在 `data/rooms.json`，会自动导入并打印迁移提示。
- **手动迁移**：`python migrate.py`（只补充 SQLite 中尚不存在的房间，不覆盖已有数据；旧 `rooms.json` 保留作备份，确认无误后可删除）。
- 部署到云端时，如需带上本地老数据，可把 `data/rooms.json` 一并放进仓库或上传到持久磁盘，再运行 `python migrate.py`。

## 项目结构

```
server.py        HTTP API + SSE 实时推送 + SQLite 单文件持久化（含专注、生词本、选择题逻辑）
words.py         四级/六级词库 + 情话例句/翻译/助记 + 情话、专注成就、打气文案
migrate.py       把旧 rooms.json 手动迁移到 SQLite
Dockerfile       容器镜像（零第三方依赖）
render.yaml      Render 一键部署配置
web/index.html   页面结构 + PWA / iOS 全屏 meta
web/style.css    暖粉/奶油/浅紫移动端样式
web/app.js       前端交互与实时同步 + 离线友好提示 + SW 注册
web/manifest.json PWA 清单
web/sw.js        Service Worker 离线缓存
web/icon-192.png / icon-512.png  PWA 图标（粉色爱心 + 单词本）
data/app.db      运行时自动生成的 SQLite 数据库（无需手动创建）
run.bat          Windows 一键启动（本机 + 局域网）
手机访问.bat      Windows 一键生成 cloudflared 公网链接（异地/流量）
使用说明.txt      面向转发的简明使用与手机访问说明
```

## 边界说明

- 无账号体系，靠「房间码 + 浏览器本地身份」识别两人；清除浏览器数据需重新加入房间。
- 服务端单进程、SQLite 单文件，适合情侣二人使用；免费托管需挂持久磁盘才能长期保留数据。
- 专注计时以服务端时间戳为准，双方时钟偏差不影响同步；倒计时到点自动提交记录。
- 单词与情话例句发音使用浏览器内置 `speechSynthesis`，无需音频文件。
