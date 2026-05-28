## 追加：本轮项目知识（自动追加，勿改既有内容）

> 说明：以下为追加内容，用于沉淀近期对 Codex LongRunner 的实现知识与使用约束；不改写、删除原有 `AGENTS.md` 任何内容。

更新时间：{{TIMESTAMP}}

### 1) 当前架构与入口

- Qt 新版 UI 入口：`qt_entry.py`（PySide6 + qfluentwidgets），用于更现代的界面、托盘与多项目管理。
- Tk 旧版 UI：`longrunner/gui.py`（Tkinter/ttk），仍保留但主要作为兼容/回退。
- 后台 runner：`longrunner/appserver_runner.py`（通过 `codex.exe app-server --listen stdio://` 驱动 Codex，适合挂机）。
- Windows UI 驱动 runner：`longrunner/desktop_ui_runner.py`（更像真人操作桌面，但锁屏/失焦/占用输入会更敏感）。
- 手机控制：`longrunner/mobile_server.py`（局域网 token 网页）。
- 打包：PyInstaller，常用 spec：`CodexLongRunner-qt.spec`，产物：`dist/CodexLongRunner.exe`。

### 2) 计划执行原则（必须逐项推进）

- 执行逻辑：从 `plan.md` 找下一条未勾选项，**一项一项**发给 Codex；完成后要求其最后单独输出 `STEP_DONE`。
- `plan.original.md` 是用户原始计划（权威、不可弱化）；`plan.md` 只是执行导航索引。

### 3) 最终审计（Final audit）策略

- 触发条件：当 `plan.md` 没有未勾选项时进入最终审计。
- 审计 prompt 已调整为：**从磁盘读取计划文件逐项核对**，不再把 `plan.original.md` 大段内容 excerpt 直接粘贴到对话里（避免一次性喂入巨量文本造成失败/噪声）。
- 审计失败：输出 `PLAN_AUDIT_INCOMPLETE` 并提炼新的 `- [ ]` 待办追加回 `plan.md` 后继续跑；避免把整段审计原文塞回执行清单。

### 4) 对话记录与日志（职责分离）

- `run.log`：运行日志（排障/回溯），以文件为主，不应挤占对话展示区域。
- 对话记录：用于 UI 展示 LongRunner 与 Codex 的交互事件（prompt/assistant/status/context/thread 等）。
- 对话文件建议：按“新对话/阈值轮转”自动分文件（时间戳/序号），便于管理与回收。

### 5) 阈值轮转（上下文接近阈值时新开对话继续）

- Runner 会监听 token usage；达到阈值（默认 75%）会自动：追加项目知识到项目 `AGENTS.md`（只能追加）→ 新建对话继续执行。
- 轮转后仍按 `plan.md` 下一条未完成项逐项推进。

### 6) 锁屏导致“运行停了”的根因与修复方向

- 现象：锁屏后看似软件“自己停了”，日志可能停在最终审计 reopen 或执行中途，随后出现 app-server 关闭。
- 根因：锁屏后 Windows 可能进入睡眠/休眠，导致 `codex.exe app-server` 的 stdio 通道断开或子进程退出，run 被动结束。
- 修复：增加“运行期间阻止系统睡眠”的能力（Windows `SetThreadExecutionState`），让锁屏不影响后台运行；项目结束后再按“全局完成后动作”执行睡眠/关机。
- 相关实现：`longrunner/power.py`（SleepBlocker）；Qt 项目设置提供 `Prevent sleep while running`（默认建议开启）。

### 7) Qt UI 兼容性注意点

- qfluentwidgets 版本差异较大：
  - 图标枚举可能缺失，需 `safe_icon()` 兜底避免 exe 启动崩溃。
  - 控件 API 可能不一致（例如 TabBar 某些方法不存在），调用前要避免或做兼容处理。
- 分隔条（splitter）：项目列表/详情、详情上下分区应可拖拽调整比例，并持久化保存。

### 8) 打包与验证建议

- 语法检查建议：
  - `python -m py_compile qt_entry.py longrunner/appserver_runner.py longrunner/desktop_ui_runner.py longrunner/mobile_server.py longrunner/power.py`
- 打包产物：`dist/CodexLongRunner.exe`
- 若 exe “一闪而过/启动崩溃”：优先查 `qt.log`（UI 异常）与对应项目 `run.log`（runner/app-server 异常）。

