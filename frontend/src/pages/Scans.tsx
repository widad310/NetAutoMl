import { useState, useEffect, type FormEvent } from 'react';
import { Search, Loader2, Play, Plus, Calendar, ArrowRight, ShieldCheck } from 'lucide-react';

interface ScanResult {
  id: number;
  scan_id: number;
  ip_address: string;
  hostname: string;
  mac_address: string;
  vendor: string;
  os_family: string;
  state: string;
  open_ports: string; // JSON string
  matched_device_id: number | null;
}

interface ScanHistory {
  id: number;
  target: string;
  scan_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  hosts_found: number;
  error: string | null;
}

export default function Scans() {
  const [target, setTarget] = useState('192.168.1.0/24');
  const [scanType, setScanType] = useState('ping');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<ScanHistory[]>([]);
  
  // Real-time scan states
  const [progress, setProgress] = useState(0);
  const [currentIp, setCurrentIp] = useState('');
  const [hostsFound, setHostsFound] = useState(0);
  const [activeResults, setActiveResults] = useState<ScanResult[]>([]);

  // Modal import state
  const [importingHost, setImportingHost] = useState<ScanResult | null>(null);
  const [importName, setImportName] = useState('');
  const [importType, setImportType] = useState('Router');

  const fetchHistory = async () => {
    try {
      const res = await fetch('/api/v1/scans/history');
      if (res.ok) {
        const data = await res.json();
        setHistory(data);
      }
    } catch (err) {
      console.error("Failed to fetch scan history:", err);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  const handleStartScan = async (e: FormEvent) => {
    e.preventDefault();
    if (!target) return;

    try {
      setLoading(true);
      setError(null);
      setProgress(0);
      setCurrentIp('');
      setHostsFound(0);
      setActiveResults([]);
      
      const res = await fetch('/api/v1/scans/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target, scan_type: scanType })
      });

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Erreur HTTP ${res.status}`);
      }
      const scanData = await res.json();
      
      // Start EventSource for real-time progress
      const eventSource = new EventSource(`/api/v1/scans/stream/${scanData.id}`);
      
      eventSource.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        if (payload.progress !== undefined) {
          setProgress(payload.progress);
        }
        if (payload.current_ip !== undefined) {
          setCurrentIp(payload.current_ip);
        }
        if (payload.hosts_found !== undefined) {
          setHostsFound(payload.hosts_found);
        }
        if (payload.status === 'success') {
          eventSource.close();
          setLoading(false);
          fetchHistory();
          // Fetch results
          fetchResults(scanData.id);
        }
        if (payload.status === 'error' || payload.status === 'failed') {
          eventSource.close();
          setLoading(false);
          setError(`Erreur de scan : ${payload.error || 'échec inconnu'}`);
        }
      };

      eventSource.onerror = (err) => {
        console.error("SSE Error:", err);
        eventSource.close();
        setLoading(false);
        setError('Connexion au flux du scan interrompue.');
      };

    } catch (err) {
      console.error(err);
      setLoading(false);
      setError(err instanceof Error ? err.message : "Une erreur s'est produite lors du lancement du scan.");
    }
  };

  const fetchResults = async (scanId: number) => {
    try {
      const res = await fetch(`/api/v1/scans/${scanId}`);
      if (res.ok) {
        const data = await res.json();
        setActiveResults(data.results || []);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleSelectHistoryScan = (scanId: number) => {
    fetchResults(scanId);
  };

  const handleOpenImport = (host: ScanResult) => {
    setImportingHost(host);
    // Set default name like router-192-168-1-5
    const nameProposal = `${host.os_family.toLowerCase().replace(/[^a-z0-9]/g, '-')}-${host.ip_address.replace(/\./g, '-')}`;
    setImportName(nameProposal);
    setImportType(host.os_family.includes('Windows') ? 'Server' : 'Router');
  };

  const handleImportSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!importingHost) return;

    try {
      const params = new URLSearchParams({ result_id: String(importingHost.id), name: importName, device_type: importType });
      const res = await fetch(`/api/v1/devices/import-scanned?${params.toString()}`, {
        method: 'POST'
      });
      if (res.ok) {
        setImportingHost(null);
        // Refresh active results to show matched state
        if (activeResults.length > 0) {
          const scanId = activeResults[0].scan_id;
          fetchResults(scanId);
        }
        alert("Équipement importé avec succès dans l'inventaire.");
      } else {
        const error = await res.json();
        alert(`Erreur : ${error.detail}`);
      }
    } catch (err) {
      console.error(err);
      alert("Erreur lors de l'importation.");
    }
  };

  const parsePorts = (portsStr: string): number[] => {
    try {
      return JSON.parse(portsStr);
    } catch {
      return [];
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Header */}
      <div className="border-b border-borderDark pb-4">
        <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono flex items-center gap-2">
          <Search className="h-5 w-5 text-accentCyan" />
          Scans Réseau
        </h1>
      </div>

      {error && (
        <div className="rounded-lg border border-accentRed/40 bg-accentRed/10 px-4 py-3 text-xs font-mono text-accentRed">{error}</div>
      )}

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        
        {/* Run Scan Panel & History (Left 5 Cols) */}
        <div className="lg:col-span-4 space-y-6">
          {/* Scan Form */}
          <div className="bg-darkCard border border-borderDark rounded-lg p-6">
            <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">
              Nouveau Scan
            </h2>
            <form onSubmit={handleStartScan} className="space-y-4">
              <div>
                <label className="block text-xs font-mono text-slate-400 mb-2">CIBLE CIDR / IP</label>
                <input 
                  type="text" 
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder="e.g. 192.168.1.0/24"
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded font-mono text-sm text-slate-200 outline-none"
                  disabled={loading}
                />
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-400 mb-2">TYPE DE DECOUVERTE</label>
                <select 
                  value={scanType} 
                  onChange={(e) => setScanType(e.target.value)}
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded font-mono text-sm text-slate-200 outline-none"
                  disabled={loading}
                >
                  <option value="ping">Ping Sweep (Rapide)</option>
                  <option value="quick">Quick Ports (Top 100)</option>
                  <option value="full">Scan Complet (OS & Banners)</option>
                </select>
              </div>

              <button 
                type="submit"
                disabled={loading}
                className="w-full bg-accentCyan hover:bg-cyan-400 text-slate-950 font-bold p-3 rounded font-mono text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Scan en cours...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4 fill-slate-950" />
                    Lancer le Scan
                  </>
                )}
              </button>
            </form>
          </div>

          {/* History Panel */}
          <div className="bg-darkCard border border-borderDark rounded-lg p-6">
            <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">
              Historique des Scans
            </h2>
            <div className="space-y-3 max-h-[350px] overflow-y-auto pr-1">
              {history.length === 0 ? (
                <p className="text-slate-500 text-xs font-mono py-4 text-center">Aucun scan dans l'historique.</p>
              ) : (
                history.map((h) => (
                  <div 
                    key={h.id} 
                    onClick={() => handleSelectHistoryScan(h.id)}
                    className="p-3 bg-slate-950/40 border border-slate-900 rounded cursor-pointer hover:border-accentCyan/50 transition-colors flex justify-between items-center"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-slate-300 font-mono">{h.target}</span>
                        <span className="text-[9px] bg-slate-900 text-slate-400 px-1 rounded uppercase font-mono">{h.scan_type}</span>
                      </div>
                      <span className="text-[10px] text-slate-500 font-mono flex items-center gap-1">
                        <Calendar className="h-3 w-3" />
                        {new Date(h.started_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-xs text-accentGreen font-bold font-mono">{h.hosts_found} UP</span>
                      <ArrowRight className="h-3 w-3 text-slate-500 ml-auto mt-1" />
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Scan progress & results (Right 7 Cols) */}
        <div className="lg:col-span-8 space-y-6">
          {/* Progress Bar (Visible during scan) */}
          {loading && (
            <div className="bg-darkCard border border-accentCyan/40 rounded-lg p-6 animate-pulse">
              <h3 className="text-xs font-bold font-mono text-accentCyan mb-2">SCAN EN COURS SUR {target.toUpperCase()}</h3>
              <div className="flex items-center justify-between text-xs text-slate-400 font-mono mb-2">
                <span>Cible active : <strong className="text-slate-200">{currentIp || 'Calcul...'}</strong></span>
                <span>{progress}%</span>
              </div>
              <div className="w-full bg-slate-950 border border-borderDark rounded-full h-3 overflow-hidden">
                <div 
                  className="bg-accentCyan h-full transition-all duration-300"
                  style={{ width: `${progress}%` }}
                ></div>
              </div>
              <p className="text-[10px] font-mono text-slate-500 mt-2">
                Découvertes en temps réel : <strong className="text-accentGreen">{hostsFound} hôtes actifs</strong>
              </p>
            </div>
          )}

          {/* Results Panel */}
          <div className="bg-darkCard border border-borderDark rounded-lg p-6 min-h-[450px]">
            <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">
              Résultats du Scan
            </h2>
            {activeResults.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-20 text-slate-500 font-mono">
                <Search className="h-10 w-10 text-slate-600 mb-2" />
                <p className="text-sm">Sélectionnez un scan historique ou lancez une découverte.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-borderDark text-slate-400 bg-slate-950/50">
                      <th className="p-3">HÔTE & IP</th>
                      <th className="p-3">OS</th>
                      <th className="p-3">PORTS DU SERVICE</th>
                      <th className="p-3">MAC / FABRICANT</th>
                      <th className="p-3 text-right">STATUT / INVENTAIRE</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeResults.map((result) => {
                      const ports = parsePorts(result.open_ports);
                      return (
                        <tr key={result.id} className="border-b border-borderDark hover:bg-slate-950/20">
                          <td className="p-3">
                            <div className="font-bold text-slate-200">{result.hostname || 'Inconnu'}</div>
                            <div className="text-slate-400 text-[10px]">{result.ip_address}</div>
                          </td>
                          <td className="p-3">
                            <span className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold bg-slate-900 border border-slate-700/50 ${result.os_family.includes('Cisco') ? 'text-accentCyan' : 'text-slate-300'}`}>
                              {result.os_family}
                            </span>
                          </td>
                          <td className="p-3">
                            <div className="flex flex-wrap gap-1 max-w-[200px]">
                              {ports.length === 0 ? (
                                <span className="text-slate-500 text-[10px]">Aucun port</span>
                              ) : (
                                ports.map(p => (
                                  <span key={p} className="bg-slate-900 border border-borderDark text-accentCyan px-1 rounded text-[10px]">
                                    {p}
                                  </span>
                                ))
                              )}
                            </div>
                          </td>
                          <td className="p-3">
                            <div className="text-slate-300">{result.mac_address || 'Inconnue'}</div>
                            <div className="text-slate-500 text-[10px]">{result.vendor || 'GNS3 / Virtualized'}</div>
                          </td>
                          <td className="p-3 text-right">
                            {result.matched_device_id ? (
                              <span className="inline-flex items-center gap-1 text-accentGreen font-bold bg-green-950/50 px-2 py-1 border border-green-800/80 rounded text-[10px]">
                                <ShieldCheck className="h-3 w-3" />
                                INVENTORIÉ
                              </span>
                            ) : (
                              <button 
                                onClick={() => handleOpenImport(result)}
                                className="bg-accentCyan hover:bg-cyan-400 text-slate-950 px-2 py-1 rounded font-bold text-[10px] inline-flex items-center gap-1 transition-colors"
                              >
                                <Plus className="h-3 w-3" />
                                IMPORTER
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Import Modal */}
      {importingHost && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-darkCard border border-borderDark rounded-lg max-w-md w-full p-6 space-y-4 animate-scaleUp">
            <div className="flex justify-between items-center border-b border-borderDark pb-2">
              <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">Importer dans l'inventaire</h3>
              <button 
                onClick={() => setImportingHost(null)}
                className="text-slate-400 hover:text-white font-bold"
              >
                &times;
              </button>
            </div>
            
            <form onSubmit={handleImportSubmit} className="space-y-4 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-1">ADRESSE IP</label>
                <input 
                  type="text" 
                  value={importingHost.ip_address} 
                  disabled
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-500 outline-none cursor-not-allowed" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1">NOM DE L'ÉQUIPEMENT</label>
                <input 
                  type="text" 
                  value={importName} 
                  onChange={(e) => setImportName(e.target.value)} 
                  required
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded text-slate-200 outline-none" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1">TYPE DE MATÉRIEL</label>
                <select 
                  value={importType} 
                  onChange={(e) => setImportType(e.target.value)}
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded text-slate-200 outline-none"
                >
                  <option value="Router">Cisco Router</option>
                  <option value="Switch">Switch L2/L3</option>
                  <option value="Firewall">Firewall (ASA/Fortigate)</option>
                  <option value="Server">Serveur (Linux/Windows)</option>
                </select>
              </div>

              <div className="flex gap-4 pt-4 border-t border-borderDark">
                <button 
                  type="button" 
                  onClick={() => setImportingHost(null)}
                  className="w-1/2 border border-borderDark hover:bg-slate-900 text-slate-300 p-3 rounded font-bold transition-colors"
                >
                  ANNULER
                </button>
                <button 
                  type="submit" 
                  className="w-1/2 bg-accentCyan hover:bg-cyan-400 text-slate-950 p-3 rounded font-bold transition-colors"
                >
                  CONFIRMER L'IMPORT
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
