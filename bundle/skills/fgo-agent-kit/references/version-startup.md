# 启动版本检查与安全更新（必须）

每次新任务、Agent 冷启动或重新加载 Skill，先执行 `python3 <技能根>/fgo-agent-kit/scripts/version_check.py check --root <技能根>`，或 `kit.py version-check`。只访问固定官网 HTTPS 清单 https://fgp.susukele.com/skills/latest.json ，严格校验版本/路径、大小、文件 SHA-256，不从任意链接下载或自执行。最新版须以本次线上清单和全部本地受管文件一致为准；历史缓存、版本字符串和在线失败不能宣称最新。额外本机私有文件不属于公开版校验，报告并保留。

- `latest_verified` / `latest_verified_with_extras`：本次实际取得最新清单、全部受管文件一致；额外文件另审查。
- `update_available`：有已保存本机发布清单且本机受管文件匹配，该版本不同于线上；先看更新说明、评估兼容和实际脚本。不抢占设备、不打断已授权正在运行的旧脚本。
- `local_unverified_or_modified`：本机可能早期未留清单或有改动；保留私人适配器，比较差异，不能声称已更新。
- `offline_unverified` / `online_unverified`：没有本次在线凭据；允许只读分析，不能冒充最新；若确有用户批准，Kit 只允许未确认版本的一次试跑。不能自动回退旧脚本或扩大批量授权。

安装新版时，固定源下载到新目录，逐文件查验后再由用户授权；避免覆盖旧址。推荐以下顺序（均不自动执行下载内容）：

```sh
python3 <已安装的检查器> stage --dest <未存在的暂存目录>
# 先审查暂存 release-manifest.json、更新说明、差异及文件hash。
python3 <已安装的检查器> prepare-activation --root <正在使用的技能根> --bundle <暂存目录> --new-root <新且独立的技能根> --backup <独立备份目录> --approved --safe-boundary --journal <实际相关持久账本>
```

prepare-activation 在用户确认、安全交接、实际账本无 pending 后，备份旧四套技能、复制并验证新版到单独路径，**不修改旧技能根、不切换发现配置、不启动任何脚本**。若宿主有独占锁，传 `--host-lock <已存在实际宿主锁绝对路径>`；不能新建假锁，只有当前主控停住并实际核对所有相关账本（可能不是同一schema）才确认安全边界。多个账本分别传 --journal。未接入锁的运行器和其他主机无法由此命令强制阻止，安全交接仍由主控确认。备份可能含私有资料，只存本地，无共享。审查历史私有覆盖，再通过 Agent 的正式发现流程冷启动新根；从原根冷启动就是回滚，不热替换、不删旧版。新安装时可在已审阅完整包执行 install.py --manifest 本次清单 --target 未冲突目录，写入原始发布清单作为本机安装回执；没有清单只标未知，不作为完整版本证明。TLS 和 SHA 是传输/文件完整性，不是代码安全审核或签名授权。

Kit doctor 默认执行启动检查；使用 --offline 只是显示未核。Kit run 在读取设备或输入之前核版本和选型；最新未核时，必须经用户同意 --allow-unverified-version --approved-single-trial 且 --max-runs 1。正在运行的外部脚本保持现场，不为版本检查重新启动。

Kit 的程序化 run() 同样必须传由 prepare_launch(...) 生成的一次启动许可，先核版本与选型、绑定实际计划和脚本hash/局数；许可仅供立即启动（最长60秒），失效、重复用或变更文件都停在设备IO前。不能绕过CLI检查直接调用run。

网络请求仅对瞬时超时、连接中断、临时DNS失败与有限临时HTTP状态重试2次（退避0.5/1s）；证书错误、403、永久DNS、重定向、大小及SHA异常立即失败，不降级。

### 匿名安装/更新统计
实际选定新版Skill根并联网核验完整hash后，运行 `kit.py doctor --confirm-activation`；普通诊断/暂存不计成功。设置 FGP_TELEMETRY=0 可禁用主动上报，网络失败不阻塞执行。安装事件仅包含版本、类型、一次性编号及测试标记；服务器额外汇总文件响应与版本检查。


### 匿名转化统计（preview.13）
- 官网复制生成一次随机流程编号，7天内用于关联复制、完整文件SHA校验、经选定安装根联网doctor确认、首次真实成功任务。使用 install.py --target <独立安装目录> --flow-id <复制指令中的UUID>；更新时另传 --previous-root <已验证旧根>，不覆盖旧版。若安装方式不同、不传编号或已过期，事件只能独立汇总，不推测用户身份。
- 完整文件返回数不等于完整下载；完整包校验下载必须经过逐文件大小与SHA-256核验；安装需实际复制并选择验证过的安装根，运行 kit.py doctor --confirm-activation。纯手工安装无安装回执时不计安装成功。
- kit.py run 仅在真实设备结算 commit、完成授权周回并成功返回后自动报告一次成功任务，按安装根及版本区分首次与重复；不传游戏任务内容、Box、账号、设备、凭据、IP或指纹。启动、读Skill、版本检查、doctor、演示、模拟、试验与失败不算实际成功调用。
- 其他经过授权、已经得到真实成功结果的有意义任务（例如完成实机Box盘点，或成功查询并交付真实数据），Agent可执行 kit.py report-success --confirmed-real-task-result。它是客户端主动确认，并非服务器独立证明；禁止在只是读取文档、检查版本、doctor、模拟、测试、失败或没有真实结果时执行。
- 测试需先设 FGP_TELEMETRY_TEST=1，隔离安装路径；测试安装的事件继续标记为测试，默认统计排除。设置 FGP_TELEMETRY=0 或首次安装使用 --no-telemetry 永久关闭该安装根的匿名事件（也可创建 .fgp-no-telemetry 空文件）。普通网页和文件请求仍有聚合访问计数。未上报不等于执行失败，网络失败不会阻止主任务。
