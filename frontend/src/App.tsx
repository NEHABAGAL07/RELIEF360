import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { IncidentProvider } from './context/IncidentContext';
import { AppShell } from './components/AppShell';
import { CommandCenterPage } from './pages/CommandCenterPage';
import { AreaStatusPage } from './pages/AreaStatusPage';

export const App: React.FC = () => {
  return (
    <IncidentProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/" element={<CommandCenterPage />} />
            <Route
              path="/mapping"
              element={
                <AreaStatusPage
                  title="Disaster Mapping"
                  phaseLabel="Phases 3 & 8"
                  description="Satellite imagery discovery (Sentinel-1/Sentinel-2 via Copernicus Data Space), AOI drawing, flood extent polygons, and before/after comparison."
                />
              }
            />
            <Route
              path="/impact"
              element={
                <AreaStatusPage
                  title="Impact Assessment"
                  phaseLabel="Phases 4 & 5"
                  description="Pre-event OpenStreetMap infrastructure ingestion, flood intersection exposure for buildings/roads/bridges/settlements, and population exposure where permitted datasets exist."
                />
              }
            />
            <Route
              path="/rescue"
              element={
                <AreaStatusPage
                  title="Rescue Operations"
                  phaseLabel="Phases 6 & 11"
                  description="NetworkX/OSMnx road connectivity graph, isolated settlement detection, primary & alternate rescue routes, explainable priority scoring, teams, missions, and field reports."
                />
              }
            />
            <Route
              path="/copilot"
              element={
                <AreaStatusPage
                  title="RESQ Copilot"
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
            <Route
              path="/explore"
              element={
                <AreaStatusPage
                  title="Explore Disasters"
                  phaseLabel="Phase 7"
                  description="Historical disaster archive and place-name search with geocoding autocomplete, date/hazard filters, map search, and saved incidents."
                />
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </IncidentProvider>
  );
};

export default App;
