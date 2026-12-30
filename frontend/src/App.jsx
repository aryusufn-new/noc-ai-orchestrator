import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from './layouts/AppLayout';
import Login from './pages/Login';
import CommandCenter from './pages/CommandCenter';
import Devices from './pages/Devices';
import Olts from './pages/Olts';
import Monitors from './pages/Monitors';
import AiChat from './pages/AiChat';
import Approvals from './pages/Approvals';
import Rules from './pages/Rules';
import Backups from './pages/Backups';
import Settings from './pages/Settings';

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<AppLayout />}>
          <Route index element={<CommandCenter />} />
          <Route path="devices" element={<Devices />} />
          <Route path="olts" element={<Olts />} />
          <Route path="monitors" element={<Monitors />} />
          <Route path="chat" element={<AiChat />} />
          <Route path="approvals" element={<Approvals />} />
          <Route path="rules" element={<Rules />} />
          <Route path="backups" element={<Backups />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
