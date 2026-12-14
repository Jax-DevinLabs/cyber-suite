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
| 春节烟花（fireworks） | ✅ 放射线大烟花+火花+重力下坠+两侧红灯笼（春节符号），38ms/帧 |
| 冬季圣诞（winter） | ✅ 4层锯齿松树+对称彩球灯串/全套雪人/麋鹿雪橇**椭圆绕屏**飞行+尾迹，55ms/帧 |
| 万圣节夜（halloween） | ✅ 弯月+紫霓虹墓碑+枯树挂南瓜+枝头蝙蝠+青蝙蝠+锯齿幽灵，54ms/帧 |
| 手机 H5 独立后台 | ⬜ 未开始（当前用板载网页） |
| 官网 | ⬜ 未开始 |
| 公网通讯 | ⬜ 只有接口和空实现 |

路线与"先做哪个"的对比 → `docs/04-开发路线图.md`
