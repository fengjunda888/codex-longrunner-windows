# Codex LongRunner

`Codex LongRunner` 是目前我认为最适合处理 Codex 长任务、复杂项目、多项目并行自动推进的 Windows 桌面软件之一。它不是简单地“自动点继续”，也不是把所有内容硬塞进同一个对话里反复压缩上下文，而是围绕“长任务交接、外置记忆、多对话轮转、多项目后台执行”重新设计的一套工作流。

它和普通自动继续工具最大的区别是：`Codex LongRunner` 会让 Codex 在需要时把项目知识追加保存到项目根目录的 `AGENTS.md`，再开启新的对话继续工作。这样可以避免一个对话越跑越长、上下文被反复压缩、响应变慢、token 消耗变高、模型逐渐忘记前面细节的问题。

简单说，它适合让 Codex 像一个能长期工作的工程助手一样，独立推进几个小时的项目；你可以选择完全不打扰，也可以让它只在 `AGENTS.md` 规定的高风险动作前停下来等你确认。

## 核心优势

- **长任务更稳**：不是无脑堆同一个聊天上下文，而是支持旧对话总结、新对话接力。
- **记忆外置**：自动把新学到的项目知识追加到 `AGENTS.md`，相当于给项目建立长期记忆。
- **多项目并行**：每个项目可以有独立计划、独立对话名、独立模型、独立智能度。
- **原始计划对齐**：软件会保存原始计划，并让 Codex 每轮对照原文执行，避免拆分清单偏离你的真实意图。
- **等同直接发给 Codex**：你贴进 LongRunner 的计划必须被当成完整 Codex 任务执行，执行清单只负责导航，不负责缩小范围。
- **细项验收优先**：主计划项勾选不等于完成；交付、真机、联调、APK、验收等细项必须逐项完成或回写待办。
- **后台执行**：可以不打开 Codex Desktop 对话框，在 LongRunner 里查看对话输出、当前步骤、上下文占用率。
- **手机控制**：桌面端启动后会提供带 token 的手机控制台地址，可在同一局域网内用手机运行、暂停、继续、停止项目。
- **简洁模式**：默认隐藏高级配置，保留常用运行控制和对话输出；需要时再展开完整设置。
- **少打扰模式**：可以选择计划完成前完全不打扰，或只在高风险动作、权限问题、外部依赖时暂停。
- **不影响手工使用**：LongRunner 后台跑项目时，你仍然可以自己手动使用 Codex 做其他项目。
- **可控边界**：支持设置项目外文件只读、可读可改、禁止读取改动，并可选择是否允许联网请求。
- **记录可导出**：对话记录可保存、打开，并一键导出为 `MD` 或 `TXT`。

## 为什么不一样

很多“自动继续”工具只是不断往同一个对话里塞提示词。短任务可以，长任务会逐渐出现几个问题：

1. 同一对话上下文越来越大，响应变慢。
2. 上下文反复压缩后，模型更容易丢失关键细节。
3. token 消耗变高，但有效记忆反而变差。
4. 长时间执行后，很难知道每一步到底做了什么。

`Codex LongRunner` 的核心流程是：

1. 按计划推进当前项目。
2. 同时保存原始计划和执行清单，执行时以原始计划为准。
3. 检测上下文占用率。
4. 在达到阈值前，把新学到的项目知识追加到 `AGENTS.md`。
5. 新建干净对话继续执行。
6. 在清单全部勾选后执行最终审计；发现残留问题会自动追加回计划继续处理。
7. 在 LongRunner 里保留对话输出和执行记录。

这让它更适合真正的多小时项目执行，而不是只做一次性的短提示自动续写。

## 当前发布形式

当前仓库优先发布 Windows 安装包 / 打包版本。  
如果某个 Release 暂时只包含安装包、不包含完整源码，这是当前发布策略的一部分。

## 使用前要求

目标 Windows 电脑需要已经安装并登录：

- `Codex Desktop`
- 可用的 `codex` CLI
- PowerShell 里可以直接运行 `codex`

先检查：

```powershell
codex --version
```

如果 PowerShell 不能输出版本号，`Codex LongRunner` 就无法正常驱动 Codex。

## Quick Start

1. Install and open `Codex LongRunner`.
2. Select a project root.
3. Make sure the project has a root `AGENTS.md`.
4. Paste a plan directly into the plan box, or point to `plan.md`.
5. Choose conversation name, model, effort level, and context threshold.
6. Click `运行`.

## Build (Packaging)

This repository keeps the legacy Tk UI source for compatibility, but the default release build targets the Qt UI (`qt_entry.py`).

Recommended preflight (offline; no network required):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-offline.ps1 -ProjectRoot .
```

Optional runtime preflight (verifies Qt deps like `numpy/scipy` used by qfluentwidgets utilities):

```powershell
.\dist\CodexLongRunner.exe --selftest
```

### Build Qt (Default)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build-exe.ps1 -UI qt -ProjectRoot .
```

Outputs:

- `dist_qt\CodexLongRunner.exe` (staging output)
- `dist\CodexLongRunner-v<version>.exe` (versioned copy)

If `dist\CodexLongRunner.exe` is currently running, the build will warn and skip overwriting it; close the app and re-run to update the main EXE.

### Build Tk (Legacy, Explicit)

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build-exe.ps1 -UI tk -ProjectRoot .
```

## Best Use Case

`Codex LongRunner` is especially useful when you want:

- a project to keep moving for several hours
- multiple projects to run independently
- the software to disturb you as little as possible
- interruptions only when `AGENTS.md` rules require them
- Codex automation running in the background while you still do your own manual Codex work

## Plan Input

You can paste:

- a Markdown checklist
- a freeform implementation plan
- a spec / task description in plain language

The app saves your original plan next to the execution checklist, then asks Codex to treat the original plan as authoritative, as if you pasted the whole plan directly into Codex. When the checklist is fully checked, LongRunner performs a final audit before declaring the run complete.
The generated checklist keeps numbered and child items from the original plan so a checked parent item cannot hide unfinished delivery or verification work.

Recommended size:

- under `200,000` characters

Very large plans increase startup latency and token usage.

## How It Works

For each active project, the app:

1. reads the project root `AGENTS.md`
2. appends newly learned project knowledge to `AGENTS.md` when needed
3. sends the next focused instruction to Codex
4. waits for the turn to finish
5. continues automatically unless the run is paused or stopped
6. opens a new conversation when context usage reaches the configured threshold

The old conversation is not reused after rotation.  
This reduces excessive context compression, slows memory drift, and keeps logs cleaner.

The result is closer to a real handoff workflow:

- the old conversation finishes its useful work
- project knowledge is written outward into `AGENTS.md`
- the next conversation starts with a cleaner window
- the long project continues without depending on one bloated thread

## Conversation Records

The app supports:

- built-in conversation output view
- separate window view
- one-click open of raw conversation record
- export to `MD`
- export to `TXT`
- custom save path for `conversation.md`

## Important Behavior

- Changing model or effort during a running turn does not change the active turn immediately
- The app can be configured to avoid disturbing you before the whole plan is complete
- If `AGENTS.md` requires confirmation for risky actions, those rules still win
- If network requests are disabled, LongRunner instructs Codex to stop with `NEEDS_USER` instead of using live web/network access
- `Pause takeover` waits for the current turn to finish, then stops auto-continuation
- `Continue` resumes a paused run
- `Stop run` stops after the current turn finishes
- Deleting a project in the UI only moves the tab into the app recycle bin; it does not delete the disk project

## Scope and Safety

This tool can drive real code changes through Codex.  
You should use clear project rules in `AGENTS.md`, especially for:

- deletion rules
- deployment restrictions
- server changes
- confirmation requirements

## Recommended GitHub Release Assets

If you publish installer-only releases, use names like:

- `CodexLongRunner-Setup-v0.6.73.exe`
- `CodexLongRunner-v0.6.73.zip`

## Support

When reporting problems, attach:

- a screenshot
- the run log (project `run.log`)
- the Qt UI log (`%APPDATA%\\CodexLongRunner\\qt.log`)
- the Tk entry log (`%APPDATA%\\CodexLongRunner\\gui_entry.log`) if applicable
- the Tk UI log (`%APPDATA%\\CodexLongRunner\\tk.log`) if applicable
- the conversation record if relevant

Contact:

- Email: `xiaojuner_2005@foxmail.com`
- WeChat: `F2280417825`
