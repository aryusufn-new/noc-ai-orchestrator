import React, { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Plus, Server, Pencil, Trash2, RefreshCw } from 'lucide-react';
import { getDevices, deleteDevice, testDevice } from '../api';
import RouterModal from '../components/RouterModal';

export default function Devices() {
  const { refreshBadge } = useOutletContext() || {};
  const [devices, setDevices] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [testingId, setTestingId] = useState(null);

  const loadDevices = async () => {
    const res = await getDevices();
    setDevices(res.data?.devices || []);
    if (refreshBadge) refreshBadge();
  };

  useEffect(() => {
    loadDevices();
  }, []);

  const handleTest = async (id) => {
    setTestingId(id);
    try {
      await testDevice(id);
      await loadDevices();
    } finally {
      setTestingId(null);
    }
  };

  const handleDelete = async (id, name) => {
    if (window.confirm(`Hapus router "${name}"?`)) {
      await deleteDevice(id);
      loadDevices();
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Devices (Armada MikroTik)</h1>
          <p className="text-xs text-slate-400">Kelola router langsung di NOC AI Orchestrator — {devices.length} router</p>
        </div>

        <button
          onClick={() => { setEditing(null); setModalOpen(true); }}
          className="px-4 py-2.5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/20"
        >
          <Plus className="w-4 h-4" />
          <span>Tambah Router</span>
        </button>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 bg-slate-950/50">
                <th className="py-3.5 px-5">Router / Model</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">IP Manajemen</th>
                <th className="py-3.5 px-4">CPU / RAM</th>
                <th className="py-3.5 px-4">RouterOS</th>
                <th className="py-3.5 px-4">Uptime</th>
                <th className="py-3.5 px-5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {devices.map((d) => {
                const isOnline = (d.status || '').toLowerCase() === 'online';
                return (
                  <tr key={d.id} className="hover:bg-slate-800/40">
                    <td className="py-4 px-5">
                      <div className="flex items-center gap-3">
                        <div className="w-9 h-9 rounded-xl bg-slate-800 flex items-center justify-center text-indigo-400">
                          <Server className="w-4 h-4" />
                        </div>
                        <div>
                          <p className="font-bold text-white">{d.name}</p>
                          <p className="text-[11px] text-slate-400">{d.model} • {d.group_name}</p>
                        </div>
                      </div>
                    </td>
                    <td className="py-4 px-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                        isOnline ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' : 'bg-red-500/15 text-red-300 border border-red-500/30'
                      }`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${isOnline ? 'bg-emerald-400' : 'bg-red-400'}`} />
                        {isOnline ? 'Online' : 'Offline'}
                      </span>
                    </td>
                    <td className="py-4 px-4 font-mono text-slate-300">{d.host}:{d.api_port}</td>
                    <td className="py-4 px-4 text-slate-300">
                      CPU <span className="font-bold text-white">{d.cpu_usage}%</span> • RAM <span className="font-bold text-white">{d.memory_usage}%</span>
                    </td>
                    <td className="py-4 px-4 text-slate-300">{d.routeros_version}</td>
                    <td className="py-4 px-4 text-slate-400">{d.uptime}</td>
                    <td className="py-4 px-5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleTest(d.id)}
                          disabled={testingId === d.id}
                          title="Sync Resource & Test"
                          className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-emerald-300"
                        >
                          <RefreshCw className={`w-3.5 h-3.5 ${testingId === d.id ? 'animate-spin' : ''}`} />
                        </button>
                        <button
                          onClick={() => { setEditing(d); setModalOpen(true); }}
                          title="Edit Router"
                          className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleDelete(d.id, d.name)}
                          title="Hapus Router"
                          className="p-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {devices.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-500">
                    Belum ada router. Klik <strong className="text-indigo-400">+ Tambah Router</strong> untuk mulai memantau.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <RouterModal
        isOpen={modalOpen}
        initialDevice={editing}
        onClose={() => { setModalOpen(false); setEditing(null); }}
        onSuccess={() => { setModalOpen(false); setEditing(null); loadDevices(); }}
      />
    </div>
  );
}

