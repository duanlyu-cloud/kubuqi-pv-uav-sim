# Data Sources & Attribution

This repository packages cropped, open-license public remote sensing samples solely for reproducible simulation research on desert PV inspection.

## Optical Satellite Imagery
- **Source**: Copernicus Sentinel-2A L2A (10 m/px, RGB bands)
- **Locations**: Public remote-sensing reference areas in the Kubuqi Desert (`EPSG:32648`, north ~12.4 km² and south ~45.6 km²)
- **Attribution**: *Contains modified Copernicus Sentinel data 2026.*
- **Packaged files**:
  - `pv_inspection_sim/data/processed/kubuqi_satellite.tif`
  - `pv_inspection_sim/data/kubuqi_south/kubuqi_south_satellite.tif`

## Digital Elevation Model (DEM)
- **Source**: Copernicus DEM GLO-30 (30 m resolution, vertical datum EGM2008)
- **Attribution**: *produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.*
- **Packaged files**:
  - `pv_inspection_sim/data/raw/dem.tif`
  - `pv_inspection_sim/data/kubuqi_south/kubuqi_south_dem_30m.tif`

## Important Boundaries & Limitations
- **Unverified Boundaries (`unverified_boundary`)**: All station polygons, sub-array partitions, candidate road corridors, and pond outlines are automatically extracted or estimated from 10 m public imagery for simulation only — they do not represent official cadastral boundaries, asset ownership, or measured capacity.
- **Pre-Construction DSM**: Copernicus GLO-30 reflects 2010–2018 pre-construction surface elevation. Derived 30 m terrain slopes and parking-grade thresholds are strictly simulation parameters and must NOT be treated as as-built road grades or field-certified vehicle limits.
- **Synthetic Parameters**: Alarms, weather sequences, camera GSD thresholds, energy curves, and cost tables in `configs/` and `experiments/` are configurable simulation assumptions, not measured plant records or vendor quotes.
