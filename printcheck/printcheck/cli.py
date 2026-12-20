"""printcheck: slice a model with OrcaSlicer and find everything that would make the print fail.

    python -m printcheck MODEL.stl [--printer NAME] [--process NAME] [--filament NAME]
                                   [--set key=value ...] [--support auto|on|off] [--orient] [--out DIR]
"""
import argparse, json, math, os, pathlib, shutil, subprocess, sys, time
import numpy as np

from . import presets, mesh as meshmod, gcode as gcodemod, render

HERE = pathlib.Path(__file__).resolve().parent.parent
CONFIG = HERE / "config.json"

SEV_ORDER = {"BLOCKER": 0, "ERROR": 1, "WARN": 2, "INFO": 3}


def load_config():
    cfg = json.loads(CONFIG.read_text())
    local = HERE / "config.local.json"
    if local.exists():
        cfg.update(json.loads(local.read_text()))
    return cfg


def find_orca(cfg):
    cands = [os.environ.get("ORCA_BIN")] + cfg.get("orca_bin_candidates", [])
    for c in cands:
        if c and os.path.exists(os.path.expandvars(c)):
            return os.path.expandvars(c)
    raise SystemExit("OrcaSlicer binary not found. Run setup.sh or set ORCA_BIN.")


def profiles_dir(cfg):
    for c in cfg.get("profiles_dir_candidates", []):
        c = os.path.expandvars(c)
        if os.path.isdir(c):
            return c
    raise SystemExit("OrcaSlicer profiles directory not found (needs resources/profiles with JSON presets).")


def orca_supports(orca, flag):
    try:
        out = subprocess.run([orca, "--help"], capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return False
    return flag in out


class Findings(list):
    def add(self, sev, code, msg, fix=None, **loc):
        self.append({"severity": sev, "code": code, "message": msg, "fix": fix, **loc})


def run_slice(orca, model, outdir, machine_json, process_json, filament_json, extra_args, timeout):
    outdir.mkdir(parents=True, exist_ok=True)
    args = [orca, "--slice", "0", "--outputdir", str(outdir), "--export-statistics",
            "--load-settings", f"{machine_json};{process_json}", "--load-filaments", str(filament_json)]
    if orca_supports(orca, "--export-diagnostics"):
        args.append("--export-diagnostics")
    args += extra_args + [str(model)]
    t0 = time.time()
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                       env={**os.environ, "LC_ALL": "C"})
    log = p.stdout + p.stderr
    (outdir / "orca.log").write_text(" ".join(map(str, args)) + "\n\n" + log)
    res_path = outdir / "result.json"
    result = json.loads(res_path.read_text()) if res_path.exists() else {}
    return {"returncode": p.returncode, "result": result, "log": log, "seconds": round(time.time() - t0, 1), "args": args}


def lw_of(cfg, key, nozzle):
    v = cfg.get(key) or cfg.get("line_width") or "0"
    v = str(v).split(",")[0]
    if v.endswith("%"):
        return nozzle * float(v[:-1]) / 100
    f = float(v or 0)
    return f if f > 0 else nozzle * 1.05


def bed_of(cfg):
    pa = cfg.get("printable_area", "0x0,256x0,256x256,0x256")
    pts = [tuple(map(float, p.split("x"))) for p in pa.split(",")]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def nearest_gcode_layer(glayers, z):
    best, bd = None, 1e9
    for i, L in enumerate(glayers):
        d = abs(L["z"] - z)
        if d < bd:
            best, bd = i, d
    return best


def check_all(m, sl, g, stats, diag, opts):
    F = Findings()
    cfg = g["config"] if g else {}
    nozzle = gcodemod.first(cfg.get("nozzle_diameter"), default=0.4)
    lw = lw_of(cfg, "outer_wall_line_width", nozzle) if cfg else 0.42
    material = (cfg.get("filament_type") or "").split(";")[0].split(",")[0].strip().upper()
    support_on = cfg.get("enable_support") == "1"

    # ---- mesh ----
    if m:
        if m.get("units_suspect"):
            F.add("BLOCKER", "units", m["units_suspect"], "Rescale the model / export in millimeters.")
        if m.get("fits_bed") is False:
            F.add("BLOCKER", "too_big", f"model {m['bbox_size']} mm does not fit the bed", "Scale down or split the part.")
        if m.get("fits_height") is False:
            F.add("BLOCKER", "too_tall", f"model height {m['bbox_size'][2]} mm exceeds printable height", "Re-orient or split.")
        if m["boundary_edges"] or m["nonmanifold_edges"]:
            F.add("WARN", "mesh_integrity",
                  f"mesh not clean: {m['boundary_edges']} open edges, {m['nonmanifold_edges']} non-manifold edges",
                  "Fix the CAD export (union all bodies, close holes); OrcaSlicer will try to auto-repair.")
        if m.get("volume_negative"):
            F.add("ERROR", "inverted", "mesh normals are inverted (negative volume)", "Flip normals / re-export.")
        t = m.get("thickness")
        if t:
            spots = m.get("thin_spots", [])
            if t["p1"] < lw * 0.9 and t["frac_below_1_line"] > 0.002:
                F.add("ERROR", "wall_too_thin",
                      f"walls thinner than one extrusion line ({lw:.2f} mm): min {t['min']} mm, "
                      f"{t['frac_below_1_line']*100:.1f}% of surface. These can vanish or print as a single fragile line.",
                      f"Make every wall >= {2*lw:.2f} mm (2 lines); >= {4*lw:.1f} mm for strength.", spots=spots[:6])
            elif t["frac_below_2_lines"] > 0.01:
                F.add("WARN", "wall_thin",
                      f"{t['frac_below_2_lines']*100:.1f}% of the surface is thinner than 2 lines ({2*lw:.2f} mm)",
                      f"Thicken to >= {2*lw:.2f} mm where strength matters.", spots=spots[:6])
        if m.get("height_to_base_ratio", 0) > 8:
            F.add("WARN", "topple", f"tall and narrow: height/sqrt(base area) = {m['height_to_base_ratio']}",
                  "Add a brim (brim_width 5-8 mm), re-orient, or widen the base.")
        for pt in (m.get("plates") or {}).get("pass_through", []):
            F.add("ERROR", "pokes_through_plate",
                  f"something comes through a flat plate ({pt['plate_thickness']} mm thick, {pt['plate_area']:.0f} mm² face, facing "
                  f"{pt['plate_normal']}) and sticks out {pt['sticks_out']} mm on the other face at {pt['at']} (model coordinates); "
                  f"{pt['member_length_behind']} mm of it is on the far side. A strut/peg/ball that should end at the plate "
                  f"(or a bump on a face that must sit flat, like a wall-mount back).",
                  "Shorten or trim the member so it ends flush with the plate (difference it with the plate's outer half-space), "
                  "or move it. If the bump is intentional, say so to the user.", at=pt["at"], normal=pt["plate_normal"])
        lb = (m.get("plates") or {}).get("lifted_base")
        if lb:
            F.add("BLOCKER", "lifted_base",
                  f"the flat bottom ({lb['base_area']} mm²) sits {lb['lift']} mm above the lowest point; only {lb['touching_area']} mm² "
                  f"touches the bed (lowest stuff around {lb['culprit_at']})",
                  "Trim whatever hangs below the base, or move the part so the big flat face is on the bed.")
        if (m.get("bodies") or 1) > 1:
            F.add("INFO", "bodies", f"mesh contains {m['bodies']} separate bodies", "Intended? Overlapping bodies should be unioned.")

    # ---- slicer result ----
    res = sl["result"]
    if sl["returncode"] != 0 or res.get("return_code", 0) != 0:
        F.add("BLOCKER", "slice_failed", f"OrcaSlicer failed: {res.get('error_string') or sl['log'][-400:]}",
              "See orca.log in the output directory.")
    for w in res.get("warnings", []):
        txt = w.get("text", "")
        sev = "WARN"
        fix = None
        if "floating" in txt.lower():
            sev = "BLOCKER" if not support_on else "WARN"
            fix = "Enable supports (--support on) or re-orient so every region grows from something below."
        F.add(sev, "slicer_warning", txt, fix)
    for line in sl["log"].splitlines():
        if "Potentially lost branch" in line:
            F.add("WARN", "tree_support_branch", "tree support reports a potentially lost branch (a support may not reach the part)",
                  "Try support_type normal(auto) or adjust tree branch settings; inspect the support in the render.")
            break

    # ---- joint audit (voxels rebuilt from the slicer's layers) ----
    for jr in opts.get("joints") or []:
        name = jr["name"]
        miss = [d for d in jr["dangling_ends"] if d["kind"] == "misses_target"]
        free = [d for d in jr["dangling_ends"] if d["kind"] == "free_end"]
        stubs = [d for d in jr["dangling_ends"] if d["kind"] == "stub"]
        if miss:
            ex = "; ".join(f"#{i+1} tip at {d['at']} stops {d['miss_distance']} mm short of the member at {d['target']} "
                           f"(strut r={d['member_radius']} mm from the node at {d['joins_at']})" for i, d in enumerate(miss[:6]))
            F.add("ERROR", "dead_end_member",
                  f"[{name}] {len(miss)} strut(s) are aimed at another member but END IN MID-AIR before reaching it - "
                  f"a truss/lattice joint that was never made. {ex}" + (f"; +{len(miss)-6} more" if len(miss) > 6 else "")
                  + ". Bed coordinates; joints.json has model coordinates too.",
                  "Run `printcheck.sh part.stl --fix` to extend each strut into the member it points at, or regenerate the "
                  "lattice from a node/strut graph with printcheck.designkit.truss so every strut ends on a node.",
                  ends=miss)
        if free or stubs:
            allf = free + stubs
            F.add("WARN", "free_end",
                  f"[{name}] {len(allf)} slender member(s) end in open air with nothing ahead of them (pins, spikes, finials, "
                  f"hooks?) - first tip at {allf[0]['at']} ({allf[0]['branch_length']} mm long, r={allf[0]['member_radius']} mm).",
                  "Fine if intended (pegs, decorative spires); otherwise remove them or join them to something.", ends=allf)
        for nm in jr["near_misses"][:8]:
            F.add("ERROR" if nm["gap"] <= 2.5 else "WARN", "member_gap",
                  f"[{name}] two members pass {nm['gap']} mm apart at {nm['at']} without joining there "
                  f"(separate solids of {nm['side_volumes_mm3']} mm³ meet across a thin air gap). Looks like they were meant to touch.",
                  "Make them overlap by >= 1 mm (or open the gap to > 3 mm if they must stay apart).",
                  z=nm["at"][2], bbox=[nm["at"][0] - 4, nm["at"][1] - 4, nm["at"][0] + 4, nm["at"][1] + 4])

    # ---- diagnostics (modified OrcaSlicer) ----
    for obj in (diag or {}).get("objects", []):
        s = obj["summary"]
        name = obj["name"]
        comps = obj.get("components") or []
        main_vol = comps[0]["volume"] if comps else 0
        total_vol = sum(c["volume"] for c in comps) or 1
        reported = set()
        for c in comps[1:]:
            if c["volume"] < max(2.0, 0.002 * main_vol):
                continue
            pct = 100 * c["volume"] / total_vol
            gap = c.get("gap_to_main")
            where = f"bbox {c['bbox']}"
            if gap is not None:
                near = (f"closest point to the main part is {gap} mm away at {c['gap_at']}"
                        + (" - it almost touches, so it was surely meant to join" if gap < 1.0 else ""))
            else:
                near = "it is nowhere near the main part"
            box = [c["bbox"][0], c["bbox"][1], c["bbox"][3], c["bbox"][4]]
            if not c["on_bed"]:
                reported.add(c["id"])
                F.add("BLOCKER", "piece_not_attached",
                      f"[{name}] piece #{c['id']} ({c['volume']:.0f} mm³, {pct:.0f}% of the part) never connects to the rest of the "
                      f"model: it starts in mid-air at z={c['z_min']} and is not joined to anything up to z={c['z_max']}; {near}. "
                      f"Supports would only hold it in place - it would come off as a loose piece. ({where})",
                      "Extend/move it until it overlaps the main body by >= 1 mm (union, not just touching), or add a connecting member.",
                      z=c["z_min"], bbox=box)
            else:
                F.add("ERROR" if gap is not None and gap < 2.0 else "WARN", "separate_piece",
                      f"[{name}] piece #{c['id']} ({c['volume']:.0f} mm³, {pct:.0f}% of the part) stands on the bed but never joins the "
                      f"main part; {near}. It will print as a loose separate piece. ({where})",
                      "If it should be one part, make them overlap by >= 1 mm. If separate parts are intended, ignore.",
                      z=c["z_min"], bbox=box)
        nm = [n for n in obj.get("near_misses", []) if len(set(n["components"])) > 1]
        if nm:
            worst = min(nm, key=lambda n: n["gap"])
            F.add("WARN", "near_miss",
                  f"[{name}] separate pieces pass within {worst['gap']} mm of each other without joining on {len(nm)} "
                  f"layer(s) (first at z={nm[0]['z']}, {nm[0]['at']}; closest at z={worst['z']}, {worst['at']}). "
                  f"They will not be fused (or only barely).",
                  "Overlap them by >= 1 mm if they should be one part.",
                  z=worst["z"], bbox=[worst["at"][0] - 3, worst["at"][1] - 3, worst["at"][0] + 3, worst["at"][1] + 3])
        loose = [fr for fr in obj["floating_regions"] if not fr["caught_by_support"] and fr.get("component") in reported]
        free = [fr for fr in obj["floating_regions"] if not fr["caught_by_support"] and fr not in loose]
        big = sorted([fr for fr in free if fr["area"] >= 2.0], key=lambda fr: -fr["area"])
        specks = [fr for fr in free if fr["area"] < 2.0]
        for fr in big[:5]:
            gb = fr.get("gap_below")
            F.add("BLOCKER", "floating_region",
                  f"[{name}] region of {fr['area']} mm² starts in mid-air at z={fr['z']} (centroid {fr['centroid']}) with nothing under it"
                  + (f"; the nearest model below is {gb} mm down" + (" - it was probably meant to sit on it" if gb <= 1.0 else "")
                     if gb is not None else ""),
                  "Enable supports, re-orient, or add a support/chamfer under it.", z=fr["z"], bbox=fr["bbox"])
        if len(big) > 5:
            F.add("BLOCKER", "floating_region", f"[{name}] {len(big) - 5} more mid-air regions >= 2 mm² "
                  f"(z {min(f['z'] for f in big[5:])}-{max(f['z'] for f in big[5:])})", "See plate_1.diagnostics.json → floating_regions.")
        if specks:
            zs = sorted({f["z"] for f in specks})
            w = max(specks, key=lambda f: f["area"])
            F.add("WARN", "floating_specks",
                  f"[{name}] {len(specks)} tiny mid-air specks (< 2 mm² each, total {sum(f['area'] for f in specks):.1f} mm²) on "
                  f"{len(zs)} layers (z {zs[0]}-{zs[-1]}): the nozzle will drop blobs/strings there. Usually the tips of slanted "
                  f"thin struts or mesh noise; largest {w['area']} mm² at z={w['z']} {w['centroid']}.",
                  "Thicken or re-angle the thin members (>= 45° from horizontal), or enable supports.", z=w["z"], bbox=w["bbox"])
        whole = [l for l in obj["lost_features"] if l["whole_island"]]
        partial = [l for l in obj["lost_features"] if not l["whole_island"]]
        if whole:
            zs = sorted({l["z"] for l in whole})
            biggest = max(whole, key=lambda l: l["area"])
            # Slivers under ~0.5 mm² (tips of rounded nodes, mesh noise) vanish without anyone noticing; bigger ones are real
            # missing geometry.
            sliver = biggest["area"] < 0.5
            F.add("WARN" if sliver else "BLOCKER", "feature_not_printed",
                  f"[{name}] {len(whole)} cross sections get NO extrusion at all on {len(zs)} layers (z {zs[0]}-{zs[-1]}); "
                  f"largest {biggest['area']} mm², width {biggest['min_width']} mm at {biggest['centroid']}. "
                  + ("Only slivers (< 0.5 mm²): tips of rounded features or mesh noise will be missing." if sliver
                     else "That part of the model will be missing."),
                  f"Make the feature at least {2*lw:.2f} mm wide, or enable detect_thin_wall / use a smaller nozzle.",
                  z=biggest["z"], bbox=biggest["bbox"])
        big_partial = [l for l in partial if l["area"] >= 1.0]
        if big_partial:
            worst = max(big_partial, key=lambda l: l["area"])
            F.add("WARN", "feature_partially_lost",
                  f"[{name}] {len(big_partial)} areas >= 1 mm² inside the outline are not covered by any extrusion "
                  f"(worst {worst['area']} mm², width {worst['min_width']} mm at z={worst['z']}): thin details will be under-filled or gappy.",
                  f"Widen thin regions to >= {2*lw:.2f} mm or lower line width.", z=worst["z"], bbox=worst["bbox"])
        reach_warn, reach_err = opts["overhang_reach_warn"], opts["overhang_reach_error"]
        bad = [o for o in obj["overhangs"] if o["support_covered_fraction"] < 0.5 and o["reach"] >= reach_warn]
        if bad:
            worst = max(bad, key=lambda o: o["reach"])
            zs = sorted({o["z"] for o in bad})
            sev = "ERROR" if worst["reach"] >= reach_err else "WARN"
            F.add(sev, "unsupported_overhang",
                  f"[{name}] unsupported overhangs on {len(zs)} layers (z {zs[0]}-{zs[-1]}): worst sticks out {worst['reach']} mm past the layer below "
                  f"(area {worst['area']} mm² at z={worst['z']}, centroid {worst['centroid']}). Expect drooping/curling.",
                  "Enable supports, add 45° chamfers under the overhang, or re-orient.", z=worst["z"], bbox=worst["bbox"])
        for b in obj["bridges"]:
            if b.get("kind") == "floating":
                continue  # reported as floating_region
            if b.get("kind") == "cantilever" and b.get("reach", 0) >= reach_warn:
                sev = "ERROR" if b["reach"] >= reach_err else "WARN"
                F.add(sev, "cantilever", f"[{name}] bridge at z={b['z']} is anchored on one side only and sticks out {b['reach']} mm "
                      f"({b['area']} mm²): it will droop/curl, not bridge",
                      "Support its free end, add a 45° gusset/chamfer under it, or re-orient.", z=b["z"], bbox=b["bbox"])
            elif b["span"] >= opts["bridge_error"]:
                F.add("ERROR", "long_bridge", f"[{name}] bridge spans {b['span']} mm at z={b['z']} (length {b['length']} mm)",
                      "Add a support pillar, reduce the span, or enable supports.", z=b["z"], bbox=b["bbox"])
            elif b["span"] >= opts["bridge_warn"]:
                F.add("WARN", "long_bridge", f"[{name}] bridge spans {b['span']} mm at z={b['z']}: will sag somewhat",
                      "OK for cosmetic-tolerant faces; otherwise support it.", z=b["z"], bbox=b["bbox"])
        # Shallow slopes: the same overhang creeping out layer after layer (each step small, but the surface
        # is far from vertical and will droop/rough up). Reported with its angle from horizontal.
        steps = [(o["z"], o["reach"], o.get("height", 0.2), o["bbox"], o["centroid"]) for o in obj["overhangs"]
                 if o["support_covered_fraction"] < 0.5 and o["reach"] > 0]
        steps += [(b["z"], b["reach"], b.get("height", 0.2), b["bbox"], b["centroid"]) for b in obj["bridges"]
                  if b.get("kind") == "cantilever" and 0 < b.get("reach", 0) < reach_warn]
        if steps:
            angles = [(math.degrees(math.atan2(h, r)), z, bb, c) for z, r, h, bb, c in steps]
            shallow = [a for a in angles if a[0] < opts.get("min_slope_deg", 35)]
            zs = sorted({a[1] for a in shallow})
            if len(zs) >= 5:
                worst = min(shallow, key=lambda a: a[0])
                F.add("WARN", "shallow_overhang",
                      f"[{name}] unsupported surface only ~{worst[0]:.0f}° from horizontal over {len(zs)} layers "
                      f"(z {zs[0]}-{zs[-1]}, near {worst[3]}): will droop and print rough",
                      "Steepen to >= 45° from horizontal, enable supports, or re-orient.", z=worst[1], bbox=worst[2])
        # Fragile islands: tiny cross sections high up (pins, spikes, posts).
        fragile = []
        for L in obj["layers"]:
            if L["z"] < 3:
                continue
            for isl in L["islands"]:
                if isl["area"] < opts["fragile_island_area"] and isl["min_width"] < 2.5:
                    fragile.append({**isl, "z": L["z"]})
        if fragile:
            w = min(fragile, key=lambda i: i["area"])
            zs = sorted({f["z"] for f in fragile})
            F.add("WARN", "fragile_feature",
                  f"[{name}] slender features: cross section < {opts['fragile_island_area']} mm² on {len(zs)} layers "
                  f"(z {zs[0]}-{zs[-1]}), smallest {w['area']} mm² ({w['min_width']} mm wide) at {w['centroid']}. "
                  "May wobble, overheat, or snap.",
                  "Thicken, add fillets at the base, or print several copies so each layer cools longer.", z=w["z"], bbox=w["bbox"])
        fl = obj.get("first_layer") or {}
        if fl and fl.get("contact_area", 0) < 40 and obj["height"] > 20:
            F.add("WARN", "small_base", f"[{name}] only {fl['contact_area']} mm² touches the bed for a {obj['height']} mm tall part",
                  "Add a brim or re-orient onto a larger face.")

    # ---- G-code ----
    if g:
        x0, y0, x1, y1 = bed_of(cfg)
        b = g["extrusion_bounds"]
        if b and (b[0] < x0 - 0.5 or b[1] < y0 - 0.5 or b[2] > x1 + 0.5 or b[3] > y1 + 0.5):
            F.add("BLOCKER", "out_of_bed", f"extrusion reaches {b} outside printable area {[x0, y0, x1, y1]}", "Re-arrange / scale.")
        mvs = gcodemod.first(cfg.get("filament_max_volumetric_speed"), default=None)
        if mvs:
            over = {k: v for k, v in g["p95_volumetric_flow"].items() if v > mvs * 1.05 and k not in ("Custom", "Prime tower")}
            if over:
                F.add("WARN", "flow_limit", f"sustained volumetric flow (95th pct) above the filament limit {mvs} mm³/s: {over}",
                      "Under-extrusion likely on these features: lower their speed or raise temperature.")
        lo = gcodemod.first(cfg.get("nozzle_temperature_range_low"), default=None)
        hi = gcodemod.first(cfg.get("nozzle_temperature_range_high"), default=None)
        nt = [t for t in g["temps"]["nozzle"] if t > 0]
        if lo and hi and nt and (max(nt) > hi or min(nt) < lo):
            F.add("WARN", "nozzle_temp", f"nozzle temps {nt} outside filament range {lo}-{hi}")
        if material in ("ABS", "ASA", "PA", "PC", "PA-CF", "PET-CF", "PAHT-CF", "NYLON"):
            bb = g["layers"][0]["bbox"] if g["layers"] else None
            size = max(bb[2] - bb[0], bb[3] - bb[1]) if bb and bb[0] != math.inf else 0
            if size > 80 and cfg.get("brim_type", "") in ("no_brim", ""):
                F.add("WARN", "warp", f"{material} part {size:.0f} mm across with no brim: corners likely to lift",
                      "Enable a brim (brim_type outer_only, 5-8 mm) and print enclosed.")
    if g and not diag:
        # Stock-slicer fallbacks from the G-code paths.
        best = None
        for L in g["layers"]:
            for feat, x0, y0, x1, y1, _ in L["paths"] or []:
                if feat == "Bridge":
                    ln = math.hypot(x1 - x0, y1 - y0)
                    if best is None or ln > best[0]:
                        best = (ln, L["z"], [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)])
        if best and best[0] >= opts["bridge_warn"]:
            sev = "ERROR" if best[0] >= opts["bridge_error"] else "WARN"
            F.add(sev, "long_bridge", f"longest bridge line is {best[0]:.1f} mm at z={best[1]:.2f}",
                  "Support it or shorten the span.", z=best[1], bbox=best[2])
        ov = [L for L in g["layers"] if L["extrude_len"].get("Overhang wall", 0) > 5]
        if ov and not support_on:
            worst = max(ov, key=lambda L: L["extrude_len"]["Overhang wall"])
            F.add("WARN", "overhang_walls", f"{len(ov)} layers print overhanging walls without support "
                  f"(z {ov[0]['z']:.2f}-{ov[-1]['z']:.2f}, most at z={worst['z']:.2f}: {worst['extrude_len']['Overhang wall']:.0f} mm)",
                  "Check the layer images; add chamfers (<=45°) or supports.", z=worst["z"], bbox=worst["bbox"])
    if stats:
        slow = gcodemod.first(cfg.get("slow_down_layer_time"), default=None)
        lay = stats.get("layers", [])
        if slow and lay:
            fast = [L for L in lay if 0 < L["time"] < slow and L["z"] > 1]
            if len(fast) > 0.2 * len(lay):
                F.add("INFO", "cooling", f"{len(fast)} of {len(lay)} layers finish under {slow}s and will be slowed down for cooling",
                      "Small parts: print 2+ copies at once for better cooling and finish.")
        sm = stats.get("summary", {})
        fil = (sm.get("filaments") or [{}])[0]
        sup_w = (fil.get("support") or {}).get("weight", 0)
        mod_w = (fil.get("model") or {}).get("weight", 0) or 1
        if sup_w > 0.3 * mod_w:
            F.add("INFO", "support_heavy", f"support is {sup_w:.1f} g vs model {mod_w:.1f} g ({100*sup_w/mod_w:.0f}%)",
                  "Consider re-orienting to need less support.")
    F.sort(key=lambda f: SEV_ORDER[f["severity"]])
    # The stock "floating regions" warning is all-or-nothing. With diagnostics we know better: when the only mid-air
    # starts are tiny specks (reported separately as floating_specks), it is not a blocker.
    if diag and not any(f["code"] in ("floating_region", "piece_not_attached") for f in F):
        for f in F:
            if f["code"] == "slicer_warning" and f["severity"] == "BLOCKER" and "floating" in f["message"].lower():
                f["severity"] = "WARN"
                f["message"] += " (diagnostics: only tiny specks start in mid-air, see floating_specks)"
    return F


def render_findings(F, g, outdir, diag, model=None):
    imgs = []
    for f in F:
        if f["code"] in ("dead_end_member",) and model is not None and f.get("ends") and f["ends"][0].get("model_at"):
            p = outdir / f"{f['code']}.png"
            try:
                ends = f["ends"]
                # zoom on the densest cluster: the ends within 25 mm of the first one
                first = np.array(ends[0]["model_at"])
                group = [e for e in ends if np.linalg.norm(np.array(e["model_at"]) - first) < 25] or ends[:1]
                render.mesh_zoom_png(model, [{"at": e["model_at"]} for e in group], p,
                                     title=f"{f['severity']} {f['code']}: red = strut tips that end in air (model coordinates)")
                imgs.append(str(p))
            except Exception as ex:
                print(f"[printcheck] zoom render failed: {ex}")
    pokes = [f for f in F if f["code"] == "pokes_through_plate"]
    if pokes and model is not None:
        p = outdir / "pokes_through_plate.png"
        try:
            render.mesh_marks_png(model, [{"at": f["at"], "normal": f["normal"], "label": f"#{i+1}"} for i, f in enumerate(pokes)],
                                  p, title="ERROR pokes_through_plate (model coordinates)")
            imgs.append(str(p))
        except Exception as ex:
            print(f"[printcheck] mesh render failed: {ex}")
    if not g or not g["layers"]:
        return imgs
    marks3d = []
    done = {(None, "piece_not_attached"), (None, "separate_piece")}
    for obj in (diag or {}).get("objects", []):
        if any(f["code"] in ("piece_not_attached", "separate_piece") for f in F):
            p = outdir / "pieces.png"
            try:
                render.pieces_png(g["layers"], obj, p, title="red = pieces that never connect to the main (grey) part")
                imgs.append(str(p))
            except Exception as ex:
                print(f"[printcheck] pieces render failed: {ex}")
            break
    for f in F:
        if "z" in f and "bbox" in f and f["severity"] in ("BLOCKER", "ERROR", "WARN"):
            if f["code"] in ("piece_not_attached", "separate_piece"):
                continue  # shown in pieces.png
            gi = nearest_gcode_layer(g["layers"], f["z"])
            if gi is None or (gi, f["code"]) in done or len(imgs) >= 10:
                continue
            done.add((gi, f["code"]))
            x0, y0, x1, y1 = f["bbox"]
            p = outdir / f"layer_{gi:04d}_{f['code']}.png"
            render.layer_png(g["layers"], gi, p, marks=[{"bbox": f["bbox"], "label": f["code"]}],
                             title=f"{f['severity']} {f['code']} - layer {gi} z={g['layers'][gi]['z']:.2f} (grey = layer below)")
            imgs.append(str(p))
            marks3d.append({"at": ((x0 + x1) / 2, (y0 + y1) / 2, f["z"]), "label": f["code"]})
    p = outdir / "overview.png"
    render.overview_png(g["layers"], p, marks=marks3d)
    imgs.insert(0, str(p))
    p = outdir / "first_layer.png"
    render.layer_png(g["layers"], 0, p, title="first layer")
    imgs.insert(1, str(p))
    return imgs


def write_report(outdir, ctx, F, imgs):
    sev_count = {s: sum(1 for f in F if f["severity"] == s) for s in SEV_ORDER}
    verdict = "DO NOT PRINT" if sev_count["BLOCKER"] else ("FIX RECOMMENDED" if sev_count["ERROR"] else
              ("PRINTABLE WITH CAVEATS" if sev_count["WARN"] else "READY TO PRINT"))
    st = ctx.get("stats", {}).get("summary", {}) if ctx.get("stats") else {}
    lines = [f"# printcheck: {ctx['model']}", "", f"**Verdict: {verdict}**  ({', '.join(f'{k} {v}' for k, v in sev_count.items())})", ""]
    lines += [f"- Printer: {ctx['presets']['machine']}", f"- Process: {ctx['presets']['process']}",
              f"- Filament: {ctx['presets']['filament']}", f"- Overrides: {ctx['overrides'] or 'none'}",
              f"- Slicer: {ctx['orca']} ({'with diagnostics' if ctx['diag'] else 'stock, no geometric diagnostics'})"]
    if st:
        lines += [f"- Print time: {st.get('time', 0)/3600:.2f} h, layers: {st.get('layer_count')}, "
                  f"filament: {st.get('weight', 0):.1f} g"]
    lines += ["", "## Findings", ""]
    for f in F:
        lines.append(f"- **{f['severity']}** `{f['code']}`: {f['message']}")
        if f.get("fix"):
            lines.append(f"  - Fix: {f['fix']}")
        if f.get("spots"):
            lines.append(f"  - Thin spots (x,y,z → mm): " + "; ".join(f"{s['at']}→{s['min_thickness']}" for s in f["spots"]))
    if not F:
        lines.append("- none")
    lines += ["", "## Images", ""] + [f"- {i}" for i in imgs]
    (outdir / "report.md").write_text("\n".join(lines) + "\n")
    (outdir / "report.json").write_text(json.dumps({"verdict": verdict, "counts": sev_count, "findings": F,
                                                    "images": imgs, "context": {k: v for k, v in ctx.items() if k not in ("stats",)}},
                                                   indent=1, default=str))
    return verdict


def parse_set(items):
    out = {}
    for it in items or []:
        k, v = it.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="printcheck", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?")
    ap.add_argument("--printer"); ap.add_argument("--process"); ap.add_argument("--filament")
    ap.add_argument("--set", action="append", metavar="KEY=VALUE", help="override any OrcaSlicer setting")
    ap.add_argument("--support", choices=["auto", "on", "off"], default=None,
                    help="on = tree(auto) support; off = none; auto = profile default")
    ap.add_argument("--orient", action="store_true", help="let OrcaSlicer auto-orient")
    ap.add_argument("--rotate-x", type=float); ap.add_argument("--rotate-y", type=float); ap.add_argument("--rotate", type=float)
    ap.add_argument("--scale", type=float)
    ap.add_argument("--out", help="output dir (default: <model>.printcheck/)")
    ap.add_argument("--no-mesh", action="store_true", help="skip mesh thickness analysis")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--list", choices=["machine", "process", "filament"], help="list presets matching --printer/--process/--filament text")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--fix", action="store_true",
                    help="after checking, repair dead-end struts and plate pokes into <model>.fixed.stl and re-check "
                         "(up to 3 rounds)")
    a = ap.parse_args(argv)

    if a.fix:
        from . import fix as fixmod
        rest = [x for x in (argv if argv is not None else sys.argv[1:]) if x != "--fix"]
        src = pathlib.Path(a.model).resolve()
        code = main(rest)
        cur = src
        for rnd in range(1, 4):
            rep = json.loads((cur.with_suffix(".printcheck") / "report.json").read_text())
            todo = [f for f in rep["findings"] if f["code"] in ("dead_end_member", "pokes_through_plate")]
            if not todo:
                break
            out = src.with_name(src.stem + ".fixed.stl")
            print(f"[printcheck] fix round {rnd}: {', '.join(sorted({f['code'] for f in todo}))}", flush=True)
            _, actions, unresolved = fixmod.fix(cur, out=out)
            if not actions:
                break
            cur = out
            code = main([str(cur) if x == a.model else x for x in rest])
        print(f"[printcheck] fixed model: {cur}" if cur != src else "[printcheck] nothing the fixer can repair")
        return code

    cfg = load_config()
    pdir = profiles_dir(cfg)
    d = cfg["defaults"]
    machine = a.printer or d["machine"]; process = a.process or d["process"]; filament = a.filament or d["filament"]
    vendor = d.get("vendor")

    if a.list:
        q = {"machine": a.printer, "process": a.process, "filament": a.filament}[a.list] or ""
        idx = presets.index(pdir)
        names = sorted({n for (vd, n), p in idx.items() if vd and p.parent.name == a.list and q.lower() in n.lower()
                        and json.loads(p.read_text()).get("instantiation", "true") != "false"})
        print("\n".join(names))
        return 0
    if not a.model:
        ap.error("model required")

    model = pathlib.Path(a.model).resolve()
    outdir = pathlib.Path(a.out).resolve() if a.out else model.with_suffix(".printcheck")
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)
    overrides = dict(cfg.get("default_overrides", {}))
    if a.support == "on":
        overrides.update({"enable_support": "1", "support_type": "tree(auto)"})
    elif a.support == "off":
        overrides.update({"enable_support": "0"})
    overrides.update(parse_set(a.set))

    mpath = presets.find(pdir, "machine", machine, vendor)
    ppath = presets.find(pdir, "process", process, vendor)
    fpath = presets.find(pdir, "filament", filament, vendor)
    proc_keys = set(presets.resolve(pdir, ppath)); fil_keys = set(presets.resolve(pdir, fpath))
    mach_keys = set(presets.resolve(pdir, mpath))
    ov = {"machine": {}, "process": {}, "filament": {}}
    for k, v in overrides.items():
        dest = "filament" if k in fil_keys else "machine" if (k in mach_keys and k not in proc_keys) else "process"
        ov[dest][k] = v
    mj = presets.write_flat(pdir, mpath, ov["machine"], outdir / "machine.json")
    pj = presets.write_flat(pdir, ppath, ov["process"], outdir / "process.json")
    fj = presets.write_flat(pdir, fpath, ov["filament"], outdir / "filament.json")

    extra = ["--arrange", "1"]
    if a.orient: extra += ["--orient", "1"]
    if a.rotate_x is not None: extra += ["--rotate-x", str(a.rotate_x)]
    if a.rotate_y is not None: extra += ["--rotate-y", str(a.rotate_y)]
    if a.rotate is not None: extra += ["--rotate", str(a.rotate)]
    if a.scale is not None: extra += ["--scale", str(a.scale)]

    orca = find_orca(cfg)
    print(f"[printcheck] slicing {model.name} with {pathlib.Path(orca).name} ...", flush=True)
    sl = run_slice(orca, model, outdir, mj, pj, fj, extra, a.timeout)
    gpath = outdir / "plate_1.gcode"
    g = gcodemod.parse(gpath) if gpath.exists() else None
    stats_p = outdir / "plate_1.statistics.json"
    stats = json.loads(stats_p.read_text()) if stats_p.exists() else None
    diag_p = outdir / "plate_1.diagnostics.json"
    diag = json.loads(diag_p.read_text()) if diag_p.exists() else None

    m = None
    if not a.no_mesh and model.suffix.lower() in (".stl", ".obj", ".3mf", ".ply", ".off"):
        print("[printcheck] analyzing mesh ...", flush=True)
        c = g["config"] if g else presets.resolve(pdir, mpath)
        noz = gcodemod.first(c.get("nozzle_diameter"), default=0.4)
        bx0, by0, bx1, by1 = bed_of({"printable_area": ",".join(c["printable_area"]) if isinstance(c.get("printable_area"), list) else c.get("printable_area", "0x0,256x0,256x256,0x256")})
        try:
            m = meshmod.analyze(model, line_width=lw_of(c, "outer_wall_line_width", noz) if g else noz * 1.05,
                                layer_height=gcodemod.first(c.get("layer_height"), default=0.2),
                                bed=(bx1 - bx0, by1 - by0), max_height=gcodemod.first(c.get("printable_height"), default=None))
        except Exception as ex:
            m = None
            print(f"[printcheck] mesh analysis failed: {ex}")

    opts = {**{"overhang_reach_warn": 1.0, "overhang_reach_error": 3.0, "bridge_warn": 15.0, "bridge_error": 35.0,
               "fragile_island_area": 4.0}, **cfg.get("thresholds", {})}
    joints_res = None
    slices_p = outdir / "plate_1.slices.json"
    if slices_p.exists():
        print("[printcheck] joint audit (voxels from the slicer's layers) ...", flush=True)
        try:
            from . import joints as jointsmod
            joints_res = jointsmod.audit(slices_p, model_path=model if model.suffix.lower() == ".stl" else None)
            (outdir / "joints.json").write_text(json.dumps(joints_res, indent=1))
        except Exception as ex:
            print(f"[printcheck] joint audit failed: {ex}")
    opts["joints"] = joints_res
    F = check_all(m, sl, g, stats, diag, opts)
    imgs = [] if a.no_render else render_findings(F, g, outdir, diag, model)
    ctx = {"model": str(model), "orca": orca, "presets": {"machine": machine, "process": process, "filament": filament},
           "overrides": overrides, "diag": diag is not None, "stats": stats, "mesh": m,
           "slice_seconds": sl["seconds"], "gcode_summary": {k: v for k, v in (g or {}).items() if k not in ("layers", "config")}}
    verdict = write_report(outdir, ctx, F, imgs)
    print((outdir / "report.md").read_text())
    print(f"[printcheck] full output in {outdir}")
    return {"DO NOT PRINT": 3, "FIX RECOMMENDED": 2}.get(verdict, 0)


if __name__ == "__main__":
    sys.exit(main())
