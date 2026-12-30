import React, { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Plus, Radio, Trash2, RefreshCw, Search, Pencil } from 'lucide-react';
import { getOlts, createOlt, updateOlt, testOltConnection, scanOlt, getOltOnus, deleteOlt } from '../api';

export default function Olts() {
  const { refreshBadge } = useOutletContext() || {};
  const [olts, setOlts] = useState([]);
  const [selectedOlt, setSelectedOlt] = useState(null);
  const [onus, setOnus] = useState([]);
  const [searchOnu, setSearchOnu] = useState('');
  const [scanningId, setScanningId] = useState(null);
  const [showAdd, setShowAdd] = useState(false);
  const [editingOlt, setEditingOlt] = useState(null);

  const [form, setForm] = useState({
    name: '',
    vendor: 'hioso',
    host: '',
    snmp_port: 161,
    snmp_community: 'public',
  });
  const [testMsg, setTestMsg] = useState(null);
  const [saving, setSaving] = useState(false);

  const loadOlts = async () => {
    const res = await getOlts();
    const list = res.data?.olts || [];
    setOlts(list);
    if (list.length > 0 && !selectedOlt) {
      loadOnus(list[0]);
    }
    if (refreshBadge) refreshBadge();
  };

  const loadOnus = async (olt) => {
    setSelectedOlt(olt);
    const res = await getOltOnus(olt.id);
    setOnus(res.data?.onus || []);
  };

  useEffect(() => {
    loadOlts();
  }, []);

  const handleTest = async () => {
    setTestMsg(null);
    const res = await testOltConnection({
      host: form.host,
      snmp_port: Number(form.snmp_port),
      snmp_community: form.snmp_community,
    });
    setTestMsg(res.data);
  };

  const openAddForm = () => {
    setEditingOlt(null);
    setForm({ name: '', vendor: 'hioso', host: '', snmp_port: 161, snmp_community: 'public' });
    setTestMsg(null);
    setShowAdd(true);
  };

  const openEditForm = (olt) => {
    setEditingOlt(olt);
    setForm({
      name: olt.name || '',
      vendor: olt.vendor || 'hioso',
      host: olt.host || '',
      snmp_port: olt.snmp_port || 161,
      snmp_community: olt.snmp_community || 'public',
    });
    setTestMsg(null);
    setShowAdd(true);
  };

  const handleSubmitForm = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form, snmp_port: Number(form.snmp_port) };
      const res = editingOlt
        ? await updateOlt(editingOlt.id, payload)
        : await createOlt(payload);
      setShowAdd(false);
      setEditingOlt(null);
      setForm({ name: '', vendor: 'hioso', host: '', snmp_port: 161, snmp_community: 'public' });
      setTestMsg(null);
      await loadOlts();
      if (res.data) loadOnus(res.data);
    } finally {
      setSaving(false);
    }
  };

  const handleScan = async (olt) => {
    setScanningId(olt.id);
    try {
      const res = await scanOlt(olt.id);
      await loadOlts();
      if (selectedOlt?.id === olt.id) {
        setOnus(res.data?.onus || []);
      }
    } finally {
      setScanningId(null);
    }
  };

  const handleDelete = async (olt) => {
    if (window.confirm(`Hapus OLT "${olt.name}"?`)) {
      await deleteOlt(olt.id);
      if (selectedOlt?.id === olt.id) {
        setSelectedOlt(null);
        setOnus([]);
      }
      loadOlts();
    }
  };

  const filteredOnus = onus.filter((o) =>
    (o.sn || '').toLowerCase().includes(searchOnu.toLowerCase()) ||
    (o.name || '').toLowerCase().includes(searchOnu.toLowerCase()) ||
    (o.pon_port || '').toLowerCase().includes(searchOnu.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">OLT & ONU Monitoring (SNMP)</h1>
          <p className="text-xs text-slate-400">Pantau OLT HIOSO, C-Data, VSOL, HSGQ, & redaman optik ONU otomatis</p>
        </div>

        <button
          onClick={() => (showAdd ? setShowAdd(false) : openAddForm())}
          className="px-4 py-2.5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/20"
        >
          <Plus className="w-4 h-4" />
          <span>Tambah OLT</span>
        </button>
      </div>

      {showAdd && (
        <form onSubmit={handleSubmitForm} className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-4">
          <h2 className="text-sm font-bold text-white">
            {editingOlt ? `Edit OLT: ${editingOlt.name}` : 'Tambah OLT Baru'}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Nama OLT *</label>
              <input
                type="text"
                required
                placeholder="mis. OLT-HIOSO-01"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">Vendor</label>
              <select
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.vendor}
                onChange={(e) => setForm({ ...form, vendor: e.target.value })}
              >
                <option value="hioso">HIOSO (EPON/GPON)</option>
                <option value="cdata">C-Data (GPON/EPON)</option>
                <option value="vsol">VSOL</option>
                <option value="hsgq">HSGQ</option>
                <option value="generic">Generic / ZTE / Huawei</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">IP OLT *</label>
              <input
                type="text"
                required
                placeholder="mis. 172.16.10.2"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.host}
                onChange={(e) => setForm({ ...form, host: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">SNMP Port</label>
              <input
                type="number"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.snmp_port}
                onChange={(e) => setForm({ ...form, snmp_port: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 mb-1">SNMP Community</label>
              <input
                type="text"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.snmp_community}
                onChange={(e) => setForm({ ...form, snmp_community: e.target.value })}
              />
            </div>
          </div>

          {testMsg && (
            <div className={`p-3 rounded-xl text-xs border ${
              testMsg.reachable ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300' : 'bg-red-500/10 border-red-500/30 text-red-300'
            }`}>
              {testMsg.details || (testMsg.reachable ? 'SNMP Terhubung!' : 'SNMP tidak merespons')}
            </div>
          )}

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={handleTest}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-emerald-300"
            >
              Tes SNMP v2c
            </button>
            <div className="flex items-center gap-2">
              <button type="button" onClick={() => { setShowAdd(false); setEditingOlt(null); }} className="px-4 py-2 text-xs text-slate-400">
                Batal
              </button>
              <button type="submit" disabled={saving} className="px-5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold">
                {saving ? 'Menyimpan & Scan...' : (editingOlt ? 'Simpan Perubahan' : 'Simpan & Scan ONU')}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* OLT Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {olts.map((olt) => {
          const isOnline = (olt.status || '').toLowerCase() === 'online';
          const isSelected = selectedOlt?.id === olt.id;
          return (
            <div
              key={olt.id}
              onClick={() => loadOnus(olt)}
              className={`p-5 rounded-3xl border cursor-pointer transition-all space-y-3 ${
                isSelected ? 'bg-slate-900 border-indigo-500 shadow-lg shadow-indigo-500/10' : 'bg-slate-900/70 border-slate-800 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <Radio className={`w-4 h-4 ${isOnline ? 'text-emerald-400' : 'text-red-400'}`} />
                  <div>
                    <h3 className="text-sm font-bold text-white">{olt.name}</h3>
                    <p className="text-[11px] text-slate-400 font-mono">{olt.vendor.toUpperCase()} • {olt.host}</p>
                  </div>
                </div>
                <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase ${
                  isOnline ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'
                }`}>
                  {isOnline ? 'Online' : 'Offline'}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 p-2.5 rounded-2xl text-xs">
                <div>
                  <p className="text-[10px] text-slate-500">Total ONU</p>
                  <p className="font-bold text-white">{olt.total_onus}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500">Online</p>
                  <p className="font-bold text-emerald-400">{olt.online_onus}</p>
                </div>
                <div>
                  <p className="text-[10px] text-slate-500">RX Lemah</p>
                  <p className="font-bold text-amber-400">{olt.low_rx_onus}</p>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-1" onClick={(e) => e.stopPropagation()}>
                <button
                  onClick={() => handleScan(olt)}
                  disabled={scanningId === olt.id}
                  className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-emerald-300 flex items-center gap-1.5"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${scanningId === olt.id ? 'animate-spin' : ''}`} />
                  <span>Scan ONU</span>
                </button>
                <button
                  onClick={() => openEditForm(olt)}
                  title="Edit OLT"
                  className="p-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200"
                >
                  <Pencil className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => handleDelete(olt)}
                  title="Hapus OLT"
                  className="p-1.5 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* ONU Table */}
      {selectedOlt && (
        <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden">
          <div className="p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-bold text-white">Daftar ONU — {selectedOlt.name} ({filteredOnus.length})</h2>
            <div className="relative w-64">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Cari SN, nama, atau PON..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl pl-8 pr-3 py-1.5 text-xs text-white"
                value={searchOnu}
                onChange={(e) => setSearchOnu(e.target.value)}
              />
            </div>
          </div>
          <div className="overflow-x-auto max-h-[420px]">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-950 text-slate-400">
                <tr>
                  <th className="py-3 px-4">PON / ID</th>
                  <th className="py-3 px-4">Nama / Deskripsi</th>
                  <th className="py-3 px-4">SN / MAC</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">RX Power</th>
                  <th className="py-3 px-4">TX Power</th>
                  <th className="py-3 px-4">Jarak</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {filteredOnus.map((o) => {
                  const st = (o.status || '').toLowerCase();
                  const isUp = st === 'online' || st === 'normal' || st === 'warning' || st === 'critical';
                  const rx = o.rx_power;
                  const rxBad = rx !== null && rx !== undefined && Number(rx) < -27;
                  return (
                    <tr key={o.id} className="hover:bg-slate-800/40">
                      <td className="py-3 px-4 font-mono text-slate-300">{o.pon_port}:{o.onu_id}</td>
                      <td className="py-3 px-4 font-semibold text-white">{o.name || '-'}</td>
                      <td className="py-3 px-4 font-mono text-slate-300">{o.sn || '-'}</td>
                      <td className="py-3 px-4">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                          st === 'normal' || st === 'online'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : st === 'warning'
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-red-500/20 text-red-300'
                        }`}>
                          {st === 'normal' ? 'Online' : o.status}
                        </span>
                      </td>
                      <td className={`py-3 px-4 font-mono font-bold ${rxBad ? 'text-red-400' : 'text-emerald-400'}`}>
                        {rx !== null && rx !== undefined ? `${rx} dBm` : '-'}
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-400">
                        {o.tx_power !== null && o.tx_power !== undefined ? `${o.tx_power} dBm` : '-'}
                      </td>
                      <td className="py-3 px-4 text-slate-400">
                        {o.distance !== null && o.distance !== undefined ? (Number(o.distance) >= 1000 ? `${(Number(o.distance) / 1000).toFixed(2)} km` : `${o.distance} m`) : '-'}
                      </td>
                    </tr>
                  );
                })}
                {filteredOnus.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-slate-500">Belum ada data ONU. Klik Scan ONU.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

