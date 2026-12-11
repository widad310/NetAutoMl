from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from app.core.database import get_db, SessionLocal
from app.models.scan import NetworkScan, ScanResult
from app.schemas.scan import ScanCreate, NetworkScanResponse
from app.services.scan_service import scan_service

router = APIRouter()

@router.post("/start", response_model=NetworkScanResponse)
def start_scan(scan_in: ScanCreate, db: Session = Depends(get_db)):
    """Creates a scan in the database and prepares for execution."""
    scan = NetworkScan(
        target=scan_in.target,
        scan_type=scan_in.scan_type,
        status="running",
        started_at=datetime.utcnow(),
        hosts_found=0
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)
    return scan

@router.get("/stream/{scan_id}")
async def stream_scan_progress(scan_id: int):
    """Streams the scanning progress in real-time using Server-Sent Events (SSE)."""
    # Fetch the scan first to make sure it exists
    with SessionLocal() as db:
        scan = db.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
        if not scan:
            raise HTTPException(status_code=404, detail="Scan not found")
        
        # If it's already finished, we just send a completed event
        if scan.status != "running":
            async def single_event():
                yield f"data: {{\n"
                yield f'data:   "progress": 100,\n'
                yield f'data:   "status": "{scan.status}",\n'
                yield f'data:   "hosts_found": {scan.hosts_found}\n'
                yield f"data: }}\n\n"
            return StreamingResponse(single_event(), media_type="text/event-stream")

    # Generate progress events using our scan service
    async def event_generator():
        with SessionLocal() as db_session:
            # Re-fetch the scan inside the generator session
            db_scan = db_session.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
            if not db_scan:
                yield "data: {\"status\": \"error\", \"error\": \"Scan not found inside generator\"}\n\n"
                return
                
            async for event in scan_service.run_scan(db_session, scan_id, db_scan.target, db_scan.scan_type):
                yield f"data: {event}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@router.get("/history", response_model=List[NetworkScanResponse])
def get_scan_history(db: Session = Depends(get_db)):
    """Retrieves all previous network scans."""
    return db.query(NetworkScan).order_by(NetworkScan.started_at.desc()).all()

@router.get("/{scan_id}", response_model=NetworkScanResponse)
def get_scan_details(scan_id: int, db: Session = Depends(get_db)):
    """Retrieves a single scan details and its discovered nodes."""
    scan = db.query(NetworkScan).filter(NetworkScan.id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan
