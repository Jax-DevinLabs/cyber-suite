# GitHub 同类项目代码研读（先读别人，再做自己）

> 目的：停止闷头调参。把 `6xdax/holocubic-cyber-aquarium` 和
> `6xdax/holocubic-realistic-aquarium` 两个仓库**源码通读**后的结论记下来。
> 源码克隆在 `docs/refs/github/`，以下所有结论都能在源码里查到行号。

---

## 1. 我之前的三个错误认知

| 我之前以为 | 源码里的真相 |
|---|---|
| "动态不好是因为参数没调对" | 人家根本不是参数问题，是**多了三层我们没有的系统** |
| "场景丰富 = 多画点水草珊瑚" | 写实版**用 SD 卡预渲染图片**，不是程序化画 |
| "鱼游动 = 移动 + 摆尾" | 人家有**转弯姿态变形 + pitch 倾斜 + 慢下来 settling** |

---

## 2. 别人的架构（两个仓库共同）

```
aquarium_model.cpp  1250 行  ← 纯生态模拟（鱼/食物/藻/珊瑚/底栖动物/繁殖/寿命/存档）
aquarium.cpp        1133 行  ← 渲染（LVGL）
aquarium_fish_draw.h 207 行  ← FishTurn 转弯姿态系统
aquarium_bottom_draw.cpp 173 行 ← 造景绘制
```

**关键：model 和 draw 完全分离。**我们的 Theme 类把两者混在一起了。

---

## 3. 三个我们完全没有的系统（这就是差距）

### 3.1 FishTurn：转弯姿态（`aquarium_fish_draw.h:26-87`）

鱼掉头不是瞬间翻面，而是：

```cpp
side_ = approach(side_, target_side, elapsed_ms * (2.0f/600.0f));  // 600ms 过渡
float easing = side * side * (3.0f - 2.0f * side);                  // smoothstep
return {pitch_, 32.5f + 68.0f * easing, ...};                       // 宽度 32%→100%
```

- 掉头时鱼身**压缩成窄侧面**，再展开到另一侧（600ms）
- `pitch_` 由速度方向算出，上限 45°，**慢下来时自动回正**（"settle toward level as it slows at the end of a glide"）
- 渲染时窄侧面用**另一套绘制路径** `drawTurnedPixelFish`

→ 这就是"鱼转身看起来自然"的核心。我们现在的鱼是瞬间 flip，所以假。

### 3.2 惯性速度 + 转向保持（`aquarium_model.cpp:891-930`）

```cpp
turn_hold_seconds = max(0, turn_hold_seconds - seconds);
if (turn_right != steering_right) {
    steering_right = turn_right;
    turn_hold_seconds = 1.10f;        // 1.1 秒内不接受反向
}
float lateral_response = (steering_right == faces_right) ? 4.0f : 2.2f;
vx += (target_vx - vx) * lateral_response * seconds;   // 指数逼近，不是直接设
// 垂直位移被水平位移限制（最多 45°）
rise_limit = abs(horizontal_travel);
y = previous_y + clamp(target_y - previous_y, -rise_limit, rise_limit);
```

- **转向有 1.1 秒锁定**，不会来回抖
- 掉头时减速慢（2.2），加速时快（4.0）——"先减速再转向"
- **45° 爬升限制**，鱼不会直上直下

→ 我们用的是角度直接插值，没有"先减速再转"的过渡。

### 3.3 完整生态（`aquarium_model.cpp:720-1035`）

| 机制 | 源码位置 | 我们的状态 |
|---|---|---|
| 饥饿度随时间下降 | 754-757 | ❌ 只有简单 hunger |
| 视力随饥饿变化 `sight = 55 + 52*(1-fullness)` | 770 | ❌ 固定半径 |
| **食物认领** `claimed[food_capacity]` | 764-790 | ❌ 所有鱼抢同一颗 |
| 捕食小鱼（`prey_width_ratio`） | 795-818 | ❌ |
| 啃藻/啃珊瑚 | 820-847 | ❌ |
| 寿命/饿死/死亡动画 | 758-766 | ❌ |
| 成长（体长随时间+进食） | 762, 970 | ❌ |
| 繁殖（亲鱼成熟+食物+栖息地） | 518 | ❌ |
| **礁缝补苗**（鱼剩 0-1 条时） | 549 | ❌ |
| 藻/珊瑚生长与更新周期 | 733-749 | ❌ 静态 |
| 底栖动物（蟹/虾/螺）单独路线 | 569 | ❌ |
| 存档/断电续接 | 1035 | ❌ |

**场景丰富度就来自这套生态**——不是多画几根草，是鱼会长大、会死、会繁殖、会啃藻，藻会重新长，然后补苗。画面永远在变。

---

## 4. 写实版的另一个答案：预渲染资源

`holocubic-realistic-aquarium/sd-card/aquarium/realistic/` 里是：

```
fish_00.r565a  fish_01.r565a ... fish_12.r565a    ← 每条鱼的预渲染帧
habitat_00..04.r565a                              ← 造景
water.rgb565   rock.mask                          ← 水面/遮挡遮罩
```

RGB565A = 像素 + alpha 遮罩。**鱼形和造景是美术资源，不是代码画的。**

更关键的是 `assets/source/README.md` 里写的生成方式：
- 礁景和鱼群原图是 **OpenAI ImageGen 生成的 PNG**
- 再用 `tools/build_asset_pack.py` / `tools/build_aquarium_sprites.py` 转成固件贴图
- 21 张贴图从 Flash 读取，不是每帧算出来

→ 我们 22×9 手搓点阵，在"好看"上永远干不过预制精灵。
正确做法：用 ImageGen 出参考图 → 脚本抽成 RGB565A 精灵 → 代码只负责运动。

---

## 5. 对我们项目的具体修改清单（按优先级）

### P0 —— 必须做（不然动态永远假）

1. **拆 Model / Draw**：`core/world.py`（生态）+ `core/render/`（绘制），Theme 只做协调
2. **FishTurn 转弯姿态**：600ms smoothstep 压缩侧面 + pitch 倾斜 + 减速回正
3. **惯性 + 转向保持**：`vx` 指数逼近、1.1s 锁向、45° 爬升限制
4. **食物认领**：每颗饲料只能被一条鱼锁定（我们现在全缸一起追）

### P1 —— 场景丰富度

5. **饥饿/成长/寿命**：让鱼会长大、会饿、会死
6. **藻/珊瑚生长**：10 个栖息地斑块，有 growth 值，被啃了会重新长
7. **底栖动物**：蟹/虾/螺三个小东西沿固定路线爬，成本极低但生动很多
8. **繁殖 + 补苗**：让缸里永远有事发生

### P2 —— 美术资源

9. **RGB565A 精灵工具**：从参考图抽鱼帧，替代手搓点阵
10. **预渲染造景**：礁石/水草做成资源，配合 mask 做遮挡

---

## 6. 结论

**不是 Python 不行，是我们只做了"鱼在移动"，没做"鱼在活着"。**

6xdax 用 C++/LVGL 是工具选择；但真正让它好看的是 1250 行生态模型、
FishTurn 姿态系统、和预渲染美术资源。这三样跟语言无关。

我们 6 轮迭代调的都是"画得像不像"，而人家解决的是"活不活"。
按上面 P0 做完，再谈 P1/P2。
