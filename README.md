# Cyber Suite · 赛博主题设备

一块 **ESP32-S3 N16R8** + **240×240 屏** + 纯黑背景的"发光物体"设备。
设备里跑的不是写死的动画，而是**可插拔的主题**：鱼缸、春节烟花、冬季圣诞、万圣节……
用户在手机网页里选主题、调参数、投喂/钓鱼/放烟花，官网负责展示、分发、烧录。

## 目录地图

```
cyber-suite/                    项目位置：D:\projeck_work\cyber-suite
├─ device/                      ① 开发板（电脑里的这一份是唯一真源）
│   ├─ VERSION                  当前版本号（1.0.0）
│   ├─ firmware/                烧录永远从这份推 → 板子根目录
│   │   ├─ main.py              引导：不画任何东西，只调度主题
│   │   ├─ core/                框架：canvas / display / themes / config / bridge
│   │   └─ themes/              主题插件（一个目录一个主题）
│   ├─ releases/vX.Y.Z/         封版快照（备份，可直接回滚覆盖 firmware/）
│   ├─ backup/                  板子回读备份（换机/救砖用）
│   ├─ tools/                   烘焙 / 打包脚本
│   ├─ preview_studio.py        预览台：本地实时渲染 + 连板子看真机画面（STUDIO.bat 双击）
│   └─ PREVIEW.bat              双击预览（可带主题名：PREVIEW.bat winter）
├─ mobile-h5/                   ② 手机端 H5 管理后台（未开始，当前用板载网页）
├─ website/                     ③ 官网落地页 / 主题商店（未开始）
├─ esp32-simulator/             通用桌面模拟器（被 device 调用）
├─ docs/                        跨项目文档（8 份：产品/框架/协议/命名/路线图）
├─ rules/                       全局规则（AI 协作、代码规范、仓库卫生）
├─ scripts/                     仓库脚本（seal.py 封版 / 抓帧 / 主题校验）
└─ releases/themes/             主题包 .ctheme 归档
```

## 版本与封版（重要）

| 规则 | 做法 |
|---|---|
| 唯一真源 | `device/firmware/`（板子只是运行端，永远从电脑推） |
| 加主题/大功能 | 次版本 +1（1.0.0 → 1.1.0） |
| 修 bug/小改 | 修订号 +1（1.0.0 → 1.0.1） |
| 封版 | `python scripts/seal.py 1.1.0`（或 `--minor` / `--patch` 自动升） |
| 封版产物 | `device/releases/v1.1.0/firmware/` 完整快照 + RELEASE.md + git tag |
| 回滚 | 把 `device/releases/vX.Y.Z/firmware/` 覆盖回 `device/firmware/`，重新烧录 |

封版脚本会：写 VERSION → 复制快照（含精灵 bin）→ 生成 RELEASE.md → 打 git tag。
**封版快照里的 .bin 会入库**（`.gitignore` 里对 `device/releases/**` 开了白名单），保证备份完整。

## 三个子项目各管一段

| 目录 | 是什么 | 谁在用 | 依赖谁 |
|---|---|---|---|
| `device/` | 板子上的固件 + 主题插件 | 买设备的用户（无感） | 无 |
| `mobile-h5/` | 手机浏览器里的遥控器 | 设备主人 | 设备协议（docs/02） |
| `website/` | 官网、主题商店、烧录、论坛 | 访客 / 付费用户 | 主题包 + 固件包 |

**关键解耦**：三个项目之间唯一的合同是
**`docs/01-主题框架设计.md`（主题长什么样）** 和 **`docs/02-设备与网页通讯协议.md`（怎么说话）**。
这两份文档改动要三方同步，其它随便各自演进。

## 快速开始

```bat
:: 看设备效果（不需要板子）
cd device && PREVIEW.bat              :: 默认烟花
cd device && PREVIEW.bat winter       :: 指定主题

:: 实时预览台（浏览器里看，可切本地渲染 / 真机画面，带同步按钮）
cd device && STUDIO.bat               :: 或 python device\preview_studio.py --theme winter
python device\preview_studio.py --theme fireworks --no-browser --port 8765

:: 给官网出主题 GIF
python scripts\snapshot_theme.py --theme fireworks --frames 80 --gif out\fireworks.gif
```

烧录到板子：把 `device/firmware/` 下全部内容传到板子根目录，复位即可。
详见 `device/docs/烧录与接线.md`。

## 当前状态

| 项 | 状态 |
|---|---|
| 主题插件框架（core + 热切换） | ✅ 已跑通，管理端 4 个主题可切换（另 1 个隐藏） |
| 管理端（板载网页） | ✅ 主题选择 + 按各主题 actions 动态生成按钮，900ms 轮询（隐藏页停），点击即时反馈；HTTP 响应 ~50ms |
| 鱼缸主题（neon） | ✅ 40ms/帧，鱼（≤3·异色）/水母（3色）/蝠鲼鳐鱼/海马/螃蟹/海星/珊瑚/水草/气泡/投喂 |
| 赛博鱼缸（aquarium） | 🟡 第一代移植版 351ms/帧，**hidden 隐藏**（仍在固件作素材来源，管理端不显示） |
| 春节烟花（fireworks） | ✅ 除夕村口舞狮夜景：牌坊（飞檐瓦楞/牌匾/春联/四只低频轻摆的红灯笼/鞭炮串）+村屋暖窗拱门，两座建筑整体下移 20~24px、直落画底（无地面），上方留出约百像素纯天空给烟花绽放；夜空 9 种花型轮换（菊花/双色环/垂柳/土星环/心形/五角星/风车/银冠闪烁/二次爆裂）；舞狮金鬃大头、穿花布身、四腿对角步、点头张嘴眨眼、转身压扁、偶尔跃起，身边跟着提灯笼的虎头帽小朋友；狮头/童身/童头/绒球/灯身全在 setup 预渲染成小精灵，每帧只做 blit_key 透明贴图（不再逐像素填充），49~53ms/帧 |
| 冬季圣诞（winter） | ✅ 圣诞夜小镇：弯月星空远山+尖顶教堂（钟面/彩窗/十字架）+两座雪顶木屋（暖窗/门灯）+松树/雪人/栅栏/路灯/雪地脚印；圣诞老人麋鹿雪橇环绕飞行，默认零星小雪、摇一摇暴雪；圣诞老人按需召唤/送走（按钮随状态变）；静态景预渲染+线段表，44ms/帧（召唤圣诞老人时 53ms/帧） |
| 万圣节夜（halloween） | ✅ 霓虹线条鬼屋山丘夜景：满月+薄云+鬼屋（窗光闪/烟囱冒烟）+枯树挂南瓜灯+猫头鹰+墓碑+栅栏+前景大南瓜+幽灵+绕月蝙蝠+落叶+低雾；静态景预渲染+每帧叠画动态元素，42ms/帧 |
| 手机 H5 独立后台 | ⬜ 未开始（当前用板载网页） |
| 官网 | ⬜ 未开始 |
| 公网通讯 | ⬜ 只有接口和空实现 |

路线与"先做哪个"的对比 → `docs/04-开发路线图.md`
