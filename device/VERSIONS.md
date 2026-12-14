# 霓虹鱼缸版本说明

## v1（精灵烘焙版）— 主版本，git tag `v1`
- 目录：`device/firmware/`（theme.py + core/）+ `device/tools/bake_neon_sprites.py`
- 架构：精灵预烘焙（3x 超采样抗锯齿）+ 透明 blit + 深度排序
- 帧率：约 26fps（SPI 80MHz，逼近硬件上限），无 GC 尖峰

### 性能优化
- SPI 40MHz 提升到 80MHz：整帧传输 24ms 降到 12.5ms
- show_fast()：全屏窗口只设一次，每帧只发 0x2C 加数据
- 简化 draw：去掉 dirty 计算，整帧重建
- MIRROR 默认关闭：避免每帧泄漏 320B 导致 GC 尖峰 174ms
- 快照：HTTP /api/snap 触发，开 MIRROR 一帧后存档并关闭

### 水草 12 相位
- 3 相位改为 12 相位，v2 画法（二次振幅加交替叶片），每 7 帧换档
- plant_phases.bin 从 82KB 增到 328KB

### 海床下移 / 虚线 / 海马水母
- 海床 210 改为 222，水草带 BED_Y 153 改为 165，鱼活动上限 190 改为 202
- 删除砂砾点状虚线（烘焙脚本每 3px 一个暗点连成的横线）
- 海马重画为直立形态（水平长吻、圆头、头顶冠、弓形背、膨腹、下部卷尾），6 相位有起伏/卷尾/背鳍动作
- 水母脉动 ±1.5px 改为 ±4px，伞宽涨缩，触须摆幅加大
- 水母改为真正巡游（有目标点漂移），海马改为直立垂直浮动加水平漂移

## v2（逐像素程序化绘制版）— 实验存档
- 目录：`device/v2_procedural/main.py`（纯 Python 约 6fps）、`main_viper.py`（viper 约 11fps）
- 结论：逐像素路线慢于 v1 精灵 blit，仅作对照保留

## 切换方式
- 跑 v1：刷 `device/firmware/` 的 main.py + core/ + themes/neon/
- 跑 v2：刷 `device/v2_procedural/main.py` 到板子根目录
