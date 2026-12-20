"""Own both simulator processes. Never accept an external robot URL."""

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUA = ROOT / "vendor/rua"
CONFIG = RUA / "examples/mujoco_sim/server.json"


@contextmanager
def simulation(marker=False, *, sorting=False, record_motion=False):
    if json.loads(CONFIG.read_text()) != {
        "arms": {"arm": {"profile": "profiles/single.toml", "profile_arm": "arm"}},
        "controllers": {"main": {"arms": ["arm"], "deployment": {"mode": "simulator"}}},
    }:
        raise RuntimeError("Only the single simulated SO-101 configuration is allowed")
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("RUA_", "HEBBIAN_", "OPENAI_"))
    }
    children = []
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        work = Path(tmp)
        # The bundled server.json predates controller records. Use the same
        # migration as tests/fixture_server.py in the official repository.
        config = work / "server.json"
        config.write_text(
            json.dumps({"files_directory": str(CONFIG.parent / "profiles")})
        )
        controllers = work / "configuration/controllers"
        controllers.mkdir(parents=True)
        (controllers / "main.json").write_text(
            json.dumps(
                {
                    "controller": "main",
                    "revision": 1,
                    "provisioning": {
                        "deployment": {"mode": "simulator"},
                        "arms": {
                            "arm": {
                                "source": "profile",
                                "profile": "single.toml",
                                "profile_arm": "arm",
                            }
                        },
                    },
                }
            )
        )
        log = work / "startup.log"
        env["RUA_WORKSPACE_DATABASE"] = str(work / "workspace.sqlite")

        def launch(args):
            with log.open("ab") as out:
                children.append(
                    subprocess.Popen(
                        args,
                        cwd=RUA,
                        env=env,
                        stdout=out,
                        stderr=out,
                        start_new_session=True,
                    )
                )

        try:
            launch(
                [
                    RUA / "target/debug/hebbian-rua-server",
                    "serve",
                    "--local-only-no-remote-cameras",
                    "--http-address",
                    "127.0.0.1:0",
                    "--config",
                    config,
                    "--configuration-directory",
                    controllers.parent,
                    "--work-directory",
                    work,
                    "--simulator-connect-seconds",
                    "120",
                ]
            )
            deadline = time.monotonic() + 130
            while True:
                logs = log.read_text(errors="replace")
                if (
                    any(p.poll() is not None for p in children)
                    or time.monotonic() > deadline
                ):
                    raise RuntimeError(f"Simulation failed to start\n{logs[-2000:]}")
                if len(children) == 1 and (work / ".simulator-arms.json").is_file():
                    launch(
                        [
                            sys.executable,
                            ROOT / "rua_fixture.py",
                            "--socket-directory",
                            work,
                            *(["--marker"] if marker else []),
                            *(["--sorting"] if sorting else []),
                            *(["--record-motion"] if record_motion else []),
                        ]
                    )
                url = re.search(
                    r"^HTTP on (http://127\.0\.0\.1:\d+)$", logs, re.MULTILINE
                )
                if (
                    len(children) == 2
                    and url
                    and (work / "tip.bin").exists()
                    and (work / "tip.bin").stat().st_size > 320
                ):
                    yield url[1], work / "tip.bin"
                    break
                time.sleep(0.1)
        finally:
            for p in children:
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGTERM)
            for p in children:
                try:
                    p.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
