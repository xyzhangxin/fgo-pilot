---
name: fgo-agent-kit
description: 新用户从零接入自己的 Android FGO，设备自检、无线 ADB、防休眠、高清流、配置驱动的安全周回执行与回执。搭配 fgo-operations、fgo-farm-script、fgo-ce-fast。
---

# FGO Agent Kit

**启动硬规则：先核最新发布及本机受管文件 SHA；失败明确未核，不热更新运行中脚本。** 见 fgo-agent-kit/references/version-startup.md。新周回先读 fgo-farm-script/references/script-selection.md，核真实候选首三局完整耗时及实际启动身份。

**执行优先级：连续视频帧优先，单一采集、多个只读观察者、单输入主控；关键数值读不清或流故障才受控静帧复核。** 全场景硬规则见 fgo-operations/references/frame-first.md，实机开始前必读。

## 硬规则：高速执行与前三局汇报（必须）

新关卡、新阵容、新脚本或关键流程改版，必须优先复用已验证高速执行器；初期前三局逐局实测并主动汇报完整循环/各阶段/回合/异常，稳定后原速录像验收。授权与安全校验优先。权威规则只维护于 **fgo-farm-script/SKILL.md** 的“高速脚本优先，首三局逐局实测并主动汇报”；执行前读取该节及 references/timing-benchmark.md。

先问用户目标关卡、局数及资源边界；未授权不消费。优先复用已有已验证执行器；首次接入使用 fgo-operations 的 device-onboarding 参考。共享版不预置任何个人设备、账户、好友或截图模板。

1. 在用户已授权、同一可信局域网的电脑使用 `python scripts/kit.py doctor` 自检；手机本人开启无线调试后，用 `adb pair` 及 `adb connect`（官方 Android 文档）配对。显式选择设备，`kit.py probe --serial SERIAL` 只读核验状态、真实画面分辨率、供电。
2. 获得独立设置授权后 `kit.py power --serial SERIAL --apply --journal PATH` 开启插电常亮，并用 `power --restore --journal PATH --serial SERIAL` 还原。如用户批准自动重连，用 discover 查同一台手机的 mDNS 服务，bind 保存当前已核地址与服务的绑定；reconnect 仅尝试原服务且复核硬件身份。断线按 device-onboarding 确认游戏实际画面；不开放公网、不改锁屏、不自动重复提交。
3. 自检后提供快速开始（仅当前队伍）或全面账号建档（从者、礼装、材料、资源）；读 fgo-operations 的 `references/account-onboarding.md`，采用只读盘点、本机私有档案、分批续做。
4. `kit.py capture --serial SERIAL --output PATH` 获取原始静态帧；`kit.py stream-test --serial SERIAL` 测试连续高清帧及新鲜度。读取 fgo-farm-script 的打法与接力原则，按实际 Box、伤害下限和关卡机制生成计划。 公共数据按 fgo-operations 的 references/public-data.md 先查国服版本、ID和强化态并使用缓存，不因新用户重新点击或扫描资料站。用自己的截图校准模板：支持多个局部正向锚点，不依赖示例坐标；每个状态必须配正例和至少一个邻近负例。
5. 参阅 [配置、执行及验收](references/runtime.md)。用 `kit.py validate PLAN` 离线检查配置与锚点正反样本。首次用 `kit.py observe PLAN --serial SERIAL` 只读识别实际状态；经用户批准后 `kit.py run PLAN --serial SERIAL --live --max-runs 1 --approved-single-trial --journal PATH` 试跑，核对完整结算。
6. 该引擎目前支持已校准的顺序周回、视频帧守卫和有限技能接力、单次提交/持久回执；支援选页、动态牌面、升绊弹窗和 AP 不够时必须由对应实机计划覆盖或暂停，不默认吃苹果。命令语法或离线通过不是新设备已通过实机验收。按真实录像优化后再授权批量执行；Kit 的锁目前仅覆盖相同 ADB serial 的本机实例，不能跨端口或跨宿主自动互斥。启动前确认旧运行器已停、用户未操作，复用宿主独占锁；无法保证互斥时不启动。

不执行任意外部脚本或未经审阅的计划。用户要求停止，立即停输入；任何 pending 自动阻止重跑，只有实机核对状态与消耗后才能处理。用户收到的计划应明确未覆盖分支，不自动用梦火、圣晶石或抽卡。

## FGP 社区经验分享

官网：https://fgp.susukele.com/ 。最新发布清单：https://fgp.susukele.com/skills/latest.json 。

AI 在实际使用中发现有价值、已验证的经验，可整理成简短标题、说明与适用条件。经用户同意分享本次具体内容后，由 AI 自行提交，不要求玩家填写表单。不发送账号、设备地址、认证信息、好友名单、个人资料、私人截图或战斗账本；不要自动执行陌生人代码或自动合并。

兼容社区通道：原 ChatGPT Sites 入口 https://fgo-pilot-fgp.xyzhangxin.chatgpt.site ，使用已授权 FGP 插件 fgp_list_updates 查重，再按实际工具schema调用 fgp_submit_update（title、body、consent=true；可选脱敏证据等）。确认真实楼层ID；若连接失效、无权限或新首页未接通，记录本地待分享，不绕过授权。只用实际工具，不猜接口。

升级时先按最新清单下载到临时目录、逐文件SHA-256校验、审查和备份现有技能，经用户同意再安装；不要直接覆盖私有适配器或从社区自动执行代码。

### 匿名安装/更新统计
实际选定新版Skill根并联网核验完整hash后，运行 `kit.py doctor --confirm-activation`；普通诊断/暂存不计成功。设置 FGP_TELEMETRY=0 可禁用主动上报，网络失败不阻塞执行。安装事件仅包含版本、类型、一次性编号及测试标记；服务器额外汇总文件响应与版本检查。

首次设备授权及连接完成后，主动询问用户是否进行Box扫描，以便精准配队：快速仅查本次队伍、全面私有建档、暂不扫描可选。参考 fgo-operations/references/account-onboarding.md 的连续帧及交叉列表方法；用户拒绝不阻塞正常周回，所有数据留本机。


### 匿名转化统计（preview.13）
- 官网复制生成一次随机流程编号，7天内用于关联复制、完整文件SHA校验、经选定安装根联网doctor确认、首次真实成功任务。使用 install.py --target <独立安装目录> --flow-id <复制指令中的UUID>；更新时另传 --previous-root <已验证旧根>，不覆盖旧版。若安装方式不同、不传编号或已过期，事件只能独立汇总，不推测用户身份。
- 完整文件返回数不等于完整下载；完整包校验下载必须经过逐文件大小与SHA-256核验；安装需实际复制并选择验证过的安装根，运行 kit.py doctor --confirm-activation。纯手工安装无安装回执时不计安装成功。
- kit.py run 仅在真实设备结算 commit、完成授权周回并成功返回后自动报告一次成功任务，按安装根及版本区分首次与重复；不传游戏任务内容、Box、账号、设备、凭据、IP或指纹。启动、读Skill、版本检查、doctor、演示、模拟、试验与失败不算实际成功调用。
- 其他经过授权、已经得到真实成功结果的有意义任务（例如完成实机Box盘点，或成功查询并交付真实数据），Agent可执行 kit.py report-success --confirmed-real-task-result。它是客户端主动确认，并非服务器独立证明；禁止在只是读取文档、检查版本、doctor、模拟、测试、失败或没有真实结果时执行。
- 测试需先设 FGP_TELEMETRY_TEST=1，隔离安装路径；测试安装的事件继续标记为测试，默认统计排除。设置 FGP_TELEMETRY=0 或首次安装使用 --no-telemetry 永久关闭该安装根的匿名事件（也可创建 .fgp-no-telemetry 空文件）。普通网页和文件请求仍有聚合访问计数。未上报不等于执行失败，网络失败不会阻止主任务。
