# -*- coding: utf-8 -*-
"""plain 隔离器（开发用）：不提供隔离，结果必须标 unsandboxed=True。P4 扩展 docker/appcontainer。"""
import subprocess

from ..canonical import sha256_json


class PlainIsolator:
    name = "plain"
    unsandboxed = True

    def __init__(self, environment=None):
        self.environment = environment or {}

    def run(self, cmd, readonly_dirs=None, limits=None):
        r = subprocess.run(cmd, capture_output=True)
        fp = sha256_json({"isolator": self.name, "environment": self.environment,
                          "readonly_dirs": sorted(readonly_dirs or []), "limits": limits or {}})
        return r.stdout, r.stderr, r.returncode, fp

    def info(self):
        return {"name": self.name, "unsandboxed": True,
                "env_fingerprint": sha256_json({"isolator": self.name, "environment": self.environment})}
