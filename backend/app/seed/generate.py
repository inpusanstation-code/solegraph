"""Deterministic synthetic data for a shoe OEM factory.

Same seed -> same data, so demos and tests are reproducible. Two patterns are
planted on purpose so the demo scenarios have something real to find:

* SC-1 (delay impact): EVA supplier SUP-EVA-1 has open purchase orders due in early
  December. Delaying them pushes production of several open customer orders.
* SC-2 (root cause): adhesive lot BAD_LOT_ID was received in November and caused a
  spike of bond_gap defects in every production order that consumed it. A sewing
  machine (BAD_MACHINE_ID) adds a smaller stitching-defect spike in late October.
"""

import math
import random
from collections import defaultdict
from datetime import date, timedelta

TODAY = date(2026, 12, 1)  # fixed "now" so the data never drifts
START = date(2026, 9, 1)

DELAY_SUPPLIER_ID = "SUP-EVA-1"
RUSH_ORDER_ID = "CO-0151"
BAD_ADHESIVE_ID = "MAT-ADH-02"
BAD_LOT_ID = "LOT-ADH-02-1110"
BAD_MACHINE_ID = "M-STI1-03"
BAD_MACHINE_WINDOW = (date(2026, 10, 15), date(2026, 11, 5))

BRANDS = [
    ("BR-STRIDER", "Strider", "US"),
    ("BR-KUMO", "Kumo", "JP"),
    ("BR-NORDLAUF", "Nordlauf", "DE"),
    ("BR-VELOX", "Velox", "IT"),
    ("BR-HANBIT", "Hanbit", "KR"),
]

# category -> (unit, qty_per_pair range, component, [material names])
MATERIAL_CATALOG = {
    "leather": (
        "sqft",
        (1.2, 2.0),
        "upper",
        ["Full-grain cowhide", "Suede split", "Nubuck", "Synthetic PU leather", "Kangaroo leather"],
    ),
    "mesh": (
        "m2",
        (0.15, 0.3),
        "upper",
        ["Engineered knit", "Air mesh", "Ripstop nylon", "Recycled PET mesh", "Spacer mesh"],
    ),
    "eva": (
        "kg",
        (0.18, 0.3),
        "midsole",
        ["Standard EVA", "Super-critical EVA", "EVA-rubber blend", "Phylon EVA", "Bio-based EVA"],
    ),
    "rubber": (
        "kg",
        (0.15, 0.25),
        "outsole",
        ["Carbon rubber", "Blown rubber", "Gum rubber", "Non-marking rubber", "Recycled rubber"],
    ),
    "adhesive": (
        "kg",
        (0.02, 0.04),
        "adhesive",
        [
            "Water-based PU adhesive",
            "Solvent PU adhesive",
            "Hot-melt adhesive",
            "Primer UV-curing",
            "Neoprene cement",
        ],
    ),
    "thread": (
        "m",
        (25, 40),
        "thread",
        [
            "Bonded nylon thread",
            "Polyester thread",
            "Kevlar thread",
            "Waxed cotton thread",
            "Recycled poly thread",
        ],
    ),
}
CATEGORY_CODE = {
    "leather": "LEA",
    "mesh": "MSH",
    "eva": "EVA",
    "rubber": "RUB",
    "adhesive": "ADH",
    "thread": "THR",
}

SUPPLIER_NAMES = {
    "leather": [("Daehan Leather", "KR"), ("Saigon Hide Co.", "VN")],
    "mesh": [("Busan Textile", "KR"), ("Taipei Knitworks", "TW")],
    "eva": [("Gimhae Foam", "KR"), ("Dongguan EVA Tech", "CN")],
    "rubber": [("Yangsan Rubber", "KR"), ("Jakarta Polymer", "ID")],
    "adhesive": [("Nakdong Chemical", "KR"), ("Osaka Bond", "JP")],
    "thread": [("Sasang Thread", "KR"), ("Hanoi Yarn", "VN")],
}

LINES = [
    ("L-CUT1", "Cutting line 1", "cutting", "cutting press"),
    ("L-STI1", "Stitching line 1", "stitching", "sewing machine"),
    ("L-STF1", "Stockfitting line 1", "stockfitting", "EVA injection press"),
    ("L-ASM1", "Assembly line 1", "assembly", "sole press"),
    ("L-ASM2", "Assembly line 2", "assembly", "sole press"),
    ("L-ASM3", "Assembly line 3", "assembly", "sole press"),
    ("L-FIN1", "Finishing line 1", "finishing", "finishing station"),
]
ASSEMBLY_LINES = ["L-ASM1", "L-ASM2", "L-ASM3"]

DEFECT_TYPES = ["bond_gap", "stitching", "stain", "size", "color_mismatch"]
DEFECT_WEIGHTS = [0.25, 0.25, 0.25, 0.1, 0.15]


def _poisson(rng: random.Random, lam: float) -> int:
    threshold, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= threshold:
            return k
        k += 1


def _day(rng: random.Random, lo: date, hi: date) -> date:
    return lo + timedelta(days=rng.randint(0, (hi - lo).days))


def generate(seed: int = 42) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    t: dict[str, list[dict]] = defaultdict(list)

    t["brands"] = [{"brand_id": b, "name": n, "country": c} for b, n, c in BRANDS]

    # Suppliers: two per material category
    supplier_for: dict[str, list[str]] = {}
    for cat, names in SUPPLIER_NAMES.items():
        ids = []
        for i, (name, country) in enumerate(names, start=1):
            sid = f"SUP-{CATEGORY_CODE[cat]}-{i}"
            ids.append(sid)
            t["suppliers"].append(
                {
                    "supplier_id": sid,
                    "name": name,
                    "country": country,
                    "material_category": cat,
                    "lead_time_days": rng.randint(7, 21),
                    "rating": round(rng.uniform(3.2, 4.9), 1),
                }
            )
        supplier_for[cat] = ids
    lead_time = {s["supplier_id"]: s["lead_time_days"] for s in t["suppliers"]}

    # Materials: five per category, alternating primary supplier
    materials_by_cat: dict[str, list[str]] = defaultdict(list)
    material_supplier: dict[str, str] = {}
    for cat, (unit, _, _, names) in MATERIAL_CATALOG.items():
        for i, name in enumerate(names, start=1):
            mid = f"MAT-{CATEGORY_CODE[cat]}-{i:02d}"
            t["materials"].append({"material_id": mid, "name": name, "category": cat, "unit": unit})
            materials_by_cat[cat].append(mid)
            material_supplier[mid] = supplier_for[cat][(i - 1) % 2]

    # Shoe models (4 per brand) and their BOM
    categories = ["running", "trail", "court", "lifestyle"]
    bom: dict[str, list[dict]] = {}
    for b_idx, (brand_id, brand_name, _) in enumerate(BRANDS):
        for m in range(4):
            model_id = f"MDL-{b_idx + 1}{m + 1:02d}"
            t["shoe_models"].append(
                {
                    "model_id": model_id,
                    "brand_id": brand_id,
                    "name": f"{brand_name} {['Aero', 'Ridge', 'Volley', 'Street'][m]} {rng.randint(1, 9)}",
                    "category": categories[m],
                    "season": rng.choice(["FW26", "SS27"]),
                }
            )
            upper_cat = "mesh" if categories[m] in ("running", "trail") else "leather"
            items = []
            for cat in (upper_cat, "eva", "rubber", "adhesive", "thread"):
                _, (lo, hi), component, _ = MATERIAL_CATALOG[cat]
                pool = materials_by_cat[cat]
                # The suspect adhesive is common so the defect spike is visible
                mid = (
                    BAD_ADHESIVE_ID
                    if cat == "adhesive" and rng.random() < 0.5
                    else rng.choice(pool)
                )
                items.append(
                    {
                        "model_id": model_id,
                        "material_id": mid,
                        "component": component,
                        "qty_per_pair": round(rng.uniform(lo, hi), 3),
                    }
                )
            bom[model_id] = items
            t["bom_items"].extend(items)

    # Lines and machines
    for line_id, name, process, mtype in LINES:
        t["production_lines"].append({"line_id": line_id, "name": name, "process": process})
        for k in range(1, 5):
            t["machines"].append(
                {
                    "machine_id": f"M-{line_id[2:]}-{k:02d}",
                    "line_id": line_id,
                    "machine_type": mtype,
                    "installed_at": date(rng.randint(2016, 2024), rng.randint(1, 12), 1),
                }
            )
    machines_by_line = defaultdict(list)
    for mch in t["machines"]:
        machines_by_line[mch["line_id"]].append(mch["machine_id"])

    # Purchase orders and lots: each material reordered every ~2 weeks
    lots_by_material: dict[str, list[dict]] = defaultdict(list)
    po_n = 0
    for mat in t["materials"]:
        mid = mat["material_id"]
        sid = material_supplier[mid]
        ordered = START - timedelta(days=rng.randint(10, 25))
        while ordered <= TODAY:
            po_n += 1
            po_id = f"PO-{po_n:04d}"
            promised = ordered + timedelta(days=lead_time[sid])
            if sid == DELAY_SUPPLIER_ID and TODAY < promised:
                promised = TODAY + timedelta(days=rng.randint(2, 9))
            qty = round(
                rng.uniform(800, 3000) if mat["unit"] != "m" else rng.uniform(60000, 150000), 2
            )
            if promised <= TODAY:
                late = rng.random() < 0.15
                received = promised + timedelta(
                    days=rng.randint(2, 6) if late else rng.randint(-1, 1)
                )
                received = min(received, TODAY)
                status = "late" if late else "received"
            else:
                received, status = None, "open"
            t["purchase_orders"].append(
                {
                    "po_id": po_id,
                    "supplier_id": sid,
                    "material_id": mid,
                    "qty": qty,
                    "ordered_at": ordered,
                    "promised_date": promised,
                    "received_date": received,
                    "status": status,
                }
            )
            if received is not None:
                lot_id = f"LOT-{mid[4:]}-{received:%m%d}"
                if mid == BAD_ADHESIVE_ID and date(2026, 11, 8) <= received <= date(2026, 11, 14):
                    lot_id = BAD_LOT_ID
                if any(lt["lot_id"] == lot_id for lt in lots_by_material[mid]):
                    lot_id += f"-{po_n}"
                lot = {
                    "lot_id": lot_id,
                    "material_id": mid,
                    "supplier_id": sid,
                    "po_id": po_id,
                    "received_at": received,
                    "qty": qty,
                    "status": "available",
                }
                lots_by_material[mid].append(lot)
                t["material_lots"].append(lot)
            ordered += timedelta(days=rng.randint(12, 16))

    # Guarantee the planted bad lot exists exactly once
    adh_lots = lots_by_material[BAD_ADHESIVE_ID]
    if not any(lt["lot_id"] == BAD_LOT_ID for lt in adh_lots):
        target = min(adh_lots, key=lambda lt: abs((lt["received_at"] - date(2026, 11, 10)).days))
        target["lot_id"] = BAD_LOT_ID

    # Customer orders and production orders
    po_counter = 0
    for n in range(1, 151):
        brand_idx = rng.randrange(len(BRANDS))
        model = t["shoe_models"][brand_idx * 4 + rng.randrange(4)]
        due = _day(rng, date(2026, 10, 1), date(2027, 1, 31))
        qty = rng.randrange(600, 4800, 100)
        order_id = f"CO-{n:04d}"
        t["customer_orders"].append(
            {
                "order_id": order_id,
                "brand_id": model["brand_id"],
                "model_id": model["model_id"],
                "qty_pairs": qty,
                "due_date": due,
                "status": "open",
            }
        )
        splits = 2 if qty >= 2400 else 1
        for s in range(splits):
            po_counter += 1
            start = due - timedelta(days=rng.randint(21, 35)) + timedelta(days=s * 6)
            end = start + timedelta(days=rng.randint(5, 10))
            if end < TODAY:
                status = "done"
            elif start <= TODAY:
                status = "in_progress"
            else:
                status = "planned"
            part = qty // splits
            t["production_orders"].append(
                {
                    "prod_order_id": f"PRD-{po_counter:04d}",
                    "order_id": order_id,
                    "line_id": rng.choice(ASSEMBLY_LINES),
                    "planned_start": start,
                    "planned_end": end,
                    "qty_planned": part,
                    "qty_good": part - rng.randint(0, part // 50) if status == "done" else None,
                    "status": status,
                    "_model_id": model["model_id"],
                }
            )

    # Planted rush order (SC-1): a short-deadline order whose production starts
    # right after a delay-supplier delivery, so a few days' delay makes it late.
    delayed_po = min(
        (
            po
            for po in t["purchase_orders"]
            if po["supplier_id"] == DELAY_SUPPLIER_ID and po["status"] == "open"
        ),
        key=lambda po: (po["promised_date"], po["po_id"]),
    )
    rush_model = next(
        b["model_id"] for b in t["bom_items"] if b["material_id"] == delayed_po["material_id"]
    )
    rush_brand = next(m["brand_id"] for m in t["shoe_models"] if m["model_id"] == rush_model)
    rush_start = delayed_po["promised_date"] + timedelta(days=1)
    t["customer_orders"].append(
        {
            "order_id": RUSH_ORDER_ID,
            "brand_id": rush_brand,
            "model_id": rush_model,
            "qty_pairs": 1200,
            "due_date": rush_start + timedelta(days=8),
            "status": "open",
        }
    )
    po_counter += 1
    t["production_orders"].append(
        {
            "prod_order_id": f"PRD-{po_counter:04d}",
            "order_id": RUSH_ORDER_ID,
            "line_id": ASSEMBLY_LINES[0],
            "planned_start": rush_start,
            "planned_end": rush_start + timedelta(days=6),
            "qty_planned": 1200,
            "qty_good": None,
            "status": "planned",
            "_model_id": rush_model,
        }
    )

    order_status = {}
    for p in t["production_orders"]:
        cur = order_status.get(p["order_id"], [])
        order_status[p["order_id"]] = [*cur, p["status"]]
    for co in t["customer_orders"]:
        statuses = order_status[co["order_id"]]
        if all(s == "done" for s in statuses) and co["due_date"] <= TODAY:
            co["status"] = "shipped"
        elif any(s in ("in_progress", "done") for s in statuses):
            co["status"] = "in_production"

    # Lot consumption: each started production order uses the newest lot received before it started
    consumed_lot = defaultdict(set)
    for p in t["production_orders"]:
        if p["status"] == "planned":
            continue
        for item in bom[p["_model_id"]]:
            candidates = [
                lt
                for lt in lots_by_material[item["material_id"]]
                if lt["received_at"] <= p["planned_start"]
            ]
            if not candidates:
                continue
            lot = max(candidates, key=lambda lt: lt["received_at"])
            t["lot_consumption"].append(
                {
                    "prod_order_id": p["prod_order_id"],
                    "lot_id": lot["lot_id"],
                    "qty_used": round(p["qty_planned"] * item["qty_per_pair"], 2),
                }
            )
            consumed_lot[p["prod_order_id"]].add(lot["lot_id"])

    # Older lots are used up
    for lot in t["material_lots"]:
        if lot["received_at"] < TODAY - timedelta(days=35):
            lot["status"] = "consumed"

    # Inspections and defects
    insp_n = defect_n = 0
    for p in t["production_orders"]:
        if p["status"] == "planned":
            continue
        n_insp = 2 if p["status"] == "done" else 1
        for k in range(n_insp):
            insp_n += 1
            inspected = min(p["planned_start"] + timedelta(days=3 + k * 4), TODAY)
            sample = rng.randrange(80, 201, 10)
            defects = [
                rng.choices(DEFECT_TYPES, DEFECT_WEIGHTS)[0] for _ in range(_poisson(rng, 1.2))
            ]
            if BAD_LOT_ID in consumed_lot[p["prod_order_id"]]:
                defects += ["bond_gap"] * _poisson(rng, 5)
            in_window = BAD_MACHINE_WINDOW[0] <= inspected <= BAD_MACHINE_WINDOW[1]
            bad_machine_hits = _poisson(rng, 1.2) if in_window else 0
            inspection_id = f"INS-{insp_n:04d}"
            for d_type in defects:
                defect_n += 1
                machine = None
                if d_type == "bond_gap" and rng.random() < 0.4:
                    machine = rng.choice(machines_by_line[p["line_id"]])
                elif d_type == "stitching" and rng.random() < 0.4:
                    machine = rng.choice(machines_by_line["L-STI1"])
                t["defects"].append(
                    {
                        "defect_id": f"DEF-{defect_n:05d}",
                        "inspection_id": inspection_id,
                        "machine_id": machine,
                        "defect_type": d_type,
                        "severity": rng.choices(["minor", "major", "critical"], [0.6, 0.3, 0.1])[0],
                    }
                )
            for _ in range(bad_machine_hits):
                defect_n += 1
                t["defects"].append(
                    {
                        "defect_id": f"DEF-{defect_n:05d}",
                        "inspection_id": inspection_id,
                        "machine_id": BAD_MACHINE_ID,
                        "defect_type": "stitching",
                        "severity": rng.choices(["minor", "major"], [0.5, 0.5])[0],
                    }
                )
            count = len(defects) + bad_machine_hits
            t["inspections"].append(
                {
                    "inspection_id": inspection_id,
                    "prod_order_id": p["prod_order_id"],
                    "inspected_at": inspected,
                    "sample_size": sample,
                    "defect_count": count,
                    "result": "fail" if count / sample > 0.04 else "pass",
                }
            )

    for p in t["production_orders"]:
        del p["_model_id"]
    return dict(t)
