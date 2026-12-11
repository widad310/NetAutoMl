from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Any, Dict, Optional

from app.core.database import get_db
from app.models.device import Device
from app.models.ssh import OperationLog

# Reuse legacy GNS3 integration logic from the Flask codebase.
# NOTE: This module exists in this repo under `web/app/services/gns3.py`.
legacy_gns3 = None
_legacy_import_error = None

# The legacy Flask code lives in the top-level `web/` directory.
# Depending on how the FastAPI app is launched, `web` might not be importable as a package.
# Try both: absolute package import, then fallback to loading the module by file path.
try:
    from web.app.services.gns3 import gns3 as legacy_gns3  # type: ignore
except Exception as e:  # pragma: no cover
    _legacy_import_error = str(e)
    try:
        import importlib.util
        import pathlib

        # __file__ = backend/app/api/v1/endpoints/gns3.py
        # Go to repo root (NEtAutoLm/) then to /web/app/services/gns3.py
        gns3_path = pathlib.Path(__file__).resolve().parents[5] / "web" / "app" / "services" / "gns3.py"

        spec = importlib.util.spec_from_file_location("legacy_web_gns3", str(gns3_path))
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)  # type: ignore
            legacy_gns3 = getattr(module, "gns3", None)
            if legacy_gns3 is None:
                _legacy_import_error = "Legacy module loaded but `gns3` symbol not found"
        else:
            _legacy_import_error = f"Cannot load legacy module from {gns3_path}"
    except Exception as e2:  # pragma: no cover
        legacy_gns3 = None
        _legacy_import_error = f"{_legacy_import_error}; fallback_load_error={e2}"


router = APIRouter()


@router.get("/gns3/topology")
def get_gns3_topology(project_id: Optional[str] = None) -> Dict[str, Any]:
    """Expose the live GNS3 nodes, links, positions and statuses."""
    if legacy_gns3 is None:
        raise HTTPException(status_code=503, detail="GNS3 service not available")
    topology, error = legacy_gns3.get_topology(project_id)
    if error:
        raise HTTPException(status_code=503, detail=error)
    return {"schema_version": "1.0", **topology}


@router.post("/gns3/sync")
def sync_gns3(project_id: Optional[str] = None, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Synchronize topology devices from GNS3 into FastAPI inventory."""

    if legacy_gns3 is None:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "GNS3 legacy service not available",
                "import_error": _legacy_import_error,
                "note": "Vérifie l'import de web.app.services.gns3.gns3",
            },
        )

    # Diagnostic snapshots
    try:
        before_count = db.query(Device).count()
    except Exception:
        before_count = None

    # Run sync
    try:
        added, updated, error = legacy_gns3.sync_devices(
            project_id=project_id,
            db=db,
            Device=Device,
            OperationLog=OperationLog,
        )
    except TypeError:
        # Backward compat if legacy signature differs.
        added, updated, error = legacy_gns3.sync_devices(project_id, db, Device, OperationLog)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"GNS3 sync failed: {e}")

    try:
        after_count = db.query(Device).count()
    except Exception:
        after_count = None

    if error:
        # Record in operation log for visibility.
        try:
            db.add(
                OperationLog(
                    op_type="system",
                    title=f"GNS3 sync failed: {error}",
                    status="failed",
                )
            )
            db.commit()
        except Exception:
            pass

        return {
            "schema_version": "1.0",
            "added": added,
            "updated": updated,
            "deleted": 0,
            "before_devices": before_count,
            "after_devices": after_count,
            "message": error,
            "success": False,
        }

    return {
        "schema_version": "1.0",
        "added": added,
        "updated": updated,
        "deleted": 0,
        "before_devices": before_count,
        "after_devices": after_count,
        "message": "GNS3 synchronization completed",
        "success": True,
    }

