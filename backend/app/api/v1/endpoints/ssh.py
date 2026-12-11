from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Dict, Any

from app.core.database import get_db
from app.models.ssh import SSHCommandLog, ConfigTemplate
from app.schemas.ssh import SSHRunRequest, SSHCommandLogResponse, ConfigTemplateResponse, ConfigTemplateBase
from app.services.ssh_service import ssh_service
from jinja2 import Template

router = APIRouter()

@router.post("/run-bulk")
async def run_bulk_ssh(run_req: SSHRunRequest, db: Session = Depends(get_db)):
    """Runs commands concurrently across multiple devices (supports dry-run diff)."""
    if not run_req.device_ids:
        raise HTTPException(status_code=400, detail="Device list cannot be empty.")
    if not run_req.commands:
        raise HTTPException(status_code=400, detail="Command list cannot be empty.")

    results = await ssh_service.execute_bulk(
        db=db,
        device_ids=run_req.device_ids,
        commands=run_req.commands,
        is_dry_run=run_req.is_dry_run
    )
    return results

@router.get("/history", response_model=List[SSHCommandLogResponse])
def get_ssh_history(db: Session = Depends(get_db)):
    """Retrieves SSH execution logs history."""
    return db.query(SSHCommandLog).order_by(SSHCommandLog.executed_at.desc()).limit(100).all()

@router.get("/templates", response_model=List[ConfigTemplateResponse])
def get_templates(db: Session = Depends(get_db)):
    """Retrieves available configuration templates."""
    # Seed default templates if they don't exist
    defaults = [
        ConfigTemplate(
            name="Interface Description Update",
            vendor="Cisco",
            content="interface {{ interface_name }}\n description {{ description }}\n no shutdown",
            description="Updates the description on a Cisco interface and ensures it is enabled."
        ),
        ConfigTemplate(
            name="Configure OSPF Routing",
            vendor="Cisco",
            content="router ospf {{ process_id }}\n network {{ network_ip }} {{ wildcard_mask }} area {{ area_id }}",
            description="Configures OSPF routing on Cisco devices."
        ),
        ConfigTemplate(
            name="Set Hostname and DNS",
            vendor="Juniper",
            content="set system hostname {{ host_name }}\nset system name-server {{ dns_server }}",
            description="Sets the hostname and system DNS server on Juniper devices."
        ),
        ConfigTemplate(
            name="System NTP Sync",
            vendor="Generic",
            content="ntp server {{ ntp_server }} prefer",
            description="Sets preferred NTP server for system clock synchronization."
        ),
        ConfigTemplate(
            name="Configure IP Address (Cisco)",
            vendor="Cisco",
            content="interface {{ interface_name }}\n ip address {{ ip_address }} {{ subnet_mask }}\n no shutdown",
            description="Configures the IP address on a Cisco interface and enables it."
        ),
        ConfigTemplate(
            name="Configure Static Route (Cisco)",
            vendor="Cisco",
            content="ip route {{ destination_prefix }} {{ subnet_mask }} {{ next_hop }}",
            description="Configures a static IPv4 route on Cisco devices."
        ),
        ConfigTemplate(
            name="Ping Diagnostics (Generic)",
            vendor="Generic",
            content="ping {{ target_ip }}",
            description="Executes a standard ping connection test."
        ),
        ConfigTemplate(
            name="Traceroute Diagnostics (Generic)",
            vendor="Generic",
            content="traceroute {{ target_ip }}",
            description="Traces the network hops to a destination IP address."
        )
    ]
    
    mutated = False
    for default_tpl in defaults:
        existing = db.query(ConfigTemplate).filter(ConfigTemplate.name == default_tpl.name).first()
        if not existing:
            db.add(default_tpl)
            mutated = True
    if mutated:
        db.commit()
        
    return db.query(ConfigTemplate).all()

@router.post("/templates", response_model=ConfigTemplateResponse)
def create_template(tpl_in: ConfigTemplateBase, db: Session = Depends(get_db)):
    """Creates a new configuration template."""
    existing = db.query(ConfigTemplate).filter(ConfigTemplate.name == tpl_in.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Template name already exists.")
    
    tpl = ConfigTemplate(
        name=tpl_in.name,
        vendor=tpl_in.vendor,
        content=tpl_in.content,
        description=tpl_in.description
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return tpl

@router.post("/render-template")
def render_template_snippet(template_id: int, variables: Dict[str, Any], db: Session = Depends(get_db)):
    """Renders a Jinja2 template based on the provided variables."""
    tpl = db.query(ConfigTemplate).filter(ConfigTemplate.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
        
    try:
        template = Template(tpl.content)
        rendered = template.render(**variables)
        # Split into list of commands
        commands = [line.strip() for line in rendered.split("\n") if line.strip()]
        return {"rendered_text": rendered, "commands": commands}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Jinja2 template rendering failed: {e}")
