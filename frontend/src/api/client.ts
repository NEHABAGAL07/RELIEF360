import { commandCenterApi } from './commandCenterApi';
import { copilotV1Api } from './copilotV1Api';
import { API_BASE, ApiError } from './http';
import { incidentsApi } from './incidentsApi';
import { operationsAndSatelliteApi } from './operationsAndSatelliteApi';

export { API_BASE, ApiError };

export const apiClient = {
  ...incidentsApi,
  ...commandCenterApi,
  ...operationsAndSatelliteApi,
  ...copilotV1Api,
};
