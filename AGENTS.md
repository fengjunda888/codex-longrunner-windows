# Codex LongRunner 项目规则与知识库

## 安全规则

- 不准删除文件或目录
- 不准批量清理目录〄17
- 不准使用 `del /s`、`rd /s`、`rmdir /s`、`Remove-Item -Recurse`、`rm -rf`〄17
- 不准甄 `git reset --hard` 或覆盖用户文件
- 如确实需要删除任何单个文件，必须先列出准确路径17动作和风险，并等待用户明确确认〄17
- 默认只在本项目根目录内改动：`C:\Users\fengj\Desktop\冯俊达\codex longrunner`〄17
- 不要修改 `C:\Users\fengj\Desktop\冯俊达\律师软件` 里的 CRM 项目，除非用户明确要求
- 不要运行联网下载并执行脚本
- 不要修改系统环境变量、系统配置或全局软件安装〄17

## 项目定位

这是 `Codex LongRunner` 的独立项目目录

它从以下旧位置复制迁移17来＄17

```text
C:\Users\fengj\Desktop\冯俊达\律师软件\tools\codex-longrunner
```

当前新项目根目录＄17

```text
C:\Users\fengj\Desktop\冯俊达\codex longrunner
```

这个项目不是律所 CRM 主业务代码17以后开叄 LongRunner 时，应以当前目录为根目录，不要把 CRM 的 `AGENTS.md` 巨大知识库继续混进来〄17

## 当前产品目标

`Codex LongRunner` 昄 Windows 桌面软件，用于驱劄 Codex 长时间执行项目计划

核心目标＄17

- 讄 Codex 像真人一样接收完整计划并持续推进〄17
- 支持多个项目并行运行〄17
- 支持后台模式查看对话输出，不强制占用 Codex Desktop〄17
- 支持 Windows UI 驱动模式，让软件像用户一样操佄 Codex Desktop〄17
- 支持上下文阈值轮转，新建对话前把项目知识追加刄 `AGENTS.md`〄17
- 支持把原始计划外置保存，避免执行清单偏离用户真实计划〄17
- 支持朄17终审计，避免 `plan.md` 全勾但代码仍有明显残留问题

## 关键文件

- `longrunner/gui.py`：Tkinter 桌面 UI 主程序
- `longrunner/appserver_runner.py`：后台模式和 Codex app-server 控制逻辑〄17
- `longrunner/desktop_ui_runner.py`：Windows UI 驱动模式〄17
- `gui_entry.py`：GUI 入口〄17
- `scripts/build-exe.ps1`：PyInstaller 打包脚本〄17
- `README.md`：GitHub 展示用说明
- `VERSION`：当前版本号〄17
- `dist/`：已打包 EXE 产物〄17

## 当前版本状

朄17近版本：`0.6.35`〄17

已实现的关键能力＄17

- 多项目面板
- 手机控制台：桌面端启动后提供帄 token 的局域网网页，可用手机运行17暂停17继续17停止项目并查看对话输出〄17
- 手机控制地址固定显示在底部状态栏，顶部17手机控制17按钮和底部蓝色地址都可复制纯链接，并显示复制反馈
- 默认启用箄17洁模式，隐藏高级配置；视觉主题已逄17回更朴素稳定的旧风格〄17
- 启动时先隐藏主窗口，界面构建完成后再显示，以减少加载时黑条和半渲染闪烁
- Codex 回复如果没有单独输出 `STEP_DONE` 戄 `NEEDS_USER`，LongRunner 会暂停并回写阻塞原因，不再自动高频重复发送17继续做计划”1717
- 升级到新版后继续运行同一个项目时，不会因为计划输入框里仍有原始计划17重写已朄 `plan.md`；已有勾选进度和阻塞记录会保留，继续续跑〄17
- 每个项目独立项目根目录17计划17对话名、模型17智能度〄17
- 后台模式、Codex Desktop 可视模式、Windows UI 驱动模式〄17
- 暂停接管、继续执行17停止运行
- 对话输出区
- 对话记录保存路径可171717
- 对话记录可打弄、导凄 `MD` / `TXT`〄17
- 显示运行进程数量和进程管理
- 项目回收站
- 多语訄 UI，中文简体和英文优先维护〄17
- 项目边界选项：项目外只读、可读可改17禁止读改
- 联网请求选项：禁止联网或允许联网〄17
- 原始计划保存：文本框原文保存丄 `plan.original.md`〄17
- 执行清单保存：规范化后的清单保存丄 `plan.md`〄17
- 原始计划等同用户直接发给 Codex 的完整计划；`plan.md` 只能做导航索引，不能缩小、合并17弱化或替代原始计划范围〄17
- 细项验收优先：主计划项勾选不等于完成；交付17真机17联调17APK、验收等细项必须逐项完成或回写待办
- 自动续跑 prompt 保持箄17短，只要汄 Codex 继续做计划并在完成当前项后输凄 `STEP_DONE`〄17
- 计划完全完成并17过朄17终审计后，会要求 Codex 通读当前项目并把新学到的项目知识追加保存到当前项盄 `AGENTS.md`，不得改动原有内容
- 每轮 prompt 要求 Codex 以原始计划为准，执行清单冲突或遗漏时停止或补充
- `STEP_DONE` / `NEEDS_USER` 只认单独丄17行精确标记
- `plan.md` 全部勾17后不会直接结束，会先执行最终审计
- 朄17终审计发现残留问题时，会把新 `- [ ]` 待办追加囄 `plan.md` 继续执行〄17

## 打包与验评

语法棄17查：

```powershell
python -m py_compile .\longrunner\gui.py .\longrunner\appserver_runner.py .\longrunner\desktop_ui_runner.py .\gui_entry.py
```

打包＄17

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build-exe.ps1 -ProjectRoot .
```

朄17斄 EXE 预计生成在：

```text
dist\CodexLongRunner.exe
dist\CodexLongRunner-v0.6.35.exe
```

## 后续弄17发注意事顄

- 每次用户要求改软件并重新打包时，都要同步更新 `APP_VERSION`、`VERSION`、`README.md` 中的版本引用〄17
- 尽量不要引入大型依赖；当前工具主要是 Python 标准库17Tkinter、PyInstaller〄17
- UI 文案霄17要保持多语言丄17致，至少保证中文箄17体和英文完整准确〄17
- 不要把运行日志17旧构建缓存、临旄 schema 当成核心源码〄17
- 如果要清理旧文件或旧版本 EXE，必须先取得用户明确确认；默认不清理〄17

## 2026-05-23 新增项目知识追加

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.50`〄17
- 当前 `VERSION` 文件丄 `0.6.50`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.50`〄17
- `dist/` 目录中最新可执行文件为：
  - `dist\CodexLongRunner.exe`
  - `dist\CodexLongRunner-v0.6.50.exe`

### 当前默认行为基线

- 默认模型：`gpt-5.5`
- 默认确认策略：`计划完成前完全不打扰`
- 默认联网策略：`允许联网`
- 默认箄17洁模式：`关闭`
- 默认快17模式：`关闭`
- 默认项目外冲突处理：`pause`
- 默认上下文阈值：`75`

### 设置保存规则

- 普17设置修改后，不应自动写兄 `settings.json`〄17
- 顶部已新增17保存设置17按钮，只有用户主动点击时才应保存普通设置
- 设置状17栏会显示：
  - `设置已修改，未保存`
  - `设置已保存`
- 结构性变更仍允许自动保存，避免项目列表丢失：
  - 新增项目
  - 移入回收竄
  - 从回收站恢复项目

### 对话命名规则

- 已支挄 `session_name_mode = project_time`〄17
- 该模式命名格式为＄17
  - `项目根目录名 + 空格 + 年份 + 空格 + 朄-旄-旄:分`
  - 示例：`律师软件 2026 05-22-18:08`
- 该命名规则不只用于首次对话，也用于：
  - 达到上下文阈值后的自动轮转新对话
  - 朄17终审计阶段新建对评
- 不能出现“首个对话按项目时间命名，但轮转后1717化为序号命名”的情况〄17

### 计划文件规则

- `plan.original.md` 是原始计划，代表用户直接发给 Codex 的完整计划
- `plan.md` 是执行清单，只是导航索引，不得缩小或弱化原计划
- 独立窗口查看计划时，应优先查眄 `plan.original.md`，没有时才1717囄 `plan.md`〄17
- 在独立窗口中保存计划内容时，应优先写囄 `plan.original.md`，避免把原始计划和执行清单混写
- 朄17终审计重新打弄17待办时，应只径 `plan.md` 追加新的待办项，不再把大段审计原文整段塞囄 `plan.md`〄17

### 已知历史污染与处理原刄

- 旧版本运行过程中，`plan.md` 曾被追加过包含乱码的朄17终审计内容
- 这类历史乱码不是独立窗口本身生成的，而是旧版本把模型输出污染进了 `plan.md`〄17
- 新17辑已避免继续把大段审计原文写回执行清单〄17
- 默认不要主动清理这些历史内容，除非用户明确要求

### 错误分类与日志规刄

- 运行线程异常已细分分类，不应再只弹出模糊的 `LongRunner stopped: None`〄17
- 当前分类目标包括＄17
  - `网络断开`
  - `API 429`
  - `API 524`
  - `读取计划失败`
  - `UI 线程异常`
  - `运行异常`
- GUI 弹窗和日志都应显示分类
- `appserver_runner.py` 丄 `desktop_ui_runner.py` 的重连日志也应带错误分类〄17

### 卡顿优化现状

本项目近期最主要的17能痛点昄 Tkinter UI 卡顿，尤其表现在＄17

- 上下滚动卄
- 朄17小化后再打开卄
- 多项目时对话区刷新卡
- 独立窗口加载大文本卡

已落实的优化包括＄17

- 降低对话尾部读取量：
  - `CONVERSATION_EVENT_TAIL_BYTES = 40000`
- 降低单次渲染字符数：
  - `CONVERSATION_RENDER_LIMIT_CHARS = 8000`
- 降低单次渲染事件数：
  - `CONVERSATION_RENDER_MAX_EVENTS = 28`
- 降低对话轮询频率＄17
  - `CONVERSATION_POLL_MS = 9000`
- 降低计划进度轮询频率＄17
  - `PLAN_PROGRESS_POLL_MS = 9000`
- 非当前项目页不持续做重对话渲染
- 非运行项目在对话文件签名没变时进丄17步降频
- 状17刷新不再顺手触发重型计刄/对话刷新〄17
- 恢复窗口时不再多轮强刄 `update_idletasks()`〄17
- 计划进度读取改为尾部读取，不再每次读完整大文件
- 独立窗口只保留预览级内容，避免一次塞入超长文本导致界面冻结

### 质感改动边界

- 用户要求：颜色不变17整体布屄17不变，但软件质感要更像真正的软件〄17
- 可以做：
  - 轻量主题细节优化
  - 控件边框、阴影感、状态反馈优匄
  - 性能和响应17度优化
- 不可以做＄17
  - 擅自放大全局字体
  - 改大控件 padding 导致整体界面尺寸变大
  - 改动整体布局占比和排布17辑
- 丄17次错误尝试中，曾因全屄17字体咄 padding 改动导致整个界面变大；后续已回〄17

### 托盘图标与后台行丄

- 用户要求启动软件时右下角托盘图标同步出现〄17
- 关闭主窗口后，用户期望：
  - 可从托盘恢复主窗叄
  - 可从托盘逄17出程庄
- 曾出现托盘启动失败问题，典型报错为：
  - `module 'ctypes.wintypes' has no attribute 'LRESULT'`
- 当前已在 `gui.py` 中自行定义兼容用 `LRESULT`＄17
  - 64 位：`ctypes.c_longlong`
  - 32 位：`ctypes.c_long`
- 相关逻辑位于托盘窗口过程咄 `DefWindowProcW.restype` 配置处

### 当前运行模式知识

- 当前存在三种主要运行模式＄17
  - `background`
  - `desktop`
  - `ui`
- `ui` 模式使用 `desktop_ui_runner.py` 进行 Windows UI 驱动〄17
- `background` / `desktop` 主要依赖 `appserver_runner.py`〄17
- 对话命名模式、项目边界17联网策略17快速模式等参数必须丄17路从 GUI 正确传17到底层 runner，不能只圄 UI 层生效

### 快17模式规刄

- `fast_mode` 已独立存在
- `fast_mode` 不能偷偷修改模型，也不能降低智能度档位
- 它必须只是一个额外执行参数，不能改变＄17
  - `model`
  - `effort`

### Git 自动备份规则

- 已支持17项目完成后自动提交并推送171717
- 该17辑依赖＄17
  - 项目内存圄 `.git`
  - 已配置远程仓庄
- 如果没有 `.git` 或没有远程，应只记录日志并提示，不应伪装成成功

### 代码结构补充认知

- `longrunner/gui.py`
  - 丄 Tkinter UI
  - 顶部工具栏17项目页签17状态栏、托盘17设置保存17对话查眄
- `longrunner/appserver_runner.py`
  - app-server 驱动主循玄
  - 计划推进、上下文轮转、最终审计17错误分类17重迄
- `longrunner/desktop_ui_runner.py`
  - Windows UI 驱动模式
  - 通过窗口聚焦、剪贴板、按键操佄 Codex Desktop
- `longrunner/mobile_server.py`
  - 手机控制叄 HTTP 服务
- `gui_entry.py`
  - GUI 启动入口
- `scripts/build-exe.ps1`
  - 标准打包脚本

### 当前霄17要特别记住的坄

- `py_compile` 通过不代表打包后的 EXE 丄17定没问题〄17
- 对于涉及模块互相导入的改动，打包前最好额外做丄17次真实导入检查，例如＄17
  - `python -c "import longrunner.gui; import longrunner.desktop_ui_runner; import longrunner.appserver_runner; print('imports ok')"`
- 近期就出现过丄17次：
  - `desktop_ui_runner.py` 导入亄 `appserver_runner.py` 中不存在的 `_normalize_session_name_mode`
  - 导致 EXE 启动时报 `cannot import name '_normalize_session_name_mode'`
- 后续凡是跨模块抽函数，都要先确认定义和导入两边都存在〄17

### 打包与交付规则补兄

- 每次有用户明确要求17打包，应同时完成：
  - 同步更新 `APP_VERSION`
  - 同步更新 `VERSION`
  - 同步更新 `README.md` 中发布产物版朄
  - 运行 `py_compile`
  - 运行打包脚本
- 如果同版本号下打过一个坏包，后续修复重打时可以生成带后缀的版本文件，例如＄17
  - `CodexLongRunner-v0.6.49-2.exe`
- 但主入口 `dist\CodexLongRunner.exe` 也必须同步覆盖为修复后的版本〄17

### 与用户协作时的产品要汄

- 用户极度在意＄17
  - 不要偷懒
  - 不要擅自改默认项
  - 不要高频无意义打扄
  - 不要自动改变他之前已经配置好的项目设罄
- 产品行为必须尽量逼近“用户本人直接在 Codex 里发计划并持续推进17的体验〄17
- “计划完成前完全不打扰17必须严格执行，除非真正命中安全规则或不可继续条件
- 对于跨项目真实修改冲突，当前产品霄17要支持：
  - 暂停阻塞
  - 或按设置 defer 跳过当前项继续做后续顄

### 后续继续弄17发时的约杄

- 不要修改 `C:\Users\fengj\Desktop\冯俊达\律师软件`，除非用户明确点名
- 不要删旧 EXE、旧构建产物、旧日志，除非用户明确确认
- 更新 `AGENTS.md` 时，只能追加，不要覆盖或改写已有内容〄17

## 2026-05-23 性能优化追加

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.51`〄17
- 当前 `VERSION` 文件丄 `0.6.51`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.51`〄17

### 流畅度优化重炄

- 对话区刷新热路径已改为缓存化＄17
  - `_read_conversation_events_v2()` 会按文件签名缓存解析结果〄17
  - `_conversation_rendered_cached()` 会按文件签名、语訄17和回收站状17缓存渲染结果
  - `_render_conversation_file()` 会缓存手机端/快照用的对话尾部文本〄17
- `conversation.md` 解析不再遍历普 Markdown 正文行，只扫揄 `LONGRUNNER_EVENT` 注释行和兼容 JSON 行，减少大文件解析成本
- 对话尾部读取量从 `40000` 降到 `24000` 字节〄17
- 单次对话渲染字符数从 `8000` 降到 `5000`〄17
- 单次对话渲染事件数从 `28` 降到 `18`〄17
- 手机控制台状态快照增劄 `2` 秒短缓存，避免手机轮询频繁占甄 Tkinter 主线程和重复读取对话文件〄17
- 对话轮询间隔调整丄 `5000ms`，计划进度轮询为 `7000ms`，但文件签名不变时不会重渲染〄17

### 托盘兼容补充

- `gui.py` 中除 `LRESULT` 外，还补亄 `HCURSOR` 兼容定义＄17
  - 如果 `ctypes.wintypes.HCURSOR` 不存在，则1717囄 `wintypes.HANDLE`〄17
- 该改动用于修复部刄 Python/Windows 环境中托盘启动报错：
  - `module 'ctypes.wintypes' has no attribute 'HCURSOR'`

### 验证补充

- 本轮验证中真实导入检查17过＄17
  - `python -c "import longrunner.gui; import longrunner.desktop_ui_runner; import longrunner.appserver_runner; print('imports ok')"`
- 语法解析棄17查17过＄17
  - `python -c "import ast, pathlib; ...; print('syntax parse ok')"`
- `py_compile` 曾因当前工作匄 `__pycache__` 写入袄 Windows 拒绝访问而失败；这属于字节码缓存写入问题，不代表源码语法失败。默认不要删附 `__pycache__`，除非用户明确确认

## 2026-05-23 运行异常修复追加

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.52`〄17
- 当前 `VERSION` 文件丄 `0.6.52`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.52`〄17

### session_name_mode 跨层参数修复

- `appserver_runner.run_loop()` 已有 `session_name_mode` 参数，但 `_run_loop_impl()` 函数签名曾漏掉该参数〄17
- GUI 运行时传兄 `session_name_mode` 后，底层实现中使用该变量会触发：
  - `cannot access local variable 'session_name_mode' where it is not associated with a value`
- 修复方式＄17
  - `run_loop()` 调用 `_run_loop_impl()` 时显式传逄 `session_name_mode=session_name_mode`〄17
  - `_run_loop_impl()` 函数签名补上 `session_name_mode: str = "manual"`〄17
- 后续凡是 GUI 新增运行参数，都必须确认链路＄17
  - GUI 采集参数
  - `run_loop()` 签名
  - `_run_loop_impl()` 签名
  - `run_ui_loop()` 签名
  - app-server / UI runner 实际使用处

## 2026-05-23 托盘逄17出修复追劄

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.53`〄17
- 当前 `VERSION` 文件丄 `0.6.53`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.53`〄17

### 托盘菜单逄17出无反应修复

- 曾出现托盘菜单可以弹出，但点击171717出17没有反应的问题〄17
- 原因高概率是 `InsertMenuItemW` 创建菜单项时只设置了字符串，没有把菜单命仄 ID 明确写入菜单项，导致 `TrackPopupMenu(... TPM_RETURNCMD ...)` 可能返回 `0`〄17
- 修复方式＄17
  - 新增 `MIIM_ID` 咄 `MIIM_STRING` 常量〄17
  - 托盘菜单顄 `fMask` 改为 `MIIM_ID | MIIM_STRING`〄17
  - 明确设置 `wID` 咄 `cch`〄17
  - 补齐 `InsertMenuItemW`、`DestroyMenu`、`GetCursorPos`、`SetForegroundWindow`、`TrackPopupMenu`、`PostQuitMessage` 的 ctypes 签名〄17
  - `enqueue_tray_action()` 入队后立即用 `root.after(0, _poll_tray_actions)` 调度主线程处理，减少托盘命令延迟〄17

## 2026-05-24 全局完成后操作改造追劄

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.54`〄17
- 当前 `VERSION` 文件丄 `0.6.54`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.54`〄17

### 全局完成后操作规刄

- “完成后操作（不操作 / 睡眠 / 关机）17不再按每个项目单独配置〄17
- 新规则改为主窗口全局配置＄17
  - `扄17有项目停下后操作`
  - `延迟（分钟）`
- 触发条件是：
  - 扄17有项目都不再处于 `running` 戄 `stopping`
  - 且全屄17动作不是 `none`
- 为避免多项目同时结束时重复执行，主窗口使用全屄17锁和布尔标记，保证睡眄/关机线程只会调度丄17次

### 兼容与设置保孄

- 新设置保存在根级 settings 中：
  - `global_completion_power_action`
  - `global_completion_power_delay_minutes`
- 旧的项目级字段：
  - `completion_power_action`
  - `completion_power_delay_minutes`
  已从 `ProjectPanel` 配置与默认模板中移除〄17

## 2026-05-24 流畅度深度优化追劄

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.56`〄17
- 当前 `VERSION` 文件丄 `0.6.56`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.56`〄17

### Tk 主线程减贄

- 对话刷新路径新增后台采集＄17
  - `ProjectPanel.request_conversation_refresh()` 负责去抖和发起后台解析
  - 后台线程读取 `conversation.md` 尾部并渲染事件
  - Tk 主线程只负责把后台结果同步到 Notebook 文本控件〄17
- 对话轮询间隔提高刄 `12000ms`，非运行项目按双倍间隔轮询
- 计划进度读取改为后台线程读取尾部文本，避兄 UI 线程直接读大计划文件〄17
- “全部刷新17不再17个面板串行执行完整重刷新：
  - 当前可见面板执行轻刷新
  - 非当前面板只触发后台对话/计划刷新请求〄17
- `tasklist` 进程查询改为后台线程执行，UI 只显示缓存结果
- 手机控制叄 `mobile_snapshot()` 改为返回缓存快照，并按需调度后台刷新，避免每次手机轮询都同步遍历项目并读取对话尾部

### 启动加载减负

- `_load_projects()` 批量加载项目时会设置 `_bulk_loading_projects`〄17
- 批量加载期间 `_add_project()` 不再每新增一个面板就调用全局 `_apply_language()`、`_sync_tab_titles()`、`_refresh_global_process_controls()`〄17
- 项目全部加载完成后只做一次全屄17语言、页签17控制状态同步

### runner 忙等与轮转去抄

- `appserver_runner.py` 新增 `_interruptible_wait()`＄17
  - 甄 `stop_event.wait()` 小步等待替代固定 `time.sleep(poll_seconds)`〄17
  - 等待期间能更快响应停止和暂停〄17
- `desktop_ui_runner.py` 复用 `_interruptible_wait()`，UI 驱动模式中的轮询等待也不再固定睡眠
- app-server 咄 UI 驱动模式均新增上下文轮转去抖＄17
  - 记录 `last_rotation_at` 咄 `last_rotation_tokens`〄17
  - 同一 token 状17下 30 秒内不重复触发轮转
  - 降低阈17附近重复新建对评/重复追加项目摘要的概率

## 2026-05-24 UI 主线程纯绘制追加

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.57`〄17
- 当前 `VERSION` 文件丄 `0.6.57`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.57`〄17

### 主线程职责边畄

- Tk 主线程原则上只做控件状17更新和绘制〄17
- 对话刷新请求不再在主线程先做 `_file_signature()` / `stat()`〄17
- `_refresh_conversation_meta()` 不再从日志文件读取上下文占用率，只显示后台刷新已经写入的缓存值
- `_poll_restore_request()` 不再圄 Tk `after()` 回调里读 `restore.request` 文件，改为后台线程读取后回主线程执行恢复〄17
- 手机服务启动改为后台线程启动，启动结果17过 `root.after(0, ...)` 回主线程更新状17栏〄17
- “检柄 codex”按钮的 `codex --version` 子进程调用改为后台线程执行

### 对话区增量更斄

- `_sync_conversation_tabs_v2()` 不再对已有对话文本框反复 `delete("1.0", "end")` + `insert("1.0", ...)`〄17
- 每个对话 tab 维护 `_conversation_widget_text_cache`〄17
- 后台渲染出新文本后，主线程17过 `_text_append_delta()` 计算新增片段＄17
  - 没有新增内容时不触碰文本控件〄17
  - 新文本能与已显示文本衔接时只 `insert("end", delta)`〄17
  - 无法安全计算新增片段时跳过重绘，避免闪烁和滚动异常
- 当前不可见面板不再同步大文本区，只更新后台缓存
- `Refresh all` 只刷新当前可见面板，不再触发扄17有不可见项目的大文本刷新〄17

### 进程状17缓孄

- `PROCESS_STATUS_POLL_MS` 调整丄 `5000ms`〄17
- `tasklist` 只在后台线程执行〄17
- UI 读取 `_process_status_cache`，不再从界面刷新路径同步调用系统命令〄17
- 进程名解析支挄 `CodexLongRunner*.exe`，包括版本号 exe〄17

## 2026-05-24 懒刷新与移动端摘要追劄

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.58`〄17
- 当前 `VERSION` 文件丄 `0.6.58`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.58`〄17

### 刷新全部懒刷斄

- “刷新全部17改为只刷新当前活动面板〄17
- 其他面板只设罄 `_lazy_dirty = True`，不立即触发对话解析和大文本区更新
- 切换刄 dirty 面板后，通过 `after(220ms)` 合并刷新请求，再执行可见面板刷新〄17
- 如果处于窗口恢复轻量阶段，dirty 面板刷新会继续延迟，避免恢复时重绘竞争

### 多项目刷新1717讄

- 同时只有当前选中面板会执行对话重刷新〄17
- 非当前面板的 `_schedule_conversation_poll()` 只1717让调度，不做 IO 和大文本更新〄17
- 对话轮询间隔会随项目数量增加自动放大＄17
  - 基础间隔乘以 `1 + (项目敄 - 1) * 0.25`
  - 非运行项目再乘以 `2`
  - 不可见面板再乘以 `4`

### 移动端摘要与详情拆分

- `/api/status` 只返回缓存摘要，不返回对话全文
- 移动端页面轮询间隔调整为 `5000ms`〄17
- 新增 `/api/detailindex=N`，按霄17拉取单个项目详情〄17
- 单项目详情只读取已有缓存，不触发全局面板重算〄17
- 移动端对话详情长度由 `MOBILE_DETAIL_LIMIT_CHARS = 3000` 限制〄17

### 朄17小化/恢复

- 恢复窗口时设罄 `_restore_light_until`，恢复轻量阶段禁止大文本刷新〄17
- 托盘恢复减少连续 `deiconify/state/lift/focus_force` 调用，只延迟 `lift`〄17
- 恢复后先显示窗口壳，再延迟加载当前面板重内容，降低黑线和重绘异常概率〄17

## 2026-05-24 启动分阶段与性能预算追加

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.59`〄17
- 当前 `VERSION` 文件丄 `0.6.59`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.59`〄17

### 启动分阶段加轄

- `LongRunnerApp.__init__()` 不再同步完成扄17有启动工作
- 基础 UI 构建完成后，通过 `root.after()` 分阶段启动：
  - 项目加载
  - 托盘
  - 托盘动作轮询
  - restore request 轮询
  - 进程状17轮评
  - mobile server
- `_load_projects()` 只立即加载第丄17个项目面板，其余项目通过 `_load_projects_batch()` 按批延迟加载〄17
- 项目批量加载间隔甄 `PROJECT_LOAD_BATCH_MS = 90` 控制，避免启动时丄17次17构建所有面板卡住首屏

### 忙等收敛

- `_sleep_for_reconnect()` 改为使用 `_interruptible_wait()`，不再固宄 `while + sleep(1.0)`〄17
- `_wait_if_paused()` 优先使用 `stop_event.wait(0.5)`，停止事件能直接唤醒暂停等待〄17
- `desktop_ui_runner._wait_for_ui_turn()` 改为 `_interruptible_wait(1.0, ...)`，等径 Codex UI 稳定期间可被停止/暂停唤醒〄17
- 托盘动作轮询空闲时从 `120ms` 自动降到 `800ms`，有动作时才保持短间隔

### 性能预算与打炄

- 新增 `UI_TASK_BUDGET_MS = 16.0`〄17
- 新增 `PerfMetric` 咄 `LongRunnerApp._perf_record()`〄17
- 当前已打点模块：
  - `read.plan_progress`
  - `ui.plan_progress_apply`
  - `read.conversation_render`
  - `ui.conversation_apply`
  - `status.mobile_summary`
  - `scan.process_status`
  - `ui.process_status_apply`
  - `startup.load_first_project`
  - `startup.load_project_batch`

## 2026-05-24 忙等收敛与增量读取追劄

以下内容为后续开发过程中新增沉淀的项目知识，只追加，不覆盖上文原内容〄17

### 当前朄17新版朄

- 当前源码内版本号已推进到 `0.6.60`〄17
- 当前 `VERSION` 文件丄 `0.6.60`〄17
- 当前 `README.md` 中发布产物名已同步到 `v0.6.60`〄17

### 忙等收敛

- 项目源码中的 `time.sleep(...)` 已清除，避免形成 `while True + sleep(...)` 的长期唤醒模式
- app-server 重连、暂停等待17Desktop UI 操作节奏、CLI 旧入口轮询17全屄17睡眠/关机延迟均改丄 `Event.wait(...)` 或已有的 `_interruptible_wait(...)`〄17
- 剩余 `while True` 均为阻塞队列等待、长任务运行主循环或有限重试循环，不应再与固宄 `sleep` 组合成空闲忙等

### 对话增量读取

- 对话刷新后台线程新增按偏移量续读状：
  - 文件正常增长时只读取新增字节〄17
  - 文件切换、截断或单次增长过大时才逄17回尾部读取
  - 后台只保留最迄 `CONVERSATION_RENDER_MAX_EVENTS` 个结构化事件用于 UI 渲染〄17
- 托盘动作处理增加单次 UI 预算限制，避免一次17处理过多队列项拖住 Tk 主线程
- mobile server 新增 `/api/perf`，可查看各模块调用次数17平均17时、最大17时、最近17时和超迄 16ms 预算次数〄17

## 2026-05-24 `bad escape \\U` ޸׷

ΪĿ֪ʶֻ׷ӣԭݡ

### ǰ°汾

- ǰԴڰ汾ƽ `0.6.61`
- ǰ `VERSION` ļΪ `0.6.61`
- ǰ `README.md` зͬ `v0.6.61`

### 쳣޸

- ޸`bad escape \U at position ...`
-  `_mark_plan_done()` ʹ `re.sub(..., f"- [x] {item}")` ʱ`item`  Windows · `C:\Users\...`滻ᱻ水ת͡
- ޸ʽΪ滻 `pat.sub(lambda _m: f"- [x] {item}", ...)`ȷ·еķбܰдء
- ͬ޸λã
  - `longrunner/appserver_runner.py`
  - `longrunner/cli.py`

## 2026-05-24 综合知识沉淀（对评+代码通读追加＄17

以下内容为本轮对项目源码与历史对话的综合沉淀，只追加，不覆盖或改写上文任何已有内容

### 丄、当前版本与产物状

- 当前源码版本：`0.6.61`〄17
- 版本文件：`VERSION = 0.6.61`〄17
- GUI 显示版本：`longrunner/gui.py` 丄 `APP_VERSION = "0.6.61"`〄17
- 朄17新打包产物：
  - `dist\CodexLongRunner.exe`
  - `dist\CodexLongRunner-v0.6.61.exe`
- 已保留历史版本产物（未清理）：`dist\CodexLongRunner-v0.6.48` 臄 `v0.6.60` 等

### 二17产品行为主线（必须保持＄17

- LongRunner 的核心目标是“持续推进用户原始计划，不是只维抄 `plan.md`〄17
- `plan.original.md` 代表用户原始意图，`plan.md` 仅为执行索引，不得替代原计划〄17
- `STEP_DONE` / `NEEDS_USER` 只认单独丄17行精确标记
- `plan.md` 全勾选后必须先做朄17终审计，审计不17过霄17把待办重新追加回 `plan.md`〄17
- “计划完成前完全不打扰17是高优先级策略，除非命中真实阻塄/不可继续条件〄17

### 三1717能与流畅度架构（现行）

- Tk 主线程职责：仅控件状态更新与绘制；重 IO/重解析尽量放后台线程〄17
- 对话刷新链路＄17
  - 后台读取 + 后台渲染
  - 主线程只应用结果
- 对话渲染限制＄17
  - `CONVERSATION_EVENT_TAIL_BYTES = 24000`
  - `CONVERSATION_RENDER_LIMIT_CHARS = 5000`
  - `CONVERSATION_RENDER_MAX_EVENTS = 18`
- 轮询与节流：
  - `CONVERSATION_POLL_MS = 12000`
  - `PROCESS_STATUS_POLL_MS = 5000`
  - 多项目时按项目数量自动1717讄
  - 非运衄/不可见面板进丄17步降预
- 增量更新＄17
  - 文本区尽釄 append delta，避免反处 `delete + insert`〄17
  - 文件读取支持按偏移续读（增长时读新增，截斄/切换时回逄17尾读）1717
- Mobile 控制端：
  - `/api/status` 返回缓存摘要
  - `/api/detailindex=N` 按需单项目详惄
  - `/api/perf` 输出性能统计快照

### 四17已落地的17去忙等”策畄

- 主要等待逻辑已从 `time.sleep(...)` 收敛为：
  - `Event.wait(...)`
  - `_interruptible_wait(...)`
- app-server / UI driver / CLI 的轮询等待支挄 stop/pause 更快响应〄17
- 剩余 `while True` 允许存在于以下场景：
  - 阻塞队列消费
  - 运行主循玄
  - 有1717出条件的重试流程

### 五17启动与恢复流程关键炄

- 启动分阶段：先基硄 UI，再分段启动托盘、restore 轮询、进程状态轮询17mobile server、项目批量加载
- 项目加载采用“先首面板17后批量延迟加载”降低首屏卡顿
- 托盘恢复阶段采用轻量恢复窗口策略，避免恢复瞬间重绘竞争
- 托盘动作轮询已有 UI 预算控制，防止队列积压一次17拖慢主线程〄17

### 六17近两轮关键缺陷与修复结讄

- 缺陷：托盘171717出17点击无反应〄17
  - 结论：菜单项 ID 丄 ctypes 菜单调用签名霄17完整设置〄17
- 缺陷：`bad escape \U at position ...` 导致运行异常〄17
  - 根因：`re.sub` 的替换字符串中包各 Windows 路径（如 `C:\Users\...`）时，`\U` 被当作正则转义
  - 修复：`_mark_plan_done()` 改为函数替换：`pat.sub(lambda _m: ..., ...)`，避免替换串转义解释〄17
  - 同步修复文件＄17
    - `longrunner/appserver_runner.py`
    - `longrunner/cli.py`

### 七17多项目并发下的稳定性规刄

- 默认只让当前活动项目享受高频刷新〄17
- 其他项目优先维护轻量状17与缓存摘要，重内容懒刷新
- “刷新全部17语义应尽量等同“当前面板立即刷斄 + 其他面板标脏待切换再刷新”1717
- 不允许所有面板同时做重解析与大文本重渲染〄17

### 八17运行模式与参数传17链跄

- 三种模式：`background` / `desktop` / `ui`〄17
- 参数链路必须端到端一致：GUI -> `run_loop()` -> `_run_loop_impl()` -> `run_ui_loop()` / runner 实际消费点
- 重点参数：`session_name_mode`、`project_scope`、`network_access`、`outside_scope_conflict`、`fast_mode`、`model`、`effort`〄17
- `fast_mode` 只能作为附加执行参数，不得暗改模型或智能度

### 九17项目边界与高风险操作执行纪律（继续严格遵守＄17

- 默认仅改动本项目根目录：`C:\Users\fengj\Desktop\冯俊达\codex longrunner`〄17
- 未经明确授权，不改动 CRM 项目目录：`C:\Users\fengj\Desktop\冯俊达\律师软件`〄17
- 不做批量删除、17归清理、`git reset --hard`、系统级配置修改〄17
- 对删附/覆盖/不可逆动作，先列路径+动作+风险，再等明确确认

### 十17后续开发优先级建议（供继续迭代时参考）

- 第一优先级：持续压缩 Tk 主线程17时峰，确保交互“无感刷新171717
- 第二优先级：继续完善可观测（轮询、渲染17读取17状态计算）并保持指标可外部读取〄17
- 第三优先级：维持多项目并发的公平节流与懒刷新策略，避免面板数上升后线性变卡
- 第四优先级：严格守住“原始计划优兄 + 朄17终审计兜底17的产品丄17致171717

## 2026-05-25 补充沉淀（稳定/卡顿/停跑定位＄17

以下内容为本轮使用与问题回放后的新增项目知识，只追加在文件末尾，不改写上文任何已有内容

### 1) 当前版本与产牄

- 当前版本＄17.6.69
- VERSION＄17.6.69
- 打包产物＄17
  - dist\\CodexLongRunner.exe
  - dist\\CodexLongRunner-v0.6.69.exe

### 2) 用户侧主要症状（本轮真实反馈＄17

- 计划跑着跑着会停，手动继续一会又停
- 进度慢
- 内存占用不高，但整机“卡卡的”1717
- 弹窗报错常见形：LongRunner stopped [运行异常]，并帄 Permission denied 路径〄17

### 3) 计划“莫名停下17的核心根因分类（按频率/影响排序＄17

1. 日志/对话文件写入袄 Windows 临时占用导致异常中断
   - 典型报错＄17
     - PermissionError: [Errno 13] Permission denied: ...\\.longrunner\\run.log
     - PermissionError: [Errno 13] Permission denied: ...\\.longrunner\\conversation.md
   - 解释：Windows 下文件可能被杄17毒17索引17编辑器、同步盘等短暂占用；如果写入不容错，会把 runner 直接带崩，用户看到17运行异帄/停了”1717

2. 项目边界/外部路径策略触发（从用户视角像17停了）
   - 常见事件：OUTSIDE_SCOPE_BLOCKED / OUTSIDE_SCOPE_DEFERRED / DEFER_USER_UNTIL_END
   - 解释：当前步骤需要修改项目根目录外的目标，但项目边界禁止外部写入时，LongRunner 会按策略暂停或跳过；如果多个步骤都依赖外部路径，会反复卡在同类阻塞

3. Codex 未按协议输出精确标记导致歧义暂停（防无限循环＄17
   - 常见事件：AMBIGUOUS_LIMIT / AMBIGUOUS（缺少单独一衄 STEP_DONE 戄 NEEDS_USER＄17
   - 解释：LongRunner 为避免高频无意义重复发，会在连续多轮无标记时暂停〄17

### 4) “内存不高但电脑卡17的主要嫌疑

- 高频刷盘：app-server stderr 逐行冄 
un.log 会17成持续磁盘 IO 与调度抖动，体感卡顿但内存不丄17定高〄17
- 多项目轮询叠加：运行项目数多时，状17刷新17对话尾部读取17进程扫描等会叠加放大卡顿（本项目已做大量降预/后台化，但刷盘仍是关键因子）〄17

### 5) 0.6.69 针对本轮问题的关键修复（必须记住＄17

- longrunner/appserver_runner.py：_write_log() 写入改为“失败不抛出 + 短重评 + fallback 日志”，避免仅因 
un.log 暂时占用就把任务打断〄17
- longrunner/appserver_runner.py：_write_conversation_event() 同样容错，conversation.md 暂时占用时不会杀任务，最多记彄 ...WRITE_SKIPPED〄17
- longrunner/appserver_runner.py：_read_stderr() 增加节流：重要错误即时记录；普 stderr 改为抽样并统讄 suppressed，降低刷盘与卡顿〄17
- longrunner/gui.py：错误分类补“日志写入失败，避免丄17律显示17运行异常171717
- longrunner/gui.py：增劄 RunnerState.last_status，把“为仄17么停/暂停/停止”的短原因保留在 UI 和手机摘要里，减少用户盲猜

### 6) 现场排查 SOP（以后用户再说17停亄/慄/卡17先看这里）

1. 先看项目日志＄17<项目栄>\\tools\\codex-longrunner\\.longrunner\\run.log
   - 如果存在 
un.fallback.log，也丄17起看〄17
2. 若出玄 Permission denied＄17
   - 优先判断是否正在使用 >= .6.69；否则升级
   - 同时排查文件占用源：杄17毄/同步盄/编辑器实时预规/索引〄17
3. 若出玄 OUTSIDE_SCOPE_*＄17
   - 这是策略触发不是崩溃：要么调整项目边界为允许外部写入，要么把外部依赖移回项目根内，或拆出可在项目内完成的子任务
4. 若出玄 AMBIGUOUS_LIMIT＄17
   - 说明模型没有按协议输凄 STEP_DONE/NEEDS_USER，需要检柄 prompt 约束或把计划项写得更可执行17更可验收

### 7) 安全边界（必须长期遵守）

- 默认只允许改动本项目根目录：C:\\Users\\fengj\\Desktop\\冯俊达\\codex longrunner〄17
- 禁止批量删除/递归清理；删除任何文件必须先逐项列出路径并等待确认
- 未经明确授权，不改动 C:\\Users\\fengj\\Desktop\\冯俊达\\律师软件 及其它项目内容
## ׷ӣĿ֪ʶԶ׷ӣļݣ

> ˵Ϊ׷ݣڳڶ Codex LongRunner ʵ֪ʶʹԼдɾԭ `AGENTS.md` κݡ

ʱ䣺2026-05-28 11:03:50

### 1) ǰܹ

- Qt ° UI ڣ`qt_entry.py`PySide6 + qfluentwidgetsڸִĽ桢Ŀ
- Tk ɰ UI`longrunner/gui.py`Tkinter/ttkԱҪΪ/ˡ
- ̨ runner`longrunner/appserver_runner.py`ͨ `codex.exe app-server --listen stdio://`  CodexʺϹһ
- Windows UI  runner`longrunner/desktop_ui_runner.py`˲棬/ʧ/ռУ
- ֻƣ`longrunner/mobile_server.py` token ҳ
- PyInstaller spec`CodexLongRunner-qt.spec``dist/CodexLongRunner.exe`

### 2) ƻִԭ򣨱ƽ

- ִ߼ `plan.md` һδѡ**һһ** CodexɺҪ󵥶 `STEP_DONE`
- `plan.original.md` ûԭʼƻȨ`plan.md` ִֻе

### 3) ƣFinal audit

-  `plan.md` ûδѡʱơ
-  prompt ѵΪ**Ӵ̶ȡƻļ˶**ٰ `plan.original.md`  excerpt ֱճԻһιıʧ/
- ʧܣ `PLAN_AUDIT_INCOMPLETE` µ `- [ ]` ׷ӻ `plan.md` ܣԭִ嵥

### 4) Ի¼־ְ룩

- `run.log`־/ݣļΪӦռԻչʾ
- Ի¼ UI չʾ LongRunner  Codex Ľ¼prompt/assistant/status/context/thread ȣ
- Իļ飺¶Ի/ֵתԶļʱ/ţڹա

### 5) ֵתĽӽֵʱ¿Ի

- Runner  token usageﵽֵĬ 75%Զ׷Ŀ֪ʶĿ `AGENTS.md`ֻ׷ӣ ½ԻִС
- ת԰ `plan.md` һδƽ

### 6) ¡ͣˡĸ޸

- Լͣˡ־ͣ reopen ִ; app-server رա
-  Windows ܽ˯/ߣ `codex.exe app-server`  stdio ͨϿӽ˳run 
- ޸ӡڼֹϵͳ˯ߡWindows `SetThreadExecutionState`Ӱ̨УĿٰȫɺִ˯/ػ
- ʵ֣`longrunner/power.py`SleepBlockerQt Ŀṩ `Prevent sleep while running`ĬϽ鿪

### 7) Qt UI ע

- qfluentwidgets 汾ϴ
  - ͼöٿȱʧ `safe_icon()` ױ exe 
  - ؼ API ܲһ£ TabBar ĳЩڣǰҪݴ
- ָsplitterĿб/顢·Ӧק־û档

### 8) ֤

- ﷨齨飺
  - `python -m py_compile qt_entry.py longrunner/appserver_runner.py longrunner/desktop_ui_runner.py longrunner/mobile_server.py longrunner/power.py`
- `dist/CodexLongRunner.exe`
-  exe һ/Ȳ `qt.log`UI 쳣ӦĿ `run.log`runner/app-server 쳣



---

# ?????????????2026-05-28?

> ????????????????????????????????/?? EXE/??????

## 1) ?????????????????????

- ???????????`C:\Users\fengj\Desktop\???\codex longrunner`
- ????????`codex/qt-modern`
- ??????????????`dist\CodexLongRunner.exe`?????? Qt ????

## 2) Qt ??????PySide6 + QFluentWidgets?????

- Qt UI ???`qt_entry.py`
- Qt ?? spec?`CodexLongRunner-qt.spec`
- Qt ?????`scripts\build_qt.ps1`
- ?????`config\config.json`?`QFluentWidgets` ???/???/ThemeMode?

## 3) ??????/???????????

- ??/?????????????? `Downloads`?`release`??? `dist` ????
- ?? Qt spec ??????????/???????????????
- ????????????????? `dist_qt`?????????? `dist\CodexLongRunner.exe`?????????????

## 4) ????????????????????

- ?? Qt ???????
  - `\.\.venv312\Scripts\python.exe -m PyInstaller -y \.\CodexLongRunner-qt.spec --distpath dist_qt --workpath build\CodexLongRunner-qt2`
- ?????????????? exe??
  - ???`dist\CodexLongRunner.exe` ? `dist\CodexLongRunner.exe.bak-???`
  - ???`dist_qt\CodexLongRunner.exe` ? `dist\CodexLongRunner.exe`

## 5) ?????????????????

- LongRunner ?????`C:\Users\fengj\AppData\Roaming\CodexLongRunner\settings.json`
  - ??????????? settings ?????? `Project2(dist)`??????????????? exe ?????
- Codex Desktop ?????? exporter/????`C:\Users\fengj\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\Local\Codex\Logs`

## 6) ??/????????????

- ????????????????????/???? app-server stdio ?????????
- ????????????????Windows `SetThreadExecutionState`????????????????????/?????
- ?????`longrunner\power.py`

## 7) ????????????????

- Qt ???`codex/qt-modern`
- ?????`https://github.com/fengjunda888/codex-longrunner-windows-private`
- ?????
  - ???merge?= ? `codex/qt-modern` ??????????????????
  - ??????????????????


---

# ??????????????2026-05-28?

> ??????????????????????????????????????????????

## ?????????

- ?????Codex LongRunner?Windows ?????
- ???????????????? Codex Desktop ?????????????????????????????????????
- ?????`plan.original.md` ????????????`plan.md` ????????????

## ????????????????????

- ????????`C:\Users\fengj\Desktop\???\codex longrunner`
- ???????`codex/qt-modern-clean`
- ?????????`dist\CodexLongRunner.exe`????? Qt ????

## ????????????/?????????

- ????/?? EXE ???????????? `Downloads`?`release`?????? `dist`??
- Qt ?? spec ??????????????/??????????
- ???????? + ???? + ?????????????/??????? git?

## ??Qt ?????PySide6 + QFluentWidgets?????

- Qt UI ???`qt_entry.py`
- Qt ?? spec?`CodexLongRunner-qt.spec`
- Qt ?????`scripts\build_qt.ps1`
- ?????`config\config.json`?`QFluentWidgets` ??/???/ThemeMode?

## ????????????????

- LongRunner ?????`C:\Users\fengj\AppData\Roaming\CodexLongRunner\settings.json`
  - ???UI ????? settings ????????????????? exe ??????
- Codex Desktop ?????`C:\Users\fengj\AppData\Local\Packages\OpenAI.Codex_2p2nqsd0c76g0\LocalCache\Local\Codex\Logs`

## ????/????????????

- ?????????????? app-server/stdio ?????????
- ??????????????Windows `SetThreadExecutionState`??????????????????????/?????
- ?????`longrunner\power.py`

## ????????????????

- ?? Qt ?????????????
  - `\.\.venv312\Scripts\python.exe -m PyInstaller -y \.\CodexLongRunner-qt.spec --distpath dist_qt --workpath build\CodexLongRunner-qt2`
- ????????????????????
  - ???`dist\CodexLongRunner.exe` ? `dist\CodexLongRunner.exe.bak-???`
  - ???`dist_qt\CodexLongRunner.exe` ? `dist\CodexLongRunner.exe`

## ??Git ??/?????Codex UI ???????

- `.venv312/`?`build/`?`dist/`?`dist_qt/`?`release/` ???????/?????????? git?
- Codex UI ?????????????????? `.gitignore` + ?????????????????????
- ???????`codex/qt-modern-clean` ?????????????????????

---

# 2026-05-29 运行稳定性与可诊断性硬化追加（只追加，不改写上文）

> 目标：尽量杜绝“莫名其妙停止/点一下就停/看起来卡住但没有原因”，并把任何异常都变成**可定位**（有日志、有 traceback、有退出码含义、有门禁防回归）。

## 一、入口与 UI 规则（现行）

- **Qt 版作为唯一入口**：`qt_entry.py` 继续是默认入口与默认打包目标。
- **Tk 源码保留但不暴露/不默认使用**：`longrunner/gui.py`（Tk）仍保留在仓库中，但不会被按钮/打包入口触发；仅在显式选择 Tk 构建/入口时才会使用。

## 二、曾出现的“点 Run 秒停”根因与防回归

- 根因：Qt 入口曾向 `longrunner.appserver_runner.run_loop()` 传入了已不存在/不接受的关键字参数（典型为 `conversation_dir=`），导致 `TypeError: unexpected keyword argument ...`，表现为点击 Run 立刻停止。
- 防回归措施：
  - runner 入口（`run_loop` / `run_ui_loop`）增加 `**unexpected_kwargs` 兼容兜底：遇到未知参数不会 TypeError 秒崩，而是写 `run.log` + 写对话事件 `NEEDS_USER`，并用非 0 返回码退出。
  - 新增/集成离线门禁：`scripts/validate-runner-interfaces.ps1` + `scripts/selftest_offline.py` + `scripts/smoke-offline.ps1`，用于在打包/自检阶段提前发现“调用参数与函数签名漂移”。

## 三、日志体系与排障路径（现行）

- **Qt 侧日志**：`qt.log`（位置：`%APPDATA%\\CodexLongRunner\\qt.log`，用于记录 Qt UI 侧吞异常、托盘、回调、渲染失败等）。
- **Tk 侧日志**：`gui.log`（位置：`%APPDATA%\\CodexLongRunner\\gui.log`，即使 Tk 不作为入口也保持可诊断，避免源码黑洞）。
- **每项目 runner 日志**：`run.log`（位于项目 `.longrunner\\logs\\run.log` 目录树下；Qt UI 状态栏/退出状态会提示该路径）。
- 关键原则：高频路径使用**节流（throttle）**写日志，避免刷爆日志导致卡顿；关键异常点尽量写入 traceback（`_qt_log_exc` / `traceback.format_exc()`）。

## 四、线程/后台任务“静默失败”处理规则（现行）

- Qt runner 线程：
  - runner 线程退出会写 `RUNNER_THREAD_EXIT` 到 `qt.log`，避免线程悄悄结束无痕。
  - 多处托盘/关闭回调/通知失败已从仅写常量字符串升级为带 traceback 的 `_qt_log_exc(...)`，便于定位“点击无反应/托盘无提示”等问题。
- app-server stdout/stderr 线程：
  - `_read_stdout` / `_read_stderr` 增加顶层 `BaseException` 捕获，线程崩溃会写完整 traceback 到 `run.log`，并 best-effort 向队列写入内部事件以避免主循环无限等待。
  - 关闭 app-server 进程时（terminate/kill/wait/taskkill）失败会写入更完整的异常细节到 `run.log`，避免只有一句 “failed”。
- Windows UI driver 模式（`longrunner/desktop_ui_runner.py`）：
  - rollout（`.codex/sessions/*.jsonl`）扫描/读取/解析失败增加节流 warning 写入 `run.log`。
  - “长时间无输出”会写节流 warning（active rollout path/startSize 等上下文），避免表现为“像停了”但 `run.log` 没线索。
- Tk（`longrunner/gui.py`）：
  - 对话/计划尾读、事件解析、增量读取失败等路径补齐节流日志与丢弃计数（`dropped/kept`），避免 UI 显示空白但原因被吞掉。

## 五、离线自检/门禁（建议保持为必跑）

- `scripts/smoke-offline.ps1`：离线冒烟门禁（接口校验、已知脚枪 grep、禁止关键模块 `except/pass`、禁止 Qt 状态误导等）。
- `scripts/selftest_offline.py`：Python 侧自检（AST/inspect 强约束 runner 入口兼容策略、禁止特定 footgun 参数等）。
- `scripts/validate-runner-interfaces.ps1`：检查 Qt/Tk 调用 runner 的关键字参数与 runner 函数签名一致性；不一致直接失败。

## 六、Mobile server（补充）

- `longrunner/mobile_server.py` 的 LAN IP 探测为 best-effort，但已加入 30 秒节流 warning（写到 `stderr`），避免 IP 探测异常完全无痕。


---

# 2026-05-29 运行稳定性与可诊断性硬化追加（只追加）

> 目标：最大限度降低“点一下就停 / 运行途中莫名其妙停止 / 停了但没原因”的概率；即使发生异常，也必须能在日志中快速定位根因，避免静默失败。

## 一、入口与 UI 选择（必须保持）

- Qt 版作为唯一入口（Tk 源码保留但不暴露/不作为按钮入口/不作为打包入口触发）。
- Tk 相关代码不删，但默认构建与发布以 Qt 为准；Tk 仅在显式参数/显式 spec 下构建。

## 二、曾经出现的“点 Run 秒停”根因与防回归措施

- 根因：Qt 入口曾向 `longrunner.appserver_runner.run_loop()` 传入未支持的关键字参数（典型是 `conversation_dir=`），触发 `TypeError: unexpected keyword argument`，表现为“点 Run 直接停”。
- 防回归（离线门禁 + 运行时兜底双保险）：
  - `scripts/validate-runner-interfaces.ps1`：静态校验 Qt/Tk 调用 `run_loop` / `run_ui_loop` 的关键字参数集合必须与函数签名一致，不一致则失败。
  - `scripts/selftest_offline.py`：Python 级自检（AST/inspect）约束 runner entrypoints 的兼容性要求（例如必须接收 `**unexpected_kwargs` 且放在签名末尾）。
  - runner 运行时兜底：`run_loop()` / `run_ui_loop()` 接收未知 kwarg 时不再直接崩溃，而是写 `run.log` + 写 `NEEDS_USER` 事件并返回非 0 rc（用于让 UI 显示“Exited N”并给出日志路径）。

## 三、日志与“停止原因可见”策略（必须保持）

- 任何 `except Exception:` 禁止“静默吞掉导致界面还能跑但功能悄悄失效”：
  - Qt：关键线程/托盘/关闭回调/设置读写等异常写入 `qt.log`，并尽量带 traceback（`_qt_log_exc`）；高频点采用节流 warning（`_qt_warn_*_throttled`）避免刷爆日志。
  - Tk：关键 after 回调、后台线程 apply 调度失败、对话/计划尾读与事件解析失败写入 `gui.log`，并节流（避免卡顿与刷屏）。
  - runner：顶层与关键后台线程（app-server stdout/stderr reader）异常写入 `run.log`，并在必要时投递内部队列事件避免主循环无限等待。
- UI 不允许“无条件 Finished”：
  - Qt UI 必须区分 `Finished`（rc=0）与 `Exited N / Crash`（rc!=0），并在状态文案中提示 `qt.log` 与项目 `run.log` 的路径线索。

## 四、UI driver（Windows UI 驱动模式）“假停/无输出”的诊断补强

- `longrunner/desktop_ui_runner.py` 增强了 rollout/jsonl 读取链路的节流日志：
  - 扫描 `.codex/sessions` 失败、rollout 读文件失败、JSON 解析错误计数、长时间无输出等情况会写入项目 `run.log`（节流），避免 UI driver 模式表现为“卡住/停了”但无原因。
- token 估算读取失败（state sqlite）为 best-effort：不影响运行，但会在项目 `run.log` 留节流 warning 线索。

## 五、移动端控制（MobileControlServer）补充

- LAN IP 探测为 best-effort：失败不影响主流程，但会节流输出 warning（避免“地址异常/打不开但无迹可循”）。

## 六、离线门禁/自检脚本（建议打包前必跑）

- `scripts/smoke-offline.ps1`：快速离线冒烟（接口校验、已知 footgun、关键静默吞异常模式、防误导状态文案）。
- `scripts/validate-runner-interfaces.ps1`：入口参数与 runner 签名一致性校验。
- `scripts/selftest_offline.py`：Python 自检（签名/兼容性约束与已知危险调用模式）。

## 七、排查“停了/卡了”的优先日志顺序（建议）

1. Qt：`%APPDATA%\\CodexLongRunner\\qt.log`
2. 项目：项目根目录下 LongRunner 日志目录中的 `run.log`（UI 状态文案会给路径提示）
3. Tk（如有人手工运行 Tk）：`%APPDATA%\\CodexLongRunner\\gui.log`

## 八、当前版本信息（以源码为准）

- `VERSION` 当前为：`0.6.75`

---

# 2026-05-29 AGENTS 维护说明（只追加）

- 说明：本文件在 2026-05-29 的“运行稳定性与可诊断性硬化追加”内容出现过重复粘贴；为避免误解，后续若再次遇到同名标题重复，请以**最后一次出现**的同名标题内容为准。

---

# 2026-05-29 项目知识沉淀（追加补全，勿改旧内容）

> 目标：最大限度降低“启动秒退/静默失败/不可诊断/不可复现”的概率；即使出错，也必须留下足够线索（日志 + 退出码 + 自测门禁）。

## 1) 项目入口与构建现状（以源码为准）

- Tk 入口：`gui_entry.py`（保留；支持 `--selftest`）
- Qt 入口：`qt_entry.py`（当前主推；支持 `--selftest`）
- 打包脚本：`scripts/build-exe.ps1`
- 离线门禁：`scripts/smoke-offline.ps1`
- 离线自测（Python）：`scripts/selftest_offline.py`
- AST 语法检查（不写 pyc）：`scripts/syntax_offline.py`
- 依赖冻结：`requirements-qt.txt`，更新脚本：`scripts/freeze-qt-requirements.ps1`
- GitHub CI（离线门禁）：`.github/workflows/offline-smoke.yml`

## 2) “以后不出错”的工程化定义（可验证的部分）

绝对“0 错误”不可保证，但可以把风险变成可验证门禁：

- 打包前：离线门禁必须通过（接口、关键字符串、语法、导入自检）。
- 打包后：EXE 必须能运行 `--selftest` 且返回码为 0。
- 运行中：任何致命异常必须能从日志定位（不允许吞异常导致“看起来还在跑但功能坏了”）。

## 3) 自测（Selftest）约定

### Qt 自测（`qt_entry.py --selftest`）

- 目的：验证 Qt 运行时依赖真实可用，并尽早暴露 PyInstaller 缺隐式依赖的问题。
- 覆盖点：
  - 强制导入 `qfluentwidgets.common.image_utils`（该模块会在 import 时引入 `numpy/scipy` 等依赖，能快速发现缺包/漏打包）。
  - 额外导入 `longrunner.appserver_runner/desktop_ui_runner/gui/mobile_server`，捕获“改名/漏导入”类启动即崩问题。
  - 基础路径可用性：`default_settings_path()` 不应抛异常。

### Tk 自测（`gui_entry.py --selftest`）

- 目的：不启动 UI，只做关键模块导入自检，确保 Tk 版本至少不会在入口阶段秒退。
- 覆盖点：导入 `tkinter` 与 `longrunner.appserver_runner/desktop_ui_runner/gui/mobile_server`。

## 4) 日志与“可诊断性”约定（路径固定，便于让用户上传）

### Qt 侧日志

- `%APPDATA%\\CodexLongRunner\\qt.log`
- 用途：
  - Qt 入口依赖缺失（PySide6/qfluentwidgets）时必须写入并以非 0 退出。
  - 未捕获异常（主线程/子线程）必须写入 traceback。
  - `faulthandler` 启用后，底层 fatal（例如崩溃）尽量留下 traceback。

### Tk 入口日志

- `%APPDATA%\\CodexLongRunner\\gui_entry.log`
- 用途：`gui_entry.py` 入口未捕获异常与自测结果记录（`SELFTEST_OK`）。

### Tk UI 侧 fatal 日志

- `%APPDATA%\\CodexLongRunner\\tk.log`
- 用途：`longrunner/gui.py` 启用 `faulthandler` 后，尽量为 Tk UI 的底层 fatal 留下线索。

### 项目运行日志（每个项目/每次运行的核心线索）

- `run.log`（通常位于项目根目录的 `tools\\codex-longrunner\\.longrunner\\run.log`；UI 状态文案会提示具体路径）
- 用途：runner/app-server/UI driver 的执行链路、错误分类、重试与暂停原因。

## 5) 打包脚本关键约束（`scripts/build-exe.ps1`）

- 默认会在构建完成后对“版本号 EXE”执行 `--selftest`，失败则构建失败（可快速拦截坏包）。
- 为避免 Windows 文件锁导致 dist 覆盖失败：先输出到 `build\\dist_qt-staging` 再复制到 `dist_qt` / `dist`。
- 离线自测执行时设置 `PYTHONDONTWRITEBYTECODE=1`，避免 `.pyc` 写入导致的权限/锁问题误报。
- 会提示是否存在正在运行的 `CodexLongRunner*.exe` 进程（这类情况很容易导致覆盖失败或用户误以为“更新没生效”）。

## 6) 离线门禁（`scripts/smoke-offline.ps1`）包含的硬性检查点

- runner 接口一致性校验（validate-runner-interfaces）。
- 禁止出现已知“秒退 footgun”字符串（例如 `conversation_dir=`）。
- 禁止关键模块出现 `except Exception: pass` 静默吞异常。
- 必须包含 Qt/Tk 的 `--selftest` 标记与 `SELFTEST_OK` 约定。
- AST 语法解析全仓 `.py`（不写 pyc）。
- 运行 `scripts/selftest_offline.py` 进行导入/签名自检。

## 7) 依赖冻结与可复现构建

- `requirements-qt.txt`：用于记录 Qt 打包运行时依赖，减少“本机能跑、别人不能跑”。
- `scripts/freeze-qt-requirements.ps1`：从 `.venv312` 的 `pip freeze` 生成/更新冻结文件（只在需要时执行）。

## 8) 实操建议（给后续维护者）

- 改动 runner 函数签名、入口参数、跨模块抽函数后：先跑 `scripts/smoke-offline.ps1` 再打包。
- 打包后：先跑 EXE `--selftest` 再交付给用户。
- 用户反馈“秒退/卡住/没输出”时：优先让用户提供 `qt.log` / `tk.log` / `gui_entry.log` + 该项目的 `run.log`。
