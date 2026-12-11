import React, { useCallback, useEffect, useMemo, useState } from 'react'

import {
  Server, Wifi, AlertTriangle, Activity, TrendingUp,
  Monitor, Cpu, RefreshCcw
} from 'lucide-react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area
} from 'recharts'


type DashboardStatsResponse = {
  schema_version?: string
  kpis: {
    total: number
    online: number
    alert: number
    offline: number
    scans_run: number
    backups: number
  }
  distribution: Record<string, number>
  top_risk_devices: Array<{ id: number; name: string; ip_address: string; risk_score: number; status: string }>
  risk_history: Array<{ time: string; risk: number }>
  telemetry: {
    resource_utilization: { cpu: number; memory: number; interface: number }
    traffic_series: Array<{ hour: string; entrant: number; sortant: number }>
    traffic_unit?: string
  }
  recent_operations: Array<{ id: number; op_type: string; title: string; status: string; created_at: string }>
}

type GNS3Topology = {
  project: { id: string; name: string; status: string }
  nodes: Array<{ id: string; name: string; type: string; status: string; x: number; y: number }>
  links: Array<{ id: string; source: string; target: string }>
}

const emptyStats: DashboardStatsResponse = {
  kpis: { total: 0, online: 0, alert: 0, offline: 0, scans_run: 0, backups: 0 },
  distribution: {},
  top_risk_devices: [],
  risk_history: [],
  telemetry: {
    resource_utilization: { cpu: 0, memory: 0, interface: 0 },
    traffic_series: [],
  },
  recent_operations: [],
}


type RecentAlertRow = {
  time: string
  device: string
  type: string
  severity: 'Critique' | 'Élevée' | 'Moyenne'
  status: 'Nouveau' | 'En cours' | 'Résolu'
}


function CircularGauge({ value, label, color, icon: Icon, suffix = '%' }: { value: number; label: string; color: string; icon: React.ElementType; suffix?: string }) {
  const radius = 36
  const circumference = 2 * Math.PI * radius
  const offset = circumference - (Math.min(100, Math.max(0, value)) / 100) * circumference

  return (
    <div className="flex flex-col items-center gap-2">
      <div className="relative">
        <svg width="100" height="100" className="transform -rotate-90">
          <circle cx="50" cy="50" r={radius} fill="none" stroke="#1a2230" strokeWidth="6" />
          <circle cx="50" cy="50" r={radius} fill="none" stroke={color} strokeWidth="6" strokeLinecap="round"
            strokeDasharray={circumference} strokeDashoffset={offset} className="transition-all duration-1000" />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <Icon className={`h-4 w-4 mb-0.5`} style={{ color }} />
          <span className="text-sm font-bold text-white font-mono">{value}{suffix}</span>
        </div>
      </div>
      <span className="text-[10px] text-slate-400 font-mono uppercase tracking-wider">{label}</span>
    </div>
  )
}

const severityColors: Record<string, string> = {
  Critique: 'text-accentRed bg-accentRed/10 border-accentRed/30',
  Élevée: 'text-accentOrange bg-accentOrange/10 border-accentOrange/30',
  Moyenne: 'text-accentYellow bg-accentYellow/10 border-accentYellow/30',
}

const statusColors: Record<string, string> = {
  Nouveau: 'text-accentCyan bg-accentCyan/10 border-accentCyan/30',
  'En cours': 'text-accentYellow bg-accentYellow/10 border-accentYellow/30',
  Résolu: 'text-accentGreen bg-accentGreen/10 border-accentGreen/30',
}

export default function Dashboard() {
  const [stats, setStats] = useState<DashboardStatsResponse>(() => {
    try {
      const cached = localStorage.getItem('netautoml.dashboard')
      return cached ? JSON.parse(cached) as DashboardStatsResponse : emptyStats
    } catch {
      return emptyStats
    }
  })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<string | null>(null)
  const [topology, setTopology] = useState<GNS3Topology | null>(null)
  const [topologyError, setTopologyError] = useState<string | null>(null)

  const loadDashboard = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError(null)
    try {
      const apiBase = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
      const res = await fetch(`${apiBase}/api/v1/dashboard`, { signal: AbortSignal.timeout(8000) })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json() as DashboardStatsResponse
      setStats(data)
      localStorage.setItem('netautoml.dashboard', JSON.stringify(data))

      const projectId = localStorage.getItem('gns3_project_id')?.trim()
      const topologyUrl = projectId
        ? `${apiBase}/api/v1/gns3/topology?project_id=${encodeURIComponent(projectId)}`
        : `${apiBase}/api/v1/gns3/topology`
      const topologyResponse = await fetch(topologyUrl, { signal: AbortSignal.timeout(8000) })
      if (topologyResponse.ok) {
        setTopology(await topologyResponse.json() as GNS3Topology)
        setTopologyError(null)
      } else {
        setTopology(null)
        setTopologyError('Topologie GNS3 inaccessible')
      }
      setLastUpdated(new Date().toLocaleTimeString('fr-FR'))
    } catch (err) {
      console.error('Failed to load dashboard stats', err)
      setError('Backend indisponible. Démarrez FastAPI sur le port 8000 puis réessayez.')
    } finally {
      if (!silent) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadDashboard()
    const timer = window.setInterval(() => void loadDashboard(true), 5000)
    return () => window.clearInterval(timer)
  }, [loadDashboard])


  const kpiData = useMemo(() => {
    const k = stats.kpis

    const availabilityPct = k.total > 0 ? (k.online / k.total) * 100 : 0

    return [
      {
        label: 'Équipements',
        value: String(k.total),
        sub: `${k.online} en ligne`,
        icon: Server,
        color: '#00f0ff',
        bgClass: 'bg-[#00f0ff]/10',
        textClass: 'text-[#00f0ff]',
      },
      {
        label: 'Disponibilité Réseau',
        value: `${availabilityPct.toFixed(2)}%`,
        sub: 'Instantané',
        icon: Wifi,
        color: '#00e676',
        bgClass: 'bg-[#00e676]/10',
        textClass: 'text-[#00e676]',
      },
      {
        label: 'Anomalies Détectées',
        value: String(k.alert),
        sub: 'En statut Alerte',
        icon: AlertTriangle,
        color: '#ff9100',
        bgClass: 'bg-[#ff9100]/10',
        textClass: 'text-[#ff9100]',
      },
      {
        label: 'Scans',
        value: String(k.scans_run),
        sub: 'Historique',
        icon: Activity,
        color: '#00f0ff',
        bgClass: 'bg-[#00f0ff]/10',
        textClass: 'text-[#00f0ff]',
      },
      {
        label: 'Backups',
        value: String(k.backups),
        sub: 'Derniers runs',
        icon: TrendingUp,
        color: '#ff1744',
        bgClass: 'bg-[#ff1744]/10',
        textClass: 'text-[#ff1744]',
      },
    ]
  }, [stats])


  // RiskHistory / TopRiskDevices are currently rendered from placeholders.
  // Next step is to fetch predictions from /api/v1/ml/predict-dashboard.
  const riskHistory = stats?.risk_history ?? []

  const topRiskDevices = useMemo(() => {
    if (!stats) return []
    return stats.top_risk_devices.map((device) => ({
      name: device.name,
      ip: device.ip_address,
      score: device.risk_score,
    }))
  }, [stats])

  const trafficData = useMemo(() => {
    const t = stats?.telemetry?.traffic_series
    if (!t || t.length === 0) return []
    return t.map((p) => ({ hour: p.hour, entrant: p.entrant, sortant: p.sortant }))
  }, [stats])

  const anomalies: RecentAlertRow[] = useMemo(() => {
    if (!stats) return []
    return stats.recent_operations.slice(0, 5).map((a) => {
      const lower = `${a.op_type} ${a.title} ${a.status}`.toLowerCase()
      let severity: RecentAlertRow['severity'] = 'Moyenne'
      if (a.status === 'critical' || lower.includes('critical') || lower.includes('critique')) severity = 'Critique'
      else if (a.status === 'warning' || lower.includes('warning') || lower.includes('avertissement')) severity = 'Élevée'

      let status: RecentAlertRow['status'] = 'En cours'
      if (a.status === 'success') status = 'Résolu'
      if (a.status === 'warning' || a.status === 'critical') status = 'En cours'

      return {
        time: new Date(a.created_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }),
        device: a.title,
        type: a.op_type,
        severity,
        status,
      }
    })
  }, [stats])

  const topologyView = useMemo(() => {
    if (!topology?.nodes.length) return null
    const padding = 55
    const xs = topology.nodes.map((node) => node.x)
    const ys = topology.nodes.map((node) => node.y)
    const minX = Math.min(...xs) - padding
    const minY = Math.min(...ys) - padding
    const width = Math.max(300, Math.max(...xs) - Math.min(...xs) + padding * 2)
    const height = Math.max(220, Math.max(...ys) - Math.min(...ys) + padding * 2)
    return { minX, minY, width, height, byId: new Map(topology.nodes.map((node) => [node.id, node])) }
  }, [topology])


  return (
    <div className="space-y-5 animate-fadeIn">

      {/* Page Title */}
      <div className="flex items-center justify-between gap-4 pb-2">
        <div className="flex items-center gap-2">
          <span className={`h-2.5 w-2.5 rounded-full ${error ? 'bg-accentRed' : 'bg-accentCyan animate-pulse'}`}></span>
          <h1 className="text-lg font-bold text-white font-mono tracking-wider">Tableau de bord</h1>
          {lastUpdated && <span className="text-[10px] text-slate-500 font-mono">Mis à jour à {lastUpdated}</span>}
        </div>
        <button
          type="button"
          onClick={() => void loadDashboard()}
          disabled={loading}
          className="flex items-center gap-2 rounded border border-borderDark px-3 py-2 text-[10px] font-bold font-mono text-slate-300 hover:border-accentCyan hover:text-accentCyan disabled:opacity-50"
        >
          <RefreshCcw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'CHARGEMENT' : 'ACTUALISER'}
        </button>
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-lg border border-accentRed/40 bg-accentRed/10 px-4 py-3 text-xs font-mono text-accentRed">
          <span>{error}</span>
          <span className="text-slate-400">Commande : uvicorn app.main:app --reload</span>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {kpiData.map((kpi, i) => {
          const Icon = kpi.icon
          return (
            <div key={i} className="bg-darkCard border border-borderDark rounded-lg p-4 hover:border-accentCyan/40 transition-all duration-300 group">
              <div className="flex items-start justify-between mb-3">
                <div className={`p-2 rounded-lg ${kpi.bgClass}`} style={{ color: kpi.color }}>
                  <Icon className="h-4 w-4" style={{ color: kpi.color }} />
                </div>
              </div>
              <p className="text-2xl font-bold text-white font-mono tracking-tight">{kpi.value}</p>
              <p className="text-xs text-slate-400 font-mono mt-0.5">{kpi.label}</p>
              <p className="text-[10px] text-slate-500 font-mono mt-0.5">{kpi.sub}</p>
            </div>
          )
        })}
      </div>

      {/* Middle Row: Topology + Anomalies */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Network Topology */}
        <div className="lg:col-span-5 bg-darkCard border border-borderDark rounded-lg overflow-hidden">
          <div className="bg-darkCardHeader border-b border-borderDark px-5 py-3">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-bold text-white font-mono uppercase tracking-wider">Topologie GNS3</h2>
              {topology?.project && <span className="text-[10px] text-accentCyan font-mono">{topology.project.name} · {topology.nodes.length} nœuds</span>}
            </div>
          </div>
          <div className="p-4">
            {topology && topologyView ? (
              <svg
                viewBox={`${topologyView.minX} ${topologyView.minY} ${topologyView.width} ${topologyView.height}`}
                className="h-[260px] w-full"
                role="img"
                aria-label={`Topologie du projet ${topology.project.name}`}
              >
                {topology.links.map((link) => {
                  const source = topologyView.byId.get(link.source)
                  const target = topologyView.byId.get(link.target)
                  if (!source || !target) return null
                  return <line key={link.id} x1={source.x} y1={source.y} x2={target.x} y2={target.y} stroke="#334155" strokeWidth="3" />
                })}
                {topology.nodes.map((node) => {
                  const online = node.status === 'started' || node.status === 'running'
                  const color = online ? '#00e676' : '#64748b'
                  return (
                    <g key={node.id} transform={`translate(${node.x} ${node.y})`}>
                      <circle r="23" fill="#111827" stroke={color} strokeWidth="3" />
                      <circle cx="17" cy="-17" r="5" fill={color} />
                      <text y="4" textAnchor="middle" fill="#f8fafc" fontSize="11" fontFamily="monospace" fontWeight="bold">{node.name.slice(0, 12)}</text>
                      <text y="39" textAnchor="middle" fill={color} fontSize="9" fontFamily="monospace">{node.status}</text>
                    </g>
                  )
                })}
              </svg>
            ) : (
              <div className="flex h-[260px] flex-col items-center justify-center gap-2 text-center font-mono">
                <p className="text-xs text-slate-400">{topologyError || 'Aucune topologie GNS3 disponible'}</p>
                <p className="text-[10px] text-slate-600">Ouvrez le projet GNS3 « NetAutoLm », puis actualisez.</p>
              </div>
            )}
            <svg viewBox="0 0 400 260" className="hidden" aria-hidden="true">
              {/* Connections */}
              <line x1="200" y1="40" x2="80" y2="120" stroke="#222f3e" strokeWidth="2" />
              <line x1="200" y1="40" x2="320" y2="120" stroke="#222f3e" strokeWidth="2" />
              <line x1="200" y1="40" x2="130" y2="180" stroke="#222f3e" strokeWidth="2" />
              <line x1="200" y1="40" x2="270" y2="180" stroke="#222f3e" strokeWidth="2" />
              <line x1="80" y1="120" x2="40" y2="200" stroke="#222f3e" strokeWidth="2" />
              <line x1="80" y1="120" x2="130" y2="200" stroke="#222f3e" strokeWidth="2" />
              <line x1="320" y1="120" x2="270" y2="200" stroke="#222f3e" strokeWidth="2" />
              <line x1="320" y1="120" x2="360" y2="200" stroke="#222f3e" strokeWidth="2" />
              {/* Alert connection */}
              <line x1="200" y1="40" x2="200" y2="180" stroke="#ff1744" strokeWidth="2" strokeDasharray="6,4" />
              {/* Core Node */}
              <circle cx="200" cy="40" r="18" fill="#141a24" stroke="#00f0ff" strokeWidth="2" />
              <text x="200" y="45" textAnchor="middle" fill="#00f0ff" fontSize="8" fontFamily="monospace" fontWeight="bold">CORE1</text>
              {/* Layer 2 Nodes */}
              <circle cx="80" cy="120" r="14" fill="#141a24" stroke="#00e676" strokeWidth="2" />
              <text x="80" y="125" textAnchor="middle" fill="#00e676" fontSize="7" fontFamily="monospace" fontWeight="bold">R1</text>
              <circle cx="320" cy="120" r="14" fill="#141a24" stroke="#00e676" strokeWidth="2" />
              <text x="320" y="125" textAnchor="middle" fill="#00e676" fontSize="7" fontFamily="monospace" fontWeight="bold">R2</text>
              <circle cx="130" cy="180" r="10" fill="#141a24" stroke="#ffd600" strokeWidth="1.5" />
              <text x="130" y="184" textAnchor="middle" fill="#ffd600" fontSize="6" fontFamily="monospace" fontWeight="bold">AP1</text>
              <circle cx="270" cy="180" r="10" fill="#141a24" stroke="#ffd600" strokeWidth="1.5" />
              <text x="270" y="184" textAnchor="middle" fill="#ffd600" fontSize="6" fontFamily="monospace" fontWeight="bold">AP2</text>
              {/* Leaf Nodes */}
              <circle cx="40" cy="200" r="9" fill="#141a24" stroke="#00f0ff" strokeWidth="1.5" />
              <text x="40" y="204" textAnchor="middle" fill="#00f0ff" fontSize="6" fontFamily="monospace" fontWeight="bold">DC1</text>
              <circle cx="130" cy="200" r="9" fill="#141a24" stroke="#00f0ff" strokeWidth="1.5" />
              <text x="130" y="204" textAnchor="middle" fill="#00f0ff" fontSize="6" fontFamily="monospace" fontWeight="bold">DC2</text>
              <circle cx="270" cy="200" r="9" fill="#141a24" stroke="#00f0ff" strokeWidth="1.5" />
              <text x="270" y="204" textAnchor="middle" fill="#00f0ff" fontSize="6" fontFamily="monospace" fontWeight="bold">FW1</text>
              <circle cx="360" cy="200" r="9" fill="#141a24" stroke="#00f0ff" strokeWidth="1.5" />
              <text x="360" y="204" textAnchor="middle" fill="#00f0ff" fontSize="6" fontFamily="monospace" fontWeight="bold">SRV1</text>
              {/* Alert indicator on CORE1 */}
              <circle cx="215" cy="25" r="8" fill="#ff1744" stroke="#ff1744" strokeWidth="1.5" />
              <text x="215" y="28" textAnchor="middle" fill="#fff" fontSize="7" fontFamily="monospace" fontWeight="bold">!</text>
            </svg>
          </div>
        </div>

        {/* Anomalies + ML Predictions */}
        <div className="lg:col-span-7 space-y-5">
          {/* Anomalies Detected Table */}
          <div className="bg-darkCard border border-borderDark rounded-lg overflow-hidden">
            <div className="bg-darkCardHeader border-b border-borderDark px-5 py-3 flex items-center justify-between">
              <h2 className="text-xs font-bold text-white font-mono uppercase tracking-wider">Anomalies Détectées (Temps Réel)</h2>
              <span className="text-[10px] text-slate-500 font-mono">5 événements</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs font-mono">
                <thead>
                  <tr className="border-b border-borderDark text-slate-500">
                    <th className="text-left px-4 py-3 font-medium">Horaire</th>
                    <th className="text-left px-4 py-3 font-medium">Équipement</th>
                    <th className="text-left px-4 py-3 font-medium">Type d'anomalie</th>
                    <th className="text-left px-4 py-3 font-medium">Sévérité</th>
                    <th className="text-left px-4 py-3 font-medium">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {anomalies.map((a, i) => (
                    <tr key={i} className="border-b border-borderDark/50 hover:bg-white/5 transition-colors">
                      <td className="px-4 py-3 text-slate-300">{a.time}</td>
                      <td className="px-4 py-3 text-slate-200">{a.device}</td>
                      <td className="px-4 py-3 text-slate-300">{a.type}</td>
                      <td className="px-4 py-3">
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${severityColors[a.severity] || severityColors.Moyenne}`}>
                          {a.severity}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${statusColors[a.status] || ''}`}>
                          {a.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* ML Predictions */}
          <div className="bg-darkCard border border-borderDark rounded-lg overflow-hidden">
            <div className="bg-darkCardHeader border-b border-borderDark px-5 py-3">
              <h2 className="text-xs font-bold text-white font-mono uppercase tracking-wider">Prédiction d'Anomalies (ML)</h2>
            </div>
            <div className="p-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {/* Chart */}
                <div className="md:col-span-2 h-40 min-w-0">
                  <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
                    <LineChart data={riskHistory} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#222f3e" />
                      <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 10 }} stroke="#222f3e" />
                      <YAxis tick={{ fill: '#64748b', fontSize: 10 }} stroke="#222f3e" />
                      <Tooltip
                        contentStyle={{ background: '#1a2230', border: '1px solid #222f3e', borderRadius: '4px', fontSize: '11px', fontFamily: 'monospace' }}
                        labelStyle={{ color: '#e2e8f0' }}
                      />
                      <Line type="monotone" dataKey="risk" stroke="#00f0ff" strokeWidth={2} dot={{ fill: '#00f0ff', r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                  {/* Risk thresholds legend */}
                  <div className="flex gap-4 mt-2 text-[10px] font-mono text-slate-500">
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-accentRed"></span> Élevé (&gt;70)</span>
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-accentYellow"></span> Moyen (40-70)</span>
                    <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-accentGreen"></span> Faible (&lt;40)</span>
                  </div>
                </div>
                {/* Top Risk Devices */}
                <div className="space-y-3">
                  <p className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">Équipements à risque</p>
                  {topRiskDevices.map((d, i) => (
                    <div key={i} className="flex items-center justify-between">
                      <div>
                        <p className="text-xs text-slate-200 font-mono">{d.name}</p>
                        <p className="text-[10px] text-slate-500 font-mono">{d.ip}</p>
                      </div>
                      <span className={`text-xs font-bold font-mono ${d.score >= 75 ? 'text-accentRed' : d.score >= 50 ? 'text-accentOrange' : 'text-accentYellow'}`}>
                        {d.score}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Row: Resource Utilization + Traffic */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Resource Gauges */}
        <div className="lg:col-span-5 bg-darkCard border border-borderDark rounded-lg overflow-hidden">
          <div className="bg-darkCardHeader border-b border-borderDark px-5 py-3">
            <h2 className="text-xs font-bold text-white font-mono uppercase tracking-wider">Utilisation des Ressources</h2>
          </div>
          <div className="p-6 flex items-center justify-around">
            <CircularGauge value={stats?.telemetry.resource_utilization.cpu ?? 0} label="CPU serveur" color="#00f0ff" icon={Cpu} />
            <CircularGauge value={stats?.telemetry.resource_utilization.memory ?? 0} label="Mémoire serveur" color="#00e676" icon={Server} />
            <CircularGauge value={stats?.telemetry.resource_utilization.interface ?? 0} label="Interfaces actives" color="#ffd600" icon={Monitor} suffix="" />
          </div>
        </div>

        {/* Traffic Graph */}
        <div className="lg:col-span-7 bg-darkCard border border-borderDark rounded-lg overflow-hidden">
          <div className="bg-darkCardHeader border-b border-borderDark px-5 py-3 flex items-center justify-between">
            <h2 className="text-xs font-bold text-white font-mono uppercase tracking-wider">Trafic Réseau</h2>
            <div className="flex gap-3 text-[10px] font-mono">
              <span className="flex items-center gap-1 text-accentCyan">
                <span className="h-2 w-2 rounded-full bg-accentCyan"></span> Entrant
              </span>
              <span className="flex items-center gap-1 text-accentGreen">
                <span className="h-2 w-2 rounded-full bg-accentGreen"></span> Sortant
              </span>
            </div>
          </div>
          <div className="p-4 h-52 min-w-0">
            <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={0}>
              <AreaChart data={trafficData} margin={{ top: 5, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#222f3e" />
                <XAxis dataKey="hour" tick={{ fill: '#64748b', fontSize: 9 }} stroke="#222f3e" interval={3} />
                <YAxis tick={{ fill: '#64748b', fontSize: 9 }} stroke="#222f3e" />
                <Tooltip
                  contentStyle={{ background: '#1a2230', border: '1px solid #222f3e', borderRadius: '4px', fontSize: '11px', fontFamily: 'monospace' }}
                  labelStyle={{ color: '#e2e8f0' }}
                  formatter={(value) => [`${Number(value).toFixed(2)} Kbit/s`]}
                />
                <Area type="monotone" dataKey="entrant" stroke="#00f0ff" fill="#00f0ff" fillOpacity={0.1} strokeWidth={2} />
                <Area type="monotone" dataKey="sortant" stroke="#00e676" fill="#00e676" fillOpacity={0.1} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  )
}
