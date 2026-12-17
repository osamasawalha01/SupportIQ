"""Start the provisioned SupportIQ working tree. No installs or downloads."""

import argparse
import http.client
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parent
PRIVATE = Path.home() / ".supportiq"


def commands(args, private):
    evidence = [
        "supportiq.evidence_api",
        "--frontend",
        "frontend/dist",
        "--compute-device",
        args.device,
    ]
    if not args.admin:
        if args.monitor:
            raise ValueError("Monitoring requires --admin.")
        return [evidence]
    if not (private / "owner.json").is_file():
        raise ValueError(
            "First run python start.py --create-owner from a trusted terminal."
        )
    cert, key = private / "localhost.pem", private / "localhost.key"
    if not cert.is_file() or not key.is_file():
        raise ValueError(
            "Provide trusted localhost.pem and localhost.key in ~/.supportiq."
        )
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert, key)
    evidence.extend(["--owner-cert", str(cert), "--owner-key", str(key)])
    dashboard = ["supportiq.dashboard_api", "serve", "--local-account"]
    if args.monitor:
        if not (private / "monitor.json").is_file():
            raise ValueError(
                "Configure ~/.supportiq/monitor.json as described in docs/SECURITY.md."
            )
        if not os.environ.get("SUPPORTIQ_DASHBOARD_GUARD_KEY"):
            raise ValueError(
                "Set the existing dashboard guard key in the server environment."
            )
        settings = json.loads((private / "monitor.json").read_bytes())
        if not isinstance(settings, dict) or set(settings) != {
            "database",
            "port",
            "owner_id",
            "domain_id",
            "guard_db",
            "guard_witness",
        }:
            raise ValueError(
                "Check monitor.json fields. Never put passwords in this file."
            )
        db, port = settings["database"], settings["port"]
        if (
            not isinstance(db, str)
            or not db.isidentifier()
            or type(port) is not int
            or not 1 <= port <= 65535
        ):
            raise ValueError("Invalid local database or port.")
        dashboard.extend(
            ["--review-monitor", "--database", db, "--database-port", str(port)]
        )
        for name in ("owner_id", "domain_id"):
            dashboard.extend(
                ["--" + name.replace("_", "-"), str(UUID(str(settings[name])))]
            )
        for name in ("guard_db", "guard_witness"):
            path = Path(settings[name])
            if not path.is_absolute() or not path.is_file():
                raise ValueError("Existing absolute guard paths required.")
            dashboard.extend(["--" + name.replace("_", "-"), str(path)])
        evidence.extend(["--feedback-database", db, "--feedback-port", str(port)])
    return [dashboard, evidence]


def check_runtime(python, monitor):
    required = [
        "supportiq",
        "fastapi",
        "uvicorn",
        "torch",
        "FlagEmbedding",
        "qdrant_client",
    ]
    if monitor:
        required.extend(["psycopg", "sqlalchemy", "alembic"])
    probe = (
        "import sys, importlib.util as u; "
        "missing=[m for m in sys.argv[1:] if u.find_spec(m) is None]; "
        "sys.exit('Use the locked Python 3.12.12 runtime.' if sys.version_info[:3]!=(3,12,12) "
        "else 'Missing packages: '+', '.join(missing) if missing else 0)"
    )
    if subprocess.call([python, "-B", "-c", probe, *required], cwd=ROOT):
        raise SystemExit("Use --python with the provisioned runtime for this mode.")


def ready(admin):
    connection = (
        http.client.HTTPSConnection("localhost", 8000, timeout=2)
        if admin
        else http.client.HTTPConnection("127.0.0.1", 8000, timeout=2)
    )
    try:
        connection.request("GET", "/health/ready")
        response = connection.getresponse()
        if response.status != 200:
            raise SystemExit(
                "Retrieval unavailable. Check the verified assets and selected device."
            )
        health = json.loads(response.read(4096))
        if health.get("status") != "ready":
            raise SystemExit("Unexpected readiness response.")
        return True
    except ssl.SSLCertVerificationError:
        raise SystemExit(
            "Check the trusted localhost certificate and its chain."
        ) from None
    except ssl.SSLError:
        raise SystemExit("Check the localhost TLS service and certificate.") from None
    except (ConnectionRefusedError, TimeoutError):
        return False
    finally:
        connection.close()


def shutdown(children):
    # Windows venv launchers can outlive or exit before the Python server.
    # Notify the entire dedicated console group so Uvicorn can close its lifespan.
    for child in reversed(children):
        if child.poll() is None:
            try:
                if os.name == "nt":
                    child.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    child.terminate()
            except OSError:
                pass
    forced = False
    for child in reversed(children):
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            forced = True
    if forced:
        raise SystemExit("Service shutdown timed out. Check local listeners.")


def supervise(python, services):
    # Refuse occupied ports before prompting for any database credentials.
    for port in [8766, 8000] if len(services) == 2 else [8000]:
        with socket.socket() as sock:
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind(("127.0.0.1", port))
    children = []
    try:
        for service in services:
            child = subprocess.Popen(
                [python, "-B", "-m", *service],
                cwd=ROOT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
                if os.name == "nt"
                else 0,
            )
            children.append(child)
            if service[0] == "supportiq.dashboard_api":
                # Serialize trusted console prompts before starting retrieval.
                while child.poll() is None:
                    with socket.socket() as probe:
                        probe.settimeout(0.2)
                        if probe.connect_ex(("127.0.0.1", 8766)) == 0:
                            break
                    time.sleep(0.2)
                if child.poll() is not None:
                    raise SystemExit("Administrator service failed to start.")
        origin = (
            "https://localhost:8000" if len(services) == 2 else "http://127.0.0.1:8000"
        )
        print(
            "Starting SupportIQ. Waiting for verified retrieval. Stop with Ctrl+C.",
            flush=True,
        )
        announced = False
        while all(child.poll() is None for child in children):
            if not announced and ready(len(services) == 2):
                print(f"Ready. Open {origin}/en or {origin}/ar", flush=True)
                if len(services) == 2:
                    print(f"Administrator sign-in at {origin}/en/dashboard", flush=True)
                announced = True
            time.sleep(0.5)
        raise SystemExit("SupportIQ service exited. Stopping the workspace.")
    except KeyboardInterrupt:
        pass
    finally:
        shutdown(children)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--admin",
        action="store_true",
        help="Serve chat and the authenticated dashboard over HTTPS",
    )
    mode.add_argument(
        "--create-owner", action="store_true", help="Run trusted local setup only"
    )
    parser.add_argument(
        "--monitor",
        action="store_true",
        help="Use provisioned PostgreSQL roles and ~/.supportiq/monitor.json",
    )
    parser.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    parser.add_argument("--python", type=Path, help="Provisioned Python 3.12 runtime")
    args = parser.parse_args()
    dense = ROOT / "data/processed/retrieval/.venv-dense/Scripts/python.exe"
    python = args.python or (dense if dense.is_file() else Path(sys.executable))
    try:
        if args.create_owner:
            if args.monitor:
                parser.error("Create the account separately from monitoring.")
            raise SystemExit(
                subprocess.call(
                    [python, "-B", "-m", "supportiq.owner_account", "create"], cwd=ROOT
                )
            )
        if not (ROOT / "frontend/dist/index.html").is_file():
            parser.error("Build the React workspace in frontend first.")
        services = commands(args, PRIVATE)
        check_runtime(python, args.monitor)
        if sys.platform == "win32":
            from scripts.stage43_memory_guard import preflight

            result = preflight([ROOT.drive])
            if result["status"] != "passed":
                parser.error(result["reason"])
        supervise(python, services)
    except (ValueError, OSError, TypeError) as error:
        parser.error(
            str(error)
            if type(error) is ValueError
            else "Check local configuration, TLS files, runtime and available ports."
        )


if __name__ == "__main__":
    main()
