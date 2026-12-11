class BackupService:
    def backup_device(self, device):
        if not device:
            return "", "Device not found"

        content = (
            f"# Backup for {device.name}\n"
            f"# IP Address: {device.ip_address}\n"
            f"# Status: {device.status}\n\n"
            "!show running-config\n"
        )
        return content, None


backup_service = BackupService()
