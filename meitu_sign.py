import base64
import datetime
import hashlib
import hmac
from urllib.parse import parse_qsl, urlencode, urlparse

import requests


DATE_FORMAT = "%Y%m%dT%H%M%SZ"
ALGORITHM = "SDK-HMAC-SHA256"
HEADER_DATE = "X-Sdk-Date"
HEADER_AUTHORIZATION = "Authorization"
HEADER_CONTENT_SHA256 = "X-Sdk-Content-Sha256"


class Signer:
    def __init__(self, access_key: str, secret_key: str) -> None:
        self.access_key = access_key
        self.secret_key = secret_key

    def sign(
        self,
        url: str,
        method: str,
        headers: dict[str, str],
        body: str,
    ) -> requests.PreparedRequest:
        signed_headers = dict(headers)
        date_value = signed_headers.get(HEADER_DATE)
        if date_value:
            timestamp = datetime.datetime.strptime(date_value, DATE_FORMAT).replace(
                tzinfo=datetime.timezone.utc
            )
        else:
            timestamp = datetime.datetime.now(datetime.timezone.utc)
            signed_headers[HEADER_DATE] = timestamp.strftime(DATE_FORMAT)

        header_names = sorted(name.lower() for name in signed_headers)
        canonical_request = self._canonical_request(
            method.upper(), url, signed_headers, body, header_names
        )
        canonical_hash = hashlib.sha256(canonical_request.encode()).hexdigest()
        string_to_sign = (
            f"{ALGORITHM}\n{timestamp.strftime(DATE_FORMAT)}\n{canonical_hash}"
        )
        signature = hmac.new(
            self.secret_key.encode(), string_to_sign.encode(), hashlib.sha256
        ).hexdigest()
        authorization = (
            f"{ALGORITHM} Access={self.access_key}, "
            f"SignedHeaders={';'.join(header_names)}, Signature={signature}"
        )
        signed_headers[HEADER_AUTHORIZATION] = "Bearer " + base64.b64encode(
            authorization.encode()
        ).decode()

        return requests.Request(
            method.upper(), url, headers=signed_headers, data=body
        ).prepare()

    def _canonical_request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: str,
        header_names: list[str],
    ) -> str:
        parsed_url = urlparse(url)
        canonical_uri = parsed_url.path or "/"
        if not canonical_uri.endswith("/"):
            canonical_uri += "/"
        canonical_query = urlencode(sorted(parse_qsl(parsed_url.query)))
        lowercase_headers = {
            name.lower(): value.strip() for name, value in headers.items()
        }
        canonical_headers = "\n".join(
            f"{name}:{lowercase_headers[name]}" for name in header_names
        )
        payload_hash = headers.get(HEADER_CONTENT_SHA256) or hashlib.sha256(
            body.encode()
        ).hexdigest()
        return (
            f"{method}\n{canonical_uri}\n{canonical_query}\n{canonical_headers}\n"
            f"{';'.join(header_names)}\n{payload_hash}"
        )