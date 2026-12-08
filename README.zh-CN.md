<p align="center">
  <img src="assets/tribody-icon.png" alt="TriBody 图标" width="112" height="112">
</p>

<h1 align="center">TriBody（三体）</h1>

<p align="center">
  <a href="README.md">English</a> · 简体中文
</p>

<p align="center">
  <strong>三体多 Agent 协同监工台与 3D 星盘视觉系统。</strong><br>
  看三颗模型星球在星盘上运转脉冲、拉出派单光流、环绕 Session 卫星、实时跳动剩余额度与燃烧速度——挂在副屏上，直观又解压。
</p>

---

## 视频演示

> **配套视频即将上线**（作者：**阿方 EricFang**，中文语音）。
>
> **预留视频标题：** `待补充 —— 我的三体 AI Agent 系统`
> **预留链接：** YouTube *（即将上线）* · Bilibili *（即将上线）*
>
> *后续发布只需将封面放到 `assets/video/cover.jpg`（或填写 YouTube 封面地址）并取消下方注释即可，保持 YouTube 优先、B 站在后。详见 [assets/video/README.md](assets/video/README.md)。*

<!--
[![视频标题占位（中文语音）](assets/video/cover.jpg)](https://www.youtube.com/watch?v=YOUTUBE_VIDEO_ID)

[在 YouTube 观看](https://www.youtube.com/watch?v=YOUTUBE_VIDEO_ID) · [在 B 站观看 · 阿方EricFang](https://www.bilibili.com/video/BILIBILI_BV_ID/)

作者：阿方 EricFang。视频语言：中文。
-->

---

## 为什么做 TriBody？

同时用好几个 AI 模型干活时，最常见两个痛点：一是把最贵、最稀缺的模型额度浪费在日常杂活上；二是并行开了一堆会话后，完全搞不清谁在传球、谁在干活、额度烧得有多快。

**TriBody** 把多 Agent 协作拆成三个清晰角色——**中枢（Hub）**、**执行（Executor）**、**稀缺顾问（Advisor）**——并把两套能力整合进一个零外部依赖的本地工具：

1. **交互式 3D 协同星盘（`/orbit`）**
   - **三颗 3D 光学星球**在星盘上各自沿轨道缓慢运转（角色名、对应模型与配色均可自定义，默认对应视频的蓝紫中枢、翠绿执行、暖橙顾问）。
   - **工作脉冲**：哪一家开始干活，对应星球立刻亮起脉冲光环与呼吸光晕。
   - **光流连线**：中枢给执行派单、回传回执，或去请示稀缺顾问时，两颗星球之间会拉出流动的贝塞尔光流连线，谁在传球扫一眼就知道。
   - **3D Session 卫星**：每个模型当前正在处理的活跃会话，会化成环绕在星球周围的发光卫星；点选任意星球即可查看活跃会话清单、剩余额度、燃烧速度与预计续航。
   - **副屏友好**：支持独立全屏 `/orbit` 副屏星盘视图，以及迷你 `/widget` 悬浮小窗。

2. **中英双语 AI 监工台与编排内核（`/`）**
   - **动态额度三轨路由**：根据各家实时余量自动给出路由建议（常规三轨 / 轻量中枢 / 执行额度回收 / 顾问熔断）。
   - **稀缺顾问三关口账本**：用 5 小时滚动限额保护最昂贵的顾问模型，只放行三类高杠杆关口（视觉与调性定调、大方案分叉、两轮返工仲裁）。
   - **待拍板决策与任务看板**：人工拍板队列、按角色筛选任务、派单/回执日志，以及 Token 占比环图与每日堆叠柱状图。
   - **SHA-256 确定性回执验真**：通过 `python3 -m tribody verify` 在白名单测试前后比对工作区哈希，避免“嘴上说做完了”。
   - **一键演示模式（Demo）**：没接真实采集脚本也能立刻开启完整 3D 星盘、脉冲、卫星、光流和用量图表，且绝不污染本地实盘数据。
   - **中英双语 + 暗/亮双主题**：默认英文入口，右上角一键切换简体中文，全站与星盘实时同步。

---

## 让你的 Agent 帮你配置（先问工作流，再分析落地）

公开版已彻底移除作者的个人规则、私有路径与本机习惯。**在你的 Agent 动任何配置之前，它会先采访你自己的工作流**，再对照 TriBody 五大通用原则做分析，等你拍板后再生成只属于你的配置。

把下面这段提示词连同仓库地址发给你的 Agent（Antigravity、Claude Code、Codex、Cursor 等具备终端权限的 Agent 均可）：

> 请在这台电脑上安装 https://github.com/AFangTeam/TriBody 。先阅读 README.zh-CN.md、docs/AGENT_START.md 和 docs/WORKFLOW_INTERVIEW.md。
>
> 重要：先不要直接写我的配置文件或 Agent 规则。请先进入第一阶段（工作流访谈）：先向我了解我实际在用的模型/工具、日常任务类型、额度或上下文痛点，以及哪些操作必须经我确认；然后结合 TriBody 五大协同原则帮我分析并给出定制建议；等我确认后，再生成本地配置、启动监工台与 3D 星盘，并运行 scripts/verify_setup.py 完成自检。

配套引导文档：
- [Agent 引导安装协议（AGENT_START.md）](docs/AGENT_START.md)
- [工作流访谈清单与映射表（WORKFLOW_INTERVIEW.md）](docs/WORKFLOW_INTERVIEW.md)
- [TriBody 五大通用协同原则（ARCHITECTURE.md）](docs/ARCHITECTURE.md)
- [可复用 Agent Skill（tribody-setup）](.agents/skills/tribody-setup/SKILL.md)

---

## 手动快速启动（零第三方依赖）

仅需 **Python 3.10+**（纯标准库 + 零构建浏览器 Canvas/SVG），支持 macOS、Linux 与 Windows。

### macOS / Linux

```bash
git clone https://github.com/AFangTeam/TriBody.git
cd TriBody
bash scripts/setup.sh

# 立即以演示模式启动，抢先体验完整 3D 星盘与光流动画
bash scripts/start.sh --demo

# 或启动干净的实盘工作区
bash scripts/start.sh
```

### Windows（PowerShell）

```powershell
git clone https://github.com/AFangTeam/TriBody.git
cd TriBody
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo
```

在浏览器打开：
- **完整 AI 监工台：** <http://127.0.0.1:8765/>
- **副屏全屏 3D 星盘 HUD：** <http://127.0.0.1:8765/orbit>
- **迷你悬浮小窗：** <http://127.0.0.1:8765/widget>

---

## 第一个可验证起步任务

在实盘模式（`bash scripts/start.sh`）启动服务后，另开一个终端运行以下四条命令，观察 3D 星盘实时亮起：

```bash
# 1. 写入示例额度遥测
python3 -m tribody quota hub --remaining 82 --burn 4.5 --window "7d window"
python3 -m tribody quota executor --remaining 66 --burn 8.0 --window "5h window"
python3 -m tribody quota advisor --remaining 58 --burn 1.5 --window "5h window"

# 2. 查看动态路由建议
python3 -m tribody status --lang zh

# 3. 给执行星球挂上一颗运行中的 3D Session 卫星
python3 -m tribody session S-01 --role executor --label "运行单元测试" --status running

# 4. 点亮一条 中枢 -> 执行 的派单光流连线
python3 -m tribody dispatch --from hub --to executor --kind dispatch "实现 CSV 导出与单测"
```

预期结果：
- 终端输出当前推荐路由档位与 `顾问自动关口余 3/3 次（5h）`。
- 打开 <http://127.0.0.1:8765/orbit> 可看到 **Executor** 周围出现发光卫星，且 **Hub → Executor** 之间拉出动态蓝色光流。

完整 REST API、SessionStart Hook 注入（`--hook`）与 SHA-256 回执校验用法见 [docs/TELEMETRY_API.md](docs/TELEMETRY_API.md)。

---

## 能力与验证边界

| 模块 | 状态 | 说明 |
|---|---|---|
| 本地 Python 3.10+ 服务、CLI、动态路由与关口账本 | 已实现并通过测试 | 通过 `python3 -m unittest discover -s tests` 与 `scripts/verify_setup.py` 验证。 |
| 3D 协同星盘、Session 卫星、双语监工台与演示模式 | 已实现并通过测试 | 纯原生 HTML/CSS/Canvas/SVG，零 CDN 依赖，默认英文且支持一键切中文。 |
| SHA-256 确定性回执校验 | 已实现并通过测试 | 校验白名单测试执行前后的工作区快照哈希一致性。 |
| 隐私与个人规则隔离 | 已通过自动审计 | 内置 `python3 scripts/privacy_audit.py` 自动扫描；本地运行态 `data/` 默认忽略不提交。 |
| 特定厂商私有额度抓取脚本与桌面封装壳 | 不内置 | 刻意与特定本机私有路径解耦；请通过 [docs/TELEMETRY_API.md](docs/TELEMETRY_API.md) 接入你自己的工具链。 |

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源许可 © 2026 AFangTeam。
