# 用 FGA 做场景查漏（不安装 FGA，不要求换执行器）

先按 [Battle](https://github.com/Fate-Grand-Automata/FGA/wiki/Battle)、[Command Editor](https://github.com/Fate-Grand-Automata/FGA/wiki/Command-Editor)、[Support Selection](https://github.com/Fate-Grand-Automata/FGA/wiki/Support-Selection)、[Settings](https://github.com/Fate-Grand-Automata/FGA/wiki/Settings) 和 [Fine-tune](https://github.com/Fate-Grand-Automata/FGA/wiki/Fine-tune) 对照。这里仅借覆盖范围，既不兼容导入格式，也不代表这些分支已经实现。

1. 复制 `assets/scenario-audit-template.json`，根据关卡和打法填写每个开关 true/false；不知道留 null 会明确提示。包括「纯宝具是否必须」「团灭/缺助战是否就停」「波次与回合是否独立」。
2. 对每个适用场景写 `status` 和 `evidence`：
   - `tested`：已在录屏回放或实机证明处理，注明是在什么证据上，不写“理论可行”。
   - `guarded_stop`：已测到该场景能停住，不会一直等或误点。必须实际跑的参战流程不能靠这个假装覆盖。
   - `unverified`：已知还不能跑，保持阻塞。
3. `python3 scripts/audit_scenarios.py my-audit.json --plan my-battle-slots.json`。从真实操作计划识别换人、补卡、苹果与部分扩展动作，和审计开关做一致性检查。输出分开显示仍缺证据、已可安全停、以及不适用。不通过不启用无人值守，不自动修改既有计划。此审核是结构和证据声明校验，不会自动替你验证录像。
4. 新场景示例：枪冠/柱子启用 `raid`，区分下一波和同一波下一回合；妖兰形态、换色、二/三选一启用 `special_choice`；不同助战礼装槽逐槽核；枪呆只用补位卡提交不设成暴击补刀。结算先核首通和升绊弹窗，再决定是否复战。
5. FGA 有“取首位”、自动撤退、自然等待和圣晶石回体等选项；这里不直接继承这些默认值。未授权时停在对应状态。不把 FGA 的识别能力当自己的能力：例如其助战说明不保证识别 NP 等级，需实际查看当前账号的助战详情或按已核好友配置。

**快路径只用已证实分支**：优先按游戏画面变化连发下一步；需确认的页用局部特征和视频，未验证则用慢路径或停。复杂场景不应拖慢普通稳定回合；由正在用的开关决定额外检查。

