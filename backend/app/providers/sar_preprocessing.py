"""SAR Preprocessing Provider using ESA SNAP.

Handles Sentinel-1 GRD preprocessing:
1. Calibration (to sigma0/gamma0)
2. Speckle filtering (Lee, Frost, or Gamma MAP)
3. Terrain correction (Range-Doppler using SRTM/DEM)

ESA SNAP is the standard tool for Sentinel-1 processing.
This provider wraps SNAP's GPT (Graph Processing Tool) command-line interface.
"""

import json
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class PreprocessingResult:
    """Result of SAR preprocessing operation."""
    status: str  # preprocessing, processed, failed
    output_path: Optional[str] = None
    error: Optional[str] = None
    progress_pct: int = 0
    metadata: Optional[Dict[str, Any]] = None


class SARPreprocessingProvider:
    """Manages Sentinel-1 GRD preprocessing using ESA SNAP GPT.

    Requires ESA SNAP to be installed with GPT available in PATH.
    """

    def __init__(
        self,
        snap_gpt_path: Optional[str] = None,
        work_dir: Optional[str] = None,
        dem_name: str = "SRTM 3Sec",
        dem_resampling: str = "BILINEAR_INTERPOLATION",
    ):
        self.snap_gpt_path = snap_gpt_path or "gpt"
        self.work_dir = work_dir or os.path.join(os.getcwd(), "data", "sar_preprocessing")
        self.dem_name = dem_name
        self.dem_resampling = dem_resampling
        os.makedirs(self.work_dir, exist_ok=True)

    def _check_snap_available(self) -> bool:
        """Check if SNAP GPT is available."""
        try:
            result = subprocess.run(
                [self.snap_gpt_path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0
        except Exception:
            return False

    def _create_calibration_graph(
        self,
        input_path: str,
        output_path: str,
        polarization: str = "VV,VH",
        output_sigma0: bool = True,
        output_gamma0: bool = False,
    ) -> Dict[str, Any]:
        """Create SNAP graph for calibration."""
        # Sentinel-1 calibration parameters
        params = {
            "sourceBands": polarization,
            "selectedPolarisations": polarization,
            "outputSigmaBand": output_sigma0,
            "outputGammaBand": output_gamma0,
            "outputBetaBand": False,
        }

        graph = {
            "nodes": [
                {
                    "id": "Read",
                    "operator": "Read",
                    "parameters": {"file": input_path},
                },
                {
                    "id": "Calibration",
                    "operator": "Calibration",
                    "parameters": params,
                    "sources": ["Read"],
                },
                {
                    "id": "Write",
                    "operator": "Write",
                    "parameters": {
                        "file": output_path,
                        "formatName": "BEAM-DIMAP",
                    },
                    "sources": ["Calibration"],
                },
            ]
        }
        return graph

    def _create_speckle_filter_graph(
        self,
        input_path: str,
        output_path: str,
        filter_type: str = "Lee",
        filter_size: int = 5,
        num_looks: float = 1.0,
    ) -> Dict[str, Any]:
        """Create SNAP graph for speckle filtering."""
        params = {
            "filter": filter_type,
            "filterSizeX": filter_size,
            "filterSizeY": filter_size,
            "numLooksStr": str(num_looks),
            "enl": 1.0,
        }

        graph = {
            "nodes": [
                {
                    "id": "Read",
                    "operator": "Read",
                    "parameters": {"file": input_path},
                },
                {
                    "id": "SpeckleFilter",
                    "operator": "SpeckleFilter",
                    "parameters": params,
                    "sources": ["Read"],
                },
                {
                    "id": "Write",
                    "operator": "Write",
                    "parameters": {
                        "file": output_path,
                        "formatName": "BEAM-DIMAP",
                    },
                    "sources": ["SpeckleFilter"],
                },
            ]
        }
        return graph

    def _create_terrain_correction_graph(
        self,
        input_path: str,
        output_path: str,
        pixel_spacing_m: float = 10.0,
        map_projection: str = "AUTO:42001",  # UTM auto
    ) -> Dict[str, Any]:
        """Create SNAP graph for terrain correction (Range-Doppler)."""
        params = {
            "demName": self.dem_name,
            "demResamplingMethod": self.dem_resampling,
            "imgResamplingMethod": "BILINEAR_INTERPOLATION",
            "pixelSpacingInMeter": pixel_spacing_m,
            "mapProjection": map_projection,
            "nodataValueAtSea": True,
            "saveProjectedLocalIncidenceAngle": True,
            "saveSelectedSourceBand": True,
        }

        graph = {
            "nodes": [
                {
                    "id": "Read",
                    "operator": "Read",
                    "parameters": {"file": input_path},
                },
                {
                    "id": "TerrainCorrection",
                    "operator": "Terrain-Correction",
                    "parameters": params,
                    "sources": ["Read"],
                },
                {
                    "id": "Write",
                    "operator": "Write",
                    "parameters": {
                        "file": output_path,
                        "formatName": "GeoTIFF",
                    },
                    "sources": ["TerrainCorrection"],
                },
            ]
        }
        return graph

    def _create_full_preprocessing_graph(
        self,
        input_path: str,
        output_path: str,
        polarization: str = "VV,VH",
        filter_type: str = "Lee",
        filter_size: int = 5,
        pixel_spacing_m: float = 10.0,
        output_sigma0: bool = True,
    ) -> Dict[str, Any]:
        """Create complete preprocessing graph: Calibration -> Speckle Filter -> Terrain Correction."""
        graph = {
            "nodes": [
                # Read
                {
                    "id": "Read",
                    "operator": "Read",
                    "parameters": {"file": input_path},
                },
                # Calibration
                {
                    "id": "Calibration",
                    "operator": "Calibration",
                    "parameters": {
                        "sourceBands": polarization,
                        "selectedPolarisations": polarization,
                        "outputSigmaBand": output_sigma0,
                        "outputGammaBand": False,
                        "outputBetaBand": False,
                    },
                    "sources": ["Read"],
                },
                # Speckle Filter
                {
                    "id": "SpeckleFilter",
                    "operator": "SpeckleFilter",
                    "parameters": {
                        "filter": filter_type,
                        "filterSizeX": filter_size,
                        "filterSizeY": filter_size,
                        "numLooksStr": "1.0",
                        "enl": 1.0,
                    },
                    "sources": ["Calibration"],
                },
                # Terrain Correction
                {
                    "id": "TerrainCorrection",
                    "operator": "Terrain-Correction",
                    "parameters": {
                        "demName": self.dem_name,
                        "demResamplingMethod": self.dem_resampling,
                        "imgResamplingMethod": "BILINEAR_INTERPOLATION",
                        "pixelSpacingInMeter": pixel_spacing_m,
                        "mapProjection": "AUTO:42001",
                        "nodataValueAtSea": True,
                        "saveProjectedLocalIncidenceAngle": True,
                        "saveSelectedSourceBand": True,
                    },
                    "sources": ["SpeckleFilter"],
                },
                # Write
                {
                    "id": "Write",
                    "operator": "Write",
                    "parameters": {
                        "file": output_path,
                        "formatName": "GeoTIFF",
                    },
                    "sources": ["TerrainCorrection"],
                },
            ]
        }
        return graph

    def _run_gpt_graph(self, graph: Dict[str, Any], progress_callback: Optional[callable] = None) -> bool:
        """Execute a SNAP GPT graph."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".xml", delete=False) as f:
            graph_xml = self._graph_to_xml(graph)
            f.write(graph_xml)
            graph_file = f.name

        try:
            if progress_callback:
                progress_callback(10)

            cmd = [self.snap_gpt_path, graph_file, "-q", "4"]  # 4 parallel threads
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )

            # Monitor progress (SNAP GPT doesn't provide granular progress, so we estimate)
            if progress_callback:
                progress_callback(30)

            stdout, stderr = process.communicate(timeout=3600)  # 1 hour max

            if progress_callback:
                progress_callback(90)

            if process.returncode != 0:
                raise RuntimeError(f"SNAP GPT failed: {stderr}")

            if progress_callback:
                progress_callback(100)

            return True

        except subprocess.TimeoutExpired:
            process.kill()
            raise RuntimeError("SNAP GPT timed out after 1 hour")
        except Exception as exc:
            raise RuntimeError(f"SNAP GPT execution failed: {exc}")
        finally:
            if os.path.exists(graph_file):
                os.remove(graph_file)

    def _graph_to_xml(self, graph: Dict[str, Any]) -> str:
        """Convert graph dict to SNAP GPT XML format."""
        # SNAP GPT expects XML format
        lines = ['<?xml version="1.0" encoding="UTF-8"?>']
        lines.append('<graph id="Graph">')
        lines.append('  <version>1.0</version>')

        for node in graph["nodes"]:
            lines.append(f'  <node id="{node["id"]}">')
            lines.append(f'    <operator>{node["operator"]}</operator>')
            lines.append('    <sources>')
            for src in node.get("sources", []):
                lines.append(f'      <sourceProduct refid="{src}"/>')
            lines.append('    </sources>')
            lines.append('    <parameters class="com.bc.ceres.binding.dom.XppDomElement">')
            for key, value in node.get("parameters", {}).items():
                if isinstance(value, bool):
                    value_str = "true" if value else "false"
                else:
                    value_str = str(value)
                lines.append(f'      <{key}>{value_str}</{key}>')
            lines.append('    </parameters>')
            lines.append('  </node>')

        lines.append('</graph>')
        return "\n".join(lines)

    def preprocess(
        self,
        input_path: str,
        output_dir: Optional[str] = None,
        polarization: str = "VV,VH",
        filter_type: str = "Lee",
        filter_size: int = 5,
        pixel_spacing_m: float = 10.0,
        progress_callback: Optional[callable] = None,
    ) -> PreprocessingResult:
        """Run full SAR preprocessing pipeline on a Sentinel-1 GRD product.

        Args:
            input_path: Path to downloaded Sentinel-1 product (ZIP or SAFE)
            output_dir: Output directory (defaults to work_dir)
            polarization: Polarization bands to process (e.g., "VV,VH")
            filter_type: Speckle filter type (Lee, Frost, Gamma MAP)
            filter_size: Filter kernel size (odd integer)
            pixel_spacing_m: Output pixel spacing in meters
            progress_callback: Optional callback(progress_pct)

        Returns:
            PreprocessingResult with output path or error
        """
        if not self._check_snap_available():
            return PreprocessingResult(
                status="failed",
                error="ESA SNAP GPT not found. Please install SNAP and ensure 'gpt' is in PATH.",
            )

        if not os.path.exists(input_path):
            return PreprocessingResult(
                status="failed",
                error=f"Input file not found: {input_path}",
            )

        output_dir = output_dir or self.work_dir
        os.makedirs(output_dir, exist_ok=True)

        # Generate output filename
        input_name = Path(input_path).stem
        if input_name.endswith(".SAFE"):
            input_name = input_name[:-5]
        output_filename = f"{input_name}_calibrated_filtered_terrain.tif"
        output_path = os.path.join(output_dir, output_filename)

        try:
            graph = self._create_full_preprocessing_graph(
                input_path=input_path,
                output_path=output_path,
                polarization=polarization,
                filter_type=filter_type,
                filter_size=filter_size,
                pixel_spacing_m=pixel_spacing_m,
            )

            self._run_gpt_graph(graph, progress_callback)

            if os.path.exists(output_path):
                return PreprocessingResult(
                    status="processed",
                    output_path=output_path,
                    progress_pct=100,
                    metadata={
                        "input_path": input_path,
                        "polarization": polarization,
                        "filter_type": filter_type,
                        "filter_size": filter_size,
                        "pixel_spacing_m": pixel_spacing_m,
                        "dem": self.dem_name,
                    },
                )
            else:
                return PreprocessingResult(
                    status="failed",
                    error="Output file was not created",
                )

        except Exception as exc:
            return PreprocessingResult(
                status="failed",
                error=str(exc),
            )


# Global provider instance
_preprocessing_provider: Optional[SARPreprocessingProvider] = None


def get_preprocessing_provider() -> SARPreprocessingProvider:
    """Get or create global SAR preprocessing provider."""
    global _preprocessing_provider
    if _preprocessing_provider is None:
        _preprocessing_provider = SARPreprocessingProvider()
    return _preprocessing_provider