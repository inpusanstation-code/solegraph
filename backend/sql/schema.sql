-- SoleGraph source schema (PostgreSQL 16)
-- Mimics a shoe factory's ERP (orders, purchasing, BOM), MES (production) and QMS (quality).
-- Allowed status values match the enums in ontology/shoe_factory.yaml.
-- Re-runnable: drops and recreates everything.

DROP TABLE IF EXISTS action_log, defects, inspections, lot_consumption, production_orders,
    machines, production_lines, material_lots, purchase_orders, customer_orders, bom_items,
    shoe_models, materials, suppliers, brands CASCADE;

-- ERP -----------------------------------------------------------------------
CREATE TABLE brands (
    brand_id    text PRIMARY KEY,
    name        text NOT NULL,
    country     text NOT NULL
);

CREATE TABLE suppliers (
    supplier_id       text PRIMARY KEY,
    name              text NOT NULL,
    country           text NOT NULL,
    material_category text NOT NULL,
    lead_time_days    integer NOT NULL CHECK (lead_time_days > 0),
    rating            numeric(2,1) NOT NULL CHECK (rating BETWEEN 0 AND 5)
);

CREATE TABLE materials (
    material_id text PRIMARY KEY,
    name        text NOT NULL,
    category    text NOT NULL CHECK (category IN ('leather','mesh','eva','rubber','adhesive','thread')),
    unit        text NOT NULL
);

CREATE TABLE shoe_models (
    model_id text PRIMARY KEY,
    brand_id text NOT NULL REFERENCES brands,
    name     text NOT NULL,
    category text NOT NULL,
    season   text NOT NULL
);

CREATE TABLE bom_items (
    model_id     text NOT NULL REFERENCES shoe_models,
    material_id  text NOT NULL REFERENCES materials,
    component    text NOT NULL,
    qty_per_pair numeric(8,3) NOT NULL CHECK (qty_per_pair > 0),
    PRIMARY KEY (model_id, material_id, component)
);

CREATE TABLE customer_orders (
    order_id  text PRIMARY KEY,
    brand_id  text NOT NULL REFERENCES brands,
    model_id  text NOT NULL REFERENCES shoe_models,
    qty_pairs integer NOT NULL CHECK (qty_pairs > 0),
    due_date  date NOT NULL,
    status    text NOT NULL CHECK (status IN ('open','in_production','shipped','cancelled'))
);

CREATE TABLE purchase_orders (
    po_id         text PRIMARY KEY,
    supplier_id   text NOT NULL REFERENCES suppliers,
    material_id   text NOT NULL REFERENCES materials,
    qty           numeric(12,2) NOT NULL CHECK (qty > 0),
    ordered_at    date NOT NULL,
    promised_date date NOT NULL,
    received_date date,
    status        text NOT NULL CHECK (status IN ('open','received','late','cancelled'))
);

CREATE TABLE material_lots (
    lot_id      text PRIMARY KEY,
    material_id text NOT NULL REFERENCES materials,
    supplier_id text NOT NULL REFERENCES suppliers,
    po_id       text REFERENCES purchase_orders,
    received_at date NOT NULL,
    qty         numeric(12,2) NOT NULL CHECK (qty > 0),
    status      text NOT NULL CHECK (status IN ('available','quarantined','consumed'))
);

-- MES -----------------------------------------------------------------------
CREATE TABLE production_lines (
    line_id text PRIMARY KEY,
    name    text NOT NULL,
    process text NOT NULL CHECK (process IN ('cutting','stitching','stockfitting','assembly','finishing'))
);

CREATE TABLE machines (
    machine_id   text PRIMARY KEY,
    line_id      text NOT NULL REFERENCES production_lines,
    machine_type text NOT NULL,
    installed_at date NOT NULL
);

CREATE TABLE production_orders (
    prod_order_id text PRIMARY KEY,
    order_id      text NOT NULL REFERENCES customer_orders,
    line_id       text NOT NULL REFERENCES production_lines,
    planned_start date NOT NULL,
    planned_end   date NOT NULL CHECK (planned_end >= planned_start),
    qty_planned   integer NOT NULL CHECK (qty_planned > 0),
    qty_good      integer,
    status        text NOT NULL CHECK (status IN ('planned','in_progress','done','on_hold'))
);

CREATE TABLE lot_consumption (
    prod_order_id text NOT NULL REFERENCES production_orders,
    lot_id        text NOT NULL REFERENCES material_lots,
    qty_used      numeric(12,2) NOT NULL CHECK (qty_used > 0),
    PRIMARY KEY (prod_order_id, lot_id)
);

-- QMS -----------------------------------------------------------------------
CREATE TABLE inspections (
    inspection_id text PRIMARY KEY,
    prod_order_id text NOT NULL REFERENCES production_orders,
    inspected_at  date NOT NULL,
    sample_size   integer NOT NULL CHECK (sample_size > 0),
    defect_count  integer NOT NULL CHECK (defect_count >= 0),
    result        text NOT NULL CHECK (result IN ('pass','fail'))
);

CREATE TABLE defects (
    defect_id     text PRIMARY KEY,
    inspection_id text NOT NULL REFERENCES inspections,
    machine_id    text REFERENCES machines,
    defect_type   text NOT NULL CHECK (defect_type IN ('bond_gap','stitching','stain','size','color_mismatch')),
    severity      text NOT NULL CHECK (severity IN ('minor','major','critical'))
);

-- Audit log for ontology actions (not an ontology object) ---------------------
CREATE TABLE action_log (
    action_id   bigserial PRIMARY KEY,
    action_type text NOT NULL,
    parameters  jsonb NOT NULL,
    status      text NOT NULL CHECK (status IN ('proposed','approved','rejected','applied','failed')),
    proposed_by text NOT NULL,
    decided_by  text,
    note        text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    decided_at  timestamptz
);

CREATE INDEX ON material_lots (material_id, received_at);
CREATE INDEX ON lot_consumption (lot_id);
CREATE INDEX ON inspections (prod_order_id);
CREATE INDEX ON defects (inspection_id);
CREATE INDEX ON production_orders (order_id);
