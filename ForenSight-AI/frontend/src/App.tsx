import React, { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ToastProvider } from "./components/ToastContext";
import { UploadEvidenceModal } from "./components/UploadEvidenceModal";
import { AppLayout } from "./layouts/AppLayout";
import { DashboardPage } from "./pages/DashboardPage";
import { EvidenceVaultPage } from "./pages/EvidenceVaultPage";
import { AnalysisWorkspacePage } from "./pages/AnalysisWorkspacePage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { api } from "./services/api";
import type { HealthResponse } from "./types";

export const App: React.FC = () => {
  const [uploadOpen, setUploadOpen] = useState(false);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [backendOnline, setBackendOnline] = useState(false);

  const checkHealth = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route
            element={
              <AppLayout
                onOpenUpload={() => setUploadOpen(true)}
                health={health}
                backendOnline={backendOnline}
                onRefreshHealth={checkHealth}
              />
            }
          >
            <Route
              path="/"
              element={
                <DashboardPage
                  onOpenUpload={() => setUploadOpen(true)}
                  refreshSignal={refreshSignal}
                />
              }
            />
            <Route
              path="/vault"
              element={
                <EvidenceVaultPage
                  onOpenUpload={() => setUploadOpen(true)}
                  refreshSignal={refreshSignal}
                />
              }
            />
            <Route
              path="/workspace"
              element={<AnalysisWorkspacePage refreshSignal={refreshSignal} />}
            />
            <Route
              path="/audit-logs"
              element={<AuditLogsPage refreshSignal={refreshSignal} />}
            />
            <Route
              path="/reports"
              element={<ReportsPage refreshSignal={refreshSignal} />}
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>

        <UploadEvidenceModal
          open={uploadOpen}
          onClose={() => setUploadOpen(false)}
          defaultInvestigator={health?.investigator || "Dr. Elena Vance"}
          onUploaded={() => setRefreshSignal((s) => s + 1)}
        />
      </BrowserRouter>
    </ToastProvider>
  );
};

export default App;
