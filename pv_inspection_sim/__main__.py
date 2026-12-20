"""CLI: python -m pv_inspection_sim generate|plan|simulate|run"""
from __future__ import annotations

import argparse
import csv as _csv
import json
import sys
from pathlib import Path

from .core import Planner, benchmark, dumps, generate_scenario, optimize_fleet, replan, simulate


def _read(path: str):
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def _write(data, path: str | None):
    text = dumps(data) + "\n"
    if path:
        with Path(path).open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pv_inspection_sim", description="Terrain-aware multi-UAV inspection planner")
    subs = parser.add_subparsers(dest="command", required=True)
    gen = subs.add_parser("generate", help="generate deterministic synthetic scenario JSON")
    gen.add_argument("--config", help="JSON configuration")
    gen.add_argument("--seed", type=int, help="override seed")
    gen.add_argument("--output", help="output JSON path; default stdout")
    for cmd in ("plan", "run"):
        p = subs.add_parser(cmd, help="plan missions for a scenario" if cmd == "plan" else "generate, plan, and replay")
        p.add_argument("--scenario", required=True)
        p.add_argument("--strategy", choices=("S0", "S1", "S2", "S4"), default="S2",
                       help="S0 distance A*, S1 slope-penalized A*, S2 priority ordering + greedy assignment, S4 route-aware ordering + joint-search initializer")
        p.add_argument("--output", help="output JSON path; default stdout")
    p = subs.add_parser("simulate", help="replay a plan as task-level events")
    p.add_argument("--scenario", required=True); p.add_argument("--plan", required=True); p.add_argument("--output")
    p = subs.add_parser("benchmark", help="run repeatable terrain and strategy matrix")
    p.add_argument("--config", help="JSON benchmark configuration"); p.add_argument("--output")
    p = subs.add_parser("optimize-fleet", help="compare candidate fleet counts")
    p.add_argument("--scenario", required=True); p.add_argument("--counts", default="1,2,4,6,8"); p.add_argument("--strategy", choices=("S0","S1","S2","S4"),default="S2"); p.add_argument("--output")
    p = subs.add_parser("replan", help="replan unfinished tasks after a discrete event")
    p.add_argument("--scenario", required=True); p.add_argument("--plan", required=True); p.add_argument("--event", required=True)
    p.add_argument("--strategy", choices=("S0","S1","S2","S4")); p.add_argument("--output")
    p = subs.add_parser("optimize-joint",help="run bounded S4 relocation/swap route-aware optimization")
    p.add_argument("--scenario",required=True);p.add_argument("--max-iterations",type=int,default=2);p.add_argument("--output")
    p = subs.add_parser("serve-api", help="run local standard-library planner API mock")
    p.add_argument("--host",default="127.0.0.1"); p.add_argument("--port",type=int,default=8765)
    p = subs.add_parser("reference-image", help="build image_reference_synthetic scenario from corrected pixel polygons")
    p.add_argument("--polygons",required=True,help="JSON containing image_size_px and arrays[{outer,holes?}]")
    p.add_argument("--metres-per-pixel",type=float,required=True,help="explicit illustrative scale assumption")
    p.add_argument("--output-dir",required=True); p.add_argument("--output",help="also write scenario JSON here")
    p = subs.add_parser("process-image",help="segment a caller-provided satellite image and write candidate artifacts")
    p.add_argument("--image",required=True);p.add_argument("--output-dir",required=True)
    p.add_argument("--threshold",type=int,default=90);p.add_argument("--min-area-px",type=int,default=100)
    p = subs.add_parser("airground", help="mobile-nest + electrical-screening comparison; export plans, CSV/JSON, cost drivers and replay HTML")
    p.add_argument("--output-dir",required=True)
    p.add_argument("--strategy",choices=("S0","S1","S2","S4"),default="S4")
    p.add_argument("--blocked-road",action="append",default=[])
    p.add_argument("--unavailable-uav",action="append",default=[])
    p.add_argument("--unavailable-vehicle",action="append",default=[])
    p.add_argument("--max-scan-age-days",type=float,default=5.0)
    p = subs.add_parser("prepare-kubuqi-south", help="crop Kubuqi South Sentinel-2 RGB and bilinear-reproject Copernicus DEM to packaged 30 m UTM rasters")
    p.add_argument("--satellite", required=True, help="read-only raw Sentinel-2 kubuqi_south.tif path")
    p.add_argument("--dem", required=True, help="read-only Copernicus DSM GLO-30 DEM GeoTIFF path")
    p.add_argument("--output-dir", default="pv_inspection_sim/data/kubuqi_south", help="packaged cropped data directory")
    p = subs.add_parser("airground-kubuqi", help="run mobile-nest strategy comparison on Kubuqi site profiles")
    p.add_argument("--data-dir",default="pv_inspection_sim/data")
    p.add_argument("--site-config",help="optional external JSON site/rules/cost configuration")
    p.add_argument("--output-dir",required=True)
    p.add_argument("--strategy",choices=("S0","S1","S2","S4"),default="S4")
    args = parser.parse_args(argv)
    try:
        if args.command == "serve-api":
            from .integration.api import serve
            serve(args.host,args.port)
            return 0
        if args.command == "prepare-kubuqi-south":
            from .airground.kubuqi_south import prepare_kubuqi_south_dataset
            meta = prepare_kubuqi_south_dataset(args.satellite, args.dem, args.output_dir)
            print(json.dumps(meta, ensure_ascii=False, indent=2))
            return 0
        if args.command == "airground-kubuqi":
            from .airground import (build_kubuqi_airground, compare_event_cases,
                                    compare_strategies, cost_drivers,
                                    replan_closed_loop, write_replay)
            out=Path(args.output_dir)
            out.mkdir(parents=True,exist_ok=True)
            scenario=build_kubuqi_airground(args.data_dir,site_config_path=args.site_config)
            comparison=compare_strategies(scenario,strategy=args.strategy)
            plans=comparison.pop("plans")
            _write(scenario,str(out/"scenario.json"))
            _write(comparison,str(out/"comparison.json"))
            for key,plan in plans.items():
                _write(plan,str(out/f"plan_{key.replace('-','_')}.json"))
            _write({key:cost_drivers(plan,scenario) for key,plan in plans.items()},
                   str(out/"cost_drivers.json"))
            rows=comparison["rows"]
            with (out/"comparison.csv").open("w",encoding="utf-8",newline="") as fh:
                writer=_csv.DictWriter(fh,fieldnames=list(rows[0].keys()))
                writer.writeheader();writer.writerows(rows)
            write_replay(str(out/"replay.html"),scenario,plans["D"],
                         title="Kubuqi reference scene: six candidate arrays, mobile-nest comparison")
            event_cases=compare_event_cases(scenario,strategy=args.strategy)
            event_cases.pop("plans",None)
            _write(event_cases,str(out/"event_cases.json"))
            first=plans["D"]["sorties"]
            if first:
                rework=replan_closed_loop(scenario,plans["D"],{
                    "type":"evidence_rejected","timestamp_s":first[0]["end_s"]+1,
                    "task_id":first[0]["task_ids"][0]})
                _write(rework,str(out/"plan_D_evidence_rework.json"))
                write_replay(str(out/"replay_evidence_rework.html"),scenario,rework,
                             title="Kubuqi reference scene: evidence rework")
            print(f"Kubuqi air-ground artifacts written to {out}")
            return 0
        if args.command == "airground":
            from .airground import (build_scenario, compare_event_cases,
                                    compare_strategies, cost_drivers,
                                    replan_closed_loop, write_replay)
            out = Path(args.output_dir)
            out.mkdir(parents=True, exist_ok=True)
            scenario = build_scenario()
            comparison = compare_strategies(
                scenario, strategy=args.strategy,
                blocked_road_ids=tuple(args.blocked_road),
                unavailable_uavs=tuple(args.unavailable_uav),
                unavailable_vehicles=tuple(args.unavailable_vehicle),
                max_scan_age_days=args.max_scan_age_days)
            plans = comparison.pop("plans")
            _write(scenario, str(out / "scenario.json"))
            _write(comparison, str(out / "comparison.json"))
            for key, plan in plans.items():
                safe = key.replace("-", "_")
                _write(plan, str(out / f"plan_{safe}.json"))
            _write({key: cost_drivers(plan, scenario) for key, plan in plans.items()},
                   str(out / "cost_drivers.json"))
            _write({key: plan.get("events", []) for key, plan in plans.items()},
                   str(out / "events.json"))
            event_cases = compare_event_cases(scenario, strategy=args.strategy)
            event_cases.pop("plans", None)
            _write(event_cases, str(out / "event_cases.json"))
            rows = comparison["rows"]
            with (out / "comparison.csv").open("w", encoding="utf-8", newline="") as fh:
                writer = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
            write_replay(str(out / "replay.html"), scenario, plans["D"])
            # Evidence rework: the first D sortie is rejected by review and reflown.
            if not plans["D"]["sorties"]:
                print(f"airground artifacts written to {out} (no D sortie to rework)")
                return 0
            first = plans["D"]["sorties"][0]
            rework = replan_closed_loop(scenario, plans["D"], {
                "type": "evidence_rejected", "timestamp_s": first["end_s"] + 1,
                "task_id": first["task_ids"][0]})
            _write(rework, str(out / "plan_D_evidence_rework.json"))
            write_replay(str(out / "replay_evidence_rework.html"), scenario, rework,
                         title="Air-ground replay: evidence rework (reviewer rejected first D sortie)")
            print(f"airground artifacts written to {out}")
            return 0
        output_path=getattr(args,"output",None)
        if args.command == "reference-image":
            from .environment.real_reference_environment import build_image_reference_environment,write_reference_outputs
            source=_read(args.polygons)
            scenario=build_image_reference_environment(source["arrays"],image_size_px=source["image_size_px"],
                metres_per_pixel=args.metres_per_pixel,pixel_origin=source.get("pixel_origin"),config=source.get("config"),
                station_id=source.get("station_id","KUBUQI-REFERENCE"))
            # Pillow is optional; when present, render a clearly synthetic mask/overlay from supplied vector corrections.
            try:
                from PIL import Image,ImageDraw
                w,h=map(int,source["image_size_px"]); mask=Image.new("L",(w,h),0); draw=ImageDraw.Draw(mask)
                for item in source["arrays"]:
                    draw.polygon([tuple(p) for p in item["outer"]],fill=255)
                    for hole in item.get("holes",[]): draw.polygon([tuple(p) for p in hole],fill=0)
                segmentation={"mask":__import__("numpy").array(mask),"polygons_px":source["arrays"],"image_shape":[h,w]}
            except ImportError: segmentation=None
            write_reference_outputs(scenario,segmentation,args.output_dir)
            result=scenario
        elif args.command=="process-image":
            from .environment.image_segmentation import process_satellite_image
            _,result=process_satellite_image(args.image,args.output_dir,threshold=args.threshold,min_area_px=args.min_area_px)
        elif args.command == "generate":
            config = _read(args.config) if args.config else {}
            if args.seed is not None: config["seed"] = args.seed
            result = generate_scenario(config)
        elif args.command in ("plan", "run"):
            scenario = _read(args.scenario)
            plan = Planner(scenario, args.strategy).plan()
            if args.command == "plan": result = plan
            else: result = {"scenario": scenario, "plan": plan, "simulation": simulate(scenario, plan)}
        elif args.command in ("simulate","benchmark","optimize-fleet","replan","optimize-joint"):
            if args.command == "simulate": result = simulate(_read(args.scenario), _read(args.plan))
            elif args.command == "benchmark": result = benchmark(_read(args.config) if args.config else None)
            elif args.command == "optimize-fleet": result = optimize_fleet(_read(args.scenario),[int(x) for x in args.counts.split(",")],args.strategy)
            elif args.command == "replan": result = replan(_read(args.scenario),_read(args.plan),_read(args.event),args.strategy)
            else:
                from .core import optimize_joint
                result=optimize_joint(_read(args.scenario),max_iterations=args.max_iterations)
        else:
            parser.error(f"unsupported command: {args.command}")
        _write(result, args.output)
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"pv_inspection_sim: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
