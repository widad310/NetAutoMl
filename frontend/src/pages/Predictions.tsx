import { useCallback, useEffect, useMemo, useState } from 'react'
import { Activity, AlertTriangle, CheckCircle, RefreshCcw, Search, TrendingUp } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

type Prediction = {
  device_id: number
  name: string
  ip_address: string | null
  device_type: string
  status: string
  forecast_score: number
  level: 'imminent' | 'watch' | 'stable'
  confidence: number | null
  horizon: string
  outcome: string
  last_seen: string
  signals: string[]
  maintenance_action: string
}

type PredictionPayload = {
  model: {
    ready: boolean
    reason: string | null
    model: string
    learning_type: string
    target: string
    horizon_hours: number
    training_samples: number
    positive_samples: number
    negative_samples: number
    validation_balanced_accuracy: number | null
    uses_heuristic_score: boolean
  }
  summary: { total: number; imminent: number; watch: number; stable: number; average_forecast: number }
  predictions: Prediction[]
}

const levelStyle = {
  imminent: { label: 'Risque imminent', color: '#fb7185', badge: 'border-red-500/40 bg-red-500/10 text-red-400' },
  watch: { label: 'Dégradation possible', color: '#fbbf24', badge: 'border-amber-400/40 bg-amber-400/10 text-amber-300' },
  stable: { label: 'Stable', color: '#34d399', badge: 'border-emerald-400/40 bg-emerald-400/10 text-emerald-300' },
}

export default function Predictions() {
  const [data, setData] = useState<PredictionPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [level, setLevel] = useState('all')
  const [selected, setSelected] = useState<Prediction | null>(null)

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError(null)
    try {
      const response = await fetch('/api/v1/ml/predictions')
      if (!response.ok) throw new Error(`HTTP ${response.status}`)
      setData(await response.json() as PredictionPayload)
    } catch {
      setError('Impossible de charger les prédictions ML.')
    } finally {
      if (!silent) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(true), 15000)
    return () => window.clearInterval(timer)
  }, [load])

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    return (data?.predictions ?? []).filter((prediction) => {
      const matchesLevel = level === 'all' || prediction.level === level
      const matchesQuery = !normalized || `${prediction.name} ${prediction.ip_address || ''} ${prediction.device_type}`.toLowerCase().includes(normalized)
      return matchesLevel && matchesQuery
    })
  }, [data, level, query])

  const chartData = useMemo(() => (data?.predictions ?? []).slice(0, 10), [data])
  const summary = data?.summary ?? { total: 0, imminent: 0, watch: 0, stable: 0, average_forecast: 0 }

  return (
    <div className="space-y-6 animate-fadeIn">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-borderDark pb-4">
        <div className="flex items-center gap-2"><TrendingUp className="h-5 w-5 text-accentCyan" /><h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono">Prédictions ML</h1></div>
        <button onClick={() => void load()} disabled={loading} className="flex items-center gap-2 rounded border border-borderDark px-3 py-2 text-xs font-bold font-mono text-slate-300 hover:border-accentCyan hover:text-accentCyan disabled:opacity-50"><RefreshCcw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /> Actualiser les prévisions</button>
      </div>

      {error && <div className="rounded border border-red-500/40 bg-red-500/10 p-3 text-xs font-mono text-red-400">{error}</div>}

      {data?.model && <div className={`rounded-lg border p-4 font-mono text-xs ${data.model.ready ? 'border-emerald-400/30 bg-emerald-400/5 text-emerald-200' : 'border-amber-400/30 bg-amber-400/5 text-amber-200'}`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><p className="font-bold uppercase">Modèle : {data.model.model} · apprentissage supervisé</p><p className="mt-1 text-slate-400">Cible : anomalie réelle dans les {data.model.horizon_hours} prochaines heures · aucun score heuristique</p></div>
          <div className="text-right"><p>{data.model.training_samples} exemples ({data.model.positive_samples} positifs / {data.model.negative_samples} négatifs)</p><p className="text-slate-400">Validation équilibrée : {data.model.validation_balanced_accuracy == null ? 'pas encore mesurable' : `${data.model.validation_balanced_accuracy}%`}</p></div>
        </div>
        {!data.model.ready && <p className="mt-3 border-t border-amber-400/20 pt-3">{data.model.reason} La plateforme refuse d'inventer une prédiction tant que le modèle ne peut pas être entraîné.</p>}
      </div>}

      <div className="grid grid-cols-2 gap-4 xl:grid-cols-5">{[
        { label: 'Équipements', value: summary.total, icon: Activity, color: 'text-accentCyan' },
        { label: 'Prévision moyenne', value: `${summary.average_forecast}%`, icon: TrendingUp, color: 'text-blue-300' },
        { label: 'Risque sous 24 h', value: summary.imminent, icon: AlertTriangle, color: 'text-red-400' },
        { label: 'À surveiller sous 72 h', value: summary.watch, icon: AlertTriangle, color: 'text-amber-300' },
        { label: 'Stables sur 7 jours', value: summary.stable, icon: CheckCircle, color: 'text-emerald-300' },
      ].map((card) => { const Icon = card.icon; return <div key={card.label} className="rounded-lg border border-borderDark bg-darkCard p-4"><Icon className={`mb-3 h-4 w-4 ${card.color}`} /><p className="text-2xl font-bold font-mono text-white">{card.value}</p><p className="text-[10px] uppercase font-mono text-slate-500">{card.label}</p></div> })}</div>

      <div className="rounded-lg border border-borderDark bg-darkCard p-5"><h2 className="mb-4 text-xs font-bold uppercase tracking-wider text-white font-mono">Probabilité de dégradation future</h2><div className="h-72">{chartData.length ? <ResponsiveContainer width="100%" height="100%"><BarChart data={chartData} margin={{ top: 5, right: 15, left: -15, bottom: 10 }}><CartesianGrid strokeDasharray="3 3" stroke="#233044" /><XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 10 }} /><YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} /><Tooltip contentStyle={{ background: '#111827', border: '1px solid #334155', fontFamily: 'monospace', fontSize: 11 }} formatter={(value) => [`${Number(value).toFixed(2)}%`, 'Prévision']} /><Bar dataKey="forecast_score" radius={[4, 4, 0, 0]}>{chartData.map((entry) => <Cell key={entry.device_id} fill={levelStyle[entry.level].color} />)}</Bar></BarChart></ResponsiveContainer> : <div className="flex h-full items-center justify-center text-xs font-mono text-slate-500">Aucune prédiction disponible</div>}</div></div>

      <div className="rounded-lg border border-borderDark bg-darkCard p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-borderDark pb-4"><h2 className="text-xs font-bold uppercase tracking-wider text-white font-mono">Prévisions par équipement et horizon</h2><div className="flex gap-2"><label className="flex items-center gap-2 rounded border border-borderDark bg-slate-950 px-3"><Search className="h-3.5 w-3.5 text-slate-500" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Équipement ou IP…" className="w-44 bg-transparent py-2 text-xs font-mono text-slate-200 outline-none" /></label><select value={level} onChange={(event) => setLevel(event.target.value)} className="rounded border border-borderDark bg-slate-950 px-3 py-2 text-xs font-mono text-slate-300"><option value="all">Tous les horizons</option><option value="imminent">Sous 24 heures</option><option value="watch">Sous 72 heures</option><option value="stable">Stable sur 7 jours</option></select></div></div>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">{filtered.map((prediction) => <button key={prediction.device_id} onClick={() => setSelected(prediction)} className="flex items-center justify-between rounded-lg border border-borderDark bg-slate-950/25 p-4 text-left hover:border-accentCyan/40"><div><div className="flex items-center gap-2"><p className="text-sm font-bold font-mono text-white">{prediction.name}</p><span className={`rounded-full border px-2 py-0.5 text-[9px] font-bold uppercase ${levelStyle[prediction.level].badge}`}>{levelStyle[prediction.level].label}</span></div><p className="mt-1 text-[10px] font-mono text-slate-500">{prediction.outcome} · horizon {prediction.horizon}</p></div><div className="text-right"><p className="text-xl font-bold font-mono" style={{ color: levelStyle[prediction.level].color }}>{prediction.forecast_score}%</p><p className="text-[9px] font-mono text-slate-600">Confiance {prediction.confidence}%</p></div></button>)}{filtered.length === 0 && <p className="col-span-full py-10 text-center text-xs font-mono text-slate-500">Aucune prédiction pour ces filtres.</p>}</div>
      </div>

      {selected && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4" onClick={() => setSelected(null)}><div className="w-full max-w-xl rounded-xl border border-borderDark bg-darkCard p-6" onClick={(event) => event.stopPropagation()}><div className="mb-5 flex items-start justify-between"><div><span className={`rounded-full border px-2 py-1 text-[9px] font-bold uppercase ${levelStyle[selected.level].badge}`}>{levelStyle[selected.level].label}</span><h2 className="mt-3 text-lg font-bold font-mono text-white">{selected.outcome}</h2><p className="text-xs font-mono text-slate-500">{selected.name} · horizon {selected.horizon} · confiance {selected.confidence}%</p></div><button onClick={() => setSelected(null)} className="text-slate-500 hover:text-white">×</button></div><h3 className="mb-2 text-xs font-bold uppercase font-mono text-accentCyan">Signaux utilisés pour la prévision</h3><ul className="mb-5 space-y-2">{selected.signals.map((signal) => <li key={signal} className="rounded border border-borderDark bg-slate-950/30 p-3 text-xs font-mono text-slate-300">{signal}</li>)}</ul><h3 className="mb-2 text-xs font-bold uppercase font-mono text-emerald-300">Maintenance préventive</h3><p className="rounded border border-emerald-400/20 bg-emerald-400/5 p-4 text-xs leading-6 font-mono text-slate-300">{selected.maintenance_action}</p></div></div>}
    </div>
  )
}
