import { useState, useEffect } from 'react';
import { Terminal, Play, Layers, CheckCircle, AlertOctagon, Loader2, Network, Route, Eye, Activity, FileCode } from 'lucide-react';

interface Device {
  id: number;
  name: string;
  ip_address: string;
  device_type: string;
  status: string;
  ssh_user: string | null;
  telnet_host: string | null;
  telnet_port: number | null;
}

interface ConfigTemplate {
  id: number;
  name: string;
  vendor: string;
  content: string;
  description: string;
}

interface ExecutionResult {
  device_id: number;
  device_name: string;
  command: string;
  output: string;
  error: string;
  status: string;
  is_dry_run?: boolean;
}

interface SSHHistory {
  id: number;
  device_name: string;
  command: string;
  output: string;
  error: string;
  status: string;
  executed_at: string;
}

type ConfigCategory = 'terminal' | 'addressing' | 'routing' | 'verification' | 'ping' | 'template';
type SyntaxDialect = 'cisco' | 'juniper' | 'linux';
type InterfaceState = 'up' | 'down';
type VerificationPreset = 'interfaces' | 'routing_table' | 'running_config' | 'ospf' | 'arp' | 'custom';

export default function SSHConfig() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [templates, setTemplates] = useState<ConfigTemplate[]>([]);
  const [history, setHistory] = useState<SSHHistory[]>([]);
  
  // Selection state
  const [selectedDeviceIds, setSelectedDeviceIds] = useState<number[]>([]);
  
  // Guided Category & Syntax Dialect State
  const [configCategory, setConfigCategory] = useState<ConfigCategory>('terminal');
  const [syntaxDialect, setSyntaxDialect] = useState<SyntaxDialect>('cisco');

  // Input states for wizard
  const [interfaceName, setInterfaceName] = useState('GigabitEthernet0/1');
  const [ipAddress, setIpAddress] = useState('192.168.1.1');
  const [subnetMask, setSubnetMask] = useState('255.255.255.0');
  const [interfaceState, setInterfaceState] = useState<InterfaceState>('up');

  const [destNetwork, setDestNetwork] = useState('10.0.0.0');
  const [destMask, setDestMask] = useState('255.255.255.0');
  const [nextHop, setNextHop] = useState('192.168.1.254');

  const [pingTarget, setPingTarget] = useState('192.168.1.1');
  const [pingCount, setPingCount] = useState(5);

  const [verificationPreset, setVerificationPreset] = useState<VerificationPreset>('interfaces');
  const [customVerificationCmd, setCustomVerificationCmd] = useState('show version');

  // Template & Command state
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');
  const [templateVariables, setTemplateVariables] = useState<Record<string, string>>({});
  const [variableNames, setVariableNames] = useState<string[]>([]);
  const [rawCommands, setRawCommands] = useState<string>('');
  
  // Action execution state
  const [running, setRunning] = useState(false);
  const [dryRunActive, setDryRunActive] = useState(false);
  const [executionResults, setExecutionResults] = useState<ExecutionResult[]>([]);

  // Fetch initial data
  const fetchData = async () => {
    try {
      const devRes = await fetch('/api/v1/devices');
      if (devRes.ok) {
        const data = await devRes.json();
        setDevices(data);
      }
      
      const tplRes = await fetch('/api/v1/ssh/templates');
      if (tplRes.ok) {
        const data = await tplRes.json();
        setTemplates(data);
      }
      
      const histRes = await fetch('/api/v1/ssh/history');
      if (histRes.ok) {
        const data = await histRes.json();
        setHistory(data);
      }
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Parse variables when template changes
  useEffect(() => {
    if (!selectedTemplateId) {
      setVariableNames([]);
      setTemplateVariables({});
      return;
    }
    
    const tpl = templates.find(t => t.id === parseInt(selectedTemplateId));
    if (tpl) {
      // Find Jinja2 variables matching {{ variable_name }}
      const regex = /\{\{\s*([a-zA-Z0-9_]+)\s*\}\}/g;
      const foundVars: string[] = [];
      let match;
      while ((match = regex.exec(tpl.content)) !== null) {
        if (!foundVars.includes(match[1])) {
          foundVars.push(match[1]);
        }
      }
      setVariableNames(foundVars);
      const initialVars: Record<string, string> = {};
      foundVars.forEach(v => {
        initialVars[v] = '';
      });
      setTemplateVariables(initialVars);
    }
  }, [selectedTemplateId, templates]);
  
  // Auto-detect syntax dialect when selected devices change
  useEffect(() => {
    if (selectedDeviceIds.length > 0) {
      const firstDev = devices.find(d => d.id === selectedDeviceIds[0]);
      if (firstDev) {
        const type = firstDev.device_type.toLowerCase();
        const name = firstDev.name.toLowerCase();
        if (type.includes('juniper') || name.includes('juniper')) {
          setSyntaxDialect('juniper');
        } else if (type.includes('server') || type.includes('linux') || type.includes('ubuntu') || name.includes('linux') || name.includes('server')) {
          setSyntaxDialect('linux');
        } else {
          setSyntaxDialect('cisco');
        }
      }
    }
  }, [selectedDeviceIds, devices]);

  const maskToCidr = (mask: string): number => {
    const parts = mask.split('.');
    let cidr = 0;
    for (const part of parts) {
      const num = parseInt(part, 10);
      if (isNaN(num)) continue;
      cidr += (num.toString(2).match(/1/g) || []).length;
    }
    return cidr;
  };

  const getGeneratedCommands = (): string[] => {
    if (configCategory === 'terminal') {
      return rawCommands.split('\n').map(c => c.trim()).filter(c => c);
    }
    
    if (configCategory === 'template') {
      return [];
    }

    const cmds: string[] = [];
    if (configCategory === 'addressing') {
      if (syntaxDialect === 'cisco') {
        cmds.push(`interface ${interfaceName}`);
        cmds.push(`ip address ${ipAddress} ${subnetMask}`);
        cmds.push(interfaceState === 'up' ? 'no shutdown' : 'shutdown');
      } else if (syntaxDialect === 'juniper') {
        const cidr = maskToCidr(subnetMask);
        cmds.push(`set interfaces ${interfaceName} unit 0 family inet address ${ipAddress}/${cidr}`);
      } else if (syntaxDialect === 'linux') {
        const cidr = maskToCidr(subnetMask);
        cmds.push(`sudo ip addr add ${ipAddress}/${cidr} dev ${interfaceName}`);
        cmds.push(`sudo ip link set ${interfaceName} ${interfaceState}`);
      }
    } else if (configCategory === 'routing') {
      if (syntaxDialect === 'cisco') {
        cmds.push(`ip route ${destNetwork} ${destMask} ${nextHop}`);
      } else if (syntaxDialect === 'juniper') {
        const cidr = maskToCidr(destMask);
        cmds.push(`set routing-options static route ${destNetwork}/${cidr} next-hop ${nextHop}`);
      } else if (syntaxDialect === 'linux') {
        const cidr = maskToCidr(destMask);
        cmds.push(`sudo ip route add ${destNetwork}/${cidr} via ${nextHop}`);
      }
    } else if (configCategory === 'ping') {
      if (syntaxDialect === 'cisco') {
        cmds.push(`ping ${pingTarget} repeat ${pingCount}`);
      } else if (syntaxDialect === 'juniper') {
        cmds.push(`ping ${pingTarget} count ${pingCount}`);
      } else if (syntaxDialect === 'linux') {
        cmds.push(`ping -c ${pingCount} ${pingTarget}`);
      }
    } else if (configCategory === 'verification') {
      if (verificationPreset === 'interfaces') {
        if (syntaxDialect === 'cisco') cmds.push('show ip interface brief');
        else if (syntaxDialect === 'juniper') cmds.push('show interfaces terse');
        else if (syntaxDialect === 'linux') cmds.push('ip address');
      } else if (verificationPreset === 'routing_table') {
        if (syntaxDialect === 'cisco') cmds.push('show ip route');
        else if (syntaxDialect === 'juniper') cmds.push('show route');
        else if (syntaxDialect === 'linux') cmds.push('ip route');
      } else if (verificationPreset === 'running_config') {
        if (syntaxDialect === 'cisco') cmds.push('show running-config');
        else if (syntaxDialect === 'juniper') cmds.push('show configuration');
        else if (syntaxDialect === 'linux') cmds.push('cat /etc/network/interfaces || cat /etc/netplan/*.yaml');
      } else if (verificationPreset === 'ospf') {
        if (syntaxDialect === 'cisco') cmds.push('show ip ospf neighbor');
        else if (syntaxDialect === 'juniper') cmds.push('show ospf neighbor');
      } else if (verificationPreset === 'arp') {
        if (syntaxDialect === 'cisco') cmds.push('show ip arp');
        else if (syntaxDialect === 'juniper') cmds.push('show arp');
        else if (syntaxDialect === 'linux') cmds.push('arp -a');
      } else if (verificationPreset === 'custom') {
        if (customVerificationCmd) {
          cmds.push(customVerificationCmd);
        }
      }
    }

    return cmds;
  };

  const handleDeviceToggle = (id: number) => {
    setSelectedDeviceIds(prev => 
      prev.includes(id) ? prev.filter(dId => dId !== id) : [...prev, id]
    );
  };

  const handleSelectAllDevices = () => {
    const availableIds = devices.filter(device => device.telnet_port).map(device => device.id);
    if (selectedDeviceIds.length === availableIds.length) {
      setSelectedDeviceIds([]);
    } else {
      setSelectedDeviceIds(availableIds);
    }
  };

  const handleVariableChange = (varName: string, val: string) => {
    setTemplateVariables(prev => ({ ...prev, [varName]: val }));
  };

  const executeAction = async (isDryRun: boolean) => {
    if (selectedDeviceIds.length === 0) {
      alert("Veuillez sélectionner au moins un équipement.");
      return;
    }
    
    let commandsToRun: string[];
    
    if (configCategory === 'template') {
      if (!selectedTemplateId) {
        alert("Veuillez sélectionner un template.");
        return;
      }
      // Fetch rendered commands from backend
      try {
        setRunning(true);
        const renderRes = await fetch(`/api/v1/ssh/render-template?template_id=${selectedTemplateId}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(templateVariables)
        });
        if (!renderRes.ok) {
          throw new Error("Erreur de rendu du template");
        }
        const rendered = await renderRes.json();
        commandsToRun = rendered.commands;
      } catch (err) {
        console.error(err);
        alert("Impossible de générer le template.");
        setRunning(false);
        return;
      }
    } else {
      commandsToRun = getGeneratedCommands();
    }

    if (commandsToRun.length === 0) {
      alert("Veuillez saisir des commandes ou remplir le formulaire.");
      setRunning(false);
      return;
    }

    try {
      setRunning(true);
      setDryRunActive(isDryRun);
      setExecutionResults([]);
      
      const res = await fetch('/api/v1/ssh/run-bulk', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          device_ids: selectedDeviceIds,
          commands: commandsToRun,
          is_dry_run: isDryRun
        })
      });

      if (res.ok) {
        const resultsData = await res.json();
        setExecutionResults(resultsData);
        fetchData(); // Refresh history
      } else {
        alert("Erreur lors de l'exécution Telnet.");
      }
    } catch (err) {
      console.error(err);
      alert("Erreur réseau.");
    } finally {
      setRunning(false);
    }
  };

  const getDiffLineClass = (line: string) => {
    if (line.startsWith('+')) return 'text-accentGreen bg-green-950/20';
    if (line.startsWith('-')) return 'text-accentRed bg-red-950/20';
    if (line.startsWith('@@')) return 'text-accentCyan/80 bg-slate-900';
    return 'text-slate-400';
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      {/* Header */}
      <div className="border-b border-borderDark pb-4">
        <h1 className="text-xl font-bold tracking-wider text-white uppercase font-mono flex items-center gap-2">
          <Terminal className="h-5 w-5 text-accentCyan" />
          Configuration Groupée (Telnet GNS3)
        </h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Device Selector & Template/Command Inputs (Left 5 Cols) */}
        <div className="lg:col-span-5 space-y-6">
          
          {/* Device Selector */}
          <div className="bg-darkCard border border-borderDark rounded-lg p-6">
            <div className="flex justify-between items-center mb-4 border-b border-borderDark pb-2">
              <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider">
                1. Cibles de Configuration
              </h2>
              <button 
                onClick={handleSelectAllDevices}
                className="text-[10px] text-accentCyan hover:underline font-mono"
              >
                {selectedDeviceIds.length === devices.filter(device => device.telnet_port).length ? "Désélectionner tout" : "Sélectionner tout"}
              </button>
            </div>
            
            <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1">
              {devices.length === 0 ? (
                <p className="text-slate-500 text-xs font-mono py-4 text-center">Aucun équipement disponible.</p>
              ) : (
                devices.map((device) => (
                  <label 
                    key={device.id} 
                    className={`flex items-center justify-between p-3 rounded border font-mono text-xs select-none transition-colors ${device.telnet_port ? 'cursor-pointer' : 'cursor-not-allowed opacity-50'} ${selectedDeviceIds.includes(device.id) ? 'bg-slate-950/60 border-accentCyan/60 text-white' : 'bg-slate-950/20 border-slate-900 text-slate-400 hover:border-slate-800'}`}
                  >
                    <div className="flex items-center gap-3">
                      <input 
                        type="checkbox" 
                        checked={selectedDeviceIds.includes(device.id)}
                        onChange={() => handleDeviceToggle(device.id)}
                        disabled={!device.telnet_port}
                        className="rounded accent-accentCyan cursor-pointer h-3.5 w-3.5"
                      />
                      <div>
                        <span className="font-semibold">{device.name}</span>
                        <span className="text-[10px] text-slate-500 ml-2">Telnet {device.telnet_host || '—'}:{device.telnet_port || '—'}</span>
                      </div>
                    </div>
                    <span className="text-[10px] text-slate-500 uppercase">{device.device_type}</span>
                  </label>
                ))
              )}
            </div>
          </div>

          {/* Config Template or Custom Command */}
          <div className="bg-darkCard border border-borderDark rounded-lg p-6">
            <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">
              2. Script de configuration
            </h2>
            
            <div className="space-y-4 font-mono text-xs">
              {/* Mode Tabs Grid */}
              <div>
                <label className="block text-[10px] text-slate-500 font-bold uppercase tracking-wider mb-2">
                  Action de Configuration
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {[
                    { id: 'terminal', label: 'Terminal', icon: Terminal },
                    { id: 'addressing', label: 'Adressage', icon: Network },
                    { id: 'routing', label: 'Routage', icon: Route },
                    { id: 'verification', label: 'Vérifier', icon: Eye },
                    { id: 'ping', label: 'Ping', icon: Activity },
                    { id: 'template', label: 'Templates', icon: FileCode }
                  ].map(cat => {
                    const IconComponent = cat.icon;
                    const active = configCategory === cat.id;
                    return (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => {
                          setConfigCategory(cat.id as ConfigCategory);
                          if (cat.id !== 'template') {
                            setSelectedTemplateId('');
                          }
                        }}
                        className={`flex flex-col items-center justify-center p-2 rounded border font-mono text-[9px] font-bold tracking-wider uppercase transition-all gap-1.5 ${active ? 'bg-accentCyan/15 border-accentCyan text-white shadow-[0_0_8px_rgba(34,211,238,0.15)]' : 'bg-slate-950/40 border-slate-900 text-slate-500 hover:border-slate-800 hover:text-slate-300'}`}
                      >
                        <IconComponent className={`h-4.5 w-4.5 ${active ? 'text-accentCyan' : 'text-slate-500'}`} />
                        <span>{cat.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Syntax Dialect Selector (for forms) */}
              {configCategory !== 'terminal' && configCategory !== 'template' && (
                <div>
                  <label className="block text-[10px] text-slate-500 font-bold uppercase tracking-wider mb-1.5">
                    Dialecte de Syntaxe Réseau
                  </label>
                  <select
                    value={syntaxDialect}
                    onChange={(e) => setSyntaxDialect(e.target.value as SyntaxDialect)}
                    className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2.5 rounded text-slate-200 outline-none transition-all text-xs font-mono"
                  >
                    <option value="cisco">Cisco IOS (Standard)</option>
                    <option value="juniper">Juniper Junos</option>
                    <option value="linux">Linux Shell (Server)</option>
                  </select>
                </div>
              )}

              {/* Dynamic Forms based on Category */}
              <div className="bg-slate-950/40 border border-slate-900/60 p-4 rounded">
                {configCategory === 'terminal' && (
                  <div>
                    <label className="block text-[10px] text-slate-400 font-bold mb-2 uppercase">COMMANDES EN LIGNE (Une par ligne)</label>
                    <textarea 
                      value={rawCommands}
                      onChange={(e) => setRawCommands(e.target.value)}
                      placeholder="show running-config&#10;show ip interface brief"
                      rows={6}
                      className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-3 rounded text-slate-200 outline-none font-mono text-xs leading-5"
                    />
                  </div>
                )}

                {configCategory === 'addressing' && (
                  <div className="space-y-3">
                    <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1 flex items-center gap-1.5">
                      <Network className="h-3.5 w-3.5 text-accentCyan" /> Configuration d'Adressage IP
                    </h4>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Nom de l'interface</label>
                      <input
                        type="text"
                        value={interfaceName}
                        onChange={(e) => setInterfaceName(e.target.value)}
                        placeholder="ex: GigabitEthernet0/1 ou ge-0/0/0"
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Adresse IP</label>
                        <input
                          type="text"
                          value={ipAddress}
                          onChange={(e) => setIpAddress(e.target.value)}
                          placeholder="ex: 192.168.1.1"
                          className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                        />
                      </div>
                      <div>
                        <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Masque</label>
                        <input
                          type="text"
                          value={subnetMask}
                          onChange={(e) => setSubnetMask(e.target.value)}
                          placeholder="ex: 255.255.255.0"
                          className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">État de l'interface</label>
                      <select
                        value={interfaceState}
                        onChange={(e) => setInterfaceState(e.target.value as InterfaceState)}
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      >
                        <option value="up">Activer (no shutdown / link up)</option>
                        <option value="down">Désactiver (shutdown / link down)</option>
                      </select>
                    </div>
                  </div>
                )}

                {configCategory === 'routing' && (
                  <div className="space-y-3">
                    <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1 flex items-center gap-1.5">
                      <Route className="h-3.5 w-3.5 text-accentCyan" /> Configuration de Route Statique
                    </h4>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Réseau de Destination</label>
                      <input
                        type="text"
                        value={destNetwork}
                        onChange={(e) => setDestNetwork(e.target.value)}
                        placeholder="ex: 10.0.0.0"
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Masque de sous-réseau</label>
                      <input
                        type="text"
                        value={destMask}
                        onChange={(e) => setDestMask(e.target.value)}
                        placeholder="ex: 255.255.255.0"
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Passerelle (Next Hop)</label>
                      <input
                        type="text"
                        value={nextHop}
                        onChange={(e) => setNextHop(e.target.value)}
                        placeholder="ex: 192.168.1.254"
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                  </div>
                )}

                {configCategory === 'ping' && (
                  <div className="space-y-3">
                    <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1 flex items-center gap-1.5">
                      <Activity className="h-3.5 w-3.5 text-accentCyan" /> Diagnostic de Connectivité (Ping)
                    </h4>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Cible (IP ou Nom d'hôte)</label>
                      <input
                        type="text"
                        value={pingTarget}
                        onChange={(e) => setPingTarget(e.target.value)}
                        placeholder="ex: 8.8.8.8"
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Nombre de paquets</label>
                      <input
                        type="number"
                        value={pingCount}
                        onChange={(e) => setPingCount(parseInt(e.target.value, 10) || 5)}
                        min={1}
                        max={100}
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      />
                    </div>
                  </div>
                )}

                {configCategory === 'verification' && (
                  <div className="space-y-3">
                    <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1 flex items-center gap-1.5">
                      <Eye className="h-3.5 w-3.5 text-accentCyan" /> Commandes de Vérification
                    </h4>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Sélectionner une commande type</label>
                      <select
                        value={verificationPreset}
                        onChange={(e) => setVerificationPreset(e.target.value as VerificationPreset)}
                        className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                      >
                        <option value="interfaces">État des interfaces</option>
                        <option value="routing_table">Table de routage IP</option>
                        <option value="running_config">Configuration en cours (running-config)</option>
                        <option value="ospf">Voisins OSPF</option>
                        <option value="arp">Table ARP</option>
                        <option value="custom">Commande de vérification personnalisée</option>
                      </select>
                    </div>
                    {verificationPreset === 'custom' && (
                      <div>
                        <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Commande Personnalisée</label>
                        <input
                          type="text"
                          value={customVerificationCmd}
                          onChange={(e) => setCustomVerificationCmd(e.target.value)}
                          placeholder="ex: show version"
                          className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs font-mono"
                        />
                      </div>
                    )}
                  </div>
                )}

                {configCategory === 'template' && (
                  <div className="space-y-3">
                    <h4 className="text-[10px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1 flex items-center gap-1.5">
                      <FileCode className="h-3.5 w-3.5 text-accentCyan" /> Templates de Configuration
                    </h4>
                    <div>
                      <label className="block text-[9px] text-slate-500 font-bold uppercase mb-1">Sélection du Template</label>
                      <select 
                        value={selectedTemplateId}
                        onChange={(e) => {
                          setSelectedTemplateId(e.target.value);
                          setRawCommands('');
                        }}
                        className="w-full bg-slate-950 border border-borderDark p-2.5 rounded text-slate-200 outline-none focus:border-accentCyan text-xs font-mono"
                      >
                        <option value="">-- Sélectionner un template --</option>
                        {templates.map(t => (
                          <option key={t.id} value={t.id}>[{t.vendor}] {t.name}</option>
                        ))}
                      </select>
                    </div>

                    {selectedTemplateId && (
                      <div className="space-y-3 bg-slate-950/40 p-3 rounded border border-slate-900/60 mt-2">
                        <h4 className="text-[9px] font-bold text-slate-400 uppercase tracking-wider border-b border-slate-900 pb-1">
                          Variables du template
                        </h4>
                        {variableNames.length === 0 ? (
                          <p className="text-slate-600 text-[10px]">Aucune variable à saisir.</p>
                        ) : (
                          variableNames.map(vName => (
                            <div key={vName}>
                              <label className="block text-slate-400 mb-1 uppercase text-[9px]">{vName.replace(/_/g, ' ')}</label>
                              <input 
                                type="text" 
                                value={templateVariables[vName] || ''}
                                onChange={(e) => handleVariableChange(vName, e.target.value)}
                                placeholder={`Entrez la valeur pour ${vName}`}
                                className="w-full bg-slate-950 border border-borderDark focus:border-accentCyan p-2 rounded text-slate-200 outline-none text-xs"
                              />
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Real-time Generated Commands Preview */}
              {configCategory !== 'template' && (
                <div className="bg-slate-950 border border-slate-900/80 rounded p-3">
                  <div className="flex justify-between items-center mb-1 pb-1 border-b border-slate-900/60">
                    <span className="text-[9px] text-slate-500 font-bold uppercase tracking-wider">
                      Commandes Générées ({syntaxDialect.toUpperCase()})
                    </span>
                    <span className="text-[8px] text-slate-600 font-mono">Dynamique</span>
                  </div>
                  {getGeneratedCommands().length === 0 ? (
                    <p className="text-slate-600 text-[10px] italic font-mono">Aucune commande générée. Remplissez les champs.</p>
                  ) : (
                    <pre className="text-[10px] text-accentCyan/80 font-mono overflow-x-auto whitespace-pre-wrap leading-relaxed max-h-[100px]">
                      {getGeneratedCommands().join('\n')}
                    </pre>
                  )}
                </div>
              )}

              {/* Action Buttons */}
              <div className="grid grid-cols-2 gap-4 pt-2">
                <button 
                  type="button" 
                  disabled={running}
                  onClick={() => executeAction(true)}
                  className="border border-accentCyan text-accentCyan hover:bg-accentCyan/10 p-3 rounded font-bold transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  <Layers className="h-4 w-4" />
                  Visual Diff (Dry)
                </button>
                <button 
                  type="button" 
                  disabled={running}
                  onClick={() => executeAction(false)}
                  className="bg-accentCyan hover:bg-cyan-400 text-slate-950 p-3 rounded font-bold transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  {running ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Envoi...
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4 fill-slate-950" />
                      Appliquer
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Real-time execution logger / visual diff (Right 7 Cols) */}
        <div className="lg:col-span-7 space-y-6">
          <div className="bg-darkCard border border-borderDark rounded-lg p-6 min-h-[480px] flex flex-col">
            <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2 flex justify-between items-center">
              <span>Console d'exécution & Comparatif</span>
              {executionResults.length > 0 && (
                <span className={`text-[10px] px-2 py-0.5 rounded font-mono font-bold ${dryRunActive ? 'bg-cyan-950 text-accentCyan border border-accentCyan/40' : 'bg-green-950 text-accentGreen border border-green-800/80'}`}>
                  {dryRunActive ? "SIMULATION DIFF" : "EXECUTION LIVE"}
                </span>
              )}
            </h2>
            
            <div className="flex-1 bg-slate-950 border border-slate-900 rounded p-4 font-mono text-xs overflow-y-auto max-h-[420px] space-y-4">
              {executionResults.length === 0 ? (
                <div className="h-full flex flex-col items-center justify-center py-24 text-slate-600">
                  <Terminal className="h-10 w-10 text-slate-700 mb-2" />
                  <p>En attente d'une action de configuration...</p>
                </div>
              ) : (
                executionResults.map((res) => (
                  <div key={res.device_id} className="border-b border-slate-900 pb-4 last:border-b-0 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-200">{res.device_name}</span>
                      <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${res.status === 'success' ? 'bg-green-900/60 text-accentGreen border border-green-700' : 'bg-red-950/60 text-accentRed border border-red-900'}`}>
                        {res.status === 'success' ? 'SUCCÈS' : 'ÉCHEC'}
                      </span>
                    </div>
                    
                    {res.error && (
                      <p className="text-accentRed bg-red-950/10 p-2 border border-red-950 rounded text-[10px]">
                        Erreur : {res.error}
                      </p>
                    )}

                    {res.is_dry_run ? (
                      /* Diff Viewer */
                      <pre className="bg-slate-950 p-3 rounded text-[10px] overflow-x-auto leading-5 max-h-[180px] border border-slate-900">
                        {res.output.split('\n').map((line, idx) => (
                          <div key={idx} className={`px-2 py-0.5 rounded ${getDiffLineClass(line)}`}>
                            {line}
                          </div>
                        ))}
                      </pre>
                    ) : (
                      /* Normal Output console */
                      <pre className="bg-slate-950 text-slate-400 p-3 rounded text-[10px] overflow-x-auto leading-5 max-h-[180px] border border-slate-900">
                        {res.output}
                      </pre>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* History log */}
      <div className="bg-darkCard border border-borderDark rounded-lg p-6">
        <h2 className="text-sm font-bold text-white font-mono uppercase tracking-wider mb-4 border-b border-borderDark pb-2">
          Journal des Sessions Telnet
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs border-collapse">
            <thead>
              <tr className="border-b border-borderDark text-slate-400 bg-slate-950/50">
                <th className="p-3">DATE / HEURE</th>
                <th className="p-3">ÉQUIPEMENT</th>
                <th className="p-3">COMMANDES EXÉCUTÉES</th>
                <th className="p-3">RÉSULTAT CONSOLE</th>
                <th className="p-3 text-right">STATUT</th>
              </tr>
            </thead>
            <tbody>
              {history.length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-4 text-center text-slate-500 font-mono">Aucun historique d'exécution.</td>
                </tr>
              ) : (
                history.map((item) => (
                  <tr key={item.id} className="border-b border-borderDark hover:bg-slate-950/10">
                    <td className="p-3 text-slate-500 text-[10px]">
                      {new Date(item.executed_at).toLocaleString('fr-FR')}
                    </td>
                    <td className="p-3 font-bold text-slate-300">{item.device_name}</td>
                    <td className="p-3 text-slate-400 truncate max-w-[200px]" title={item.command}>{item.command}</td>
                    <td className="p-3">
                      <button 
                        onClick={() => alert(`Output console de ${item.device_name} :\n\n${item.error ? 'ERREUR : ' + item.error + '\n\n' : ''}${item.output}`)}
                        className="text-accentCyan hover:underline text-[10px]"
                      >
                        Visualiser le log
                      </button>
                    </td>
                    <td className="p-3 text-right">
                      <span className={`inline-flex items-center gap-1 font-bold rounded text-[10px] ${item.status === 'success' ? 'text-accentGreen' : 'text-accentRed'}`}>
                        {item.status === 'success' ? (
                          <>
                            <CheckCircle className="h-3.5 w-3.5" />
                            SUCCÈS
                          </>
                        ) : (
                          <>
                            <AlertOctagon className="h-3.5 w-3.5" />
                            ÉCHEC
                          </>
                        )}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
