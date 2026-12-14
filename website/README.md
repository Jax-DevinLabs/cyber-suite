# website · 官网 / 主题商店 / 独立站

第一版只做三件事：**讲清楚产品 · 展示主题 · 让人下单或留下联系方式**。

## 页面结构（v1）

```
/                 落地页：一句话 + 设备实拍视频 + 3 个主题 GIF + 价格/预约
/themes           主题墙：一格一个主题（GIF + 名称 + 参数 + 下载/安装）
/themes/<id>      主题详情：动效大图 + 能调什么 + 兼容固件版本
/download         固件下载 + 在线烧录（WebSerial，Chrome/Edge）
/docs             接线、烧录、常见问题
/forum            论坛（v2，第一版先留入口）
```

## 主题格子怎么来

`themes/<id>/theme.json` + `preview.gif`（由仓库脚本生成）：

```bash
python ../scripts/snapshot_theme.py --theme fireworks --gif out/fireworks.gif
```

构建时扫描 `device/firmware/themes/*` 自动生成页面，**加主题不用改官网代码**。

## 在线烧录（v1 方案）

- 用 **esptool-js**（浏览器 WebSerial）烧"通用固件 .bin"，USB 只烧一次。
- 换主题**不走 USB**，走 H5 在线安装（WiFi 下发主题包）——这才是正确的产品形态：
  用户买的是设备，不该每次插线。
- 所以**不需要**给每个主题单独编译固件，省掉 ESP-IDF 工具链。

## 结构

```
website/
├─ README.md
├─ docs/            信息架构、文案、SEO、烧录页交互说明
├─ rules/           官网专属约束（首屏体积、SEO、图片规范）
├─ scripts/         构建、部署（Cloudflare Pages）
├─ src/  public/
└─ tests/
```

## 状态

⬜ 未开始（等 device 出 3 个主题的 GIF + 一段实拍视频）
