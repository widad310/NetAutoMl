import asyncio
from concurrent.futures import ThreadPoolExecutor
from jinja2 import Template
from datetime import datetime
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from loguru import logger
from netmiko import ConnectHandler
import paramiko

from app.models import Device, SSHCommand as SSHCommandLog, OperationLog

class SshService:
    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=10)

    def _is_config_command(self, cmd: str, device_type: str) -> bool:
        """Determines if a command is a configuration command or an operational command."""
        cmd_clean = cmd.strip()
        if not cmd_clean:
            return False
            
        first_word = cmd_clean.split()[0].lower()
        
        if "juniper" in device_type.lower():
            # Junos configuration commands start with set, delete, edit, commit, rollback, replace, rename, etc.
            junos_config_keywords = {"set", "delete", "edit", "commit", "rollback", "replace", "rename", "deactivate", "activate"}
            return first_word in junos_config_keywords
            
        # Default/Cisco: treat command as config if it does NOT start with a known operational keyword
        exec_keywords = {
            "show", "ping", "traceroute", "write", "copy", "clear", 
            "debug", "undebug", "dir", "terminal", "pwd", "more", 
            "ssh", "telnet", "request", "test", "monitor", "help"
        }
        return first_word not in exec_keywords

    def _execute_netmiko_commands(
        self, 
        device_ip: str, 
        device_port: int, 
        username: str, 
        password: str, 
        device_type: str, 
        commands: List[str]
    ) -> Tuple[str, str]:
        """Runs configuration or show commands on network devices via Netmiko."""
        output_log = []
        
        # Map device_type string to Netmiko device types
        netmiko_type = "cisco_ios"
        if "juniper" in device_type.lower():
            netmiko_type = "juniper_junos"
        elif "switch" in device_type.lower() and "cisco" not in device_type.lower():
            netmiko_type = "cisco_ios" # Default fallback
            
        connection_params = {
            "device_type": netmiko_type,
            "host": device_ip,
            "username": username,
            "password": password,
            "port": device_port,
            "timeout": 10,
        }
        
        # Classify and group consecutive commands by their classification
        grouped_commands = []
        current_group = []
        current_is_config = None
        
        for cmd in commands:
            cmd_stripped = cmd.strip()
            if not cmd_stripped:
                continue
            
            # Skip explicit configure terminal / conf t commands if they are written manually
            first_word = cmd_stripped.split()[0].lower()
            if first_word in ["configure", "conf"] and len(cmd_stripped.split()) > 1 and cmd_stripped.split()[1].lower() in ["terminal", "t"]:
                continue
            
            is_cfg = self._is_config_command(cmd_stripped, device_type)
            
            if current_is_config is None:
                current_is_config = is_cfg
                current_group.append(cmd_stripped)
            elif current_is_config == is_cfg:
                current_group.append(cmd_stripped)
            else:
                grouped_commands.append((current_is_config, current_group))
                current_is_config = is_cfg
                current_group = [cmd_stripped]
                
        if current_group:
            grouped_commands.append((current_is_config, current_group))
            
        try:
            logger.info(f"Connecting to {device_ip} via Netmiko ({netmiko_type})")
            net_connect = ConnectHandler(**connection_params)
            
            for is_config, cmds in grouped_commands:
                if is_config:
                    # Config mode
                    logger.info(f"Sending config set to {device_ip}: {cmds}")
                    output = net_connect.send_config_set(cmds)
                    output_log.append(output)
                else:
                    # Exec mode
                    for cmd in cmds:
                        logger.info(f"Sending command to {device_ip}: {cmd}")
                        output = net_connect.send_command(cmd)
                        output_log.append(f"{net_connect.find_prompt()}{cmd}\n{output}")
            
            net_connect.disconnect()
            return "\n".join(output_log), ""
            
        except Exception as e:
            error_msg = f"Connection failed: {e}"
            logger.error(error_msg)
            return "", error_msg

    def execute_single_sync(
        self, 
        device: Device, 
        commands: List[str], 
        is_dry_run: bool
    ) -> Dict[str, Any]:
        """Synchronously executes commands on a single device and saves results to DB."""
        if not device.ip_address:
            return {
                "device_id": device.id,
                "device_name": device.name,
                "command": "; ".join(commands),
                "output": "",
                "error": "No IP address configured",
                "status": "failed",
                "is_dry_run": is_dry_run
            }

        # Setup custom credential check (fall back to defaults)
        username = device.ssh_user or "admin"
        password = device.ssh_password or ""
        port = device.ssh_port or 22
        
        if is_dry_run:
            # Simulate a dry-run connection by just rendering diff-ish template response
            simulated_output = []
            for cmd in commands:
                simulated_output.append(f"! [DRY-RUN] Will execute command on {device.name} ({device.ip_address}):\n{cmd}")
            return {
                "device_id": device.id,
                "device_name": device.name,
                "command": "; ".join(commands),
                "output": "\n\n".join(simulated_output),
                "error": "",
                "status": "success",
                "is_dry_run": True
            }

        # Real execution via ThreadPool netmiko wrapper
        output, error = self._execute_netmiko_commands(
            device_ip=device.ip_address,
            device_port=port,
            username=username,
            password=password,
            device_type=device.device_type,
            commands=commands
        )

        status = "failed" if error else "success"
        return {
            "device_id": device.id,
            "device_name": device.name,
            "command": "; ".join(commands),
            "output": output,
            "error": error,
            "status": status,
            "is_dry_run": False
        }

    async def execute_bulk(
        self, 
        db: Session, 
        device_ids: List[int], 
        commands: List[str], 
        is_dry_run: bool = False
    ) -> List[Dict[str, Any]]:
        """Concurrently runs commands across multiple devices and logs to DB."""
        devices = db.query(Device).filter(Device.id.in_(device_ids)).all()
        if not devices:
            return []

        # Run concurrently using the ThreadPoolExecutor
        loop = asyncio.get_event_loop()
        tasks = []
        for dev in devices:
            # We create a separate copy of the ID and fields to avoid multi-thread state sharing on SQLAlchemy model
            # but wait, to write logs to DB we need a Session
            tasks.append(
                loop.run_in_executor(
                    self.executor, 
                    self.execute_single_sync, 
                    dev, 
                    commands, 
                    is_dry_run
                )
            )

        results = await asyncio.gather(*tasks)

        # Write execution logs and alerts to DB
        if not is_dry_run:
            for r in results:
                # Save Command Log
                log_entry = SSHCommandLog(
                    device_id=r["device_id"],
                    device_name=r["device_name"],
                    command=r["command"],
                    output=r["output"],
                    error=r["error"],
                    status=r["status"],
                    executed_at=datetime.utcnow()
                )
                db.add(log_entry)
                
                # Save Operation Alert Log
                op_status = "success" if r["status"] == "success" else "failed"
                title = f"Déploiement SSH sur {r['device_name']} : "
                title += "réussi." if r["status"] == "success" else f"échoué ({r['error']})."
                
                db.add(OperationLog(
                    op_type="command",
                    title=title,
                    status="success" if op_status == "success" else "failed"
                ))
            
            db.commit()

        return results

ssh_service = SshService()
