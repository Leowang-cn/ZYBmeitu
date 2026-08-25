import requests
from sign_sdk import sign

key = "VYQ***L5PL"
secret = "XZK***sfEp"
url = "http://openapi.meitu.com/demo/authorization"
method = "POST"
headers = {
    "Content-Type": "application/json",
    sign.HeaderHost: "openapi.meitu.com",
}
body = "asdf"

signer = sign.Signer(key, secret)

signed_request = signer.sign(url, method, headers, body)
session = requests.Session()
response = session.send(signed_request)

print(response.status_code)
print(response.text)
