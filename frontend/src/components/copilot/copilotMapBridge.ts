import type { CopilotMapAction, CopilotMapBounds } from './copilotTypes';

type ActionListener = (action: CopilotMapAction) => void;

interface ViewportSnapshot {
  map_bounds: CopilotMapBounds | null;
  active_layers: string[];
}

const listeners = new Set<ActionListener>();
let currentViewport: ViewportSnapshot = {
  map_bounds: null,
  active_layers: [],
};

export function updateMapViewportSnapshot(partial: Partial<ViewportSnapshot>): void {
  currentViewport = {
    ...currentViewport,
    ...partial,
  };
}

export function getMapViewportSnapshot(): ViewportSnapshot {
  return currentViewport;
}

export function subscribeCopilotMapActions(listener: ActionListener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function dispatchCopilotMapAction(action: CopilotMapAction): void {
  listeners.forEach((listener) => {
    try {
      listener(action);
    } catch {
      // Isolate listener errors
    }
  });
}
