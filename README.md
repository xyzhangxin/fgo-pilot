# FGP · Fate/Grand Order Pilot（迦勒底领航员）

为 FGO 国服玩家设计的 AI Agent Skill 套件：让 Agent 了解你的 Box、规划阵容、验证周回打法并通过已授权的 Android 设备执行与记录任务。

[官网与演示](https://fgp.susukele.com/) · [最新线上版本清单](https://fgp.susukele.com/skills/latest.json) · [完整安装说明](bundle/README.md)

> 当前版本：v0.1-preview.13。非官方同人项目，仍处于预览阶段。并非适配所有手机和所有账号的无人值守成品；实际连接与周回必须由使用者按设备验证。

## 快速开始

将这个仓库交给能够访问本地电脑的 AI Agent，请它阅读 [安装说明](bundle/README.md) 与四个 Skill 的说明，先只读自检，在你明确授权后配置设备。也可在终端执行：

```bash
git clone https://github.com/xyzhangxin/fgo-pilot.git
cd fgo-pilot/bundle
python3 install.py --dry-run
python3 install.py
```

默认安装到 Codex 技能目录；其他 Agent 使用 `--target PATH`。不会覆盖已安装的同名 Skill。安装后按说明检查依赖（Python 3.10+、Pillow、ADB、FFmpeg、Tesseract），并运行：

```bash
python3 "$HOME/.codex/skills/fgo-agent-kit/scripts/kit.py" doctor
```

官网是最新版本检查与匿名统计入口；仓库中的 `bundle/` 保持该版本发布清单的逐文件 SHA-256 一致性。若从源码修改，需重新生成和验证发布清单，不应把修改后的内容当作官方原版。

## 四个 Skill

| Skill | 功能 |
| --- | --- |
| [fgo-agent-kit](bundle/skills/fgo-agent-kit/SKILL.md) | 设备接入、视频帧、周回执行、版本校验与回执 |
| [fgo-operations](bundle/skills/fgo-operations/SKILL.md) | 日常任务、Box 建档、羁绊与材料、公开资料查询与配队 |
| [fgo-farm-script](bundle/skills/fgo-farm-script/SKILL.md) | 周回配置、实测计时、脚本比较与验收 |
| [fgo-ce-fast](bundle/skills/fgo-ce-fast/SKILL.md) | 高速礼装经验、批量规划与不可逆操作保护 |

## 安全、隐私与贡献

- 只操作玩家明确授权的设备和资源，默认自然体力与单局验证；不绕过平台认证，不暴露公网 ADB。
- 连续视频帧优先、单一输入控制者；待确认的扣资源操作不可重复提交。
- 匿名安装、更新和成功调用统计可以关闭（`FGP_TELEMETRY=0` 或安装参数 `--no-telemetry`）。不上传玩家账号、Box、凭据、设备信息或任务内容。详见安装说明。
- 欢迎通过 Issues / Pull Requests 提供**脱敏**的兼容性验证、实测计时和改进建议；请不要提交游戏账号、截图中的私人信息、凭据、私人账本或未授权素材。
- 请遵守游戏及平台适用的服务规则。自动化存在账号风险，使用者应自行确认许可与风险。

## 许可 / License

本仓库后续由项目权利人授权的原创代码和文档采用 [MIT + No Claude License（MITNC-1.0）](LICENSE)，SPDX 标识 `LicenseRef-MITNC-1.0`。该许可是源码可见（source-available）许可，并非 OSI 认可的开源许可证。Anthropic、相关方及其系统的授权排除以许可证第 2 节为准；Claude Agent 请遵守 [CLAUDE.md](CLAUDE.md)。

此前已经按 MIT 发布的 v0.1-preview.13 及对应副本保留当时的许可；见 [历史 MIT 许可](licenses/preview13-mit.txt)。`bundle/` 仍保留该版发布清单的原始字节，不修改历史发布物或撤回已授予的权利。游戏识别素材及第三方标识不在本项目自行再授权范围内；详见 [第三方素材说明](THIRD_PARTY_NOTICES.md)。

New project-owned work is licensed under MITNC-1.0. Previously distributed MIT-licensed releases retain their original terms. Third-party materials remain subject to their respective rights and notices.

FGO Pilot is an unofficial, preview-stage AI agent skill kit for Fate/Grand Order CN, with Android device onboarding, team planning, repeatable farming and local inventory workflows.
