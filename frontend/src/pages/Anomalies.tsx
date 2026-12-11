import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertOctagon, AlertTriangle, Brain, Loader2, RefreshCcw, Search, ServerOff, Terminal, Wrench, X } from 'lucide-react'

type AnomalyDevice = {
  id: number
  name: string
  ip_address: string | null
  device_type: string
  status: string
  risk_score: number
  last_seen: string
}

type AnomalyEvent = {
  id: number
  type: string
  title: string
  severity: 'critical' | 'warning' | 'failed'
  created_at: string
}

type AnomalyPayload = {
  summary: { critical: number; warning: number; offline: number; total_events: number }
  devices: AnomalyDevice[]
  events: AnomalyEvent[]
}

type AnomalyDetails = {
  event: AnomalyEvent
  device: null | { id: number; name: string; ip_address: string | null; device_type: string; status: string; risk_score: number; telnet_host: string | null; telnet_port: number | null }
  diagnosis: string
  diagnostic_status: 'live' | 'historical'
  findings: Array<{ severity: 'critical' | 'warning' | 'info'; title: string; detail: string }>
  live_checks: Array<{ interface: string; ip_address: string; status: string; protocol: string }>
  recommended_steps: string[]
  verification_commands: string[]
  safety_note: string
}

const severityStyle: Record<string, string> = {
  critical: 'border-red-500/40 bg-red-500/10 text-red-400',
  failed: 'border-red-500/40 bg-red-500/10 text-red-400',
  warning: 'border-amber-400/40 bg-amber-400/10 text-amber-300',
}

export default function Anomalies() {
  const [data, setData] = useState<AnomalyPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [analyzing, setAnalyzing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [severity, setSeverity] = useState('all')
  const [query, setQuery] = useState('')
  const [details, setDetails] = useState<AnomalyDetails | null>(null)
  const [detailsLoading, setDetailsLoading] = useState(false)

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError(null)
    try {
      const response = await fetch('/api/v1/ml/anomalies')
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      setData(await response.json() as AnomalyPayload)
    } catch {
      setError('Impossible de charger les anomalies depuis le backend.')
    } finally {
      if (!silent) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(true), 10000)
    return () => window.clearInterval(timer)
  }, [load])

  const runAnalysis = async () => {
    setAnalyzing(true)
    setError(null)
    try {
      const response = await fetch('/api/v1/ml/predict-dashboard?top_n=20', { method: 'POST' })
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      await load(true)
    } catch {
      setError("L'analyse ML n'a pas pu être exécutée.")
    } finally {
      setAnalyzing(false)
    }
  }

  const openDetails = async (eventId: number) => {
    setDetailsLoading(true)
    setError(null)
    try {
      const response = await fetch(`/api/v1/ml/anomalies/${eventId}`)
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      setDetails(await response.json() as AnomalyDetails)
    } catch {
      setError("Impossible de charger les détails de l'anomalie.")
    } finally {
      setDetailsLoading(false)
    }
  }

  const events = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    return (data?.events ?? []).filter((event) => {
      const matchesSeverity = severity === 'all' || event.severity === severity
      const matchesQuery = !normalized || `${event.title} ${event.type}`.toLowerCase().includes(normalized)
      return matchesSeverity && matchesQuery
    })
  }, [data, query, severity])

  const riskyDevices = useMemo(
    () => (data?.devices ?? []).filter((device) => device.risk_score >= 50 || ['critical', 'alert', 'warning', 'offline'].includes(device.status)),
    [data],
  )

  const summary = data?.summary ?? { critical: 0, warning: 0, offline: 0, total_events: 0 }

  return (
    <div className="space-y-6 animate-fadeIn">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-borderDark pb-4">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-amber-400" />
          <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono">Anomalies</h1>
        </div>
        <div className="flex gap-2">
          <button onClick={() => void load()} disabled={loading} className="flex items-center gap-2 rounded border border-borderDark px-3 py-2 text-xs font-bold font-mono text-slate-300 hover:border-accentCyan hover:text-accentCyan disabled:opacity-50">
            <RefreshCcw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Actualiser
          </button>
          <button onClick={() => void runAnalysis()} disabled={analyzing} className="flex items-center gap-2 rounded bg-accentCyan px-3 py-2 text-xs font-bold font-mono text-slate-950 hover:bg-cyan-400 disabled:opacity-50">
            {analyzing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Brain className="h-4 w-4" />} Analyser avec ML
          </button>
        </div>
      </div>

      {error && <div className="rounded border border-red-500/40 bg-red-500/10 p-3 text-xs font-mono text-red-400">{error}</div>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { label: 'Critiques', value: summary.critical, icon: AlertOctagon, color: 'text-red-400', bg: 'bg-red-500/10' },
          { label: 'Avertissements', value: summary.warning, icon: AlertTriangle, color: 'text-amber-300', bg: 'bg-amber-400/10' },
          { label: 'Hors ligne', value: summary.offline, icon: ServerOff, color: 'text-slate-300', bg: 'bg-slate-500/10' },
          { label: 'Événements', value: summary.total_events, icon: Brain, color: 'text-accentCyan', bg: 'bg-accentCyan/10' },
        ].map((card) => {
          const Icon = card.icon
          return <div key={card.label} className="rounded-lg border border-borderDark bg-darkCard p-4"><div className={`mb-3 inline-flex rounded-lg p-2 ${card.bg}`}><Icon className={`h-4 w-4 ${card.color}`} /></div><p className="text-2xl font-bold font-mono text-white">{card.value}</p><p className="text-xs font-mono text-slate-400">{card.label}</p></div>
        })}
      </div>

      <div className="rounded-lg border border-borderDark bg-darkCard p-5">
        <h2 className="mb-4 text-xs font-bold uppercase tracking-wider text-white font-mono">Équipements à surveiller</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {riskyDevices.map((device) => <div key={device.id} className="flex items-center justify-between rounded border border-borderDark bg-slate-950/30 p-3"><div><p className="text-xs font-bold font-mono text-slate-200">{device.name}</p><p className="text-[10px] font-mono text-slate-500">{device.ip_address || 'IP non attribuée'} · {device.device_type}</p></div><div className="text-right"><p className={`text-sm font-bold font-mono ${device.risk_score >= 70 ? 'text-red-400' : device.risk_score >= 50 ? 'text-amber-300' : 'text-slate-400'}`}>{device.risk_score}%</p><p className="text-[9px] uppercase font-mono text-slate-500">{device.status}</p></div></div>)}
          {riskyDevices.length === 0 && <p className="col-span-full py-6 text-center text-xs font-mono text-slate-500">Aucun équipement à risque.</p>}
        </div>
      </div>

      <div className="rounded-lg border border-borderDark bg-darkCard p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-borderDark pb-4">
          <h2 className="text-xs font-bold uppercase tracking-wider text-white font-mono">Journal des anomalies</h2>
          <div className="flex gap-2">
            <label className="flex items-center gap-2 rounded border border-borderDark bg-slate-950 px-3"><Search className="h-3.5 w-3.5 text-slate-500" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Rechercher…" className="w-48 bg-transparent py-2 text-xs font-mono text-slate-200 outline-none" /></label>
            <select value={severity} onChange={(event) => setSeverity(event.target.value)} className="rounded border border-borderDark bg-slate-950 px-3 py-2 text-xs font-mono text-slate-300 outline-none"><option value="all">Toutes</option><option value="critical">Critiques</option><option value="warning">Avertissements</option><option value="failed">Échecs</option></select>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono"><thead><tr className="border-b border-borderDark text-slate-500"><th className="p-3">Date</th><th className="p-3">Type</th><th className="p-3">Sévérité</th><th className="p-3">Description</th></tr></thead><tbody>
            {events.map((event) => <tr key={event.id} onClick={() => void openDetails(event.id)} className="cursor-pointer border-b border-borderDark/60 hover:bg-accentCyan/5"><td className="whitespace-nowrap p-3 text-slate-400">{new Date(event.created_at).toLocaleString('fr-FR')}</td><td className="p-3 uppercase text-slate-300">{event.type}</td><td className="p-3"><span className={`rounded-full border px-2 py-1 text-[9px] font-bold uppercase ${severityStyle[event.severity] || severityStyle.warning}`}>{event.severity}</span></td><td className="p-3 text-slate-200">{event.title}</td></tr>)}
            {events.length === 0 && <tr><td colSpan={4} className="p-10 text-center text-slate-500">Aucune anomalie pour ces filtres.</td></tr>}
          </tbody></table>
        </div>
      </div>

      {detailsLoading && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80"><Loader2 className="h-8 w-8 animate-spin text-accentCyan" /></div>}

      {details && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-sm" onClick={() => setDetails(null)}>
          <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-borderDark bg-darkCard shadow-2xl" onClick={(event) => event.stopPropagation()}>
            <div className="sticky top-0 flex items-start justify-between gap-4 border-b border-borderDark bg-darkCard px-6 py-5">
              <div><div className="mb-2 flex items-center gap-2"><span className={`rounded-full border px-2 py-1 text-[9px] font-bold uppercase ${severityStyle[details.event.severity] || severityStyle.warning}`}>{details.event.severity}</span><span className="text-[10px] uppercase font-mono text-slate-500">{details.event.type}</span></div><h2 className="text-base font-bold font-mono text-white">Détails de l'anomalie</h2><p className="mt-1 text-[10px] font-mono text-slate-500">{new Date(details.event.created_at).toLocaleString('fr-FR')}</p></div>
              <button onClick={() => setDetails(null)} className="rounded p-2 text-slate-500 hover:bg-white/5 hover:text-white"><X className="h-5 w-5" /></button>
            </div>
            <div className="space-y-5 p-6">
              <div className="rounded-lg border border-borderDark bg-slate-950/40 p-4"><p className="text-xs leading-6 font-mono text-slate-200">{details.event.title}</p></div>

              {details.device && <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{[
                ['Équipement', details.device.name], ['Type', details.device.device_type], ['Statut', details.device.status], ['Risque', `${details.device.risk_score}%`],
                ['Adresse IP', details.device.ip_address || 'Non attribuée'], ['Console', details.device.telnet_port ? `${details.device.telnet_host}:${details.device.telnet_port}` : 'Indisponible'],
              ].map(([label, value]) => <div key={label} className="rounded border border-borderDark bg-slate-950/20 p-3"><p className="text-[9px] uppercase font-mono text-slate-500">{label}</p><p className="mt-1 text-xs font-bold font-mono text-slate-200">{value}</p></div>)}</div>}

              <section><div className="mb-2 flex items-center justify-between gap-3"><h3 className="flex items-center gap-2 text-xs font-bold uppercase font-mono text-amber-300"><AlertTriangle className="h-4 w-4" /> Problème identifié</h3><span className={`rounded-full border px-2 py-1 text-[9px] font-bold uppercase font-mono ${details.diagnostic_status === 'live' ? 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300' : 'border-slate-500/30 bg-slate-500/10 text-slate-400'}`}>{details.diagnostic_status === 'live' ? 'Vérification en direct' : 'Données historiques'}</span></div><p className="rounded border border-amber-400/20 bg-amber-400/5 p-4 text-xs leading-6 font-mono text-slate-300">{details.diagnosis}</p></section>

              {details.findings.length > 0 && <section><h3 className="mb-3 text-xs font-bold uppercase font-mono text-white">Constats techniques</h3><div className="space-y-2">{details.findings.map((finding, index) => <div key={`${finding.title}-${index}`} className={`rounded border p-3 ${finding.severity === 'critical' ? 'border-red-500/30 bg-red-500/5' : finding.severity === 'warning' ? 'border-amber-400/30 bg-amber-400/5' : 'border-emerald-400/30 bg-emerald-400/5'}`}><p className={`text-xs font-bold font-mono ${finding.severity === 'critical' ? 'text-red-400' : finding.severity === 'warning' ? 'text-amber-300' : 'text-emerald-300'}`}>{finding.title}</p><p className="mt-1 whitespace-pre-wrap text-[11px] leading-5 font-mono text-slate-400">{finding.detail}</p></div>)}</div></section>}

              {details.live_checks.length > 0 && <section><h3 className="mb-3 text-xs font-bold uppercase font-mono text-accentCyan">État actuel des interfaces</h3><div className="overflow-x-auto rounded border border-borderDark"><table className="w-full text-left text-[10px] font-mono"><thead className="bg-slate-950/60 text-slate-500"><tr><th className="p-2">Interface</th><th className="p-2">Adresse IP</th><th className="p-2">Physique</th><th className="p-2">Protocole</th></tr></thead><tbody>{details.live_checks.map((item) => <tr key={`${item.interface}-${item.ip_address}`} className="border-t border-borderDark"><td className="p-2 text-slate-200">{item.interface}</td><td className="p-2 text-slate-300">{item.ip_address}</td><td className="p-2 text-slate-300">{item.status}</td><td className={`p-2 font-bold ${item.protocol === 'up' && item.status.toLowerCase() === 'up' ? 'text-emerald-300' : 'text-red-400'}`}>{item.protocol}</td></tr>)}</tbody></table></div></section>}

              <section><h3 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase font-mono text-accentCyan"><Wrench className="h-4 w-4" /> Proposition de résolution</h3><ol className="space-y-2">{details.recommended_steps.map((step, index) => <li key={step} className="flex gap-3 rounded border border-borderDark bg-slate-950/20 p-3 text-xs leading-5 font-mono text-slate-300"><span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accentCyan/10 text-[10px] font-bold text-accentCyan">{index + 1}</span>{step}</li>)}</ol></section>

              <section><h3 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase font-mono text-emerald-300"><Terminal className="h-4 w-4" /> Commandes de vérification</h3><div className="rounded border border-borderDark bg-slate-950 p-4">{details.verification_commands.map((command) => <code key={command} className="block py-1 text-xs font-mono text-emerald-300">$ {command}</code>)}</div></section>

              <div className="rounded border border-blue-400/20 bg-blue-400/5 p-3 text-[10px] leading-5 font-mono text-blue-300">{details.safety_note}</div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
