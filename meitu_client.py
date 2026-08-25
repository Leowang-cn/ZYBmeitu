import json
from dataclasses import dataclass
from typing import Any

import requests

from meitu_sign import HEADER_CONTENT_SHA256, Signer


BASE_URL = "https://openapi.meitu.com"
PUSH_PATH = "/api/v1/sdk/sync/push"
STATUS_PATH = "/api/v1/sdk/status"


@dataclass(frozen=True)
class Capability:
    label: str
    task: str
    kind: str


CAPABILITIES = {
    "video_super_resolution": Capability(
        "视频超清", "/v1/video_super_resolution/488146", "basic"
    ),
    "portrait_enhancement_basic": Capability(
        "人像增强基础版", "/v1/portrait_enhancement_basic/488147", "basic"
    ),
    "portrait_enhancement_pro": Capability(
        "人像增强极致版", "/v1/portrait_enhancement_pro/488148", "pro"
    ),
}


class ValidationError(ValueError):
    pass


class UpstreamError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.details = details or {}


def _number(
    params: dict[str, Any],
    name: str,
    default: float,
    minimum: float,
    maximum: float | None = None,
    integer: bool = False,
) -> int | float:
    raw_value = params.get(name, default)
    try:
        value = int(raw_value) if integer else float(raw_value)
    except (TypeError, ValueError) as error:
        raise ValidationError(f"参数 {name} 必须是数字") from error
    if value < minimum or (maximum is not None and value > maximum):
        range_text = f"{minimum}～{maximum}" if maximum is not None else f"不小于 {minimum}"
        raise ValidationError(f"参数 {name} 必须在 {range_text} 范围内")
    return value


def build_task_payload(
    capability_key: str, video_url: str, params: dict[str, Any]
) -> dict[str, Any]:
    capability = CAPABILITIES.get(capability_key)
    if capability is None:
        raise ValidationError("不支持的 AI 能力")
    if not isinstance(video_url, str) or not video_url.strip().lower().startswith(
        ("http://", "https://")
    ):
        raise ValidationError("视频地址必须是可公开访问的 HTTP 或 HTTPS URL")

    profile: dict[str, Any] = {"media_profiles": {"media_data_type": "url"}}
    if capability.kind == "pro":
        profile["version"] = str(params.get("version", "v1"))
        profile["media_profiles"].update(
            {
                "sr_mode": _number(params, "sr_mode", 1, 1),
                "assign_degree": _number(
                    params, "assign_degree", 60, 0, 100, integer=True
                ),
            }
        )
        parameter = {"media_data_type": "url"}
    else:
        parameter = {
            "media_data_type": "url",
            "assign_degree": _number(
                params, "assign_degree", 80, 0, 100, integer=True
            ),
            "sharp_degree": _number(
                params, "sharp_degree", 5, 0, 10, integer=True
            ),
            "sr_rate": _number(params, "sr_rate", 1, 1),
        }

    return {
        "task": capability.task,
        "task_type": "formula",
        "init_images": [{"url": video_url.strip(), "profile": profile}],
        "params": json.dumps(
            {"parameter": parameter}, ensure_ascii=False, separators=(",", ":")
        ),
        "sync_timeout": -1,
    }


class MeituClient:
    def __init__(
        self,
        access_key: str,
        secret_key: str,
        session: requests.Session | None = None,
    ) -> None:
        self.signer = Signer(access_key, secret_key)
        self.session = session or requests.Session()

    def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", PUSH_PATH, payload)

    def status(self, task_id: str) -> dict[str, Any]:
        if not task_id.strip():
            raise ValidationError("Task ID 不能为空")
        return self._request("GET", f"{STATUS_PATH}?task_id={task_id.strip()}")

    def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = BASE_URL + path
        body = (
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            if payload is not None
            else ""
        )
        headers = {
            "Host": "openapi.meitu.com",
            "Content-Type": "application/json",
            HEADER_CONTENT_SHA256: "UNSIGNED-PAYLOAD",
        }
        prepared = self.signer.sign(url, method, headers, body)
        try:
            response = self.session.send(prepared, timeout=(10, 120))
        except requests.RequestException as error:
            raise UpstreamError("无法连接美图服务，请稍后重试") from error

        try:
            response_data = response.json()
        except ValueError as error:
            raise UpstreamError(
                "美图服务返回了无法解析的响应", response.status_code
            ) from error
        if not response.ok or response_data.get("code", 0) != 0:
            message = response_data.get("message") or "美图服务调用失败"
            raise UpstreamError(message, response.status_code, response_data)
        return response_data