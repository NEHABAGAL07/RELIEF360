import { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { IncidentProvider } from './context/IncidentContext';
import { ThemeProvider } from './context/ThemeContext';
import { AppShell } from './components/AppShell';
import { CommandCenterPage } from './pages/CommandCenterPage';
import { Curtain } from './motion/Curtain';

const LandingPage = lazy(() =>
  import('./pages/LandingPage').then((m) => ({ default: m.LandingPage }))
);
const DisasterMappingPage = lazy(() =>
  import('./pages/DisasterMappingPage').then((m) => ({ default: m.DisasterMappingPage }))
);
const ImpactAssessmentPage = lazy(() =>
  import('./pages/ImpactAssessmentPage').then((m) => ({ default: m.ImpactAssessmentPage }))
);
const RescueOperationsPage = lazy(() =>
  import('./pages/RescueOperationsPage').then((m) => ({ default: m.RescueOperationsPage }))
);
const CopilotPage = lazy(() =>
  import('./pages/CopilotPage').then((m) => ({ default: m.CopilotPage }))
);
const WatchPage = lazy(() =>
  import('./pages/WatchPage').then((m) => ({ default: m.WatchPage }))
);
const ReportsPage = lazy(() =>
  import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage }))
);
const PreparednessPage = lazy(() =>
  import('./pages/PreparednessPage').then((m) => ({ default: m.PreparednessPage }))
);
const ExplorePage = lazy(() =>
  import('./pages/ExplorePage').then((m) => ({ default: m.ExplorePage }))
);

function RouteLoadingFallback() {
  return (
    <div className="flex h-full w-full items-center justify-center bg-[var(--bg-canvas)] p-6">
      <div className="r360-skeleton h-8 w-48 rounded-md" />
    </div>
  );
}

export function App() {
  return (
    <ThemeProvider>
      <IncidentProvider>
        <BrowserRouter>
          <Curtain />
          <Routes>
            <Route
              path="/"
              element={
                <Suspense fallback={<RouteLoadingFallback />}>
                  <LandingPage />
                </Suspense>
              }
            />
            <Route element={<AppShell />}>
              <Route path="/command" element={<CommandCenterPage />} />
              <Route path="/mapping" element={<DisasterMappingPage />} />
              <Route path="/impact" element={<ImpactAssessmentPage />} />
              <Route path="/rescue" element={<RescueOperationsPage />} />
              <Route path="/copilot" element={<CopilotPage />} />
              <Route path="/watch" element={<WatchPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/preparedness" element={<PreparednessPage />} />
              <Route path="/explore" element={<ExplorePage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </IncidentProvider>
    </ThemeProvider>
  );
}

export default App;
