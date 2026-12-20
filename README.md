# kubuqi-pv-uav-sim

面向**库布其沙漠光伏站**智能巡检研究与工程验证的**开源算法与仿真套件**。

本项目将广域沙戈荒光伏巡检中最耗费前期搭建成本的四块基础能力拆解为**零私密依赖、可本地复跑、参数全外化**的独立开源模块，旨在**降低致力于库布其沙漠光伏厂智能巡检、无人机自主作业与空地协同调度研究者的入门门槛**。

> **范围与边界声明**：本仓库仅包含算法、公开遥感处理、参数化数字样机与确定性仿真基准；所有场区边界均为公开遥感估算（`unverified_boundary`），Copernicus GLO-30 为施工前参考高程，告警、气象、能耗与单价均为可配置仿真假设，不含实机飞控指令或现场测绘结论。数据归因详见 [DATA_SOURCES.md](DATA_SOURCES.md)。

---

## 四大核心模块

| 模块 | 目录 | 核心能力 | 关键指标 / 验证口径 |
|---|---|---|---|
| **1. 遥感数据处理与应用** | `pv_inspection_sim/environment/`<br>`pv_inspection_sim/airground/{geo_enu,kubuqi_site,kubuqi_south,real_station}.py`<br>`pv_inspection_sim/data/` | Sentinel-2A（10 m）与 Copernicus GLO-30 DEM（30 m）单源 `EPSG:32648 → 局部 ENU` 仿射对齐（EGM2008）；暗像元光伏区自动分割、水体与沙丘空洞掩膜留白、单连通候选路网提取、30 m 格网纵坡重采样与六层空间建模 | 覆盖南北两处公开遥感参考区（约 12.4 km² 与 45.6 km²），局部 ENU 对齐误差 `< 0.001 m`（实测 `3.6×10⁻⁵ m`），水体/方阵零穿越几何核验 |
| **2. 无人机系统建模与仿真** | `pv_inspection_sim/core.py`<br>`pv_inspection_sim/online_sim.py`<br>`pv_inspection_sim/environment/coverage.py` | 扫描线蛇形覆盖航带、多起点有界 2-opt 排序、3D 栅格 A* 仿地避障转场；方向风分解与低温电池折减能耗建模、硬返航余量约束；相机视锥有效覆盖评估与定向复拍；事件驱动前缀冻结重规划与低电量安全降级 | 强风低温压力工况（9 m/s、−8 °C、86% SOC）下自适应拆片消除负返航余量（`+60.6 ~ +227.8 Wh`）；30 组蒙特卡洛扰动完成率 100%，定向复拍有效覆盖 `0.856 → 0.971`，重规划 P95 `21 ms` |
| **3. 移动无人机巢参数化仿真** | `dock_prototype/` | 单一参数源（`configs/dimensions.yaml`）驱动的履带式移动无人机巢三维数字样机（SolidWorks API + Blender 脚本化生成），含 `1200×1200 mm` 起降平台、滑轨开合舱盖、四旋翼载荷、双虚拟相机与动画 `.glb` 资产 | 导出轻量化 `KUBUSH-PV-01_stageC.glb` 及预览图；支持开闭舱起降关键帧与停车坡度硬约束联动（仿真边界 `≤ 1.86°` 自动触发迁站） |
| **4. 无人机巡检策略与空地协同调度** | `pv_inspection_sim/airground/{airground,closure,compare,model,replay,scenario}.py`<br>`pv_inspection_sim/experiments/` | L0–L3 分级与高危 L1 SLA 硬保护；物理行驶时长与 30 m 陡坡软惩罚严格解耦，真实峰值纵坡控制硬通行上限；多起点边际构造 + 有界局部搜索（2-opt / relocate / swap）、联合停靠选址、MILP vs ALNS 子问题基准及四阶段多高度主动巡检 | 统一大尺度任务集下，30 m 坡度感知优化降低 `>5°` 暴露 `46.4%`（`384.7 → 206.2 m`），车队局部搜索较贪心缩短工期 `15.3%`；单车单机联合选址较最近邻减少车程 `38.55 km`、缩短总时长 `3.67 h` |

---

## 目录结构

```text
kubuqi-pv-uav-sim/
├─ pv_inspection_sim/
│  ├─ core.py                # 地形感知多 UAV 规划、A*、能量模型与离散事件重规划
│  ├─ online_sim.py          # 在线时钟、事件日志、历史冻结与安全降级适配器
│  ├─ environment/           # 遥感分割、DEM 读取、坐标转换、相机视锥覆盖评估
│  ├─ airground/             # 遥感参考场构建、坡度约束路由、车队优化、闭环回放
│  ├─ experiments/           # 010/012/P2 可复现消融、方向风、蒙特卡洛与 MILP/ALNS 实验
│  ├─ integration/           # v1.0 规划数据契约、JSON 校验、标准库离线 Mock API
│  ├─ configs/               # 北区/南区/六方阵及参数覆盖示例 JSON 配置
│  └─ data/                  # 公开裁切 Sentinel-2A 与 Copernicus GLO-30 样例栅格
├─ dock_prototype/           # KUBUSH-PV-01 履带移动机巢参数化 YAML、CAD/Blender 脚本与 GLB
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
