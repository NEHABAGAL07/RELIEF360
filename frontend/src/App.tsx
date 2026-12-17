import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { IncidentProvider } from './context/IncidentContext';
import { ThemeProvider } from './context/ThemeContext';
import { AppShell } from './components/AppShell';
import { CommandCenterPage } from './pages/CommandCenterPage';
import { DisasterMappingPage } from './pages/DisasterMappingPage';
import { ImpactAssessmentPage } from './pages/ImpactAssessmentPage';
import { RescueOperationsPage } from './pages/RescueOperationsPage';
import { CopilotPage } from './pages/CopilotPage';
import { WatchPage } from './pages/WatchPage';
import { ReportsPage } from './pages/ReportsPage';
import { PreparednessPage } from './pages/PreparednessPage';
import { ExplorePage } from './pages/ExplorePage';
import { LandingPage } from './pages/LandingPage';
import { Curtain } from './motion/Curtain';

export function App() {
  return (
    <ThemeProvider>
      <IncidentProvider>
        <BrowserRouter>
          <Curtain />
          <Routes>
            <Route path="/" element={<LandingPage />} />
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
