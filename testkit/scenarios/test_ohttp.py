"""OHTTP 캡슐 시험. RFC 9458 부록 A의 시험 벡터를 그대로 재현한다."""
from __future__ import annotations

import pytest

from backend.ohttp import bhttp
from backend.ohttp.capsule import OhttpError, generate_keypair, key_config, open_request, public_from_private, seal_request

H = bytes.fromhex
GW_SK = H("3c168975674b2fa8e465970b79c8dcf09f1c741626480bd4c6162fc5b6a98e1a")
KEY_CONFIG = H("01002031e1f05a740102115220e9af918f738674aec95f54db6e04eb705aae8e79815500080001000100010003")
REQUEST = H("00034745540568747470730b6578616d706c652e636f6d012f")
EPH_SK = H("bc51d5e930bda26589890ac7032f70ad12e4ecb37abb1b65b1256c9c48999c73")
ENC_REQUEST = H("010020000100014b28f881333e7c164ffc499ad9796f877f4e1051ee6d31bad19dec96c208b4726374e469135906992e1268c594d2a10c695d858c40a026e7965e7d86b83dd440b2c0185204b4d63525")
RESPONSE_NONCE = H("c789e7151fcba46158ca84b04464910d")
RESPONSE = H("0140c8")
ENC_RESPONSE = H("c789e7151fcba46158ca84b04464910d86f9013e404feea014e7be4a441f234f857fbd")
# 부록 A의 키 설정은 암호 묶음 두 개(AES-128-GCM, ChaCha20)를 싣는다. 이 구현은 첫 번째만 쓴다.
VECTOR_PK = KEY_CONFIG[3:35]


def test_rfc9458_appendix_a_request_and_response():
    assert public_from_private(GW_SK) == VECTOR_PK
    config = key_config(1, VECTOR_PK)
    enc_request, client = seal_request(config, REQUEST, _ephemeral_sk=EPH_SK)
    assert enc_request == ENC_REQUEST
    opened, server = open_request(1, GW_SK, ENC_REQUEST)
    assert opened == REQUEST
    assert server.secret == H("62d87a6ba569ee81014c2641f52bea36")
    assert server.seal_response(RESPONSE, _response_nonce=RESPONSE_NONCE) == ENC_RESPONSE
    assert client.open_response(ENC_RESPONSE) == RESPONSE


def test_rfc9292_vectors_from_appendix_a():
    assert bhttp.encode_request(bhttp.Request("GET", "https", "example.com", "/")) == REQUEST
    assert bhttp.encode_response(bhttp.Response(200)) == RESPONSE
    req = bhttp.decode_request(REQUEST)
    assert (req.method, req.authority, req.path) == ("GET", "example.com", "/")
    assert bhttp.decode_response(RESPONSE).status == 200


def test_roundtrip_with_headers_and_body():
    sk, pk = generate_keypair()
    body = ("가" * 5000).encode("utf-8")
    req = bhttp.Request("POST", "https", "node.example", "/v1/chat/completions", [("content-type", "application/json"), ("n2sf-salt", "ab" * 32)], body)
    capsule, client = seal_request(key_config(7, pk), bhttp.encode_request(req))
    opened, server = open_request(7, sk, capsule)
    got = bhttp.decode_request(opened)
    assert got.content == body and got.header("n2sf-salt") == "ab" * 32
    resp = bhttp.decode_response(client.open_response(server.seal_response(bhttp.encode_response(bhttp.Response(200, [("content-type", "application/json")], b"{}")))))
    assert resp.status == 200 and resp.content == b"{}"


def test_one_flipped_byte_is_rejected():
    sk, pk = generate_keypair()
    capsule, client = seal_request(key_config(1, pk), REQUEST)
    tampered = bytearray(capsule)
    tampered[-1] ^= 1
    with pytest.raises(OhttpError):
        open_request(1, sk, bytes(tampered))
    _, server = open_request(1, sk, capsule)
    sealed = bytearray(server.seal_response(RESPONSE))
    sealed[-1] ^= 1
    with pytest.raises(OhttpError):
        client.open_response(bytes(sealed))
