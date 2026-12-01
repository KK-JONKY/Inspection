# -*- coding: utf-8 -*-
"""确定性规范化与哈希（零依赖）。"""
import hashlib
import json


def canonical_json(obj):
    """RFC 8785 风格：UTF-8、sort_keys、紧凑分隔；不写时间戳与绝对路径。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_bytes(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj):
    return sha256_bytes(canonical_json(obj))
