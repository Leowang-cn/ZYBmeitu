import logging
import os
from typing import Any

from flask import Flask, jsonify, render_template, request

from meitu_client import (
    CAPABILITIES,
    MeituClient,
    UpstreamError,
    ValidationError,
    build_task_payload,
)


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(JSON_SORT_KEYS=False)
    if test_config:
        app.config.update(test_config)

    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/configs")
    def configs():
        return jsonify(
            capabilities=[
                {"id": key, "label": value.label, "kind": value.kind}
                for key, value in CAPABILITIES.items()
            ],
            supported_containers=["mp4", "mov"],
            supported_codecs=[
                "H.263",
                "H.264",
                "H.265",
                "AV1",
                "MPEG-4",
                "VP8",
                "VP9",
            ],
            status_ttl_hours=24,
            upload_enabled=False,
        )

    @app.post("/api/submit")
    def submit():
        data = _json_body()
        access_key, secret_key = _credentials(data)
        params = data.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            raise ValidationError("params 必须是 JSON 对象")
        payload = build_task_payload(
            str(data.get("capability", "")), str(data.get("video_url", "")), params
        )
        result = MeituClient(access_key, secret_key).submit(payload)
        return jsonify(result)

    @app.post("/api/status")
    def status():
        data = _json_body()
        access_key, secret_key = _credentials(data)
        result = MeituClient(access_key, secret_key).status(
            str(data.get("task_id", ""))
        )
        return jsonify(result)

    @app.post("/api/upload-policy")
    def upload_policy():
        data = _json_body()
        _credentials(data)
        suffix = str(data.get("suffix", "")).lower().lstrip(".")
        if suffix not in {"mp4", "mov"}:
            raise ValidationError("仅支持 MP4 和 MOV 文件")
        return (
            jsonify(
                error="本地文件直传尚未通过真实账号和部署域验证",
                code="UPLOAD_POLICY_UNVERIFIED",
            ),
            503,
        )

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        return jsonify(error=str(error), code="VALIDATION_ERROR"), 400

    @app.errorhandler(UpstreamError)
    def handle_upstream_error(error: UpstreamError):
        status_code = error.status_code if 400 <= error.status_code < 600 else 502
        return (
            jsonify(
                error=str(error), code="MEITU_API_ERROR", details=error.details
            ),
            status_code,
        )

    @app.errorhandler(404)
    def handle_not_found(_: Exception):
        return jsonify(error="接口不存在", code="NOT_FOUND"), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_: Exception):
        return jsonify(error="请求方法不允许", code="METHOD_NOT_ALLOWED"), 405

    return app


def _json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("请求体必须是 JSON 对象")
    return data


def _credentials(data: dict[str, Any]) -> tuple[str, str]:
    access_key = str(data.get("ak", "")).strip()
    secret_key = str(data.get("sk", "")).strip()
    if not access_key or not secret_key:
        raise ValidationError("Access Key 和 Secret Key 不能为空")
    return access_key, secret_key


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8902")))