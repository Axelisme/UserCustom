---
name: engineering-habits
description: 用户的通用工程与操作偏好：改动前查读取方与产生方、先读源码、竞态查架构、测试不靠计时、用户文档写会发生什么、bug 当场修、装工具、配额重试、独立 session 用 pi 或 agy、不用 Claude（除非用户要求；Claude subagent 最多 3 个）、session 失去存在理由就回收
metadata:
  node_type: memory
  type: feedback
  originSessionId: 880478c2-78ea-4b1f-b6c7-7ebcf7e8356a
  modified: 2026-11-20T16:22:46.750Z
---

用户在 2026-09 至 2026-10 多次纠正后的偏好，2026-10-26 合并。

**工程习惯。**
- 改一个通道（消息、字段、argv、文件格式）之前，grep 整个 repo 列出所有读取方和产生方（谁写入、谁会走到这条路径），验收至少跑一个真实的产生方，不只用合成案例。大量测试同因失败是生产代码的线索，不是测试噪音。
- 行为不一致时，先读依赖源码推出原因，再考虑设计观测手段。
- 竞态是架构不良的症状。同一 owner 第二次出现竞态类问题时，停止打补丁，做根因诊断，带至多两个架构选项给用户。
- 测试不靠计时（`Event.wait(1)`、sleep 后断言），用确定性同步；只有围绕设计保证会发生的事件、余量几十秒的防挂死 timeout 可以。
- 给用户看的文档写会发生什么、留下什么状态，不写「不会 X」。
- 中途发现的 bug 和小错误马上安排修正；backlog 只放需要设计决策或大工程的事项。

**操作与资源。**
- 缺开发工具（py-spy、perf 等）就用户级安装（如 `uv tool install`），不手写替代品；repo 依赖不动。
- 配额快用完不暂停工作：用完有 credit 接手；遇到 quota 或 provider 错误，过一阵再重试。
- 独立 session（herdr 起的 agent、新的 Claude Code session）除非用户要求，否则不用 Claude，改用 pi 或 agy。Claude subagent（Agent 工具）仍可用，同时最多 3 个。pi session 不限数量；调查、prototype、实现仍优先用 `mcp__subagents__spawn_subagent` 交给 pi。（2026-11-18 用户修订；2026-11-21 加入 agy）
- session 失去存在理由就当场回收：任务落地或结案、问题已裁、调查报告已接受，或任务无限期搁置、状态都在文件里时，关掉它的 herdr workspace／pane，不留着等人问。重开时用新 session 从文件 resume。（2026-11-22 用户原话「當一個session已經失去存在的理由，就請回收清除」；起因是三个已落地 task 的 workspace 一直没关，用户问「怎麼那麼多停下來的session?」）
