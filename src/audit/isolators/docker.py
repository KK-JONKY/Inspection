# -*- coding: utf-8 -*-
"""docker 隔离器：--network none --read-only，快照与验证器只读挂载，结果只经 stdout。

路径约定：readonly_dirs[i] 挂载为容器内 /ro/<i>:ro；cmd 必须用容器内路径。
本机无 Docker → available()=False（selfcheck 标 untested，不伪造隔离）。
"""
import shutil
import subprocess

from ..canonical import sha256_json


class DockerIsolator:
    name = "docker"
    unsandboxed = False

    def __init__(self, environment=None, image="python:3.13-slim"):
        self.environment = environment or {}
        self.image = image

    @staticmethod
    def available():
        exe = shutil.which("docker")
        if not exe:
            return False
        try:
            r = subprocess.run([exe, "version", "--format", "{{.Server.Version}}"],
                               capture_output=True, timeout=60)
            return r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def run(self, cmd, readonly_dirs=None, limits=None):
        if not isinstance(cmd, (list, tuple)):
            cmd = [cmd]
        argv = ["docker", "run", "--rm", "--network", "none", "--read-only",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--memory", f"{(limits or {}).get('memory_mb', 512)}m",
                "--pids-limit", str((limits or {}).get("pids", 64))]
        for i, d in enumerate(readonly_dirs or []):
            argv += ["-v", f"{d}:/ro/{i}:ro"]
        argv.append(self.image)
        argv += list(cmd)
        r = subprocess.run(argv, capture_output=True, timeout=(limits or {}).get("timeout_s", 600))
        fp = sha256_json({"isolator": self.name, "environment": self.environment,
                          "image": self.image, "readonly_dirs": sorted(readonly_dirs or []),
                          "limits": limits or {}})
        return r.stdout, r.stderr, r.returncode, fp

    def info(self):
        return {"name": self.name, "unsandboxed": False,
                "env_fingerprint": sha256_json({"isolator": self.name,
                                                 "environment": self.environment,
                                                 "image": self.image})}
