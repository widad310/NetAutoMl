import asyncio
from concurrent.futures import ThreadPoolExecutor
from jinja2 import Template
from datetime import datetime
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from loguru import logger
from netmiko import ConnectHandler
import paramiko
import telnetlib
import time

from app.models.device import Device
from app.models.ssh import SSHCommandLog, OperationLog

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
            
            for is_cfg, group in grouped_commands:
                if is_cfg:
                    # Write headers for each config command
                    for cmd in group:
                        output_log.append(f"netautoml(config)# {cmd}")
                    
                    # Execute all configuration commands in this group together
                    output = net_connect.send_config_set(group)
                    if output:
                        output_log.append(output)
                else:
                    # Execute operational commands one by one
                    for cmd in group:
                        output_log.append(f"netautoml# {cmd}")
                        output = net_connect.send_command(cmd)
                        if output:
                            output_log.append(output)
                            
            net_connect.disconnect()
            return "\n".join(output_log), ""
        except Exception as e:
            logger.error(f"SSH failed for {device_ip}: {e}")
            return "\n".join(output_log), str(e)

    def _execute_paramiko_ssh(
        self, 
        device_ip: str, 
        device_port: int, 
        username: str, 
        password: str, 
        commands: List[str]
    ) -> Tuple[str, str]:
        """Runs commands on linux servers / endpoints via direct Paramiko SSH."""
        output_log = []
        error_log = []
        
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        try:
            logger.info(f"Connecting to Linux host {device_ip} via Paramiko")
            ssh.connect(device_ip, port=device_port, username=username, password=password, timeout=10)
            
            for cmd in commands:
                output_log.append(f"user@host$ {cmd}")
                stdin, stdout, stderr = ssh.exec_command(cmd)
                out = stdout.read().decode("utf-8", errors="ignore")
                err = stderr.read().decode("utf-8", errors="ignore")
                
                if out:
                    output_log.append(out)
                if err:
                    error_log.append(err)
                    
            ssh.close()
            return "\n".join(output_log), "\n".join(error_log)
        except Exception as e:
            logger.error(f"Linux SSH failed for {device_ip}: {e}")
            return "\n".join(output_log), str(e)

    def run_on_device(
        self, 
        device: Device, 
        commands: List[str], 
        is_dry_run: bool = False
    ) -> Dict[str, Any]:
        """Runs the commands on a single device, handling dry-run diff emulation."""
        if not device.telnet_host or not device.telnet_port:
            return {
                "device_id": device.id,
                "device_name": device.name,
                "command": "; ".join(commands),
                "output": "",
                "error": "Console Telnet GNS3 non disponible. Synchronisez l'inventaire avec GNS3.",
                "status": "failed"
            }

        if is_dry_run:
            # Emulate dry-run by generating a simulated diff of the configurations
            diff_lines = []
            diff_lines.append(f"--- current_config (active)")
            diff_lines.append(f"+++ proposed_config (dry-run)")
            diff_lines.append(f"@@ -1,1 +1,{len(commands)+1} @@")
            for cmd in commands:
                diff_lines.append(f"+{cmd}")
            diff_log = "\n".join(diff_lines)
            
            return {
                "device_id": device.id,
                "device_name": device.name,
                "command": "; ".join(commands),
                "output": diff_log,
                "error": "",
                "status": "success",
                "is_dry_run": True
            }

        output, error = self._execute_telnet_commands(
            device.telnet_host,
            device.telnet_port,
            device.ssh_user or "",
            device.ssh_password or "",
            commands,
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

    def _execute_telnet_commands(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        commands: List[str],
    ) -> Tuple[str, str]:
        """Execute commands against a GNS3 Telnet console."""
        transcript: List[str] = []
        try:
            logger.info(f"Connecting to GNS3 console via Telnet {host}:{port}")
            with telnetlib.Telnet(host, port, timeout=10) as connection:
                connection.write(b"\r\n")
                time.sleep(0.5)
                banner = connection.read_very_eager().decode("utf-8", errors="ignore")
                if banner:
                    transcript.append(banner.strip())

                if username and ("login:" in banner.lower() or "username:" in banner.lower()):
                    connection.write(username.encode() + b"\r\n")
                    time.sleep(0.3)
                    prompt = connection.read_very_eager().decode("utf-8", errors="ignore")
                    transcript.append(prompt.strip())
                    if password and "password:" in prompt.lower():
                        connection.write(password.encode() + b"\r\n")
                        time.sleep(0.5)
                        transcript.append(connection.read_very_eager().decode("utf-8", errors="ignore").strip())

                for command in commands:
                    command = command.strip()
                    if not command:
                        continue
                    transcript.append(f"> {command}")
                    connection.write(command.encode("utf-8") + b"\r\n")
                    time.sleep(0.7)
                    response = connection.read_very_eager().decode("utf-8", errors="ignore")
                    if response:
                        transcript.append(response.strip())

            return "\n".join(part for part in transcript if part), ""
        except Exception as exc:
            logger.error(f"Telnet failed for {host}:{port}: {exc}")
            return "\n".join(transcript), str(exc)

    async def execute_bulk(
        self, 
        db: Session, 
        device_ids: List[int], 
        commands: List[str], 
        is_dry_run: bool = False
    ) -> List[Dict[str, Any]]:
        """Executes the commands across multiple devices in parallel."""
        devices = db.query(Device).filter(Device.id.in_(device_ids)).all()
        if not devices:
            return []

        # Run device connection tasks in the thread pool executor
        loop = asyncio.get_event_loop()
        tasks = []
        for dev in devices:
            tasks.append(
                loop.run_in_executor(
                    self.executor, 
                    self.run_on_device, 
                    dev, 
                    commands, 
                    is_dry_run
                )
            )

        results = await asyncio.gather(*tasks)

        # Log results to database and trigger OperationLog if not dry run
        if not is_dry_run:
            for res in results:
                # Add command log
                cmd_log = SSHCommandLog(
                    device_id=res["device_id"],
                    device_name=res["device_name"],
                    command=res["command"],
                    output=res["output"],
                    error=res["error"],
                    status=res["status"]
                )
                db.add(cmd_log)
                
                # Add operational status change / log
                db.add(OperationLog(
                    op_type="command",
                    title=f"Configuration groupée sur {res['device_name']} : {res['status'].upper()}",
                    status="info" if res["status"] == "success" else "warning"
                ))
            db.commit()

        return results

ssh_service = SshService()
