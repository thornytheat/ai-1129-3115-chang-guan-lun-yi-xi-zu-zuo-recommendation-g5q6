> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 场馆轮椅席组座推荐

剧院票务专员通过无障碍组座申请核对候选。座位图邻接组合、陪同席连座和轮椅席库存、视线排序。

## 开始验证

```sh
docker compose up -d --build
docker compose exec -T app pytest -q
docker compose exec -T app python -m seatpair.cli search primary
```

本地端口为 `18214`。查询接口为 `POST /api/v1/search`，接口清单位于 `/docs`。工作台从 `/` 打开。

```sh
docker compose exec -T app python -m seatpair.cli cases
docker compose exec -T app python -m seatpair.cli search exception
docker compose exec -T app python -m seatpair.cli evaluate --cutoff 5
docker compose exec -T app python -m seatpair.cli plan 批次.json
```

## 输入和复核

- 使用 `GET /api/v1/cases` 获取完整查询样例。将 `request` 对象发送到搜索接口，可修改业务条件进行复盘。
- 同场多组使用 `POST /api/v1/group_booking`（或 `seatpair.cli plan`）合并落座：请求含 `as_of`、`groups[]` 与可选 `previous_holds[]`，返回每组可确认座组或候补位次。工作台首屏即该视图。
- 若需使用新台账，将文件挂载到容器并执行 `python -m seatpair.cli inspect 请求.json --ledger 台账.json`。
- `results` 是放行且位于截位内的候选。`alternatives` 保留同一排序中的截位外项。`rejections` 带裁决理由和证据。
- [字段及计算](docs/SPEC.md) · [模块与边界测试](docs/DEPTH.md)

| 业务模块 | 查询入口 |
|---|---|
| `access_request` | `/api/v1/access_request` |
| `performance_inventory` | `/api/v1/performance_inventory` |
| `seat_graph` | `/api/v1/seat_graph` |
| `companion_admission` | `/api/v1/companion_admission` |
| `sightline_balance` | `/api/v1/sightline_balance` |
| `seating_receipt` | `/api/v1/seating_receipt` |
| `group_booking` | `/api/v1/group_booking` |
