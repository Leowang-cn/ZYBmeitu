# 项目接口调用说明

本项目实际调用的是美图 AI 开放平台接口。浏览器前端不会持有或使用 AK/SK 直接请求美图平台，而是调用本地 Flask 服务，由服务端完成 AK/SK 签名、任务提交和状态查询。本地文件上传方案验证通过后，浏览器使用后端取得的最小权限临时凭证直传对象存储。

## 1. AI 任务提交接口

```http
POST https://openapi.meitu.com/api/v1/sdk/sync/push
```

项目通过请求体中的 `task` 字段区分具体 AI 能力：

| 功能 | `task` 值 | 文档 ID |
| --- | --- | ---: |
| 视频超清 | `/v1/video_super_resolution/488146` | 404 |
| 人像增强基础版 | `/v1/portrait_enhancement_basic/488147` | 405 |
| 人像增强极致版 | `/v1/portrait_enhancement_pro/488148` | 406 |

任务提交统一设置：

```json
{
  "sync_timeout": -1
}
```

`-1` 表示立即返回并异步处理。批量任务仍然完全串行：当前任务经状态查询进入成功或失败终态后，才开始下一个文件。

### 1.1 视频超清和人像增强基础版参数

适用于文档 ID 404 和 405：

| 参数 | 类型 | 范围或默认值 |
| --- | --- | --- |
| `media_data_type` | String | 固定为 `url` |
| `assign_degree` | Int | 0～100，默认 80 |
| `sharp_degree` | Int | 0～10，默认 5 |
| `sr_rate` | Float | 默认 1；官方未给出明确上限 |

### 1.2 人像增强极致版参数

适用于文档 ID 406：

| JSON 位置 | 参数 | 类型 | 范围或默认值 |
| --- | --- | --- | --- |
| `profile` | `version` | String | 默认 `v1` |
| `profile.media_profiles` | `media_data_type` | String | 固定为 `url` |
| `profile.media_profiles` | `sr_mode` | Float | 大于等于 1，默认 1；输出长边不得超过 4096 |
| `profile.media_profiles` | `assign_degree` | Int | 0～100，默认 60 |

不得发送旧字段 `open_degree`、`more_face`、`save_rate`、极致版的 `sr_rate` 和 `hdv4_flag`。

## 2. 任务状态查询接口

```http
GET https://openapi.meitu.com/api/v1/sdk/status?task_id=xxx
```

任务提交后，前端会通过本地 `/api/status` 路由轮询该接口，查询处理状态及结果。

本地接口使用 `POST /api/status`，请求体为 JSON：

```json
{
  "ak": "用户输入的 Access Key",
  "sk": "用户输入的 Secret Key",
  "task_id": "美图任务 ID"
}
```

AK、SK 和 Task ID 不得出现在本地查询字符串或访问日志中。Flask 校验请求后，再签名调用上述美图 GET 接口。

美图状态映射如下：

| 状态 | 含义 | 本地处理 |
| ---: | --- | --- |
| `-1` | 没有找到任务 | 不存在或已过期 |
| `0` | 任务创建成功 | 继续轮询 |
| `1` | 任务执行中 | 继续轮询 |
| `2` | 任务失败 | 终态，显示错误 |
| `10` | 任务成功 | 终态，显示结果 |

能力提交示例还出现过未在通用查询文档中定义的 `status=9`，本项目将其暂按“已受理或处理中”处理。其他未知状态保留原始值、显示“未知状态”并继续有限轮询，不得直接判定失败。

美图只保留提交后 24 小时内的任务查询结果，过期后结果为空且不支持历史任务查询。本地近期记录可继续展示 Task ID、能力、输入、提交时间、最后状态、结果 URL 和最后查询时间，但不得承诺超过 24 小时仍可恢复上游结果。

## 3. 文件上传策略接口

选择本地视频文件时，服务端计划调用以下既有上传策略接口，获取临时 S3/OSS 上传凭证：

```http
GET https://strategy.app.meitudata.com/ai/token_policy?type=mtai&count=1&suffix=mp4
```

其中 `suffix` 仅允许 `mp4` 或 `mov`，并根据实际上传文件的扩展名变化。

获取上传策略后，项目使用响应中动态返回的：

- `url`：S3/OSS endpoint
- `bucket`：存储桶名称
- `key`：对象路径
- `credentials`：临时上传凭证
- `data` 或 `access_url`：上传后的视频访问地址

美图当前公开文档没有说明该策略接口、临时凭证字段、对象存储 CORS 或浏览器直传流程，因此以上字段名称不能在验证前视为稳定协议。实现前必须使用真实账号和最终部署域完成以下验证：

1. 后端可以成功取得策略，且不会把 AK/SK 暴露给浏览器。
2. 临时凭证只能写入当前 `bucket/key`，不能列举、读取或删除其他对象。
3. 凭证有效期足以完成单个文件的完整上传过程。
4. 对象存储 Endpoint 的 CORS 允许最终部署域执行实际上传。
5. MP4 和 MOV 上传成功，访问 URL 可被美图服务端下载。

验证通过后，项目由浏览器通过官方或 S3 兼容 SDK 直传视频，并将得到的视频 URL 交给本地 `/api/submit`。验证失败时不得上线本地文件功能，应改用 Flask 中转上传，或等待美图提供正式上传接口和 CORS 配置。

## 4. 浏览器调用的本地接口

| 方法 | 本地路由 | 用途 |
| --- | --- | --- |
| `POST` | `/api/upload-policy` | 获取浏览器直传所需的临时上传策略；仅在验证通过后启用 |
| `POST` | `/api/submit` | 使用公网视频 URL 提交异步 AI 任务 |
| `POST` | `/api/status` | 使用 JSON 请求体查询美图 AI 任务状态 |
| `GET` | `/api/configs` | 获取项目支持的 AI 接口配置 |
| `GET` | `/api/health` | 返回不依赖美图接口和 AK/SK 的健康状态 |

本地服务默认运行地址：

```text
http://localhost:8902
```

## 5. 请求签名

请求美图平台前，服务端使用 AK/SK 生成签名，签名算法为：

```text
SDK-HMAC-SHA256
```

实现以仓库中保存的官方 Python SDK 1.0.2 为基准：

- [官方 SDK 压缩包](reference/meitu-official/AIGCP-API-python-sdk-1.0.2.zip)
- [官方签名实现](reference/meitu-official/AIGCP-API-python-sdk-1.0.2/sign_sdk/sign.py)
- [官方调用示例](reference/meitu-official/AIGCP-API-python-sdk-1.0.2/demo.py)

签名请求统一添加：

```http
X-Sdk-Content-Sha256: UNSIGNED-PAYLOAD
```

官方 SDK 会规范化请求路径并补尾随 `/`、排序查询参数、将参与签名的 Header 名称转为小写并排序、添加 UTC 格式的 `X-Sdk-Date`，最后生成 `Bearer` 形式的 `Authorization`。调用方必须发送 SDK 返回的 `requests.PreparedRequest`，不得在签名后修改 URL、查询参数或参与签名的 Header。

AK/SK 签名认证只支持不超过 12 MB 的请求 Body。本项目仅在任务 Body 中提交视频 URL 和短 JSON，不传输视频本体。部署服务器必须保持时间同步；`X-Sdk-Date` 与网关时间偏差超过 30 分钟时会被拒绝。

## 6. 视频输入约束

- 只接受 `.mp4` 和 `.mov` 容器。
- 视频编码必须属于 H.263、H.264、H.265、AV1、MPEG-4、VP8 或 VP9；第一版以 H.264 MP4/MOV 作为强制验收组合。
- 宽、高必须为偶数，长边不得超过 4096。
- 宽、高建议均不小于 144；官方原文存在歧义，最小尺寸边界待真实接口验证。

## 7. 限速、重试与错误映射

- 所有美图请求合计默认不超过 1 QPS。
- 状态查询默认间隔 5 秒；HTTP 429、503 和短暂网络故障使用退避重试，不立即判定任务失败。
- 至少区分 HTTP 403 鉴权失败、429 QPS 超限和 503 并发过高。
- 至少映射 `90024` 网关 QPS、`29904` 算法并发、`23202`/`24202` 视频编解码格式、`23203`/`24203` 视频编解码尺寸、`21201` 下载超时、`21203` 文件不存在及 `22201`～`22204` 上传类错误。
- 轮询达到本地最大等待时间时保留 Task ID 并允许用户继续等待或跳过当前任务；提交满 24 小时后停止自动轮询。

## 调用流程

```text
浏览器前端
  -> 本地 Flask 获取上传策略（上传本地文件且直传验证通过时）
  -> 浏览器使用临时凭证直传 S3/OSS（上传本地文件时）
  -> 本地 Flask 签名提交美图异步任务（sync_timeout=-1）
  -> 本地 Flask 签名查询美图任务状态
  -> 当前任务成功或失败后再处理队列中的下一个任务
  -> 返回处理后的视频地址
```
