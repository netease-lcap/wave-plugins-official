# wave-plugins-official

Wave 官方插件集合，包含多种 AI 辅助开发工具、文档处理、浏览器自动化、代码规范转换等能力。

## 插件列表

| 插件 | 描述 |
|------|------|
| **code-modernization** | 把存量老系统交给 Wave：先摸清它是什么、能做什么，再出评估、交互式地图、从代码里挖出的业务规则、由人拍板的改造计划，最后完成同栈升级 / 重写 / 重建，并用脚本级证据证明新代码的行为与旧代码一致；含安全加固、单页报告与 8 个专家子代理。移植自 Anthropic 官方插件 code-modernization 1.1.0（实时进度面板暂未移植） |
| **code2spec** | 分析代码仓库，自动识别功能模块并生成编号规格说明文档（多智能体架构） |
| **commit-skills** | 简化的 Git 工作流技能，支持提交、推送和创建 Pull Request |
| **cw-sdd-procode** | 高码项目的端云协同 SDD 开发工具集：按迭代规格（`docs/<迭代>/specs` 与 `plans`）审计现状、拆分任务并生成端侧与云侧代码；在独立 worktree 开发分支开发，按需推送当前分支或合并 master |
| **deep-wiki** | AI 驱动的 Wiki 生成器，支持 Mermaid 图表、源码引用、入职指南和 llms.txt |
| **document-skills** | 文档处理套件，包含 Excel、Word、PowerPoint 和 PDF 处理能力 |
| **frontend-design** | 创建独特的、生产级前端界面，避免千篇一律的 AI 审美 |
| **playwright** | 微软的 Playwright MCP 服务器，提供浏览器自动化与端到端测试能力（截图、填表、点击、交互网页） |
| **superpowers** | AI 编程助手核心技能库：TDD、调试、协作模式和成熟技巧 |
| **tavily** | Tavily 官方 skills 集（search / extract / map / crawl / research），依赖本机 `tvly` CLI；来源为上游仓库 [tavily-ai/skills](https://github.com/tavily-ai/skills) |
| **typescript-lsp** | TypeScript/JavaScript 语言服务器，提供代码智能提示 |
| **chrome-devtools** | Chrome DevTools Protocol MCP 服务器，用于浏览器自动化 |
| **security-guidance** | 写码过程中的自动代码安全审核：逐次编辑的危险模式比对、回合结束的语义复核、提交推送前的深度复核 |
| **security-audit** | 按需深度安全审计：skill 前门给出三件事——扫全库 / 扫改动 / 出补丁；多 agent 扫描 + 每条发现独立复核，产出报告与由人拍板的补丁 |
| **skill-creator** | 技能创建与迭代评测：和用户一起起草 SKILL.md、写测试用例、跑带技能/不带技能对照评测、在本地查看器里逐例评审、按反馈迭代，并优化 description 的触发准确率（移植自 Anthropic 官方插件市场 claude-plugins-official） |
| **iflytek-skillhub** | 接入讯飞 Astron SkillHub 技能注册中心（`skill.xfyun.cn`）：搜索 / 安装 / 卸载 / 升级技能包，支持客户私有化部署地址（全局或按项目配置） |

## 插件市场管理

插件市场通过中央注册表文件进行管理：

- **市场注册表**: `.wave-plugin/marketplace.json`
- **插件配置**: `plugins/<plugin-name>/.wave-plugin/plugin.json`

改完注册表或本 README 后，跑 `node scripts/check-marketplace.mjs` 自检（注册表可解析、本地插件与注册条目一致、README 插件列表与目录结构同步），必须输出 `PASS`。

### 添加新插件

**方式一：随市场仓库一起分发（默认）**

1. 确保插件目录存在于 `plugins/` 下
2. 验证插件包含有效的 `.wave-plugin/plugin.json` 文件
3. 在 `.wave-plugin/marketplace.json` 的 `plugins` 数组中添加条目

```json
{
  "name": "plugin-name",
  "description": "插件简要描述",
  "source": "./plugins/plugin-name"
}
```

**方式二：指向外部 Git 仓库（如 `tavily`）**

`source` 写完整 Git URL（`http(s)://` / `git@` / `ssh://`）时，安装该插件会单独克隆那个仓库，并读取其 `.wave-plugin/plugin.json`
（兼容 `.claude-plugin/plugin.json`）。适合直接复用上游维护的插件，避免在本仓库内做 vendoring。

```json
{
  "name": "plugin-name",
  "description": "插件简要描述",
  "source": "https://github.com/owner/repo.git"
}
```

代价（选这种形式前先确认能接受）：

- 安装/更新需要**直连该 Git 仓库**——官方市场的镜像 zip 快照通道只覆盖市场本身，不会代理这类插件的获取。
- URL 后只能跟**分支或标签**（`#ref`，走 `git clone -b`），不能固定 commit sha。
- 插件市场内不展示该插件的「最新版本」（市场检出目录里没有它的清单），只展示已安装版本。

## 目录结构

```
wave-plugins-official/
├── .wave-plugin/
│   └── marketplace.json      # 插件市场注册表
├── plugins/
│   ├── code-modernization/   # 存量系统现代化（升级 / 重写 / 重建 + 独立验证）
│   ├── code2spec/            # 代码转规格说明
│   ├── commit-skills/        # Git 工作流技能
│   ├── cw-sdd-procode/       # SDD 端云协同开发与推送（高码项目）
│   ├── deep-wiki/            # Wiki 生成器
│   ├── document-skills/      # 文档处理套件
│   ├── frontend-design/      # 前端界面设计
│   ├── playwright/           # 浏览器自动化 / 端到端测试
│   ├── typescript-lsp/       # TypeScript 语言服务器
│   ├── chrome-devtools/      # 浏览器自动化
│   ├── security-guidance/    # 写码过程中的自动代码安全审核
│   ├── security-audit/       # 按需深度安全审计
│   ├── skill-creator/        # 技能创建与迭代评测（移植自 Anthropic 官方市场）
│   └── iflytek-skillhub/     # 讯飞 Astron SkillHub 技能注册中心接入（含私有化实例）
├── scripts/
│   └── check-marketplace.mjs # 插件市场一致性自检
└── AGENTS.md                 # 插件市场管理说明
```

注：`tavily` 不在 `plugins/` 下，其 `source` 指向上游仓库 `tavily-ai/skills`（见「添加新插件」方式二）。
