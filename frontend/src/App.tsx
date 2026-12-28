import { Navigate, Route, Routes } from "react-router";
import AuthGate from "./components/AuthGate";
import MeshBackground from "./components/visual/MeshBackground";
import AuthPage from "./pages/AuthPage";
import HomePage from "./pages/HomePage";
import LandingPage from "./pages/LandingPage";

export default function App() {
  return (
    <>
      {/* Outside <Routes>, so it is never remounted when the page changes. */}
      <MeshBackground />
      <div className="relative z-10">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route element={<AuthGate signedIn />}>
            <Route path="/dashboard" element={<HomePage />} />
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
