-- 009_transport_inventory.sql
-- Transport routes, stops, capacity-enforced assignments, and inventory stock/movements.

CREATE TABLE IF NOT EXISTS transport_routes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    vehicle_no TEXT NOT NULL DEFAULT '',
    driver_name TEXT NOT NULL DEFAULT '',
    driver_phone TEXT NOT NULL DEFAULT '',
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    monthly_fee_paise INTEGER NOT NULL DEFAULT 0 CHECK (monthly_fee_paise >= 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transport_stops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id INTEGER NOT NULL REFERENCES transport_routes(id) ON DELETE CASCADE,
    stop_name TEXT NOT NULL,
    stop_order INTEGER NOT NULL DEFAULT 1,
    pickup_time TEXT NOT NULL DEFAULT '',
    UNIQUE (route_id, stop_name)
);

CREATE TABLE IF NOT EXISTS transport_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    route_id INTEGER NOT NULL REFERENCES transport_routes(id),
    stop_id INTEGER NULL REFERENCES transport_stops(id),
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'CANCELLED')),
    assigned_on TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (academic_year_id, student_id)
);

CREATE INDEX IF NOT EXISTS idx_transport_assign_route
    ON transport_assignments(academic_year_id, route_id, status);

CREATE TABLE IF NOT EXISTS inventory_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    unit TEXT NOT NULL DEFAULT 'pcs',
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    min_stock INTEGER NOT NULL DEFAULT 5 CHECK (min_stock >= 0),
    unit_cost_paise INTEGER NOT NULL DEFAULT 0 CHECK (unit_cost_paise >= 0),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES inventory_items(id) ON DELETE CASCADE,
    delta_qty INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    moved_by_user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);
