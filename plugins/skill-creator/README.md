# skill-creator

与用户一起把技能从想法做到可用：起草 `SKILL.md`、写测试用例、跑「带技能 / 不带技能」对照评测、在本地查看器里逐例评审、按反馈迭代，最后优化 `description` 的触发准确率。

从 Anthropic 官方插件市场仓库 `anthropics/claude-plugins-official` 移植。

## 装了它会多出什么

- **技能** `skills/skill-creator/`：主流程 `SKILL.md`，加三个子代理说明（`agents/grader.md` / `comparator.md` / `analyzer.md`）与 JSON 结构参考（`references/schemas.md`）。说要「写个 X 的技能」「把这个流程变成技能」「改改这个技能的描述」时会自动触发。
- **脚本** `scripts/`：触发率评测（`run_eval.py`）、描述优化循环（`run_loop.py`）、评测聚合（`aggregate_benchmark.py`）、打包（`package_skill.py`）等。
- **查看器** `eval-viewer/generate_review.py`：起本地服务，逐例看输出、留反馈、看 pass rate / 耗时 / token；无显示环境用 `--static <path>` 出单文件 HTML。

## 依赖

- Python 3.10+（只用标准库：上游校验脚本依赖 PyYAML，这里换成了自带的 frontmatter 读取，不需要 `pip install`）
- wave CLI，且要认识 `-p` 的 `--skills` 与 `--no-session-persistence`（触发率评测靠它们隔离被测技能、避免几百次运行留下会话记录）。旧版 CLI 会报 unknown argument

评测脚本默认调 PATH 上的 `wave`，可用 `--cli <path>` 或环境变量 `WAVE_CLI` 指向别处。

## 常用命令

```bash
cd skills/skill-creator   # 脚本用 `python -m scripts.xxx`，需要在这个目录下跑

# 触发率评测：一组 should/should-not-trigger 查询，看当前 description 命中率
python -m scripts.run_eval --eval-set trigger-eval.json --skill-path /path/to/skill

# 描述优化循环：跑评测 → 让模型改进 description → 再评测，挑 test 分数最高的
python -m scripts.run_loop --eval-set trigger-eval.json --skill-path /path/to/skill \
  --model <本会话的模型 id> --max-iterations 5 --verbose

# 评测结果聚合 / 打包
python -m scripts.aggregate_benchmark <workspace>/iteration-1 --skill-name <name>
python -m scripts.package_skill /path/to/skill
```

## 相对上游的改动

- CLI 调用 `claude` → `wave`；触发检测改读 wave 的 `tool/begin` / `tool/delta` / `tool/start` 事件（Claude Code 走的是 `stream_event` 包裹的厂商原始事件，两者不同构）。
- 评测隔离方式：上游往 `.claude/commands/` 写一个临时命令文件；这里改成临时项目里的 `.wave/skills/<name>/` + `--skills` 白名单 + `--no-session-persistence`，顺带把查询超时改成跨平台读法（上游用 `select`，Windows 上跑不了）。
- 去掉 Claude.ai / Cowork 专属章节，换成一节 Wave 说明（子代理用 `Agent` 工具、无显示环境 `--static`、技能安装目录 `~/.wave/skills/<name>/`）。
- 提示词与查看器文案里的 Claude / Claude Code 换成模型 / Wave 会话。

## 许可

沿用上游许可：见 `LICENSE`（插件目录）与 `skills/skill-creator/LICENSE.txt`。
