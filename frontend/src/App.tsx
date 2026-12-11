import { useState } from 'react'
import {
  LayoutDashboard, Monitor, AlertTriangle,
  TrendingUp, Brain, Server, ChevronLeft, ChevronRight
} from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Inventory from './pages/Inventory'
import Scans from './pages/Scans'
import SSHConfig from './pages/SSHConfig'
import Reports from './pages/Reports'
import Anomalies from './pages/Anomalies'
import Predictions from './pages/Predictions'

import './App.css'



const navItems = [
  { id: 'dashboard', label: 'Tableau de bord', icon: LayoutDashboard },
  { id: 'inventory', label: 'Inventaire', icon: Server },
  { id: 'supervision', label: 'Supervision', icon: Monitor },
  { id: 'anomalies', label: 'Anomalies', icon: AlertTriangle },
  { id: 'predictions', label: 'Prédictions', icon: TrendingUp },
  { id: 'models', label: 'Configuration', icon: Brain },
  { id: 'reports', label: 'Reports', icon: LayoutDashboard },
]


function App() {
  const [activeTab, setActiveTab] = useState('dashboard')

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  return (
    <div className="flex h-screen overflow-hidden bg-darkBg text-slate-200">
      {/* Sidebar */}
      <aside className={`flex flex-col border-r border-borderDark bg-darkSidebar transition-all duration-300 ${sidebarCollapsed ? 'w-16' : 'w-56'}`}>
        {/* Logo */}
        <div className="flex items-center h-14 px-4 border-b border-borderDark">
          <div className="flex items-center gap-2 min-w-0">
            <div className="h-7 w-7 rounded-lg bg-gradient-to-br from-accentCyan to-accentGreen flex items-center justify-center shrink-0">
              <Server className="h-4 w-4 text-darkBg" />
            </div>
            {!sidebarCollapsed && <span className="text-sm font-bold text-white tracking-wider truncate">NetAutoML</span>}
          </div>
        </div>

        {/* Nav Items */}
        <nav className="flex-1 py-4 space-y-1 px-2">
          {navItems.map(item => {
            const Icon = item.icon
            const isActive = activeTab === item.id
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200 ${
                  isActive
                    ? 'bg-accentCyan/10 text-accentCyan border border-accentCyan/30'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-white/5 border border-transparent'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!sidebarCollapsed && (
                  <span className="truncate">{item.label}</span>
                )}
              </button>
            )
          })}
        </nav>

        {/* Bottom Status */}
        <div className="p-3 border-t border-borderDark">
          <div className="flex items-center gap-2 px-1">
            <span className="h-2 w-2 rounded-full bg-accentGreen animate-pulse shrink-0"></span>
            {!sidebarCollapsed && <span className="text-[10px] font-bold text-accentGreen tracking-wider">OPÉRATIONNEL</span>}
          </div>
        </div>

        {/* Collapse Toggle */}
        <button
          onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
          className="p-2 text-slate-500 hover:text-slate-300 border-t border-borderDark transition-colors flex justify-center"
        >
          {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </aside>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto p-6">
        {activeTab === 'dashboard' && <Dashboard />}
        {activeTab === 'inventory' && <Inventory />}

        {activeTab === 'supervision' && <Scans />}
        {activeTab === 'anomalies' && <Anomalies />}
        {activeTab === 'predictions' && <Predictions />}

        {activeTab === 'models' && <SSHConfig />}
        {activeTab === 'reports' && <Reports />}

        {activeTab !== 'dashboard' && activeTab !== 'inventory' && activeTab !== 'supervision' && activeTab !== 'anomalies' && activeTab !== 'predictions' && activeTab !== 'models' && activeTab !== 'reports' && (

          <div className="flex h-[60vh] items-center justify-center text-slate-500">
            <p className="text-lg font-mono">{navItems.find(n => n.id === activeTab)?.label} — en construction</p>
          </div>
        )}

      </main>
    </div>
  )
}

export default App
