import React, { useState, useEffect } from 'react';
import { NavLink, Outlet, Navigate, useNavigate } from 'react-router-dom';
import {
  Bot,
  Activity,
  Server,
  MessageSquareCode,
  ShieldCheck,
  Workflow,
  Settings,
  Radio,
  LogOut,
  HardDriveDownload,
  Wifi,
} from 'lucide-react';
import { getOverview } from '../api';

export default function AppLayout() {
  const navigate = useNavigate();
  const token = localStorage.getItem('noc_token');
  const userStr = localStorage.getItem('noc_user');
  const currentUser = userStr ? JSON.parse(userStr) : { username: 'admin', full_name: 'Admin NOC', role: 'admin' };

  const [pendingCount, setPendingCount] = useState(0);
  const [fleetStats, setFleetStats] = useState({ online: 0, total: 0 });

  const refreshBadge = async () => {
    try {
      const res = await getOverview();
      setPendingCount(res.data?.pending_approvals_count || 0);
      setFleetStats({
        online: res.data?.online_routers || 0,
        total: res.data?.total_routers || 0,
      });
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (!token) return;
    refreshBadge();
    const timer = setInterval(refreshBadge, 10000);
    return () => clearInterval(timer);
  }, [token]);

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  const handleLogout = () => {
    localStorage.removeItem('noc_token');
    localStorage.removeItem('noc_user');
    navigate('/login', { replace: true });
  };

  const navItems = [
    { name: 'Command Center', path: '/', icon: Activity },
    { name: 'Devices', path: '/devices', icon: Server, badge: fleetStats.total > 0 ? fleetStats.total : null },
    { name: 'OLT & ONU', path: '/olts', icon: Radio },
    { name: 'Ping & Uptime', path: '/monitors', icon: Wifi },
    { name: 'Karyawan AI Chat', path: '/chat', icon: MessageSquareCode },
    { name: 'Approval & Audit', path: '/approvals', icon: ShieldCheck, badge: pendingCount > 0 ? pendingCount : null, badgeAmber: true },
    { name: 'Rule Engine', path: '/rules', icon: Workflow },
    { name: 'Backup & Drift', path: '/backups', icon: HardDriveDownload },
    ...(currentUser.role === 'admin' ? [{ name: 'Settings & Bot', path: '/settings', icon: Settings }] : []),
  ];

  return (
    <div className="flex h-screen w-screen bg-slate-950 text-slate-100 overflow-hidden">
      <aside className="w-64 min-w-[16rem] bg-slate-900/80 border-r border-slate-800 p-5 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3 px-2 py-2 mb-7">
            <div className="w-10 h-10 rounded-2xl bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-600/30">
              <Bot className="w-6 h-6 text-white" />
            </div>
            <div>
              <h1 className="text-sm font-extrabold tracking-tight text-white">NOC AI</h1>
              <p className="text-[11px] font-semibold text-indigo-400">Standalone v1</p>
            </div>
          </div>

          <nav className="space-y-1.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === '/'}
                  className={({ isActive }) =>
                    `flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-xs font-semibold transition-all ${
                      isActive
                        ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/20'
                        : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100'
                    }`
                  }
                >
                  <div className="flex items-center gap-3">
                    <Icon className="w-4 h-4" />
                    <span>{item.name}</span>
                  </div>
                  {item.badge && (
                    <span className={`px-2 py-0.5 text-[10px] rounded-full font-extrabold ${
                      item.badgeAmber ? 'bg-amber-500 text-slate-950' : 'bg-slate-800 text-slate-200'
                    }`}>
                      {item.badge}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </nav>
        </div>

        <div className="space-y-2.5">
          <div className="p-3 rounded-2xl bg-slate-950/70 border border-slate-800 text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 font-medium">Mode Mandiri</span>
              <span className="inline-flex items-center gap-1.5 font-bold text-emerald-400">
                <Radio className="w-3.5 h-3.5" />
                {fleetStats.online}/{fleetStats.total} Online
              </span>
            </div>
          </div>

          <div className="p-3 rounded-2xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
            <div className="truncate">
              <p className="text-xs font-bold text-white truncate">{currentUser.full_name}</p>
              <p className="text-[10px] uppercase font-semibold text-indigo-400">{currentUser.role}</p>
            </div>
            <button
              onClick={handleLogout}
              title="Keluar"
              className="p-2 rounded-xl bg-slate-800 hover:bg-red-500/20 text-slate-400 hover:text-red-400 transition-colors"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 h-full overflow-y-auto p-6">
        <Outlet context={{ refreshBadge }} />
      </main>
    </div>
  );
}
