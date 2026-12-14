"""Command line entry point: `python -m focuslock_agent [run|pair|unpair|status|doctor]`."""

import argparse
import logging
import subprocess
import sys
from logging.handlers import RotatingFileHandler

from focuslock_agent import config as cfgmod
from focuslock_agent import credentials
from focuslock_agent.api import ApiClient, ApiError, Status, Unavailable
from focuslock_agent.config import AgentConfig


def setup_logging(verbose: bool) -> None:
    cfgmod.LOG_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(cfgmod.LOG_DIR / "agent.log", maxBytes=1_000_000, backupCount=3)
    ]
    if sys.stderr.isatty():
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def computer_name() -> str:
    try:
        out = subprocess.run(["/usr/sbin/scutil", "--get", "ComputerName"],
                             capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    return out or "Mac"


def cmd_run(args) -> int:
    from focuslock_agent.activity import ActivitySampler
    from focuslock_agent.agent import Agent
    from focuslock_agent.face import FaceSampler
    from focuslock_agent.menubar import AgentMenuApp
    from focuslock_agent.outbox import Outbox

    cfg = AgentConfig.load()
    token = credentials.get_token(cfg.server_url) if cfg.paired else None
    agent = Agent(cfg, Outbox(cfgmod.OUTBOX_DB), ActivitySampler(), FaceSampler(), token=token)
    agent.start()
    logging.getLogger(__name__).info("Agent started (paired=%s, server=%s)",
                                     cfg.paired, cfg.server_url)
    AgentMenuApp(agent, computer_name()).run()
    return 0


def cmd_pair(args) -> int:
    server = args.server.rstrip("/")
    client = ApiClient(server)
    try:
        result = client.claim(args.code, args.name or computer_name())
    except (ApiError, Unavailable) as exc:
        print(f"Pairing failed: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()
    credentials.set_token(server, result["token"])
    AgentConfig(server, result["device"]["id"], result["device"]["name"]).save()
    print(f"Paired as “{result['device']['name']}” (device {result['device']['id']}). "
          "Token stored in the Keychain.")
    return 0


def cmd_unpair(args) -> int:
    cfg = AgentConfig.load()
    credentials.delete_token(cfg.server_url)
    cfgmod.CONFIG_FILE.unlink(missing_ok=True)
    cfgmod.CACHE_FILE.unlink(missing_ok=True)
    print("Removed the device token and local config. "
          "Revoke the device on the dashboard too.")
    return 0


def cmd_status(args) -> int:
    cfg = AgentConfig.load()
    token = credentials.get_token(cfg.server_url) if cfg.paired else None
    if not token:
        print("Not paired. Run: focuslock_agent pair --server URL --code XXXX-XXXX")
        return 1
    client = ApiClient(cfg.server_url, token)
    try:
        st = Status.parse(client.state())
    except (ApiError, Unavailable) as exc:
        print(f"Backend: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()
    print(f"Day {st.day_status}, {'locked' if st.locked else 'unlocked'} ({st.reason})")
    print(f"Verified {st.verified}/{st.required} min — debt {st.debt.done}/{st.debt.required}, "
          f"target {st.target.done}/{st.target.required}")
    return 0


def cmd_doctor(args) -> int:
    from focuslock_agent import permissions
    from focuslock_agent.face import FaceDetector

    cfg = AgentConfig.load()
    print(f"Server:  {cfg.server_url}")
    print(f"Paired:  {'yes — ' + str(cfg.device_name) if cfg.paired else 'no'}")
    print(f"Token:   {'in Keychain' if credentials.get_token(cfg.server_url) else 'missing'}")
    try:
        FaceDetector().close()
        print("Face model: OK (checksum verified)")
    except Exception as exc:  # noqa: BLE001 - report anything to the user
        print(f"Face model: FAILED — {exc}")
    print(permissions.format_checks(permissions.run_checks(request=args.request)))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="focuslock_agent")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("run", help="start the menu bar agent (default)")
    p = sub.add_parser("pair", help="pair this Mac with a code from the dashboard")
    p.add_argument("--server", default=cfgmod.DEFAULT_SERVER)
    p.add_argument("--code", required=True)
    p.add_argument("--name", help="device name (default: this Mac's name)")
    sub.add_parser("unpair", help="forget the device token")
    sub.add_parser("status", help="print today's progress from the backend")
    d = sub.add_parser("doctor", help="check permissions and setup")
    d.add_argument("--no-request", dest="request", action="store_false",
                   help="don't trigger macOS permission prompts")
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    handler = {"pair": cmd_pair, "unpair": cmd_unpair, "status": cmd_status,
               "doctor": cmd_doctor}.get(args.cmd, cmd_run)
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
