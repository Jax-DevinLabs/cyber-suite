# 版本管理规范（cyber-suite）

> 建立日期：2026-12-17
> 起因：本地 H5 与线上发布版割裂、回滚靠临时备份、溯源困难。
> 目标：**每次迭代留版本号 + 归档快照，不覆盖旧的；固件与 H5 分版本线管理。**

## 一、两条独立版本线

| 版本线 | 代码位置 | 版本号规则 | 当前版本 |
|---|---|---|---|
| 固件（fw） | `device/firmware/` + 板子 `/` | `fw-YYYY.MM.DD`（构建日期） | `fw-2026.12.17`（归档在 `device/releases/fw-2026.12.17/`，从板子实拉） |
| 控制端（h5） | `mobile-h5/prototype/` | `h5-v主.次.补`（语义化） | `h5-v1.1.0`（恢复中） |

两条线**物理独立**：改固件不动 H5，改 H5 不动固件；提交信息必须标明改的是哪条线。

## 二、归档目录

### 固件 `device/releases/fw-YYYY.MM.DD/`
从**板子实际运行的文件**拉取归档（`mpremote connect COM5 fs cp :/xxx 本地路径`），保证归档=真机现状，不是"我以为的代码"。
- 含 `main.py`、`core/*.py`、`themes/*/theme.py|json`
- `cfg.json` 含账号密码 → **仅本地归档，不进 git**

### 控制端 `mobile-h5/prototype/`（working copy）
当前唯一 H5 版本 = `h5-v1.1.0`（标题栏有可见徽标）。
- 每次迭代前把当前 working copy 压缩归档到项目外 `_archive_cyber_*/`，项目内只留一份 working copy
- 不再在项目内堆 `versions/` 历史快照（2026-12-17 老板要求：只保留可上线的两个版本）

## 三、当前保留版本（2026-12-17 清理后）

| 版本 | 内容 | 位置 | 状态 |
|---|---|---|---|
| h5-v1.1.0 | 主题秒同步、真抓帧、丰富按钮（春节6按钮/万圣夜6按钮） | `mobile-h5/prototype/` | ✅ 可上线（待账号发布） |
| fw-2026.12.17 | 板子现状：托举刚体旋转、双桥、ping秒回、抓帧回传 | `device/firmware/` + `device/releases/fw-2026.12.17/` 归档 | ✅ 可上线 |

历史版本（releases v1.0~v2.1、h5 v1.0.0、_待删除 垃圾）已于 2026-12-17 清理出项目，
备份在 `D:\projeck_work\_archive_cyber_cleanup_20261217\`（3 个 tar.gz，可恢复）。

## 四、迭代流程（强制）

1. 改任何代码前：`cp -r mobile-h5/prototype mobile-h5/versions/h5-vX.Y.Z-说明/`（归档当前）
2. 在 `mobile-h5/prototype/` 上改，改完验
3. git commit 信息格式：`[h5 vX.Y.Z] 说明` 或 `[fw YYYY.MM.DD] 说明`
4. 发布到线上：用有权限的账号，发布后在本文件记录"线上版本=X"，并抓线上 md5 存证
5. 回滚：从 `versions/` 或 `releases/` 对应目录拷回 working copy，不重新造

## 五、为什么之前会割裂（教训）

- 20:07 发布成功后，后续发布均失败（`SITES_ACCOUNT_MISMATCH`：应用属另一账号）→ 本地改了几十次，线上一次没更新
- 我在同一条 commit 里混改固件和 H5，溯源困难
- H5 无版本号、无归档，回滚只能靠临时备份 → 本次已补齐
