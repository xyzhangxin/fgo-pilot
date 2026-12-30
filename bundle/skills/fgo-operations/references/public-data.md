# FGP 公共数据：先按 ID 查询，再核国服实机

本参考仅用于读取公开的 FGO 资料与纸面配队，不接游戏私有接口、不读取账号、登录态、认证信息，也不控制设备。不要下载整套游戏库、图像、语音、剧情或资源包；不要转载站点全文/整表/整个数据文件。私有 Box 与公共数据分开保存。

## 优先级和最省时路线

1. **当前国服实机 + 官方公告**决定可打关卡、阶段、强化是否已开启/完成、当前血量/耐性、特攻、羁绊、材料和上限。先核账号实际从者、宝具、技能等级、芙芙、冠位星图、礼装及助战。官方公告决定开放时间（北京时间）；JP 未来视不能冒充 CN。
2. **Atlas Academy API**优先取 CN（2026-12-25 已验证 CN basic、nice、礼装）。CN 缺字段且 JP/NA 有时，只用于明确标注的参考，并与国服强化/实机复核。中文俗称先查中文名，按从者 collectionNo、id、职阶和稀有度消歧；同名金时有狂/骑两张，不能按名称合并。
3. **Mooncell** 是快速中文补充：单页 pageid/lastrevid → sections → 只读取目标章节。用于国服强化、关卡说明、掉落与活动时间，不能把 Wiki 页面中的日服和国服栏混用。实时柱子余量、已经打完的决断战/降耐性仍然读实机。
4. **Chaldea** 的单个公开映射文件用于中文名/特性歧义；Laplace 用作伤害、NP 和战斗流程交叉验证，指定服务器、强化版本和最低随机数。未实现的敌方机制必须明示，不采用模拟高roll作为稳定阈值。
5. 本地已有缓存时先读缓存，不为一次查询拉完整 JSON 数据集；确需批量查数百个对象才考虑提供方的轻量 basic 索引，先 HEAD 看体积与许可，按需求取用；不得把全量数据文件/素材/账号资料放进 FGP 或社区。

## 可运行工具（仅 Python 3 标准库）

在 fgo-operations 目录运行；不需 pip、不启动 ADB、不记录账号，不会预拉任何数据库，所有命令仅请求对应单条/小型公开资料。建议从一条具体查询开始。

~~~bash
# 版本指纹：查一次，记录CN hash（勿在每个查询前重复请求）
python3 scripts/public_data.py atlas-info
# 先小索引消歧；同名金时实际返回骑阶115、狂阶51
python3 scripts/public_data.py atlas-search CN servant '坂田金时'
python3 scripts/public_data.py atlas-search CN equip '黑之圣杯'
# 选定collectionNo或明确ID后查单条；加 --field 只输出需要的字段
python3 scripts/public_data.py --version-tag a23dae --field skills.0.functions atlas-unit CN servant 51
python3 scripts/public_data.py --field noblePhantasms atlas-unit CN servant 51
python3 scripts/public_data.py atlas-unit NA servant 51
# 已知关卡ID和phase才查，不从关卡名称瞎猜ID；下面ID以变量代替
python3 scripts/public_data.py --field stages atlas-quest CN "$QUEST_ID" "$PHASE"
# 小常量/属性、卡色倍率、相性、特性
python3 scripts/public_data.py atlas-constant JP class
python3 scripts/public_data.py atlas-constant JP attribute
# Wiki页面修订与章节目录；选择实际章节编号取得该片段
python3 scripts/public_data.py mooncell-info '坂田金时'
python3 scripts/public_data.py mooncell-sections '坂田金时'
python3 scripts/public_data.py mooncell-section '坂田金时' 4
# 查单个中文映射，返回精确匹配而不是整张字典
python3 scripts/public_data.py chaldea-map servant '坂田金时'
python3 scripts/public_data.py chaldea-map trait 1
# 已有缓存时不发网络；遇故障且明确允许才使用过期缓存
python3 scripts/public_data.py --offline atlas-search CN servant '坂田金时'
python3 scripts/public_data.py --refresh --allow-stale atlas-search CN servant '坂田金时'
~~~

a23dae 是一次实测历史 CN 指纹，不是最新值；应使用实际 atlas-info 返回的 CN hash。若 URL 对应资料更新过，使用新 version-tag 或 --refresh。每次输出来源 URL、HTTP 状态、读取时间、结果SHA、缓存状态与结果；字段路径从实际 schema/对象核对，不自行猜测。不支持的字段会报错而不是填零。

缓存按 URL、版本标签及内容型别隔离，默认在 ~/.cache/fgp-public-data。首次冷读通常比重复读取慢；命中 TTL 不联网，过期/--refresh 有 ETag 或 Last-Modified 就条件请求，304 重用旧数据并更新时间；无缓存头时按 TTL 与 /info hash 控制（Atlas API 动态端点实际 no-cache，不能承诺服务端304）。缓存默认单条最多 750 KB，限制128项/32 MiB，只有公开数据。活动/关卡默认短TTL（5分钟），其他按内容1小时至1天；关键资源操作前重新核实CN版本和实机。429 尊重 Retry-After、停止本轮；403/认证/挑战不绕过；错误不会覆盖正常缓存。--offline 显示 cache 或 stale 标记；任何 stale 不作为自动消费或最新活动依据。少量串行查询即可，避免请求风暴、持续轮询、无界重试。

## Atlas Academy API

- [提供方接口说明](https://api.atlasacademy.io/docs)；[API 源码/导出文档](https://github.com/atlasacademy/fgo-game-data-api/blob/master/app/main.py)；[数据版本](https://api.atlasacademy.io/info)。返回地区的 hash/timestamp，以请求时实际值为准。
- GET /basic/CN/servant/search?name=中文名、/basic/CN/equip/search?name=中文礼装名，JP/NA同一路径换地区。basic从者含 id、collectionNo、name、className、attribute、traits、rarity、atkMax；礼装数据按实际返回字段。atkMax 不是玩家实机 ATK。
- GET /nice/CN/servant/{collectionNo_or_id}、/nice/{region}/equip/{id}（礼装详情路由见官方文档）；CN/JP 单条从者详情实测。nice字段实际包括 skills（id、num、condQuestId、strengthStatus、functions）、noblePhantasms、traits、atkMax、atkGrowth 等；同槽技能/同宝具存在多个强化记录，必须匹配实际通关/强化态，不能简单取最后一条。JP 可用 ?lang=en 辅助；国服优先用自己的中文返回。
- 已确认具体 questId + phase 时，按文档 GET /nice/{region}/quest/{quest_id}/{phase}；实际敌方 stages 是否有完整血量、技能、掉落和稀有分支要核。该任务未做任意关卡全数据查询，所以此端点为文档验证，不能把空数据当不存在。查活动时优先实机和官方公告。
- 对批量检索可用文档的 /export/{JP|NA}/basic_servant.json、basic_equip.json、basic_war.json、basic_event.json 等（轻量索引）；CN basic_servant.json 只做过HEAD，实际 Content-Length 498486，未拉取整索引。单对象查 search/nice 更节省。不要拉取完整 nice_servant_lore、asset_storage、BGM/图片或全部游戏库。
- 伤害常量优先查询小 JSON：/export/JP/NiceClassAttackRate.json、NiceClassRelation.json、NiceAttributeRelation.json、NiceCard.json、NiceConstant.json、NiceBuffList.ActionList.json、nice_trait.json（JP/NA路径有文档，CN对应小常量是否存在还需核验）。数值比例不可直接把整数当倍率；例：实测 Berserker 职阶攻击系数1100表示1.1。不同字段按各自 schema/文档换算。

### 伤害计算与NP核对

[Atlas Academy 伤害公式与字段映射](https://github.com/atlasacademy/fgo-docs/blob/master/deeper/battle/damage.md) 是计算依据。把攻击/防御、卡色/卡耐性、威力/宝威、特殊抗性、宝具特攻及特殊伤害倍率分桶，先分清相加还是相乘。ATK取当前玩家/助战面板，单体宝具以最低 roll（常见0.9，需核版本/特殊规则）计算，0.23 基础常数与职阶攻击系数、克制、天地人、宝具倍率一起作用；不要把宝具段数乘总倍率或把防御穿透当特殊耐性穿透。最终分别核每发宝具伤害和初始/技能/回收NP，至少记下每个假设、强化状态、是否有随机成功、关卡/冠位加成和弱化；有复杂敌技、破条、临时耐性、活动追加或后排拐时以完整公式/Laplace日志与实机一局校准，不把近似公式当真实下限。只花授权资源做最有价值的实测，不因网上数字高就开自动连战。

## Chaldea：映射与 Laplace

现行公开 [chaldea-data](https://github.com/chaldea-center/chaldea-data) 的 mappings（旧 [chaldea-dataset](https://github.com/chaldea-center/chaldea-dataset) 已于2022-05-23归档，不是最新源）。只查必要映射：
- https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/mappings/svt_names.json
- https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/mappings/ce_names.json
- https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/mappings/trait.json

键可能是JP原名或字符串数字ID，值含 JP/CN/TW/NA/KR；CN名字相同也不能拿来当唯一ID。使用提供者现有映射，不登录，不读取玩家导入/抓包，不复制整个dist、wiki、dataset-text.zip或图标包。GitHub REST如 rate limit，停止REST请求，已有公开文件直链可以按其正常用途访问，但不规避限流或认证。

[Chaldea 中文文档](https://docs.chaldea.center/zh/)；[Laplace 编队](https://docs.chaldea.center/zh/laplace/team) 与 [战斗模拟](https://docs.chaldea.center/zh/laplace/battle)。官方文档说明通过关卡ID/URL自动读取仅支持JP/NA，默认强化按JP活动日期。CN必须手动核对当前活动/决断状态、实机强化和星图；Atlas CN公开数据与Laplace自动读取范围不可混为一谈。手动选择CN的实际关卡/自定义已核机制、从者实际技能/宝具/芙芙、礼装、特性和固定随机低值；模拟日志交叉核验伤害和NP。明确区分尚未实现的敌方特殊技能、强制充能或人为自定义技能，不用这些设置证明实战可行。用户的私有 Chaldea Box 只在明确授权后做只读自查；本工具不提供账户同步。

## Mooncell 与 B站公告

官方公开 [MediaWiki API](https://fgo.wiki/api.php)，[Mooncell 对API说明](https://fgo.wiki/w/话题:V5kxjqtxer19oz22)，[关卡配置说明](https://fgo.wiki/w/模板:关卡配置)。GET action=query&format=json&formatversion=2&titles=页名&prop=info 返回 pageid/lastrevid；action=parse&page=页名&prop=sections&format=json&formatversion=2 返回章节编号；用 action=parse&page=页名&section=编号&prop=wikitext 取得目标章节（按页面今日章节，不沿用历史编号）。只提取相关数值和引用，不读取语音、剧情等无关内容。Wiki未提供ETag时使用 lastrevid 作为修订指纹。对SMW不猜属性、不循环扫描；公开API不通就正常浏览具体页面或使用缓存，遇挑战停止。不可重复主线掉落可能只列必定项，不据此推导掉率。

官方国服公告列表 https://game.bilibili.com/fgo/news.html 与 https://www.biligame.com/detail/?action=5&id=49 。列表HTML可能只是JS壳（200不代表读到了公告）；本次用独立临时 Chromium 正常渲染已取得公告列表（无需登录，约57 KB DOM），能定位终章相关条目。优先正常网页呈现、从官方列表或Mooncell的明确国服官方链接打开具体公告，核标题/发布日期/更新日期、北京时间、开放顺序、资格与维护；不猜私有接口或使用逆向认证。若公告不可达，引用已验证网页来源并标记待确认，不能把日服日期或玩家转述当作国服公告。

## 2026-12-25 Ubuntu 单次公开读取实证

以下为不同网络条件下的单次体积和实测耗时，非长期延时保证；不含图片/音频，不含用户私有信息。

| 端点/动作 | 结果 | 耗时/响应体 |
|---|---|---|
| Atlas /info | 200；CN/JP/NA等hash与timestamp；其中一次SSL握手超时，之后成功 | 1.97s / 231 B（另一次6.14s） |
| basic/CN/servant/search 坂田金时 | 200；#115 Rider、#51 Berserker | 2.43s / 2,131 B |
| nice/CN/servant/51 | 200；ATKMax12712、3技能、2宝具版本；强化宝具condQuestId存在 | 3.55s / 133,350 B |
| basic/CN/equip/search 黑之圣杯 | 200；#48、ATKMax2400 | 1.58s / 234 B |
| basic/NA/servant/search Sakata Kintoki | 200；2条、地区/ID/职阶可消歧 | 1.38s / 2,157 B |
| nice/JP/servant/51?lang=en | 200；19 traits、3技能、2宝具版本 | 2.39s / 146,759 B |
| JP NiceClassAttackRate | 200、ETag+Last-Modified；If-None-Match 实测304 | 1.40s / 1,912 B；304 1.38s |
| CN basic_servant export HEAD | 200，Content-Length 498486、ETag；未GET | 2.50s |
| Chaldea trait、svt_names | 200、各地区字段/ETag；GitHub contents REST 403 rate limit，已停止 | 1.55s/60,749 B；2.03s/92,633 B |
| Mooncell query/info 坂田金时、parse/sections | 200；pageid3500、lastrevid560580；章节目录实际可得 | 0.25s/264 B；0.19s/4,693 B |
| B站官方新闻列表及游戏中心 | 200，正常官网标题/ETag；初始HTML未含终章公告文本；正常Chromium渲染57,204 B DOM，确认带终章12月20日公告条目 | 0.25s/3,802 B；0.44s/25,763 B |

记录统计只作为查询策略依据，不发表全量数据库；任何未实际查询的 endpoint（例如单CE详情、具体phase、目标章节wikitext、其他映射、Laplace模拟）明确注明文档路径，使用时再核。

已安装 CLI 的独立实测：同一 CN 金时 basic 查询首次真实 HTTP200 约1.93秒/2,131 B，第二次显示 fresh-cache；--offline 端到端约43毫秒（同条缓存），两个从者ID保持一致。10项离线测试覆盖304、版本指纹、过期/离线、429/403、错误/超体积、不同host拒绝、同名消歧和缓存SHA等边界。

