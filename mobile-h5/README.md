# mobile-h5 · 手机端管理后台

设备主人在手机浏览器里用的"遥控器"。扫码即用，不装 App。

## 它要解决的问题

选主题、调参数、按互动按钮（投喂/钓鱼/放烟花/摇一摇暴雪）、看设备状态。

## 核心设计原则（最重要的一条）

**H5 不认识任何主题。**

界面 100% 由设备/主题包给的 `theme.json` 生成：

| schema 字段 | 渲染成 |
|---|---|
| `params[].type = int` | 滑杆 + 数值 |
| `params[].type = bool` | 开关 |
| `params[].type = enum` | 分段按钮 |
| `params[].type = color` | 取色盘 |
| `actions[]` | 一排大按钮 |
| `events[]` | 监听后做反馈（震动/闪屏/音效） |

所以：**新增主题不需要改 H5、不需要发版**。出现 `if (theme === 'winter')` 就是架构错误。

## 结构

```
mobile-h5/
├─ README.md
├─ docs/            交互稿、状态机、真机适配记录
├─ rules/           H5 专属约束（禁硬编码主题、首屏体积）
├─ scripts/         开发/构建/部署脚本
├─ src/             源码
│  ├─ pages/        主题墙 / 控制面板 / 钓鱼
│  ├─ components/   ParamSlider、ActionPad…
│  └─ transport/    http.js / mqtt.js（协议见 ../../docs/02）
├─ public/          图标、字体
└─ tests/
```

## 传输层（按阶段）

1. **局域网**：`fetch('http://<设备IP>/api/...')`，零依赖，先跑通手感。
2. **公网**：MQTT over WSS（HiveMQ / EMQX 免费额度），页面部署 Cloudflare Pages（免备案）。

两层共用同一份报文（`../../docs/02-设备与网页通讯协议.md`），所以传输层可替换。

## 状态

⬜ 未开始（等 `device` 的局域网桥 + 协议确认）
