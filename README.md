# kubuqi-pv-uav-sim

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-7a4f32.svg)](LICENSE)
[![Unit Tests](https://img.shields.io/badge/unittest-125%20passed-2e7d32.svg)](#2-%E8%BF%90%E8%A1%8C%E5%85%A8%E9%83%A8%E5%8D%95%E5%85%83%E6%B5%8B%E8%AF%95)
[![Public Data](https://img.shields.io/badge/Data-Sentinel--2A%20%26%20GLO--30-455a64.svg)](DATA_SOURCES.md)

面向**库布其沙漠光伏站**智能巡检研究与工程验证的**开源算法与仿真套件**。

本项目将广域沙戈荒光伏巡检中最耗费前期搭建成本的四块基础能力拆解为**零私密依赖、可本地复跑、参数全外化**的独立开源模块，旨在**降低致力于库布其沙漠光伏厂智能巡检、无人机自主作业与空地协同调度研究者的入门门槛**。

<table>
  <tr>
    <td width="54%" align="center">
      <img src="docs/images/south_3d_scene_oblique.jpg" alt="库布其南区光伏场区三维参考建模与巡检航迹渲染" width="100%">
      <br><sub><b>南区 3D 参考场区与仿真航迹</b>（Sentinel-2A + GLO-30 · 约 45.6 km²）</sub>
    </td>
    <td width="46%" align="center">
      <img src="dock_prototype/renders/KUBUSH-PV-01_stageC.png" alt="KUBUSH-PV-01 履带式移动无人机巢参数化数字样机渲染" width="100%">
      <br><sub><b>KUBUSH-PV-01 履带移动无人机巢</b>（单一 YAML 参数化数字样机）</sub>
    </td>
  </tr>
</table>

> **范围与边界声明**：本仓库仅包含算法、公开遥感处理、参数化数字样机与确定性仿真基准；所有场区边界均为公开遥感估算（`unverified_boundary`），Copernicus GLO-30 为施工前参考高程，告警、气象、能耗与单价均为可配置仿真假设，不含实机飞控指令或现场测绘结论。数据归因详见 [DATA_SOURCES.md](DATA_SOURCES.md)。

---

## 系统流水线总览

```mermaid
flowchart LR
    A["公开遥感与 DEM<br/>Sentinel-2A (10 m) · GLO-30 (30 m)"] --> B["模块 1 · 空间环境重建<br/>EPSG:32648 → ENU · 分割与留白<br/>单连通坡度路网"]
    B --> C["模块 2 · 无人机系统仿真<br/>扫描线 2-opt · 3D A* 仿地<br/>方向风能耗 · 定向复拍与重规划"]
    B --> D["模块 3 · 移动无人机巢样机<br/>YAML 单参数源 · SolidWorks/Blender<br/>GLB 动画 · 坡度迁站约束"]
    C --> E["模块 4 · 空地协同调度<br/>L0–L3 SLA · 30 m 坡度路由<br/>车队局部搜索 · 联合选址 / MILP·ALNS"]
    D --> E
    E --> F["确定性回放与消融基准<br/>HTML 回放 · 指标 JSON · 对照图表"]
```

---

## 四大核心模块

| 模块 | 目录 | 核心能力 | 关键指标 / 验证口径 |
|---|---|---|---|
| **1. 遥感数据处理与应用** | `pv_inspection_sim/environment/`<br>`pv_inspection_sim/airground/{geo_enu,kubuqi_site,kubuqi_south,real_station}.py`<br>`pv_inspection_sim/data/` | Sentinel-2A（10 m）与 Copernicus GLO-30 DEM（30 m）单源 `EPSG:32648 → 局部 ENU` 仿射对齐（EGM2008）；暗像元光伏区自动分割、水体与沙丘空洞掩膜留白、单连通候选路网提取、30 m 格网纵坡重采样与六层空间建模 | 覆盖南北两处公开遥感参考区（约 12.4 km² 与 45.6 km²），局部 ENU 对齐误差 `< 0.001 m`（实测 `3.6×10⁻⁵ m`），水体/方阵零穿越几何核验 |
| **2. 无人机系统建模与仿真** | `pv_inspection_sim/core.py`<br>`pv_inspection_sim/online_sim.py`<br>`pv_inspection_sim/environment/coverage.py` | 扫描线蛇形覆盖航带、多起点有界 2-opt 排序、3D 栅格 A* 仿地避障转场；方向风分解与低温电池折减能耗建模、硬返航余量约束；相机视锥有效覆盖评估与定向复拍；事件驱动前缀冻结重规划与低电量安全降级 | 强风低温压力工况（9 m/s、−8 °C、86% SOC）下自适应拆片消除负返航余量（`+60.6 ~ +227.8 Wh`）；30 组蒙特卡洛扰动完成率 100%，定向复拍有效覆盖 `0.856 → 0.971`，重规划 P95 `21 ms` |
| **3. 移动无人机巢参数化仿真** | `dock_prototype/` | 单一参数源（`configs/dimensions.yaml`）驱动的履带式移动无人机巢三维数字样机（SolidWorks API + Blender 脚本化生成），含 `1200×1200 mm` 起降平台、滑轨开合舱盖、四旋翼载荷、双虚拟相机与动画 `.glb` 资产 | 导出轻量化 `KUBUSH-PV-01_stageC.glb` 及预览图；支持开闭舱起降关键帧与停车坡度硬约束联动（仿真边界 `≤ 1.86°` 自动触发迁站） |
| **4. 无人机巡检策略与空地协同调度** | `pv_inspection_sim/airground/{airground,closure,compare,model,replay,scenario}.py`<br>`pv_inspection_sim/experiments/` | L0–L3 分级与高危 L1 SLA 硬保护；物理行驶时长与 30 m 陡坡软惩罚严格解耦，真实峰值纵坡控制硬通行上限；多起点边际构造 + 有界局部搜索（2-opt / relocate / swap）、联合停靠选址、MILP vs ALNS 子问题基准及四阶段多高度主动巡检 | 统一大尺度任务集下，30 m 坡度感知优化降低 `>5°` 暴露 `46.4%`（`384.7 → 206.2 m`），车队局部搜索较贪心缩短工期 `15.3%`；单车单机联合选址较最近邻减少车程 `38.55 km`、缩短总时长 `3.67 h` |

---

## 可视化预览

### 1. 遥感分割与单连通坡度路网（南区 / 北区参考场）

基于 Sentinel-2A（10 m）与 Copernicus GLO-30（30 m）公开数据在统一 `EPSG:32648 → ENU` 坐标系下自动提取光伏方阵分区、中央水塘/空洞禁行留白及单连通候选巡检路网（均为公开遥感估算边界 `unverified_boundary`）。

<table>
  <tr>
    <td width="53%" align="center">
      <img src="docs/images/south_road_topology.jpg" alt="库布其南区光伏场区遥感分区、水塘留空与单连通坡度路网拓扑" width="100%">
      <br><sub><b>南区参考场</b>：13 个估算方阵 · 109 路网节点 · 连通分量 = 1 · ENU 误差 0.000036 m</sub>
    </td>
    <td width="47%" align="center">
      <img src="docs/images/north_road_topology.jpg" alt="库布其北区光伏场区遥感分区与单连通正交路网拓扑" width="100%">
      <br><sub><b>北区参考场</b>：约 12.445 km² · 63 路网节点 · 连通分量 = 1 · ENU 误差 0.000029 m</sub>
    </td>
  </tr>
</table>

### 2. 地形坡度风险、封控绕行与 3D 仿地航迹剖面

将 30 m 施工前地表差分坡度映射到候选道路，解耦物理行驶时长与陡坡软惩罚，并通过合成封路试验与长航段仿地剖面校验约束一致性。

![库布其南区地表坡度、路段坡度风险、候选停靠点、封控绕行与 24.3 km 仿地航迹剖面](docs/images/south_terrain_slope_profile.png)

### 3. 部署架构对照、成本敏感性与核心实验汇总

对比单固定机巢、普通移动机巢（最近邻停靠）与联合选址移动机巢在相同任务集下的单轮用时、输入电量及 5 年折现成本情景（均为可配置仿真假设，用于方法对比而非工程报价）。

![北区与南区固定机巢、普通移动与联合移动部署方案对照及底盘临界价格敏感性曲线](docs/images/deployment_strategy_comparison.png)

| 实验维度 | 关键设置 / 对照口径 | 仿真结果 |
|---|---|---|
| **方向风与低温拆片** | `9 m/s` 强风、`−8 °C`、起始 SOC `86%` | 自适应拆片消除负返航余量，余量回升至 `+60.6 ~ +227.8 Wh` |
| **30 组蒙特卡洛扰动** | 随机风速、临时封控与遮挡劣化 | 任务完成率 `100%`；定向复拍有效覆盖 `0.856 → 0.971`；重规划 P95 `21 ms` |
| **坡度感知路由** | 统一大尺度任务集、30 m 格网纵坡加权 | `>5°` 陡坡暴露降低 `46.4%`（`384.7 m → 206.2 m`） |
| **车队局部搜索** | 贪心构造 vs 多起点 `2-opt / relocate / swap` | 总工期缩短 `15.3%` |
| **单车单机联合选址** | 最近邻停靠 vs 边际联合停靠 | 减少车程 `38.55 km`、缩短总时长 `3.67 h` |
| **子问题求解器基准** | MILP 精确解 vs ALNS 启发式（同算例） | 目标值差距 `0.00%`（`1877.4` vs `1877.4`） |

---

## 目录结构

```text
kubuqi-pv-uav-sim/
├─ docs/
│  └─ images/                # README 预览用遥感拓扑、坡度剖面、3D 渲染与对照图表
├─ pv_inspection_sim/
│  ├─ core.py                # 地形感知多 UAV 规划、A*、能量模型与离散事件重规划
│  ├─ online_sim.py          # 在线时钟、事件日志、历史冻结与安全降级适配器
│  ├─ environment/           # 遥感分割、DEM 读取、坐标转换、相机视锥覆盖评估
│  ├─ airground/             # 遥感参考场构建、坡度约束路由、车队优化、闭环回放
│  ├─ experiments/           # 010/012/P2 可复现消融、方向风、蒙特卡洛与 MILP/ALNS 实验
│  ├─ integration/           # v1.0 规划数据契约、JSON 校验、标准库离线 Mock API
│  ├─ configs/               # 北区/南区/六方阵及参数覆盖示例 JSON 配置
│  └─ data/                  # 公开裁切 Sentinel-2A 与 Copernicus GLO-30 样例栅格
├─ dock_prototype/           # KUBUSH-PV-01 履带移动机巢参数化 YAML、CAD/Blender 脚本、渲染图与 GLB
├─ requirements.txt
├─ DATA_SOURCES.md
└─ LICENSE
```

---

## 快速开始

### 1. 环境准备（Python 3.11 / 3.12）

```powershell
python -m pip install -r requirements.txt
```

### 2. 运行全部单元测试

```powershell
python -B -m unittest discover -s pv_inspection_sim -t .
```

### 3. 复跑库布其南区空地协同仿真与 HTML 回放

```powershell
python -B -m pv_inspection_sim airground-kubuqi `
  --site-config pv_inspection_sim/configs/kubuqi_south_config.json `
  --output-dir outputs/kubuqi_south
```

切换北区参考场只需将 `--site-config` 改为 `pv_inspection_sim/configs/kubuqi_real_station_config.json`。

### 4. 运行基准实验与移动机巢检查

```powershell
# 南区同场景基线 vs 车队联合优化基准
python -B -m pv_inspection_sim.experiments.p2_south_joint_benchmark --output-dir outputs/p2_south

# 方向风、多车多机、MILP vs ALNS 与 30 组蒙特卡洛扰动实验
python -B -m pv_inspection_sim.experiments.run_012a_p1

# 履带移动无人机巢开发环境检测（零第三方依赖）
python dock_prototype/scripts/check_env.py
```

---

## 致谢与文献参考

本套件中的规划与评估方法参考并建立在 A*（Hart et al., 1968）、覆盖路径规划综述（Galceran & Carreras, 2013; Cabreira et al., 2019）、能量感知覆盖规划（Di Franco & Buttazzo, 2015）以及 ALNS（Ropke & Pisinger, 2006）等公开工作之上；卫星影像与高程数据归因见 [DATA_SOURCES.md](DATA_SOURCES.md)。

## 开源协议

[MIT License](LICENSE)
