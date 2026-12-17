import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { IncidentProvider } from './context/IncidentContext';
import { AppShell } from './components/AppShell';
import { CommandCenterPage } from './pages/CommandCenterPage';
import { DisasterMappingPage } from './pages/DisasterMappingPage';
import { ImpactAssessmentPage } from './pages/ImpactAssessmentPage';
import { RescueOperationsPage } from './pages/RescueOperationsPage';
import { AreaStatusPage } from './pages/AreaStatusPage';
import { ExplorePage } from './pages/ExplorePage';
import { LandingPage } from './pages/LandingPage';
import { Curtain } from './motion/Curtain';

export const App: React.FC = () => {
  return (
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
            <Route
              path="/copilot"
              element={
                <AreaStatusPage
                  title="RELIEF360 Copilot"
                  phaseLabel="Phase 9"
                  description="Disaster-specialized LLM assistant with RAG over curated Indian disaster guidelines and strict tool-first database/GIS queries."
                />
              }
            />
            <Route
              path="/watch"
              element={
                <AreaStatusPage
                  title="Disaster Watch"
                  phaseLabel="Phase 10"
                  description="Official hazard alerts (NDMA SACHET, IMD, CWC, GDACS, USGS) and verified media connectors with deduplication and incident linking."
                />
              }
            />
            <Route
              path="/reports"
              element={
                <AreaStatusPage
                  title="Reports & Intelligence"
                  phaseLabel="Phase 11"
                  description="Government-style situation report preview and PDF export strictly derived from verified backend records."
                />
              }
            />
            <Route
              path="/preparedness"
              element={
                <AreaStatusPage
                  title="Preparedness"
                  phaseLabel="Phase 12"
                  description="Pre-disaster terrain susceptibility (Copernicus DEM), critical infrastructure vulnerability, and evacuation planning support."
                />
              }
            />
            <Route path="/explore" element={<ExplorePage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </IncidentProvider>
  );
};

export default App;
