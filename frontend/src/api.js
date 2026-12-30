import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('noc_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401 && !window.location.pathname.startsWith('/login')) {
      localStorage.removeItem('noc_token');
      localStorage.removeItem('noc_user');
      window.location.href = '/login';
    }
    return Promise.reject(err);
  }
);

export const login = (username, password) => api.post('/auth/login', { username, password });
export const getMe = () => api.get('/auth/me');
export const changePassword = (old_password, new_password) => api.put('/auth/change-password', { old_password, new_password });
export const getUsers = () => api.get('/users');
export const createUser = (data) => api.post('/users', data);
export const deleteUser = (id) => api.delete(`/users/${id}`);

export const getOverview = () => api.get('/overview');
export const runPollNow = () => api.post('/poller/run-now');

export const getDevices = () => api.get('/devices');
export const createDevice = (data) => api.post('/devices', data);
export const updateDevice = (id, data) => api.put(`/devices/${id}`, data);
export const deleteDevice = (id) => api.delete(`/devices/${id}`);
export const testDevice = (id) => api.post(`/devices/${id}/test`);
export const probeDeviceResource = (data) => api.post('/devices/probe-resource', data);

export const getOlts = () => api.get('/olts');
export const createOlt = (data) => api.post('/olts', data);
export const updateOlt = (id, data) => api.put(`/olts/${id}`, data);
export const testOltConnection = (data) => api.post('/olts/test-connection', data);
export const scanOlt = (id) => api.post(`/olts/${id}/scan`);
export const getOltOnus = (id) => api.get(`/olts/${id}/onus`);
export const deleteOlt = (id) => api.delete(`/olts/${id}`);

export const diagnoseCustomer = (q) => api.get('/pppoe/diagnose', { params: { q } });
export const proposeKickPppoe = (device_id, username) =>
  api.post('/pppoe/propose-kick', null, { params: { device_id, username } });

export const getIncidents = (status = 'all') => api.get('/incidents', { params: { status } });
export const ackIncident = (id) => api.post(`/incidents/${id}/ack`);
export const resolveIncident = (id) => api.post(`/incidents/${id}/resolve`);

export const getApprovals = (status = 'all') => api.get('/approvals', { params: { status } });
export const decideApproval = (id, decision, decided_by = null) =>
  api.post(`/approvals/${id}/decide`, { decision, decided_by });

export const getRules = () => api.get('/rules');
export const createRule = (data) => api.post('/rules', data);
export const toggleRule = (id) => api.put(`/rules/${id}/toggle`);
export const deleteRule = (id) => api.delete(`/rules/${id}`);

export const getChatHistory = () => api.get('/chat');
export const sendChatMessage = (message) => api.post('/chat', { message });

export const getAuditLogs = () => api.get('/audit-logs');

export const getBackups = () => api.get('/backups');
export const getBackupDetail = (id) => api.get(`/backups/${id}`);
export const runBackupNow = () => api.post('/backups/run-now');
export const backupDevice = (deviceId) => api.post(`/backups/device/${deviceId}`);
export const sendDailyReport = () => api.post('/reports/daily/send');

export const getMonitors = () => api.get('/monitors');
export const getMonitorDetail = (id) => api.get(`/monitors/${id}`);
export const createMonitor = (data) => api.post('/monitors', data);
export const testMonitor = (id) => api.post(`/monitors/${id}/test`);
export const deleteMonitor = (id) => api.delete(`/monitors/${id}`);
export const resetMonitorStats = (id) => api.post(`/monitors/${id}/reset-stats`);
export const runMtr = (data) => api.post('/tools/mtr', data);

export const getSettings = () => api.get('/settings');
export const updateSettings = (data) => api.put('/settings', data);
export const testTelegram = () => api.post('/settings/test-telegram');

export default api;
