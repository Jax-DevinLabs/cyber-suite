# bikini 主题总规格书（项目经理下发，各角色照此执行）

> 项目：赛博桌面摆件 ESP32-S3 + 1.54" 240×240 RGB565 屏
> 目标：复刻参考视频（抖音 7719130935626714394，"1.54 寸屏+30mm 分光棱镜赛博鱼缸"）的内容效果——
> 霓虹线稿精灵（海绵宝宝/派大星/水母/鲸鲨/小鱼/水草），远处小而暗、近处大而亮，暗底强辉光。
> **独立新主题，id = `bikini`，绝不改动现有 6 个主题（aquarium/fireworks/halloween/neon/sponge/winter）的任何文件。**

## 一、目录与产物

- 美术原图（AI 生成 PNG）：`device/docs/ref/bikini/src/*.png`（1024 级原图，入库留档）
- 烘焙产物：`device/firmware/themes/bikini/bikini_sprites.bin` + `bikini_index.py`
- 主题代码：`device/firmware/themes/bikini/theme.json` + `theme.py`
- 验证产物：`device/docs/ref/bikini/preview_montage.png`（全部帧解码拼图）+ 整缸仿真截图
- 临时脚本一律放 `device/tools/_bikini_*.py`，收工移工作区 `_待删除/`

## 二、美术规格（美工角色）

画法：**霓虹灯管线稿**——纯黑背景，单一色相细亮线（核心线 1~2px）+ 柔和光晕，简约几何轮廓，
无填充面、无文字、无水印、无背景元素，主体居中。

| key | 内容 | 视角 | 色相 | 数量 | 画幅占比（主体高/画布高） |
|---|---|---|---|---|---|
| sb | 海绵宝宝（站立，大圆眼+两颗门牙+方身体波浪边+短裤） | 正面 | 亮黄 | 1 | ~0.72 |
| pj | 派大星（站立海星，微胖，手臂自然下垂微张） | 正面 | 亮粉 | 1 | ~0.70 |
| jelly | 水母（钟形伞+5 条波状触须，触须占下 40%） | 正面 | 青蓝 | 1 | ~0.66 |
| whale | 鲸鲨（大，张嘴，侧视，身体细长带背鳍尾鳍） | 侧面 | 浅青 | 1 | ~0.5（横向占 85%） |
| fish_a | 小热带鱼（侧视，普通鱼形+三角尾） | 侧面 | 亮绿 | 1 | ~0.42 |
| fish_b | 小热带鱼（圆润型，与 fish_a 区分） | 侧面 | 橙色 | 1 | ~0.42 |
| weed | 一丛水草（3~5 条从底部升起的波浪长叶） | 正面 | 绿 | 1 | ~0.78 |

提示词模板（美工可按 ai-image-control-expert 方法论润色，但不得改风格关键词）：
`"Neon sign wireframe line art of <主体>, <视角>, thin glowing <色> outline lines with soft neon glow halo, pure black background, minimal geometric cartoon contours, no fill, no shading, subject centered occupying <占比> of frame, no text, no watermark"`

约束：
- 每张图独立生成，主体必须完整不裁边
- 生成后自检：黑底是否纯净（RGB 均值 < 12）、线条是否连续闭合可提取、颜色是否单一色相
- 不合格就重生成（换 seed/调 prompt），最多 5 轮；ImageGen 失败重试，连续失败换可用模型
- 交付：PNG 落盘 `device/docs/ref/bikini/src/<key>.png` + 一句话自检报告

## 三、矢量化与烘焙规格（资产角色）

流程（复用鳐鱼项目验证过的 OpenCV 提轮廓流程）：
1. 颜色阈值提取该色相的亮线 → 形态学 CLOSE 连线 → findContours(RETR_EXTERNAL) →
   approxPolyDP(0.001~0.002×周长) → 按弧长均匀重采样 → 归一化到目标像素尺寸
2. 帧动画全部由**烘焙期形变**生成（保证帧间形状一致，这是本方案的核心优点）：
   - `sb`/`pj`：2 帧 idle（整体 y 平移 ±2px + 底部锚定的 3% 纵向压缩交替）
   - `jelly`：4 帧（钟形伞绕伞底心 y 缩放 1.0/0.92/0.86/0.92，触须相位滞后反向）
   - `whale`/`fish_*`：4 帧摆尾（轮廓尾部 30% 点按 sin(phase-u·1.2)·amp·(u^1.3) 横向偏移，
     尾根 0 → 尾尖最大 amp≈宽度 8%）
   - `weed`：3 帧摆动（叶顶 x 偏移 ±3px 正弦，根部钉死）
3. 镜像帧：whale/fish 全部再出一套 x 镜像（游向翻转）
4. 辉光烘焙：先画 2px 暗色同色相打底（亮度 ~35%），再叠 1px 亮核心线（参考
   `tools/bake_neon_sprites.py` 的"细亮线+微光晕"画法，区段化存储格式**直接复用**
   neon 的 bin+index 格式——读 `firmware/themes/neon/theme.py` 的 `blit_sprite`/
   `_px_fb` 和 `neon_index.py`、`tools/bake_neon_sprites.py` 的写入端，格式必须逐字节一致）
5. 命名（与 neon 索引兼容）：`<key>_<dir>_<frame>`，dir∈{1,-1}，站立角色 dir=1 一套即可
6. 自检：解码全部帧拼 montage PNG，肉眼核对形状/辉光/无撕裂

## 四、主题代码规格（开发角色）

- `theme.json`：仿 neon 的 schema（params：鱼速/草速/游速缩放；actions：投喂/加鱼/敲击彩蛋），id=bikini，name=比奇堡霓虹缸，ver=1.0.0
- `theme.py`：以 `themes/neon/theme.py` 为骨架（复制改），**必须保留 blit_sprite/精灵加载实现**，
  内容：
  - 游泳层（远中近三层纵深，模拟视频的"3D 空间"）：远层 fish_a/b 缩放 0.7+调暗、
    中层 jelly/whale 1.0、近层偶尔 1.2 大个体；恒速巡航+缓转弯+调头镜像切换（带 2 帧过渡）
  - 海底/背景：纯黑底 + 少量浮游光点（程序化）+ weed 摆动 + sb/pj 站在底部中央两侧（idle 动画）
  - 气泡程序化上升（复用 neon 的气泡画法思路）
  - 敲击/投喂互动沿用 neon 的框架行为
- 性能红线：**PC 仿真 median ≤ 12ms/帧**（板端预算 ~50ms），精灵 blit 用区段化直写，
  禁止逐像素 Python 循环画大图
- 自检：无头仿真（Canvas(240,240)+Theme(fake api)，sys.path 加 firmware 根**和主题目录**，
  参照归档脚本 `_待删除/cyber_v10_debug/_verify_neon_sim.py`）跑 40s 抓 8 帧拼图，无报错无花屏

## 五、集成与验收（项目经理）

- git commit（只进：themes/bikini/ 全部 + docs/ref/bikini/ 源图；临时脚本不入库）
- 上板：mpremote cp 主题目录 → `machine.reset()` 硬复位 → HTTP 切主题验证（**不覆盖用户的当前主题配置以外的任何东西**）
- 验收标准：板端能切到 bikini 主题、画面无花屏、帧率 ≥15fps、海绵宝宝/派大星"画得像"
