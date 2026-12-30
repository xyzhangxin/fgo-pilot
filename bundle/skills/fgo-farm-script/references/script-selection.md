# 周回候选脚本选择与性能验收（必须）

不能凭旧脚本名字、历史推荐、局部技能速度或一次最快成绩选择当前脚本。先查当前关卡/地区/难度/phase、游戏机制与决断、真实队伍及所有礼装、助战规则、NP/伤害下限、目标回合和授权资源；同设备和视频/输入链路、游戏速度、相同计时起讫。匹配不到就排除，绝不因为旧脚本曾成功就套用。用高速执行原则（SKILL.md）和全场景帧指南。

## 真实候选数据

`scripts/script_selection.py compare CATALOG.json --root <经过授权的本机项目根>` 只读取本地明确文件，不执行脚本、不接设备。候选样例见 assets/script-candidates-example.json（占位、不可直接执行）。上下文全字段必须一致；机制/队伍/礼装等指纹可用本地规范化配置hash，避免公开账号资料。每候选必须提供真实脚本版本、实际相对路径与SHA-256；有独立打法配置必须也提供实际路径和SHA。若脚本依赖其他执行文件，宿主先把真实依赖版本、控制连接、游戏版本一起记录在上下文 profile 指纹中，避免同名脚本或隐藏依赖混用。

各候选取**原始前三次尝试**，记录实际同一节点进入和再次出现（support_list 或 support_confirm）及单调时间，按相同起讫口径；记录实际通关/回合、各阶段 support/loading/skills/attack_cards/np_transition/settlement，明确手工等待、补体和异常时间。前三次逐局报用户，失败/部分范围如实标注；不丢失败换成第四局，不用预计耗时、合成演示或历史另一机型当真实结果。若末局未回到相同支持节点，标 partial，不为计时擅自进下一局或多扣AP。可以使用已授权的正常结算后回到安全入口而不启动下一战；仍须真实证据。

事件接口 `BenchmarkWriter(path, context, identity, attempt, run_id)` 在实际宿主收到已验证的画面/回执后写入 start、stage begin/end、note、end。每个文件一次且持久；只有实际证据确定同节点才标 boundary_verified，只有实证通关标 clear_verified、实际回合数。时间值单调、非估算。不要将旧日志改写成不曾采集的事件；已有历史日志仅在确有当时脚本身份、完整边界、分段和回执可核时才迁移，其他保持历史参考（timing_benchmark.py 仅历史成功样本统计）。事件记录接口不是自动游戏识别器，通用 Kit 的旧 elapsed_to_loot_s 仍不是完整周回。缺完整数据即待验证。本机所有字段、记录、路径不上传。

有手工/补体/异常、非目标回合或缺边界/分段记录的前三局保留在结果中但不参与可比排名。候选必须3/3完全可比才按完整时长 P50、P90（最近秩）依次排序；分段一并比较，未分配时间单列。若所有候选都无充分证据，结论“待验证”，仅明确获准试一局并计时，不随意回退旧脚本。若只有一个可比候选，不能声称全局最优；若还有未验候选，标“目前已验证中较快”，批量需用户确认这个暂定结果。只有满足安全/伤害/队伍和用户资源边界的候选才能进入比较。排名依赖用户提供的真实事件，合成模式只供离线测试，不生成实际执行许可。

## 启动及实际身份

```sh
python3 scripts/script_selection.py compare CATALOG.json --root <本机项目根>
python3 scripts/script_selection.py verify-launch CATALOG.json --root <本机项目根> --candidate ID --script <实际要执行的绝对路径> --version <实际版本> --config <实际打法文件> --decision-digest <刚才输出摘要> --cap <授权数量>
```

核验器重新评估最新证据，并匹配实际要运行文件、配置路径、版本、hash 与选型；不执行脚本。若没有外部配置，省略 --config；Kit 的运行计划是配置，必须包含。不能拿已校验脚本甲结果启动脚本乙。存在其他待验证但使用已验证候选批量时，用 --ack-pending 记录用户认可的暂定结论；无已验证候选仅使用 --approved-single-trial 且 cap=1。禁止合成模式冒充生产。变动任一脚本/依赖/队伍/机制后重新建立候选及首三局。

Kit CLI run 通过 --selection-catalog、--selection-root、--candidate、--decision-digest、--script-version 接入此核验，并在任何设备IO前输出实际执行身份与版本信息。--max-runs>1 必须有匹配的排名决策；首次尚无目录时经用户同意 --approved-single-trial --max-runs 1，记录实际身份和待验证状态。对现有外部控制器，先按上面独立 verify-launch，再由唯一操作者使用原来已批准链路；此公开工具不自动启动外部脚本、不热替换正在运行的生产进程。若真实日志未满足新schema、不可用，则明示不能评估最优，并保持已授权运行不抢占。
