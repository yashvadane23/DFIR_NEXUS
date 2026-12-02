import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ParticleBackground } from "./components/ParticleBackground";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import { AppShell } from "./layouts/AppShell";
import { AuthPage } from "./pages/AuthPage";
import { BulkProcessingPage } from "./pages/BulkProcessingPage";
import { CasesPage } from "./pages/CasesPage";
import { CategorizationPage } from "./pages/CategorizationPage";
import { CertificatesPage } from "./pages/CertificatesPage";
import { ChainOfCustodyPage } from "./pages/ChainOfCustodyPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EvidenceManagerPage } from "./pages/EvidenceManagerPage";
import { ForensicToolsPage } from "./pages/ForensicToolsPage";
import { HashVerificationPage } from "./pages/HashVerificationPage";
import { LearningPage } from "./pages/LearningPage";
import { MetadataPage } from "./pages/MetadataPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TimelinePage } from "./pages/TimelinePage";
import { UsersPage } from "./pages/UsersPage";

const AppRoutes: React.FC = () => {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="relative z-10 min-h-screen flex items-center justify-center text-sm text-[#B59CA6]">
        Initializing DFIR-NEXUS Security Context...
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/cases" element={<CasesPage />} />
        <Route path="/bulk" element={<BulkProcessingPage />} />
        <Route path="/evidence" element={<EvidenceManagerPage />} />
        <Route path="/categorization" element={<CategorizationPage />} />
        <Route path="/metadata" element={<MetadataPage />} />
        <Route path="/hashing" element={<HashVerificationPage />} />
        <Route path="/timeline" element={<TimelinePage />} />
        <Route path="/custody" element={<ChainOfCustodyPage />} />
        <Route path="/tools" element={<ForensicToolsPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/certificates" element={<CertificatesPage />} />
        <Route path="/learning" element={<LearningPage />} />
        <Route path="/monitoring" element={<MonitoringPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/users" element={<UsersPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <div className="relative min-h-screen bg-[#09090B]">
          <ParticleBackground />
          <AppRoutes />
        </div>
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
