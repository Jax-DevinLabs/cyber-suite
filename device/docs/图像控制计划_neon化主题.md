# 通用控制计划：把真实画面帧受控转成 240×240 霓虹线条主题素材

> 万象图像控制专家 v2.2 产出。编译器角色：本文件给出控制意图与编译后的提示词；真正执行由宿主 ImageGen 完成，QA 基于实际回看的图像。

## Universal Control Plan（模型无关控制意图）

| 字段 | 值 |
|---|---|
| TARGET_MODEL | hy-image-3.5（宿主默认；不在已知 8 Adapter 内 → generic-fallback） |
| DELIVERABLE | 2 张 1:1 设定图：①海绵宝宝抓水母双人组 ②霓虹鱼缸生物组 |
| INTENDED_USE | 作为固件代码的造型锚点（不是直接贴到屏幕；主题由 cv.line/circle 绘制） |
| OPERATION | RESTYLE（保身份、换媒介）+ COMPOSITE（真实主体 + 霓虹背景元素） |
| REFERENCE_REGISTRY | Image 1 = IDENTITY MASTER（抖音真实帧裁图）；Image 2 = STYLE SOURCE（已有 neon 主题截帧，只取配色/发光语言） |
| SUBJECT_HIERARCHY | P0 两个角色身份 → P1 数量/站位 → P2 场景元素 → P3 霓虹风格 |
| CHANGE_SET | 仅渲染媒介：真实卡通上色 → 霓虹管亮线 + 暗辉光；纯黑底 |
| PRESERVE_SET | 派大星圆润五角身形/绿花短裤/憨笑、海绵宝宝长方身/大眼/龅牙/红领带、两人相对站位与高矮关系、水母伞盖+触须结构 |
| DEPENDENCY_CHANGE_SET | 换媒介后五官需按霓虹线条重新概括，但语义位置不变 |
| COUNT_CONTRACT | 双人组：派大星×1、海绵宝宝×1、水母 2~3、花云≥2、海草≥2；鱼缸组：鱼×2~3、水母×2、海马×1、螃蟹×1、海星×1 |
| SPATIAL_CONTRACT | 派大星在左、海绵宝宝在右；都在下部沙地；水母在上半部；黑底留白≥30% |
| TEXT_CONTRACT | 无文字（小屏主题不放字） |
| PRIORITY_STACK | Identity > Count/Spatial > Object > Scene > Style |
| STYLE/MATERIAL INTENT | MEDIUM=霓虹灯管；PROCESS=亮芯+外圈暗辉光；FORM=整数像素线条、无抗锯齿感；PALETTE=青/黄/粉/绿/橙高饱和亮线；FINISH=纯黑底无渐变 |
| OUTPUT_INTENT | 1:1、简洁线条、角色占画面 40%~55%、可在 240px 下辨识 |
| QA_GATES | G1 角色身份（IFS≥85，无 wrong-identity 硬失败）；G2 数量正确；G3 站位左右正确；G4 风格统一（霓虹管感、无写实阴影）；G5 无参考图污染（不把真人/水印带进来）；G6 小屏可读性 |

## 纠偏记录（为什么这次不一样）

前几版失败根因：用文字描述直接生成 → 模型重新"设计"角色 → 派大星变成水滴形/扁星、海绵宝宝脸型漂移。
本次按身份锁定协议：**以真实帧为 MASTER ANCHOR 做受控编辑（RESTYLE），明确 PRESERVE_SET，禁止重新设计角色**。

## 编译后的提示词（generic-fallback 原生输出）

### 提示词 A：海绵宝宝抓水母双人组

```
RESTYLE ONLY — preserve subject identity from Image 1.
Image 1 is the authoritative identity and layout reference.
Image 2 is a STYLE-ONLY reference: take neon-tube glowing outline language and palette; do NOT take its subjects.

PRESERVE (locked):
- left subject: pink starfish, rounded five-point body, green shorts with small flowers, wide goofy grin, two close-set eyes — same silhouette and proportions as Image 1
- right subject: yellow rectangular sponge, large round eyes, blue irises, two buck teeth, red tie, brown shorts — same silhouette and proportions as Image 1
- their relative positions (starfish left, sponge right) and height relationship
- 2 to 3 small pink jellyfish with dome-and-tentacle structure

CHANGE ONLY the rendering medium:
- convert to neon-tube line art on pure black background
- bright thin glowing outlines with a soft dark halo, like a neon sign
- flat saturated colors: yellow #FCD63E, pink #F88EBE, cyan #74D6F6, green #6CD88A, orange #FFAC48
- no gradients, no realistic shading, no text, no watermark

COMPOSITION: both characters in the lower half standing on a simple curved sand line; jellyfish floating in upper half; a few cyan five-petal flower shapes and green seaweed; leave black negative space ≥30%.
CRITICAL: do not redesign the characters, do not change their body shapes, do not add or remove characters.
```

### 提示词 B：霓虹鱼缸生物组

```
STYLE TRANSFER to neon-tube line art on pure black background, using Image 2 as STYLE-ONLY reference (palette + glow only, NOT its subjects).

SUBJECTS (count locked): exactly 2 small fish, 2 jellyfish, 1 seahorse, 1 crab, 1 starfish, several seaweed strands and a curved seabed line.
Each subject drawn with bright thin glowing outlines + soft dark halo; flat saturated cyan/pink/yellow/green/orange; no gradients, no realistic shading, no text.
COMPOSITION: seabed along the bottom, seaweed rising from it, subjects distributed in the water column with generous black negative space (≥35%).
CRITICAL: keep each creature's silhouette simple and readable at small size; do not add extra creatures.
```

## 参数与工作流（generic，不编造模型专属字段）

- 参考图：提示词 A 传 `[真实帧裁图, neon主题截帧]`；提示词 B 传 `[neon主题截帧]`。
- aspect_ratio=1:1；分辨率 1K 足够（锚点是造型，不是高清贴图）。
- 每主题先出 2 张候选，逐张过 QA_GATES；不过闸的按 Repair Matrix 做 R1 局部修复，两次不过则 R3 重锚。

## QA 结论（基于实际回看图像，2026-12-15）

| 候选 | G1 身份 | G2 数量 | G3 站位 | G4 风格 | G5 污染 | G6 小屏 | 判定 |
|---|---|---|---|---|---|---|---|
| A1 双人组 | **FAIL**（派大星瘦长五角、眼叠一起，ID-09+ID-02） | PASS | PASS | PASS | PASS | FAIL | 拒绝 |
| A2 R3重锚 | **FAIL**（仍尖顶水滴、眼位错，未回到权威锚点） | PASS | PASS | PASS | PASS | FAIL | 拒绝（two-strike） |
| B1 鱼缸组 | PASS（通用生物无身份锁） | PASS（2鱼/2水母/海马/蟹/海星各1） | PASS | PASS | PASS | PASS | **APPROVED_STATE** |

### 处置
- B1 归档为 `device/docs/approved/neon_tank.png`，作为 neon 主题优化锚点。
- A 分支按 R5 回退：AI 对派大星身份连续两次漂移，判定该模型路线不适合锁此角色；派大星改由代码层按权威锚点（`device/docs/ref/patrick_anchor.png`）精确绘制，已回退到 v1.9.7 已批准版本，失败图存 `_rejected_patrick_R3.png` 不进主链。
- 关键发现：真实帧里派大星是**尖顶+梯形宽底、两条斜下手臂、两只大白眼黑瞳朝右下、粗眉小歪笑、绿紫花短裤**；此前代码画的"圆润五角"和 AI 画的"水滴/瘦五角"都不对。

### 未验收声明
被拒候选 A1/A2 未通过身份硬闸门，不得作为后续编辑基线。


## 追加：用户批准素材直接转代码（2026-12-15 下午）

用户提供霓虹双人组截图作为 APPROVED MASTER（`device/docs/ref/user_approved_sponge_pair.png`）：
- 派大星：尖顶梯形空心轮廓 + 两条斜下手臂 + 紧挨竖椭圆眼黑瞳 + 粗眉歪笑 + 绿边紫花短裤 + 粉点
- 海绵宝宝：波浪边方海绵 + 大小洞洞 + 超大白眼蓝瞳 + 大椭圆鼻 + 大笑两牙 + 橙领带蓝衬衫棕短裤 + 条纹袜

按此直接改代码（不再 AI 生成）：
- 海绵宝宝 → **APPROVED**，特征全部对齐批准素材
- 派大星 → **R2 PARTIAL**：体型（宽水滴梯形）、空心轮廓、眼/眉/短裤/粉点已对齐；但 240px 下内部细节仍偏简，判定为部分通过（不是失败状态，可继续 R1 精修）
- 板子 57ms/帧，verify_web 全过；挥网交互 3 次全中


## v2.1 媒介切换：从"代码画线"改为"位图直显"（用户指定方向）

用户指出：固定霓虹线条画法导致出不来图片效果，要求换方式直接用图片生成的效果。
按专家协议重新编译：DELIVERABLE 从"线条设定图"改为"整屏位图"；OPERATION=RESTYLE→BITMAP_CONVERT；QA 增加 G7=屏幕实显与批准图一致。

- 生成：以用户批准双人组图为 MASTER，ImageGen 生成 1536² 整屏霓虹场景 → QA G1~G6 通过，G5 水印 FAIL → R1 清除水印 → APPROVED（`device/docs/approved/sponge_bitmap_scene.png`）
- 转换：LANCZOS 缩到 240×240 → RGB565 大端 → `device/firmware/themes/sponge/scene.bin`（115200B）
- 落地：主题 setup 读 bin，draw 直接 `cv.buf[:] = self.scene` 整帧显示图片，叠加少量动态气泡+水母保留生机
- 结果：屏幕显示=批准图片本身，角色/发光/细节全部到位；板子帧耗时 57ms→25ms；verify_web 全过
- 结论：对小屏主题，"图片直接转位图"比"代码线条复刻"在视觉还原上压倒性更优，且更快。此前反复"画不像"的根因就是媒介错配。
