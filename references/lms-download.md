# 从思源学堂（lms.xjtu.edu.cn）取录播视频

`formalsample/` 里的源视频不是凭空来的：它们是思源学堂（西安交通大学 LMS）课后
自动生成的课堂录播。本文件记录**已经实测跑通**的取链/下载方法，供换机器或换学期时复用。
全链路实测（2026-12-14）：数学Ⅰ + 语文1 + 物质结构与性质-无机篇 共 128 节、256 路视频、
0 失败。**但不要全下**：各课需要的机位不同，见第 3 步的机位策略表。

## 0. 先理解三层结构

| 层 | 域名 | 需要什么 | 给什么 |
|---|---|---|---|
| 课程层 | `lms.xjtu.edu.cn` | 登录态（Cookie） | 活动列表、每节课的 `player-url` |
| 播放器层 | `rms-v5.xjtu.edu.cn` | `player-url` 里的 embed JWT | `embed-token` → Bearer；`captures` → 两机位元数据 |
| 存储层 | `review-class.xjtu.edu.cn` | 无需认证（S3 预签名） | 直接可下的 mp4 直链 |

关键点：**存储层不要 Cookie**。所以"登录态"只需要用一次，把每节课的 embed JWT 换出来；
之后的解析与下载完全可以在命令行离线完成。

## 1. 接口清单（实测）

```text
GET {LMS}/api/courses/{courseId}/activities?sub_course_id=0      # 需登录
    -> {"activities":[...]}           筛 type=='lesson'；data.allow_download=true
GET {LMS}/api/lessons/{activityId}/player-url?from_page=course   # 需登录
    -> {"url":"https://rms-v5.xjtu.edu.cn/embed/lms/lesson-activity/{code}/detail?token=<JWT>&..."}
GET {RMS}/api/v1/auth/embed-token?token=<JWT>
    -> {"data":"<Bearer JWT>"}        # 注意 data 是字符串，不是对象
GET {RMS}/api/embed/lesson-activities/captures/{code}?lesson_activity_id={activityId}
    Authorization: Bearer <Bearer JWT>
    -> {"data":{"lesson_videos":[{"label":"ENCODER"|"INSTRUCTOR","size":...,"download_url":"https://review-class..."}]}}
```

- `code`：每节独立，形如 `/lesson-activity/([0-9a-f]{16,})/detail`，32 位 hex。
- embed JWT：约 1457 字符，`exp-iat = 86400`（**24 小时**）。
- `download_url`：S3 预签名，`X-Amz-Expires=518400` = **6 天**。
- 机位：`INSTRUCTOR` = 教师（含黑板与教师麦克风），`ENCODER` = 屏幕（PPT/PDF）。
- 活动列表里 **没有** `properties.replay_code`（为 null）——所以必须逐节调 `player-url`。
- JWT payload 里 `permissions.download:false`、`track_capture.can_download:false`，但活动级
  `data.allow_download:true`，`captures` 照样返回 `download_url`。

课程 id 速查（2026-2027 秋）：

| 课程 | id | 课程代码 | 教师 | 课时 |
|---|---|---|---|---|
| 数学Ⅰ | 38528 | 202620271MATH29340701 | 王立周 | 50 |
| 语文1 | 44309 | — | 翟杨莉 / 梁宏安 | 50 |
| 物质结构与性质-无机篇 | 33122 | 202620271CHEM25190902 | 杨晓龙 | 28 |

课程 id 就在地址栏：`https://lms.xjtu.edu.cn/course/<id>/learning-activity`。

## 2. 三步流水线

### 第 0 步：登录（一次性）

在**一个能跑 JS 的浏览器**里登录 `https://lms.xjtu.edu.cn/`（CAS 跳转）。浏览器必须
长期保留 profile：

- 有 DSH + `dsh-ego-browser` 插件：`ego_navigate https://lms.xjtu.edu.cn/` → 让用户在
  弹出的受管 Chrome 里完成 CAS → `ego_wait_for_url "https://lms.xjtu.edu.cn/**"` →
  `ego_auth_flush`（把 cookie 写盘，重启后仍在）。
- 没有插件：用自己的 Chrome/Edge，手动登录后按第 3 步的"人工 F12"路线走。

> DSH 右侧栏的内置浏览器**不能**用来下载：guest 的 permissions/downloads 全被禁，
> 而且它不注册任何 agent 工具。它只能用来"看"。

### 第 1 步：在 lms 页面里收 token

在已登录的 lms 页面执行 `lms_browser_collect.js`（仓库 `batch/lms_browser_collect.js`；
复制整份内容即可，改开头的 `COURSES` 就行）。它做两件事：

1. 逐课拉活动列表 → 逐节拉 `player-url` → 解析出 `{activityId, courseId, courseName, title,
   start_time, code, token}`，进度挂在 `window.__lmsDump`（`state/done/total/items/errors`）；
2. `window.__lmsExport(true)` 用**页面 Blob + `<a download>`** 把 JSON 落盘成
   `lms_tokens.json`（同源，不涉网络，不触发 CORS）。

两种跑法：

- **DSH + ego 插件（推荐）**：`ego_js` 里跑脚本内容（必须 fire-and-forget，见"坑"），
  轮询 `window.__lmsDump` 到 `state==='done'`，再
  `ego_download({triggerScript:"window.__lmsExport(true)", savePath:"…\\batch\\work\\lms_tokens.json"})`。
- **人工 F12**：粘贴脚本，等 `__lmsDump.state === 'done'`，执行
  `copy(JSON.stringify(__lmsDump))`，把剪贴板内容存成 `batch/work/lms_tokens.json`。

128 节约 3 分钟（每节一次 `player-url`）。

### 第 2 步：命令行解析成 manifest（不需要 Cookie）

```bash
py -3.14 batch/lms_fetch.py resolve --tokens batch/work/lms_tokens.json
# -> batch/work/lms_links.json：按课程分组的 lessons[]，每条带两路 {kind,size,download_url}
```

失败（`失败 N>0`，退出码 2）时先看原因：`401/403` 一般是 JWT 过期（超过 24 h），
重跑第 1 步；`embed-token 没有拿到 JWT` 多是 `code`/`lesson_activity_id` 对不上。

### 第 3 步：下载

```bash
py -3.14 batch/lms_fetch.py fetch-manifest --manifest batch/work/lms_links.json --camera auto --dry-run
py -3.14 batch/lms_fetch.py fetch-manifest --manifest batch/work/lms_links.json --camera auto
```

- `--camera auto`（**默认，推荐**）：按课程的机位策略自动选（见下表）。
  也可显式写 `教师|屏幕|all|ENCODER|INSTRUCTOR` 覆盖，此时所有课同一种机位。
- `--out` 默认 `formalsample/`；`--skip-existing` 默认开；`--since 2026-11-01` 补最近的。
- 落盘命名与历史文件完全一致：`formalsample/<课程>/<课程> <日期> <上|下> <视角>.mp4`，
  同日按 `start_time` 排序：第 1 节 = 上、第 2 节 = 下、其余 = 第 N 节。
- 断点续传：`.part` + `Range`，中断后重跑同一条命令即可。

机位策略（**用户 2026-12-14 明确要求**，已内置为 `--camera auto` 的 `CAMERA_POLICY`）：

| 课程 | 要下 | 不下 | 理由 |
|---|---|---|---|
| 数学Ⅰ | 教师 + 屏幕 | — | 黑板推导在教师机位，PPT 在屏幕机位，两路都要 |
| 语文1 | 屏幕 | 教师 | 屏幕轨自带课堂声音（`ENCODER` 带 `is_best_audio`），ASR 够用 |
| 物质结构与性质-无机篇 | 屏幕 | 教师 | 同上；且化学 09-18 上/下、09-21 下没有教师机位 |

```bash
# 一条命令按策略下全部：数学两路，语文/化学只屏幕
py -3.14 batch/lms_fetch.py fetch-manifest --manifest batch/work/lms_links.json --camera auto
# 只补最近两次课
py -3.14 batch/lms_fetch.py fetch-manifest --manifest batch/work/lms_links.json --camera auto --since 2026-12-10
```

总量参考：每半节 教师 ≈ 0.93 GiB、屏幕 ≈ 0.12–0.3 GiB（语文屏幕偏大，0.4–1.3 GiB）。
三科双机位全量 165.5 GiB，按上面策略 **98.5 GiB**（数学 55.2 + 语文 31.8 + 化学 11.5）。

## 3. 备选路线

### A. 面板手点（最省事，没自动化）

课程页 → 学习活动 → 每节课右侧"下载"。活动级 `allow_download` 都是 true，
但一节课两个机位要各点一次，50 节就是一整天的手工活。

### B. Cookie 命令行（旧路线，仅当浏览器完全不可用时）

`lms_fetch.py probe|list|links|fetch --course <id>`，Cookie 从 F12 → Network →
任一 `lms.xjtu.edu.cn` 请求 → 复制请求头 `Cookie` 整行，放 `--cookie` 或
`NOTEGEN_LMS_COOKIE`。缺点：`session`/`role_token` 是会话 Cookie，浏览器一关就失效、
也不落盘，每次都得手抄。

## 4. 坑（都是实测踩过的）

- **别想从磁盘偷 Cookie**：`session`/`role_token` 在 HAR 里 `expires=None`（会话 Cookie，
  本来就不写盘）；DSH 的 Electron `…\electron-user-data\Network\Cookies` 被独占锁死
  （`shutil.copy2` → `WinError 32`，`sqlite3 mode=ro` → `unable to open database file`）。
- **页面不要 fetch 本机端口**：https 公网页 → `http://127.0.0.1:PORT` 被 Chrome 静默拦
  （连 `/health` 都挂死），`Access-Control-Allow-Private-Network` 也救不回来。
  要落盘就用 Blob 下载，或 `copy()` 走剪贴板。
- **跨域限制**：lms 页面里 fetch `rms-v5` / `review-class` 一律 CORS 失败（无响应头），
  所以浏览器只干第 1 步，别想着在页面里一路下到底。
- **`ego_js` 约 30 s 评估超时**：长循环必须 fire-and-forget —— 先把 job 挂到
  `window.__xxx`，立刻 return，再用短表达式轮询；否则 `Runtime.evaluate timed out`。
- **JWT 24 h / 直链 6 天**：manifest 带 `generatedAt`；过期就重跑 `resolve`，
  浏览器登录态不受影响（profile 在磁盘上）。
- **活动 ≠ 课时**：活动列表里有 `lecture_live`（直播回放占位）等类型，只筛 `type==='lesson'`。

## 5. 下完视频之后

回到主流程：`batch/prepare_batch.py`（`NOTEGEN_SRC` 可指向 `formalsample/数学Ⅰ` 子目录）
→ 半节底稿 → 融合 → 按天笔记。见 `references/workflow.md` 与仓库 `batch/RUNBOOK.md`。
