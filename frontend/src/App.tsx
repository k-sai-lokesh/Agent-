import { lazy } from "react";
import { Navigate, Route, Routes } from "react-router";
import AuthGate from "./components/AuthGate";
import MeshBackground from "./components/visual/MeshBackground";
import AppLayout from "./layouts/AppLayout";
import AuthPage from "./pages/AuthPage";
import HomePage from "./pages/HomePage";
import LandingPage from "./pages/LandingPage";

// Loaded only when first opened, which keeps the first page small.
const DatasetsPage = lazy(() => import("./pages/DatasetsPage"));
const AnalyzePage = lazy(() => import("./pages/AnalyzePage"));
const AskPage = lazy(() => import("./pages/AskPage"));
const PredictPage = lazy(() => import("./pages/PredictPage"));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage"));
const AgentsPage = lazy(() => import("./pages/AgentsPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));

export default function App() {
  return (
    <>
      {/* Outside <Routes>, so it is never remounted when the page changes. */}
      <MeshBackground />
      <div className="relative z-10">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route element={<AuthGate signedIn />}>
            <Route element={<AppLayout />}>
              <Route path="/dashboard" element={<HomePage />} />
              <Route path="/datasets/:datasetId?" element={<DatasetsPage />} />
              <Route path="/ask/:datasetId?" element={<AskPage />} />
              <Route path="/analyze/:datasetId?" element={<AnalyzePage />} />
              <Route path="/predict/:datasetId?" element={<PredictPage />} />
              <Route path="/documents" element={<DocumentsPage />} />
              <Route path="/reports/:reportId?" element={<ReportsPage />} />
              <Route path="/agents" element={<AgentsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>
          </Route>
          <Route element={<AuthGate signedIn={false} />}>
            {/* Keys give each page its own form state. */}
            <Route path="/login" element={<AuthPage key="login" mode="login" />} />
            <Route path="/register" element={<AuthPage key="register" mode="register" />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </>
  );
}
