# 规划器与外部系统数据契约草案 v1.0

状态：独立离线仿真契约规范，供外部调度或平台对接参考（仿真环境资产 ID 默认采用 `SIM-*` / `IMG-*` 命名空间）。

## 通用约定

- JSON UTF-8；`schema_version` 必填。
- `station_id` 代表站点标识；`environment_id`、`plan_id`、`asset_id` 均稳定且唯一，可通过显式映射关联外部台账。
- 内部坐标为局部 ENU 米制：`x_m=east`、`y_m=north`、`z_m=up`。`origin` 保存 WGS84 `lon_deg`、`lat_deg`、`height_m`；`vertical_datum` 必须明确（未知时为 `null/unknown`，不得推算绝对高度）。
- 时间统一为相对仿真起点的 `timestamp_s`；绝对时间另用带时区 ISO-8601 字段。
- ENU 坐标不得写进标准 GeoJSON 经纬度数组。仅有图像参考时 `data_source=image_reference_synthetic`，原点为空，声明像素比例尺假设。

## Environment

必需：`schema_version`、`station_id`、`environment_id`、`scenario_id`、`data_source`、`coordinate_system`、`terrain`、`assets`、`roads`、`obstacles`、`no_fly_zones`、`bases`、`uavs`、`tasks`、`weather`、`assumptions`。

- `Terrain` 记录 `resolution_m`、行列、ENU 原点、栅格方向、NoData、垂直基准、来源及质量告警。
- `Asset` 至少有 `asset_id`、`polygon_xy_m`、`data_source`；内部孔洞需单独表达，不得静默丢弃。
- `Base` / `UAV` 记录位置、可用状态、容量、周转、能源、传感器及运动/能耗参数。

## Plan / Mission

必需：`schema_version`、`station_id`、`environment_id`、`plan_id`、递增整数 `plan_version`、`plan_status`（`feasible/partial/infeasible`）、`strategy`、`missions`、`metrics`、`unassigned_tasks`、`violations`、`assumptions`。

- `Mission` 含 `mission_id`、`uav_id`、`task_ids`、`asset_ids`、状态与按时间排序的 `waypoints`（含 `x_m/y_m/z_m/timestamp_s/action/target_asset_id`）。
- `Metrics` 区分计划估计与执行仿真统计，包含有效覆盖代理、总航程、`makespan`、估算能耗、架次、充换电、违规数、已完成/未分配任务数及单位/来源。禁止将模型代理标记为真实检出率。

## Replan Request

```json
{
  "schema_version": "1.0",
  "environment_id": "...",
  "plan": { "plan_id": "...", "plan_version": 1 },
  "event": {
    "type": "uav_unavailable",
    "timestamp_s": 300,
    "uav_id": "UAV-01",
    "completed_task_ids": ["TASK-01"]
  }
}
```

每次重规划递增 `plan_version`，保留已完成任务，返回未完成任务的重新分配或不可行原因。当前默认假设事件发生在架次边界。

## 本地标准库 REST Mock（离线实验用）

`pv_inspection_sim/integration/api.py` 提供零第三方依赖的本地内存 Mock 服务：

- `GET /api/planner/health`
- `POST/GET /api/planner/environment`
- `POST /api/planner/plan`
- `GET /api/planner/result/{id}`
- `POST /api/planner/replan`
- `POST /api/planner/optimize-fleet`

启动方式：`python -B -m pv_inspection_sim serve-api`（默认 `127.0.0.1:8765`，无鉴权，仅限本机离线实验）。示例输入见 `examples/environment_request.json` 与 `examples/plan_request.json`，可使用 `python -B pv_inspection_sim/integration/demo_client.py --base-url http://127.0.0.1:8765 --output-dir outputs/planner-client` 验证全链路。
