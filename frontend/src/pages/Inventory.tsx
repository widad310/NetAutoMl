import { useState, useEffect, useCallback, type FormEvent } from 'react';
import { Database, Trash2, Key, RefreshCcw } from 'lucide-react';

interface Device {
  id: number;
  name: string;
  ip_address: string | null;
  device_type: string;
  status: string;
  ssh_user: string | null;
  ssh_password: string | null;
  ssh_port: number;
  last_seen: string;
  risk_score: number;
}

export default function Inventory() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  
  // Filters
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Add Device Modal State
  const [showAddModal, setShowAddModal] = useState(false);
  const [name, setName] = useState('');
  const [ipAddress, setIpAddress] = useState('');
  const [deviceType, setDeviceType] = useState('Router');
  const [sshUser, setSshUser] = useState('admin');
  const [sshPassword, setSshPassword] = useState('');
  const [sshPort, setSshPort] = useState(22);

  // Edit SSH Modal State
  const [editingDevice, setEditingDevice] = useState<Device | null>(null);

  const fetchDevices = useCallback(async () => {
    try {
      setLoading(true);
      let url = '/api/v1/devices?';
      if (typeFilter) url += `device_type=${typeFilter}&`;
      if (statusFilter) url += `status=${statusFilter}&`;

      const res = await fetch(url);
      if (res.ok) {
        const data = await res.json();
        setDevices(data);
      }
    } catch (err) {
      console.error("Failed to fetch devices:", err);
    } finally {
      setLoading(false);
    }
  }, [typeFilter, statusFilter]);

  useEffect(() => {
    fetchDevices();
  }, [fetchDevices]);

  const handleGns3Sync = async () => {
    setSyncing(true);
    setSyncMessage(null);
    setSyncError(null);
    try {
      const projectId = localStorage.getItem('gns3_project_id')?.trim();
      const url = projectId
        ? `/api/v1/gns3/sync?project_id=${encodeURIComponent(projectId)}`
        : '/api/v1/gns3/sync';
      const res = await fetch(url, { method: 'POST' });
      const body = await res.json();
      if (!res.ok || body.success === false) {
        throw new Error(body.message || body.detail || `HTTP ${res.status}`);
      }
      await fetchDevices();
      setSyncMessage(`${body.added} ajouté(s), ${body.updated} mis à jour depuis GNS3.`);
    } catch (err) {
      setSyncError(err instanceof Error ? err.message : 'Synchronisation GNS3 impossible.');
    } finally {
      setSyncing(false);
    }
  };

  const handleAddSubmit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const res = await fetch('/api/v1/devices', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name,
          ip_address: ipAddress,
          device_type: deviceType,
          ssh_user: sshUser || null,
          ssh_password: sshPassword || null,
          ssh_port: sshPort
        })
      });

      if (res.ok) {
        setShowAddModal(false);
        // Reset form
        setName('');
        setIpAddress('');
        setSshPassword('');
        fetchDevices();
        alert("Équipement ajouté avec succès.");
      } else {
        const err = await res.json();
        alert(`Erreur : ${err.detail}`);
      }
    } catch (err) {
      console.error(err);
      alert("Erreur lors de l'ajout.");
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Voulez-vous vraiment supprimer cet équipement de l'inventaire ?")) return;

    try {
      const res = await fetch(`/api/v1/devices/${id}`, {
        method: 'DELETE'
      });
      if (res.ok) {
        fetchDevices();
        alert("Équipement supprimé.");
      }
    } catch (err) {
      console.error(err);
      alert("Erreur de suppression.");
    }
  };

  const handleSaveCredentials = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingDevice) return;

    try {
      // Create full schema object including all details (endpoint expects DeviceCreate layout or we can just send it as modification)
      // Since our POST /devices creates a device, let's see. If we delete and re-add or write a simple update?
      // Wait, we don't have an update endpoint, but let's check what endpoints we wrote in `devices.py`. We have POST /devices and DELETE /devices. We don't have a PUT endpoint.
      // So instead, we can write a quick update credentials method!
      // Wait! Let's check how we can handle this. We can just add a PUT endpoint to backend/app/api/v1/endpoints/devices.py or do a custom update in the backend!
      // Let's check our devices.py endpoint. No PUT endpoint exists. We should add a PUT endpoint to edit device parameters (credentials)!
      // This is a great design choice and will be easily handled since we have code editing tools!
      // Let's implement the PUT endpoint in devices.py first, or let's use the code replace tool to add it. Let's do that!
      // Wait, let's first check if we need it. Yes! Editing credentials is a critical requirement of configurations groupées.
      // Let's write the handler first in the frontend, assuming we have:
      // PUT /api/v1/devices/{device_id}
      
      const res = await fetch(`/api/v1/devices/${editingDevice.id}/credentials`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ssh_user: editingDevice.ssh_user,
          ssh_password: editingDevice.ssh_password,
          ssh_port: editingDevice.ssh_port
        })
      });

      if (res.ok) {
        setEditingDevice(null);
        fetchDevices();
        alert("Identifiants SSH mis à jour.");
      } else {
        alert("Erreur de mise à jour des identifiants.");
      }
    } catch (err) {
      console.error(err);
      alert("Erreur.");
    }
  };

  const getStatusDotClass = (status: string) => {
    switch (status.toLowerCase()) {
      case 'online': return 'bg-accentGreen';
      case 'alert': return 'bg-accentYellow';
      case 'offline': default: return 'bg-accentRed';
    }
  };

  const getDeviceTypeClass = (deviceType: string) => {
    switch (deviceType.toLowerCase()) {
      case 'router': return 'border-cyan-400/40 bg-cyan-400/10 text-cyan-300';
      case 'switch': return 'border-violet-400/40 bg-violet-400/10 text-violet-300';
      case 'host': return 'border-emerald-400/40 bg-emerald-400/10 text-emerald-300';
      case 'server': return 'border-blue-400/40 bg-blue-400/10 text-blue-300';
      case 'firewall': return 'border-orange-400/40 bg-orange-400/10 text-orange-300';
      default: return 'border-slate-600 bg-slate-800 text-slate-300';
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-borderDark pb-4">
        <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono flex items-center gap-2">
          <Database className="h-5 w-5 text-accentCyan" />
          Inventaire Équipements
        </h1>
        <button 
          onClick={() => void handleGns3Sync()}
          disabled={syncing}
          className="bg-accentCyan hover:bg-cyan-400 text-slate-950 px-4 py-2 rounded font-mono text-xs font-bold flex items-center gap-2 transition-colors"
        >
          <RefreshCcw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
          {syncing ? 'Synchronisation…' : 'Synchroniser depuis GNS3'}
        </button>
      </div>

      {syncMessage && <div className="rounded border border-accentGreen/40 bg-accentGreen/10 p-3 text-xs font-mono text-accentGreen">{syncMessage}</div>}
      {syncError && <div className="rounded border border-accentRed/40 bg-accentRed/10 p-3 text-xs font-mono text-accentRed">{syncError}</div>}

      {/* Filter Row */}
      <div className="flex flex-wrap gap-4 bg-darkCard border border-borderDark p-4 rounded-lg font-mono text-xs">
        <div className="flex items-center gap-2">
          <span className="text-slate-400">TYPE:</span>
          <select 
            value={typeFilter} 
            onChange={(e) => setTypeFilter(e.target.value)}
            className="bg-slate-950 border border-borderDark p-2 rounded text-slate-300 outline-none"
          >
            <option value="">Tous</option>
            <option value="Router">Cisco Router</option>
            <option value="Switch">Switch</option>
            <option value="Host">Host</option>
            <option value="Firewall">Firewall</option>
            <option value="Server">Serveur</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-slate-400">STATUT:</span>
          <select 
            value={statusFilter} 
            onChange={(e) => setStatusFilter(e.target.value)}
            className="bg-slate-950 border border-borderDark p-2 rounded text-slate-300 outline-none"
          >
            <option value="">Tous</option>
            <option value="online">En Ligne</option>
            <option value="alert">Alerte</option>
            <option value="offline">Hors Ligne</option>
          </select>
        </div>
      </div>

      {/* Devices List Table */}
      <div className="bg-darkCard border border-borderDark rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-20 text-center font-mono text-slate-400">Chargement de l'inventaire...</div>
        ) : devices.length === 0 ? (
          <div className="p-20 text-center font-mono text-slate-400">Aucun équipement enregistré dans l'inventaire.</div>
        ) : (
          <table className="w-full text-left font-mono text-xs border-collapse">
            <thead>
              <tr className="border-b border-borderDark text-slate-400 bg-slate-950/50">
                <th className="p-4">ÉQUIPEMENT</th>
                <th className="p-4">ADRESSE IP</th>
                <th className="p-4">TYPE</th>
                <th className="p-4">RISQUE ML</th>
                <th className="p-4 text-center">STATUT</th>
                <th className="p-4 text-right">ACTIONS</th>
              </tr>
            </thead>
            <tbody>
              {devices.map((device) => (
                <tr key={device.id} className="border-b border-borderDark hover:bg-slate-950/20">
                  <td className="p-4 font-bold text-slate-200">{device.name}</td>
                  <td className="p-4 text-slate-300">{device.ip_address || 'Non attribuée'}</td>
                  <td className="p-4">
                    <span className={`inline-flex rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider ${getDeviceTypeClass(device.device_type)}`}>
                      {device.device_type}
                    </span>
                  </td>
                  <td className="p-4">
                    <div className="flex items-center gap-2">
                      <span className={`font-bold ${device.risk_score > 70 ? 'text-accentRed' : device.risk_score > 40 ? 'text-accentOrange' : 'text-accentGreen'}`}>
                        {device.risk_score}%
                      </span>
                    </div>
                  </td>
                  <td className="p-4 text-center">
                    <span className="inline-flex items-center gap-2">
                      <span className={`h-2 w-2 rounded-full ${getStatusDotClass(device.status)}`}></span>
                      <span className="text-[10px] uppercase font-bold text-slate-300">{device.status}</span>
                    </span>
                  </td>
                  <td className="p-4 text-right space-x-2">
                    <button 
                      onClick={() => setEditingDevice({ ...device })}
                      className="bg-slate-900 hover:bg-slate-850 border border-slate-700 text-accentCyan px-2 py-1 rounded inline-flex items-center gap-1 transition-colors"
                      title="Configurer SSH"
                    >
                      <Key className="h-3.5 w-3.5" />
                      CRÉDENTIELS
                    </button>
                    <button 
                      onClick={() => handleDelete(device.id)}
                      className="bg-red-950/80 border border-red-800 text-accentRed hover:bg-red-900 px-2 py-1 rounded inline-flex items-center gap-1 transition-colors"
                      title="Supprimer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Add Device Modal */}
      {showAddModal && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-darkCard border border-borderDark rounded-lg max-w-md w-full p-6 space-y-4 animate-scaleUp">
            <div className="flex justify-between items-center border-b border-borderDark pb-2">
              <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">Ajouter un Équipement</h3>
              <button 
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-white font-bold"
              >
                &times;
              </button>
            </div>
            
            <form onSubmit={handleAddSubmit} className="space-y-4 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-1 font-semibold">NOM</label>
                <input 
                  type="text" 
                  value={name} 
                  onChange={(e) => setName(e.target.value)} 
                  placeholder="e.g. core-router-01"
                  required
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded text-slate-200 outline-none" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">ADRESSE IP</label>
                <input 
                  type="text" 
                  value={ipAddress} 
                  onChange={(e) => setIpAddress(e.target.value)} 
                  placeholder="e.g. 192.168.1.1"
                  required
                  className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded text-slate-200 outline-none" 
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-400 mb-1 font-semibold">TYPE</label>
                  <select 
                    value={deviceType} 
                    onChange={(e) => setDeviceType(e.target.value)}
                    className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none"
                  >
                    <option value="Router">Cisco Router</option>
                    <option value="Switch">Switch L2/L3</option>
                    <option value="Firewall">Firewall</option>
                    <option value="Server">Linux Server</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1 font-semibold">PORT SSH</label>
                  <input 
                    type="number" 
                    value={sshPort} 
                    onChange={(e) => setSshPort(parseInt(e.target.value))} 
                    required
                    className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none" 
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">UTILISATEUR SSH</label>
                <input 
                  type="text" 
                  value={sshUser} 
                  onChange={(e) => setSshUser(e.target.value)} 
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">MOT DE PASSE SSH</label>
                <input 
                  type="password" 
                  value={sshPassword} 
                  onChange={(e) => setSshPassword(e.target.value)} 
                  placeholder="Laisser vide si pas d'accès"
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none" 
                />
              </div>

              <div className="flex gap-4 pt-4 border-t border-borderDark">
                <button 
                  type="button" 
                  onClick={() => setShowAddModal(false)}
                  className="w-1/2 border border-borderDark hover:bg-slate-900 text-slate-300 p-3 rounded font-bold transition-colors"
                >
                  ANNULER
                </button>
                <button 
                  type="submit" 
                  className="w-1/2 bg-accentCyan hover:bg-cyan-400 text-slate-950 p-3 rounded font-bold transition-colors"
                >
                  AJOUTER
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Credentials Modal */}
      {editingDevice && (
        <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-darkCard border border-borderDark rounded-lg max-w-md w-full p-6 space-y-4 animate-scaleUp">
            <div className="flex justify-between items-center border-b border-borderDark pb-2">
              <h3 className="text-sm font-bold text-white font-mono uppercase tracking-wider">Identifiants SSH pour {editingDevice.name}</h3>
              <button 
                onClick={() => setEditingDevice(null)}
                className="text-slate-400 hover:text-white font-bold"
              >
                &times;
              </button>
            </div>
            
            <form onSubmit={handleSaveCredentials} className="space-y-4 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-1 font-semibold">UTILISATEUR SSH</label>
                <input 
                  type="text" 
                  value={editingDevice.ssh_user || ''} 
                  onChange={(e) => setEditingDevice({ ...editingDevice, ssh_user: e.target.value })} 
                  required
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none focus:border-accentCyan" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">MOT DE PASSE SSH</label>
                <input 
                  type="password" 
                  value={editingDevice.ssh_password || ''} 
                  onChange={(e) => setEditingDevice({ ...editingDevice, ssh_password: e.target.value })} 
                  placeholder="Entrez le mot de passe de connexion SSH"
                  required
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none focus:border-accentCyan" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">PORT SSH</label>
                <input 
                  type="number" 
                  value={editingDevice.ssh_port} 
                  onChange={(e) => setEditingDevice({ ...editingDevice, ssh_port: parseInt(e.target.value) })} 
                  required
                  className="w-full bg-slate-950 border border-borderDark p-3 rounded text-slate-200 outline-none focus:border-accentCyan" 
                />
              </div>

              <div className="flex gap-4 pt-4 border-t border-borderDark">
                <button 
                  type="button" 
                  onClick={() => setEditingDevice(null)}
                  className="w-1/2 border border-borderDark hover:bg-slate-900 text-slate-300 p-3 rounded font-bold transition-colors"
                >
                  ANNULER
                </button>
                <button 
                  type="submit" 
                  className="w-1/2 bg-accentCyan hover:bg-cyan-400 text-slate-950 p-3 rounded font-bold transition-colors"
                >
                  SAUVEGARDER
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
