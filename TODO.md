# Migration HTML → React (Flask backend)

## Step 1 — Analyze data contracts
- [x] Inspect Flask templates and dashboard rendering logic
- [x] Inspect React pages and current API usage
- [x] Identify missing JSON payloads for React dashboard (distribution + telemetry + predictions + recent ops)

## Step 2 — Extend backend (FastAPI) API payloads to match React needs
- [x] Add endpoint(s) for dashboard payload: kpis, distribution, telemetry, predictions, recent ops

- [x] Port Flask dashboard computations (distribution + telemetry + traffic series) into FastAPI

- [x] Ensure endpoints return stable JSON schema matching React components



## Step 3 — Rewrite React dashboard to match existing HTML UI/style
- [ ] Port canvas charts from `web/static/js/main.js` into React components
- [ ] Update `frontend/src/pages/Dashboard.tsx` to use new payload endpoints

## Step 4 — Align remaining screens (Inventory/Scans/SSH/Backups/Reports)
- [ ] Ensure each React page consumes correct backend endpoints and matches HTML layout
- [ ] Add missing API endpoints as needed (credentials update, backups list/download, reports)

## Step 5 — Verification
- [ ] Run backend and frontend
- [ ] Confirm all routes render and charts/controls work

---

## Step 6 — Complete / Migration Hardening
- [ ] Add end-to-end smoke tests for: dashboard load, scans list, device inventory, SSH config submit, report generation, backups list
- [ ] Validate backend JSON schema versioning (e.g., `schema_version`) so React can safely evolve
- [ ] Add basic monitoring/logging for API latency + error rates
- [ ] Remove/alias any obsolete HTML routes (or mark them deprecated)


