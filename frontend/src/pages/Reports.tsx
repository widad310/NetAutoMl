import { useEffect, useMemo, useState } from 'react'
import { Download, FileText, Loader2 } from 'lucide-react'

type ReportOperation = {
  id: number
  op_type: string
  status: string
  title: string
  created_at: string
}

type ReportsStats = {
  schema_version?: string
  total_devices?: number
  online_devices?: number
  offline_devices?: number
  total_scans?: number
  success_scans?: number
  failed_scans?: number
  total_backups?: number
  success_backups?: number
  failed_backups?: number
  device_types?: Record<string, number>
  recent_operations?: ReportOperation[]
  start_date?: string
  end_date?: string
}

export default function Reports() {
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [stats, setStats] = useState<ReportsStats | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [downloading, setDownloading] = useState(false)

  const fetchReports = async () => {
    setLoading(true)
    setError(null)
    try {
      const qs = new URLSearchParams()
      if (startDate) qs.set('start_date', startDate)
      if (endDate) qs.set('end_date', endDate)
      const res = await fetch(`/api/v1/reports?${qs.toString()}`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setStats(data)
    } catch {
      setError('Endpoint de reports non disponible côté backend.')
      setStats(null)
    } finally {
      setLoading(false)
    }
  }

  const downloadPdf = async () => {
    setDownloading(true)
    setError(null)
    try {
      const qs = new URLSearchParams()
      if (startDate) qs.set('start_date', startDate)
      if (endDate) qs.set('end_date', endDate)
      const res = await fetch(`/api/v1/reports/pdf?${qs.toString()}`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const blob = await res.blob()
      const disposition = res.headers.get('Content-Disposition') || ''
      const filename = disposition.match(/filename="?([^";]+)"?/)?.[1] || 'netautoml-rapport.pdf'
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
    } catch {
      setError('Impossible de générer le rapport PDF.')
    } finally {
      setDownloading(false)
    }
  }

  useEffect(() => {
    fetchReports()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const recent = useMemo(() => {
    if (!stats?.recent_operations) return []
    return stats.recent_operations
  }, [stats])

  return (
    <div className="space-y-6 animate-fadeIn">
      <div className="flex items-center justify-between gap-4 border-b border-borderDark pb-4">
        <div className="flex items-center gap-2">
          <FileText className="h-5 w-5 text-accentCyan" />
          <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono">Rapports</h1>
        </div>
        <button
          type="button"
          onClick={() => void downloadPdf()}
          disabled={downloading}
          className="flex items-center gap-2 rounded bg-accentCyan px-4 py-2 text-xs font-bold font-mono text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
        >
          {downloading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
          {downloading ? 'Génération…' : 'Télécharger PDF'}
        </button>
      </div>

      <div className="bg-darkCard border border-borderDark rounded-lg p-6 space-y-4">
        <div className="flex flex-wrap gap-4">
          <div>
            <label className="block text-xs text-slate-400 font-mono mb-2">Du</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 font-mono mb-2">Au</label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
            />
          </div>

          <div className="flex items-end">
            <button
              onClick={fetchReports}
              disabled={loading}
              className="bg-accentCyan hover:bg-cyan-400 text-slate-950 px-4 py-2 rounded font-mono text-xs font-bold transition-colors disabled:opacity-50"
            >
              {loading ? 'Chargement…' : 'Appliquer'}
            </button>
          </div>
        </div>

        {error && <div className="text-accentRed text-xs font-mono">{error}</div>}

        {stats && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <div className="bg-slate-950/40 border border-borderDark rounded-lg p-4">
              <div className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">Devices</div>
              <div className="text-2xl font-bold text-white font-mono mt-2">{stats.total_devices ?? '—'}</div>
              <div className="text-xs text-slate-400 font-mono mt-1">Online: {stats.online_devices ?? '—'} / Offline: {stats.offline_devices ?? '—'}</div>
            </div>
            <div className="bg-slate-950/40 border border-borderDark rounded-lg p-4">
              <div className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">Scans</div>
              <div className="text-2xl font-bold text-white font-mono mt-2">{stats.total_scans ?? '—'}</div>
              <div className="text-xs text-slate-400 font-mono mt-1">OK: {stats.success_scans ?? '—'} / KO: {stats.failed_scans ?? '—'}</div>
            </div>
            <div className="bg-slate-950/40 border border-borderDark rounded-lg p-4">
              <div className="text-[10px] text-slate-500 font-mono uppercase tracking-wider">Backups</div>
              <div className="text-2xl font-bold text-white font-mono mt-2">{stats.total_backups ?? '—'}</div>
              <div className="text-xs text-slate-400 font-mono mt-1">OK: {stats.success_backups ?? '—'} / KO: {stats.failed_backups ?? '—'}</div>
            </div>
          </div>
        )}
      </div>

      <div className="bg-darkCard border border-borderDark rounded-lg p-6 overflow-hidden">
        <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">Recent operations</h2>
        {recent.length === 0 ? (
          <div className="text-slate-500 text-xs font-mono py-6 text-center">No recent operations.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs border-collapse">
              <thead>
                <tr className="border-b border-borderDark text-slate-500">
                  <th className="px-4 py-3 font-medium">Time</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Description</th>
                </tr>
              </thead>
              <tbody>
                {recent.slice(0, 10).map((op) => (
                  <tr key={op.id} className="border-b border-borderDark/50 hover:bg-white/5 transition-colors">
                    <td className="px-4 py-3 text-slate-300">{new Date(op.created_at).toLocaleString('fr-FR')}</td>
                    <td className="px-4 py-3 text-slate-300">{op.op_type}</td>
                    <td className="px-4 py-3 text-slate-200">{op.status}</td>
                    <td className="px-4 py-3 text-slate-200">{op.title}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

