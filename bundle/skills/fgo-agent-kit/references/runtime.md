# 独立执行器 v0.1（预览）

持续采集、只读帧共享、有限原图兜底按 fgo-operations/references/frame-first.md；运行中的宿主优先使用同源读取接口，不另启 stream-test/observe。

安装 Python 3.10+、Pillow、官方 Android Platform-Tools、FFmpeg 和 Tesseract（连战读AP所需）；不要在系统 ADB 监听公网端口。一键安装脚本仅复制 Skill 文件，不自动装第三方软件、授权设备或覆盖已有技能；Python 依赖按提示安装，用户许可后才更改设置。若 ADB/FFmpeg 不在 PATH，可用 FGO_ADB/FGO_FFMPEG 指向自己安装的可执行文件。

`doctor` 检查依赖，`probe`、`capture`、`stream-test` 均为只读。设备 serial 从 `adb devices -l` 确认。确认用户指定手机的实际连接地址后，`kit.py discover` 只读查询 TLS 连接服务，`kit.py bind --serial HOST:PORT --service EXACT_NAME --journal binding.json` 保存明确匹配的服务及本地硬件身份，`kit.py reconnect --journal binding.json` 有界重找同一服务、校验硬件身份。若服务名或系统信任变化、没有稳定硬件标识，要求用户确认，不猜测。重连只返回新 serial，游戏状态/pending 仍需重新核验，不自动启动战斗。绑定文件不能共享。默认无手机操作。首个端到端用户验收必须在本人账号自然 AP、指定关卡进行。

## 计划 schema
JSON 顶层：`screen: [width,height]` 为已校准横屏实际触控尺寸，`stream_size: [width,height]` 为视频帧尺寸（保持同纵横比），`quest`、`ap_per_run`、`max_runs`、`refill: "none"`。所有模板路径相对计划目录，局部图以 **stream_size** 为坐标系，点按位置以 **screen** 为坐标系。状态定义 `states`：每个对象含 `anchors:[{box:[x1,y1,x2,y2],image:"cropped.png",max_mae:12}]`（至少两个独立锚点）、`positives:["full-screen.png"]`、`negatives:["neighbor-screen.png"]`。所有正负样本真实可校准；不能用相同画面冒充负例。全画面必须一致。不使用内置账号或关卡模板。相邻状态可能有共用区域，须用可区分锚点，负样本包含上一动作画面、遮挡弹窗、不同从者或 NP 值。

`steps` 是线性校验有界序列，每步 `{id,type,before,after,xy,timeout,interval}`。type:
- verify：不输入，仅核两张新鲜帧指定 before。
- tap：安全常规操作，必须 before、after、xy，写 pending 后一次点按，双帧确定 after 才消 pending。
- skill：同样先核 before，点击后持续观察新帧，只有仍匹配 before、尚未出现 after、同一个已验证技能阶段才允许按有界间隔重试；after 应是游戏接受技能的标题、目标窗或明确状态，不等冷却。
- commit：不点按，只能在已完成的 loot 真实证明下记一局；必须在 repeat 之前且每轮一次。
- repeat：单次按键，从确证仍可使用自然 AP 的连续出击页面进入助战，必须有开局及 AP 授权状态的实际正负样本；没有可可靠判定的 AP 模板时不要构造 repeat，使用单局模式。repeat 必须配置 ap_ocr.current_box 和 ap_ocr.cost_box 两个真实独立数字区域，Tesseract 双帧读取当前/上限AP与成本一致、置信度≥75且实际AP足够才点。茶壶等资源状态仍须配置真实正负锚点，不能把固定数字猜测为实读。批量运行必须覆盖 repeat，在 commit 后可以加以 settlement. 为前缀的单次结算导航（必须是校准后的真实战利品→连战确认页面），最后一局 commit 后自动退出，不点任何后续按钮。

引擎拒绝缺失模板、正负样本不区分、屏幕变化、未知弹窗、断流及重复不明的动作；默认只有一个明确 serial，局数 ≤ 计划上限，禁止自动补体。所有真实动作必须由用户允许；计划生成后先读、再 dry validate、observe、单局试跑。通用技能接力不保证各 OEM 支持 120ms 间隔；实测前保守。自动动态助战搜索、OCR 资源检查、条件分支、复杂升绊安全恢复仍需在独立适配器补齐；不能把该预览当完整 1T 工厂。

持久日志是一局一账本，在 `run` 首次进入后自动生成并原子替换；pending 任意非空或 active_run 非空时禁止重新启动。同一设备使用跨进程锁。断流后需先核 AP、关卡、回执，不能盲目重启或手动删 pending。支持 `status --journal PATH` 只读检查。首次跑用新 journal，正常到上限停止。已完成局数不自动归零。

设备视频用 ADB screenrecord H264 + FFmpeg 解码。持续过程连接断开/分辨率变化/屏幕熄灭时停止输入。老系统 screenrecord 存在时间限制，下一局安全边界自动创建新视频流；长局可能安全停而不是未经核实续跑。初版不承诺所有厂商无线调试重启恢复。

## 首三局验收（必须）

遵循 SKILL.md 的高速脚本硬规则；首次单局试跑只是第一个样本。用统一起止节点逐局记录实测时间、回合与各阶段，前三局每局主动汇报；授权不足三局不得擅自补体或多跑。现有日志不能证明完整循环时明确仅为区间，允许从同源录像或独立事件补证。

## 职责边界与版本兼容

- Agent Kit：设备授权/接入、独占执行、实机状态和持久回执；Farm Script：打法与配置、速度、首三局、录屏和验收规范；Operations：资源授权、Box、公共数据、共享队伍与运营决策；CE Fast：礼装经验与指令纹章独立安全流水线。
- 不把 Farm 的高阶逻辑计划（quest-plan.json、check_plan.py）、槽位编译计划（battle-slots-example.json、compile_battle.py）和 Kit 的 screen/states/steps运行时 JSON 混用。它们暂为三种不同schema，未提供自动转换；必须逐项转换/实机校准到实际使用的宿主，运行 Kit validate。dry_compile_only 或 structure_only 不是实机通行证。
- Kit v0.1日志 elapsed_to_loot_s 是进执行至战利品，不是同节点完整周回；尚无结构化分段/逐局消息回调。以宿主真实事件或同源原速录像完成逐局记录，Agent负责逐次发送；不得把未覆盖功能称为自动完成。

## 启动与选型核验

执行前按 [启动版本检查](version-startup.md) 和 fgo-farm-script/references/script-selection.md；新的 Kit CLI 在任何设备IO之前核版本和实际脚本路径/版本/hash、计划hash及当前排名。未知/未排名先仅获准一局，不能把语法验证当真实性能验收。
