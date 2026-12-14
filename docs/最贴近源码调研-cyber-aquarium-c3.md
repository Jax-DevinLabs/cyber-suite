# 最贴近本项目的源码：cyber-aquarium-c3（调研结论）

> 全网扫描 "cyber aquarium" 相关仓库，按硬件形态 / 渲染方式 / 行为系统 / 许可四项对比后确认。

## 结论

**`baggioyfan/cyber-aquarium-c3`（MIT 许可，上游 `mochimochi-man/Aquarium_Espresso_C3`）**

跟我们产品 1:1 贴合：

| 维度 | 它 | 我们 |
|---|---|---|
| 硬件 | ESP32 + ST7789 **240×240** | ESP32-S3 N16R8 + 240×240 |
| 形态 | 25.4mm 分光棱镜 + 悬浮鱼 | 同款棱镜方案 |
| 背景 | **纯黑**（棱镜里照片背景会让鱼失去悬浮感） | 纯黑 |
| 鱼数 | 16 条 | 16 条 |
| 性能 | 无 FPU 定点数学，23fps | 目标 25fps |

已克隆到 `docs/refs/github/cyber-aquarium-c3/`。

## 它有而我们没有的四个核心机制（都可移植）

### 1. Trail 骨骼系统（`sim.cpp` Bone/Trail）
鱼的脊柱是**沿游动路径记录的骨节队列**（`Bone{x,y,a,z}`），鱼转弯时身体自然沿旧路径弯曲。
我们现在是 heading + sin 相位拼的假脊柱——这就是"灵动不起来"的最大差距。

### 2. DepthEvent 深度冲刺（`sim.cpp startDepthEvent`）
sf（深度缩放）在 0.74~1.28 之间，**只有受惊时**才做朝/离镜头的冲刺（`ambient swimming stays strictly side-on`——平时严格侧视）。
我们让 z 随机漂移是错的：平时鱼永远侧视，远景变化只在"受惊/投喂事件"时发生。

### 3. Water haze 水雾（`renderer.cpp hazeFor`）
把鱼色**往水色插值**（近 sf 1.28 → 远 sf 0.74），远景感靠"沉入水中"，不是只缩小变暗。
我们的远鱼只是缩小+压暗——这就是小屏远景感不足的正解。

### 4. fore 透视压缩（`fore = |cos(yaw)|`）
鱼朝镜头转身时身长透视缩短，比我们的 width_pct 更物理。

另有：水面倒影（vflip）、鱼个性（Personality）、涌动（Surge）、悬浮微粒（Mote）、水面反光——全部是低成本高观感的元素。

## 许可对比（关键）

| 仓库 | 许可 | 能否抄 |
|---|---|---|
| **cyber-aquarium-c3** | **MIT** | ✅ 可直接移植进商用产品 |
| 6xdax/holocubic-cyber-aquarium | GPL-3.0 | ❌ 只能参考思路 |
| SDGOODS/CyberAquarium | GPL-3.0 | ❌ 同上 |

## 次候选

- `SDGOODS/CyberAquarium`：ESP32-S3 + 360°圆屏 + 四种画风 + 触摸投喂 + 设备端选鱼——功能形态贴近但 GPL
- `KamiOrz/PrismTide`：657 行实现 9 个场景——多主题架构的轻量参考

## 建议移植顺序（P0）

1. **Trail 骨骼**替换假脊柱（观感提升最大）
2. **haze 水雾**替换单纯压暗（远景感正解）
3. **DepthEvent**：z 改为事件驱动，平时锁定侧视
4. 水面倒影 + 悬浮微粒（几乎零成本）
