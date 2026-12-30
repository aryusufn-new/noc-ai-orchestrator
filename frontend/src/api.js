import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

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

export const getIncidents = (status = 'all') => api.get('/incidents', { params: { status } });
export const ackIncident = (id) => api.post(`/incidents/${id}/ack`);
export const resolveIncident = (id) => api.post(`/incidents/${id}/resolve`);

export const getApprovals = (status = 'all') => api.get('/approvals', { params: { status } });
export const decideApproval = (id, decision, decided_by = 'Admin NOC') =>
  api.post(`/approvals/${id}/decide`, { decision, decided_by });

export const getRules = () => api.get('/rules');
export const createRule = (data) => api.post('/rules', data);
export const toggleRule = (id) => api.put(`/rules/${id}/toggle`);
export const deleteRule = (id) => api.delete(`/rules/${id}`);

export const getChatHistory = () => api.get('/chat');
export const sendChatMessage = (message) => api.post('/chat', { message });

export const getAuditLogs = () => api.get('/audit-logs');

export const getSettings = () => api.get('/settings');
export const updateSettings = (data) => api.put('/settings', data);
export const testTelegram = () => api.post('/settings/test-telegram');

export default api;
