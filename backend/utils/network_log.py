import re
from pathlib import Path


def read_router_network_log(
    router_id: str,
    log_file_path: Path | None = None,
) -> tuple[str, dict[str, float | str]]:
    if log_file_path is None:
        project_root = Path(__file__).resolve().parents[2]
        log_file_path = project_root / "logs" / "network.log"

    if not log_file_path.exists():
        return "No log entries found. Network log file does not exist yet.", {}

    try:
        with log_file_path.open("r", encoding="utf-8") as log_file:
            client_lines = [
                line for line in log_file if router_id in line
            ]
    except (OSError, UnicodeError) as exc:
        return f"Error reading network log file: {exc}", {}

    if not client_lines:
        return "", {}

    latest_line = client_lines[-1]
    metrics: dict[str, float | str] = {}
    packet_loss = re.search(r"\bpacket_loss=(\d+(?:\.\d+)?)", latest_line)
    interface_status = re.search(
        r"\binterface_status=(up|down)\b",
        latest_line,
        re.IGNORECASE,
    )
    if packet_loss:
        metrics["packet_loss"] = float(packet_loss.group(1))
    if interface_status:
        metrics["interface_status"] = interface_status.group(1).lower()

    return "".join(client_lines[-15:]), metrics
