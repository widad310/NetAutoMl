import os
import json
import urllib.request
import urllib.error
import urllib.parse
import re
import telnetlib
import time

GNS3_URL = os.environ.get("GNS3_URL", "http://localhost:3080/v2")
GNS3_TOKEN = os.environ.get("GNS3_TOKEN") or os.environ.get("GNS3_API_KEY")
GNS3_AUTH_TYPE = os.environ.get("GNS3_AUTH_TYPE", "auto").strip().lower()


# =========================
# TOPOLOGY IP MAPPING
# =========================
TOPO_IP_MAP = {
    "PC1": "192.168.1.10",
    "PC2": "192.168.1.11",
    "PC3": "192.168.1.12",
    "PC4": "192.168.1.13",
}


def _discover_cisco_interface_ip(host, port):
    """Read IOS interfaces and return the first operational IPv4 address."""
    if not port:
        return None

    console_host = host or "127.0.0.1"
    if console_host in {"0.0.0.0", "::", "localhost"}:
        console_host = "127.0.0.1"

    try:
        with telnetlib.Telnet(console_host, int(port), timeout=5) as connection:
            connection.write(b"\r\n")
            time.sleep(0.4)
            connection.read_very_eager()
            connection.write(b"terminal length 0\r\n")
            time.sleep(0.2)
            connection.read_very_eager()
            connection.write(b"show ip interface brief\r\n")
            chunks = []
            for _ in range(5):
                time.sleep(0.4)
                chunk = connection.read_very_eager().decode("utf-8", errors="ignore")
                if chunk:
                    chunks.append(chunk)
                if "IP-Address" in "".join(chunks):
                    break
            output = "".join(chunks)
    except (OSError, EOFError, ValueError):
        return None

    candidates = []
    line_pattern = re.compile(
        r"^\s*\S+\s+(\d{1,3}(?:\.\d{1,3}){3})\s+\S+\s+\S+\s+(.+?)\s+(up|down)\s*$",
        re.IGNORECASE,
    )
    for line in output.splitlines():
        match = line_pattern.match(line)
        if not match:
            continue
        address, status, protocol = match.groups()
        if address == "0.0.0.0":
            continue
        candidates.append((address, status.strip().lower(), protocol.lower()))

    operational = next(
        (address for address, status, protocol in candidates if status == "up" and protocol == "up"),
        None,
    )
    return operational or (candidates[0][0] if candidates else None)


def _build_url(path: str) -> str:
    # Windows: use forward slashes in URLs, not backslashes.
    # Example: http://localhost:3080/v2 + /projects -> http://localhost:3080/v2/projects
    return f"{GNS3_URL.rstrip('/')}/{path.lstrip('/')}"


def _fetch_json(path: str):
    url = _build_url(path)
    base_headers = {"Accept": "application/json"}

    def request_with_headers(headers):
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=10) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return json.loads(response.read().decode(charset))

    auth_styles = []

    if GNS3_AUTH_TYPE in {"none", "noauth", "no-auth", "off"}:
        auth_styles.append(None)
    elif GNS3_TOKEN:
        auth_styles.append(("Authorization", f"Token {GNS3_TOKEN}"))
        auth_styles.append(("Authorization", f"Bearer {GNS3_TOKEN}"))
        auth_styles.append(("X-Api-Key", GNS3_TOKEN))
        auth_styles.append(("X-Access-Token", GNS3_TOKEN))

    auth_styles.append(None)

    errors = []

    for auth in auth_styles:
        headers = base_headers.copy()
        if auth:
            headers[auth[0]] = auth[1]

        try:
            return request_with_headers(headers), None

        except urllib.error.HTTPError as exc:
            errors.append(f"GNS3 HTTP {exc.code}: {exc.reason}")
            if exc.code != 401:
                break

        except urllib.error.URLError as exc:
            return None, f"GNS3 connection error: {exc.reason}"

        except json.JSONDecodeError as exc:
            return None, f"GNS3 JSON decode error: {exc}"

    return None, "; ".join(errors)


def _get_projects():
    projects, error = _fetch_json("/projects")
    if error:
        return [], error
    return projects or [], None


class GNS3Service:
    def get_projects(self):
        return _get_projects()

    def get_topology(self, project_id=None):
        """Return a compact, UI-safe snapshot of a GNS3 topology."""
        projects, error = _get_projects()
        if error:
            return None, error
        if not projects:
            return None, "No GNS3 project found"

        selected = None
        if project_id:
            selected = next((p for p in projects if p.get("project_id") == project_id), None)
        if selected is None:
            wanted_name = os.environ.get("GNS3_PROJECT_NAME", "NetAutoLm").strip().lower()
            selected = next(
                (p for p in projects if str(p.get("name", "")).strip().lower() == wanted_name),
                projects[0],
            )

        selected_id = selected.get("project_id")
        nodes, error = _fetch_json(f"/projects/{urllib.parse.quote(str(selected_id))}/nodes")
        if error:
            return None, error
        links, error = _fetch_json(f"/projects/{urllib.parse.quote(str(selected_id))}/links")
        if error:
            return None, error

        return {
            "project": {
                "id": selected_id,
                "name": selected.get("name", "GNS3"),
                "status": selected.get("status", "unknown"),
            },
            "nodes": [
                {
                    "id": node.get("node_id"),
                    "name": node.get("name", "node"),
                    "type": node.get("node_type", "unknown"),
                    "status": node.get("status", "unknown"),
                    "x": node.get("x", 0),
                    "y": node.get("y", 0),
                }
                for node in (nodes or [])
            ],
            "links": [
                {
                    "id": link.get("link_id"),
                    "source": link.get("nodes", [{}])[0].get("node_id") if link.get("nodes") else None,
                    "target": link.get("nodes", [{}, {}])[1].get("node_id") if len(link.get("nodes", [])) > 1 else None,
                }
                for link in (links or [])
            ],
        }, None

    def sync_devices(self, project_id, db, Device, OperationLog):
        """Synchronise les nœuds GNS3 vers la DB FastAPI.

        Important: `db` est une SQLAlchemy Session (FastAPI) et ne possède pas forcément `.session`.
        On ne doit donc référencer que `session = ...` dans tout le fichier.
        """

        session = getattr(db, "session", db)

        # Accept "no project id" mode: pick a default project from GNS3.
        if not project_id or (isinstance(project_id, str) and not project_id.strip()):
            projects, error = _get_projects()
            if error:
                return 0, 0, error
            if not projects:
                return 0, 0, "No GNS3 project found"

            first = projects[0]
            wanted_name = os.environ.get("GNS3_PROJECT_NAME", "NetAutoLm").strip().lower()

            chosen = None
            for p in projects:
                if str(p.get("name", "")).strip().lower() == wanted_name:
                    chosen = p
                    break

            if chosen is None:
                chosen = first

            project_id = (
                chosen.get("project_id")
                or chosen.get("id")
                or chosen.get("_id")
                or chosen.get("uuid")
                or chosen.get("name")
                or chosen.get("project")
                or chosen.get("gns3_project_id")
            )

            if not project_id:
                return 0, 0, "No usable GNS3 project id found"

        nodes, error = _fetch_json(f"/projects/{urllib.parse.quote(str(project_id))}/nodes")
        if error:
            return 0, 0, error
        if not nodes:
            return 0, 0, "No nodes found in GNS3 project"

        added = 0
        updated = 0
        seen_names = set()

        # prevent UNIQUE(ip_address) crash
        used_ips = {
            ip
            for (ip,) in session.query(Device.ip_address).all()
            if ip is not None
        }

        type_mapping = {
            "dynamips": "Router",
            "qemu": "Host",
            "docker": "Host",
            "vpcs": "Host",
            "ethernet_switch": "Switch",
            "ethernet_hub": "Switch",
            "cloud": "Firewall",
            "nat": "Firewall",
        }

        status_mapping = {
            "started": "online",
            "running": "online",
            "stopped": "offline",
            "suspended": "offline",
        }

        for node in nodes:
            name = node.get("name") or "gns3-node"

            if name in seen_names:
                continue
            seen_names.add(name)

            gns3_type = node.get("node_type") or "Router"
            console_host = node.get("console_host") or "127.0.0.1"
            console_port = node.get("console")

            # Dynamips routers expose their configured addresses through IOS.
            # Do not invent an inventory address from a static topology map.
            if gns3_type == "dynamips":
                ip_address = _discover_cisco_interface_ip(console_host, console_port)
            else:
                ip_address = TOPO_IP_MAP.get(name)

            if gns3_type != "dynamips" and not ip_address and isinstance(node.get("properties"), dict):
                props = node["properties"]
                ip_address = (
                    props.get("ip")
                    or props.get("ip_address")
                    or props.get("address")
                    or props.get("host")
                    or props.get("hostname")
                )

            # Safety check
            if ip_address:
                conflict = (
                    session.query(Device)
                    .filter(
                        Device.ip_address == ip_address,
                        Device.name != name,
                    )
                    .first()
                )

                if conflict:
                    # A GNS3 compute/console host can be shared by many nodes;
                    # it is not a unique management IP for each device.
                    ip_address = None

                if ip_address:
                    used_ips.add(ip_address)

            device_type = type_mapping.get(gns3_type, "Router")
            if "switch" in name.lower():
                device_type = "Switch"

            gns3_status = node.get("status") or "unknown"
            status = status_mapping.get(gns3_status, "offline")

            existing = session.query(Device).filter_by(name=name).first()

            if existing:
                existing.device_type = device_type
                existing.status = status
                existing.ip_address = ip_address
                existing.telnet_host = console_host
                existing.telnet_port = console_port
                updated += 1
            else:
                session.add(
                    Device(
                        name=name,
                        ip_address=ip_address,
                        device_type=device_type,
                        status=status,
                        telnet_host=console_host,
                        telnet_port=console_port,
                    )
                )
                added += 1

        # Cleanup: remove devices not present anymore in GNS3
        to_delete = session.query(Device).filter(~Device.name.in_(list(seen_names))).all()
        deleted = len(to_delete)
        for dev in to_delete:
            session.delete(dev)

        if added or updated or deleted:
            session.add(
                OperationLog(
                    op_type="system",
                    title=f"GNS3 sync: {added} added, {updated} updated, {deleted} deleted",
                    status="success",
                )
            )
            session.commit()

        return added, updated, None


gns3 = GNS3Service()

