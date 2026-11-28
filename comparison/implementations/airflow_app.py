"""LocalExecutor with a local SQLite metadata DB, execution API and real scheduler."""
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Runtime:
    def __init__(self, cfg):
        self.services = []
        self.home = Path(cfg["home"]) / "airflow"
        dags = self.home / "dags"
        dags.mkdir(parents=True)
        self.dags = dags
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.token = None
        self.password = secrets.token_urlsafe(30)
        passwords = self.home / "passwords.json"
        passwords.write_text(json.dumps({"bench": self.password}))
        passwords.chmod(0o600)
        os.environ.update(AIRFLOW_HOME=str(self.home), AIRFLOW__CORE__LOAD_EXAMPLES="False",
            AIRFLOW__CORE__EXECUTOR="LocalExecutor", AIRFLOW__CORE__PARALLELISM="2",
            AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION="False",
            AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS="bench:admin",
            AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE=str(passwords),
            AIRFLOW__API__HOST="127.0.0.1", AIRFLOW__API__PORT=str(self.port),
            AIRFLOW__API_AUTH__JWT_SECRET=secrets.token_hex(32),
            AIRFLOW__CORE__EXECUTION_API_SERVER_URL=self.base + "/execution/",
            AIRFLOW__SCHEDULER__SCHEDULER_HEARTBEAT_SEC="1",
            AIRFLOW__SCHEDULER__SCHEDULER_IDLE_SLEEP_TIME="0.5",
            AIRFLOW__DAG_PROCESSOR__REFRESH_INTERVAL="2",
            AIRFLOW__DAG_PROCESSOR__MIN_FILE_PROCESS_INTERVAL="15",
            AIRFLOW__DAG_PROCESSOR__PARSING_PROCESSES="1",
            AIRFLOW__LOGGING__WORKER_LOG_SERVER_PORT=str(free_port()),
            MNIST_AIRFLOW_SLOTS="2" if cfg["mode"] == "concurrent" else "1")
        subprocess.run(["airflow", "db", "migrate"], check=True)
        try:
            for command in [["api-server", "--workers", "1"], ["dag-processor"], ["scheduler"]]:
                self.services.append(subprocess.Popen(["airflow", *command]))
            self.wait_for(self.login)
        except BaseException:
            self.close()
            raise

    def request(self, path, data=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(self.base + path, headers=headers,
                                     data=json.dumps(data).encode() if data is not None else None)
        with self.opener.open(req, timeout=8) as response:
            return json.load(response)

    def login(self):
        self.token = self.request("/auth/token", {"username": "bench", "password": self.password})["access_token"]
        return True

    def wait_for(self, operation):
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            if any(p.poll() is not None for p in self.services):
                raise RuntimeError("Airflow component exited")
            try:
                value = operation()
                if value:
                    return value
            except (urllib.error.URLError, TimeoutError):
                pass
            time.sleep(.25)
        raise TimeoutError(f"Airflow readiness timeout in {operation.__name__}")

    def build(self):
        shutil.copyfile(Path(__file__).with_name("airflow_dag.py"), self.dags / "airflow_dag.py")
        self.wait_for(lambda: self.request("/api/v2/dags/mnist_training"))

    def run(self, path, submit):
        endpoint = "/api/v2/dags/mnist_training/dagRuns"
        run = submit(self.request, endpoint, {"logical_date": None, "conf": {"spec": path}})
        def terminal():
            state = self.request(endpoint + "/" + run["dag_run_id"])["state"]
            if state == "failed":
                raise RuntimeError("Airflow DAG failed")
            return state == "success"
        self.wait_for(terminal)

    def close(self):
        for p in reversed(self.services):
            if p.poll() is None:
                p.terminate()
        for p in self.services:
            try:
                p.wait(timeout=12)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
