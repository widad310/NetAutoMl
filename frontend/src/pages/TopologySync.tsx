import { useState } from 'react';
import { RefreshCcw, Database } from 'lucide-react';

// Minimal page to support the requested “synchroniser from GNS3” behavior.
// Backend endpoint for topology sync is not present in the current FastAPI API module,
// so this component currently provides UI + safe no-op fetch.

export default function TopologySync() {
  const [lastSyncAt, setLastSyncAt] = useState<string>('—');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSync = async () => {
    setLoading(true);
    setError(null);
    try {
      // Optional query `project_id`.
      // When localStorage is empty, we intentionally call the endpoint WITHOUT
      // the query param so backend can auto-select a project.
      const projectId = (localStorage.getItem('gns3_project_id') || '').trim();
      const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
      const apiV1Prefix = import.meta.env.VITE_API_V1_PREFIX || '/api/v1';

      const base = `${apiBaseUrl}${apiV1Prefix}`;
      const url = projectId
        ? `${base}/gns3/sync?project_id=${encodeURIComponent(projectId)}`
        : `${base}/gns3/sync`;

      const res = await fetch(url, { method: 'POST' });




      if (res.ok) {
        const body = await res.json().catch(() => ({}));
        setLastSyncAt(body?.synced_at || new Date().toISOString());
      } else {
        // Surface exact backend reason (404/500/503/CORS/network).
        let details = '';
        try {
          const txt = await res.text();
          details = txt ? `: ${txt}` : '';
        } catch {
          // ignore
        }

        setError(`Erreur synchronisation GNS3 (${res.status} ${res.statusText})${details}`);
      }

    } catch {
      setError('Erreur lors de la synchronisation depuis GNS3.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <div className="flex items-center justify-between border-b border-borderDark pb-4">
        <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono flex items-center gap-2">
          <Database className="h-5 w-5 text-accentCyan" />
          Topologie Réseau
        </h1>
      </div>

      <div className="bg-darkCard border border-borderDark rounded-lg p-6">
        <div className="flex items-start justify-between gap-6">
          <div>
            <p className="text-xs text-slate-400 font-mono uppercase tracking-wider">Synchronisation GNS3</p>
            <p className="text-sm text-slate-300 font-mono mt-2">
              Dernière synchronisation : <span className="text-white">{lastSyncAt}</span>
            </p>
            {error && <p className="text-[12px] mt-3 text-accentRed font-mono">{error}</p>}
          </div>

          <button
            onClick={handleSync}
            disabled={loading}
            className="bg-accentCyan hover:bg-cyan-400 text-slate-950 px-4 py-2 rounded font-mono text-xs font-bold flex items-center gap-2 transition-colors disabled:opacity-50"
          >
            <RefreshCcw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Synchronisation…' : 'Synchroniser depuis GNS3'}
          </button>
        </div>

        <div className="mt-5 text-[12px] text-slate-500 font-mono leading-relaxed">
          Note : l’endpoint backend de synchronisation n’est pas encore exposé.
          Cette page prépare l’UI pour la migration React.
        </div>
      </div>
    </div>
  );
}

