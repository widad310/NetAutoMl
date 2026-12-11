import asyncio
import socket
import subprocess
import ipaddress
import json
import nmap
import shutil
from datetime import datetime
from typing import Generator, List, Dict, Any, Optional
from sqlalchemy.orm import Session
from loguru import logger

from app.models.scan import NetworkScan, ScanResult
from app.models.device import Device
from app.models.ssh import OperationLog

class ScanService:
    def __init__(self):
        self.nmap_available = shutil.which("nmap") is not None
        try:
            if not self.nmap_available:
                raise RuntimeError("nmap executable not found")
            # Quick check if nmap is on PATH
            self.nm = nmap.PortScanner()
        except Exception as e:
            logger.warning(f"python-nmap initialization failed: {e}. Falling back to native concurrent scanner.")
            self.nmap_available = False

    async def ping_host(self, ip: str) -> bool:
        """Pings a host using the OS ping command."""
        # Windows uses '-n 1 -w 500', Linux/Mac uses '-c 1 -W 1'
        cmd = ["ping", "-n", "1", "-w", "500", ip]
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            # On Windows, ping returns 0 if successful, but check output as well
            if proc.returncode == 0 and "TTL=" in stdout.decode(errors="ignore"):
                return True
            return False
        except Exception:
            return False

    async def probe_port(self, ip: str, port: int, timeout: float = 0.5) -> Optional[int]:
        """Probes a single port to check if it's open."""
        try:
            conn = asyncio.open_connection(ip, port)
            reader, writer = await asyncio.wait_for(conn, timeout=timeout)
            writer.close()
            await writer.wait_closed()
            return port
        except Exception:
            return None

    async def scan_single_ip_native(self, ip: str) -> Dict[str, Any]:
        """Runs a native scan on a single IP by pinging and probing common management ports."""
        is_up = await self.ping_host(ip)
        
        common_ports = [22, 23, 80, 443, 161, 445, 135, 3389, 8080]
        open_ports = []
        
        # Concurrently probe ports
        tasks = [self.probe_port(ip, port) for port in common_ports]
        probed_results = await asyncio.gather(*tasks)
        open_ports = [p for p in probed_results if p is not None]

        if len(open_ports) > 0:
            is_up = True

        if not is_up:
            return {"ip": ip, "state": "down", "ports": [], "os": "Unknown", "hostname": ""}

        # OS and device fingerprinting based on open ports and banners
        os_fingerprint = "Unknown"
        hostname = ""
        
        # Simple heuristic fingerprinting
        if 445 in open_ports or 135 in open_ports or 3389 in open_ports:
            os_fingerprint = "Windows Server/PC"
        elif 22 in open_ports:
            # Let's check banner if possible, otherwise guess Linux/Cisco
            os_fingerprint = "Linux/Unix"
            # Routers often have 23 or 22
            if 23 in open_ports:
                os_fingerprint = "Cisco IOS / Network Device"
        elif 23 in open_ports:
            os_fingerprint = "Network Device (Telnet)"
        elif 80 in open_ports or 443 in open_ports:
            os_fingerprint = "Embedded/Web Server"
            
        try:
            # Try to get hostname
            loop = asyncio.get_event_loop()
            hostname_info = await loop.run_in_executor(None, socket.gethostbyaddr, ip)
            hostname = hostname_info[0]
        except Exception:
            hostname = f"host-{ip.replace('.', '-')}"

        return {
            "ip": ip,
            "state": "up",
            "ports": open_ports,
            "os": os_fingerprint,
            "hostname": hostname,
            "mac": "",
            "vendor": "",
        }

    def scan_with_nmap(self, target: str, scan_type: str) -> List[Dict[str, Any]]:
        """Scans using Nmap binary."""
        arguments = "-sn" # ping scan by default
        if scan_type == "quick":
            arguments = "-F -O --version-light"
        elif scan_type == "full":
            arguments = "-p 1-1024 -O -sV"

        logger.info(f"Running nmap scan with arguments: {arguments} on target: {target}")
        self.nm.scan(hosts=target, arguments=arguments)
        
        results = []
        for host in self.nm.all_hosts():
            state = self.nm[host].state()
            if state != "up":
                continue
                
            os_family = "Unknown"
            if "osmatch" in self.nm[host] and len(self.nm[host]["osmatch"]) > 0:
                os_family = self.nm[host]["osmatch"][0]["name"]
            elif "osclass" in self.nm[host] and len(self.nm[host]["osclass"]) > 0:
                os_family = self.nm[host]["osclass"][0]["osfamily"]

            hostname = ""
            if "hostnames" in self.nm[host] and len(self.nm[host]["hostnames"]) > 0:
                hostname = self.nm[host]["hostnames"][0]["name"]
                
            open_ports = []
            for proto in self.nm[host].all_protocols():
                ports = self.nm[host][proto].keys()
                for port in ports:
                    if self.nm[host][proto][port]["state"] == "open":
                        open_ports.append(port)

            mac = self.nm[host].get("addresses", {}).get("mac", "")
            vendor = self.nm[host].get("vendor", {}).get(mac, "")

            results.append({
                "ip": host,
                "state": state,
                "ports": open_ports,
                "os": os_family,
                "hostname": hostname or f"host-{host.replace('.', '-')}",
                "mac": mac,
                "vendor": vendor
            })
        return results

    async def run_scan(self, db: Session, scan_id: int, target: str, scan_type: str) -> Generator[str, None, None]:
        """Runs the network scan, saves to DB, performs reconciliation and yields SSE progress."""
        logger.info(f"Starting scan {scan_id} for target {target}")
        
        # Fetch the scan object from DB
        scan = db.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
        if not scan:
            yield json.dumps({"status": "error", "error": "Scan not found"})
            return

        try:
            # Parse target into list of IPs
            if "/" in target:
                net = ipaddress.ip_network(target, strict=False)
                ips = [str(ip) for ip in net.hosts()]
            else:
                ips = [target]
        except Exception as e:
            scan.status = "failed"
            scan.error = f"Invalid CIDR target: {e}"
            scan.finished_at = datetime.utcnow()
            db.commit()
            yield json.dumps({"status": "error", "error": f"Invalid CIDR: {e}"})
            return

        total_ips = len(ips)
        if total_ips == 0:
            scan.status = "success"
            scan.finished_at = datetime.utcnow()
            db.commit()
            yield json.dumps({"progress": 100, "status": "success", "hosts_found": 0})
            return

        discovered_hosts = []

        # If nmap is available and it's not a huge subnet, we can try nmap
        # However, to support progress updates, we scan in chunks or fall back to native.
        # Native concurrent scanner is perfect for progress updates since we control the loop!
        
        batch_size = 8  # Process 8 IPs concurrently
        for i in range(0, total_ips, batch_size):
            batch_ips = ips[i : i + batch_size]
            
            # Run scan for this batch
            tasks = [self.scan_single_ip_native(ip) for ip in batch_ips]
            batch_results = await asyncio.gather(*tasks)
            
            for res in batch_results:
                if res["state"] == "up":
                    discovered_hosts.append(res)
            
            progress = int(((i + len(batch_ips)) / total_ips) * 100)
            yield json.dumps({
                "progress": progress,
                "status": "running",
                "current_ip": batch_ips[-1],
                "hosts_found": len(discovered_hosts)
            })
            # Small yield pause
            await asyncio.sleep(0.05)

        logger.info(f"Scan {scan_id} completed native phase. Discovered {len(discovered_hosts)} hosts.")

        # Reconciliation: update or match with existing inventory
        db_devices = db.query(Device).all()
        device_map = {d.ip_address: d for d in db_devices}
        
        # Save scan results to DB and perform matching
        hosts_found_count = 0
        for host in discovered_hosts:
            hosts_found_count += 1
            matched_device = device_map.get(host["ip"])
            matched_device_id = None
            
            if matched_device:
                matched_device_id = matched_device.id
                # Update inventory status
                matched_device.status = "online"
                matched_device.last_seen = datetime.utcnow()
                # Update OS if unknown
                if matched_device.device_type == "Router" and host["os"] != "Unknown":
                    # Keep existing or enrich
                    pass
            
            # Save ScanResult
            db_res = ScanResult(
                scan_id=scan.id,
                ip_address=host["ip"],
                hostname=host["hostname"],
                mac_address=host["mac"],
                vendor=host["vendor"],
                os_family=host["os"],
                state="up",
                open_ports=json.dumps(host["ports"]),
                matched_device_id=matched_device_id
            )
            db.add(db_res)

        # Update remaining devices not found in this scan to offline (if they were scanned)
        # For simplicity, if we scanned a range, any device inside that range that was NOT found
        # is marked offline
        if "/" in target:
            net = ipaddress.ip_network(target, strict=False)
            for ip, dev in device_map.items():
                try:
                    if ipaddress.ip_address(ip) in net:
                        # Check if it was found in discovered_hosts
                        if not any(h["ip"] == ip for h in discovered_hosts):
                            dev.status = "offline"
                except Exception:
                    pass

        # Update scan statistics
        scan.status = "success"
        scan.finished_at = datetime.utcnow()
        scan.hosts_found = hosts_found_count
        
        # Log system operation
        db.add(OperationLog(
            op_type="scan",
            title=f"Scan réseau {target} terminé : {hosts_found_count} équipements découverts.",
            status="success"
        ))
        
        db.commit()

        yield json.dumps({
            "progress": 100,
            "status": "success",
            "hosts_found": hosts_found_count
        })

scan_service = ScanService()
