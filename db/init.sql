-- HR/IT Helpdesk Agent - PostgreSQL Schema and Seed Data
-- Auto-executed on first Docker boot via /docker-entrypoint-initdb.d/

CREATE TABLE IF NOT EXISTS employees (
    employee_id VARCHAR(10) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    department VARCHAR(80) NOT NULL,
    role VARCHAR(100) NOT NULL,
    manager_id VARCHAR(10),
    manager_name VARCHAR(120),
    location VARCHAR(80) NOT NULL,
    joined_date DATE NOT NULL,
    email VARCHAR(160) UNIQUE NOT NULL,
    phone VARCHAR(30) NOT NULL,
    gov_id VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS leave_balances (
    employee_id VARCHAR(10) PRIMARY KEY REFERENCES employees(employee_id) ON DELETE CASCADE,
    annual_total INT NOT NULL CHECK (annual_total >= 0),
    annual_used INT NOT NULL CHECK (annual_used >= 0),
    sick_total INT NOT NULL CHECK (sick_total >= 0),
    sick_used INT NOT NULL CHECK (sick_used >= 0),
    casual_total INT NOT NULL CHECK (casual_total >= 0),
    casual_used INT NOT NULL CHECK (casual_used >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS it_assets (
    asset_id VARCHAR(20) PRIMARY KEY,
    employee_id VARCHAR(10) NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    device_type VARCHAR(40) NOT NULL,
    model VARCHAR(120) NOT NULL,
    serial_number VARCHAR(80) UNIQUE NOT NULL,
    assigned_date DATE NOT NULL,
    warranty_expiry DATE NOT NULL,
    status VARCHAR(30) NOT NULL CHECK (status IN ('active', 'warranty_expired', 'maintenance', 'retired'))
);

CREATE SEQUENCE IF NOT EXISTS ticket_id_seq START WITH 1 INCREMENT BY 1;

CREATE TABLE IF NOT EXISTS tickets (
    id SERIAL PRIMARY KEY,
    ticket_id VARCHAR(20) UNIQUE NOT NULL DEFAULT ('TKT-' || LPAD(nextval('ticket_id_seq')::TEXT, 4, '0')),
    employee_id VARCHAR(10) NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    category VARCHAR(10) NOT NULL CHECK (category IN ('HR', 'IT')),
    subject VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    priority VARCHAR(10) NOT NULL DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    monday_item_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed 10 employees (E101 through E110) with realistic mock PII
INSERT INTO employees (employee_id, full_name, department, role, manager_id, manager_name, location, joined_date, email, phone, gov_id) VALUES
    ('E101', 'Arjun Sharma',    'Engineering', 'Staff Backend Engineer',     'E108', 'Kavita Nair',      'Bengaluru', '2021-03-15', 'arjun.sharma@acmecorp.com',    '+91-98201-44510', 'ABCDE1234F'),
    ('E102', 'Meera Iyer',      'Product',     'Product Manager',            'E109', 'Rohan Deshmukh',   'Mumbai',    '2022-06-01', 'meera.iyer@acmecorp.com',      '+91-98112-33421', 'BCPMI4821K'),
    ('E103', 'Vikram Rao',      'Engineering', 'DevOps Engineer',            'E101', 'Arjun Sharma',     'Hyderabad', '2023-01-10', 'vikram.rao@acmecorp.com',      '+91-99001-77632', 'CDVRP9012M'),
    ('E104', 'Ananya Verma',    'Design',      'Senior Product Designer',    'E109', 'Rohan Deshmukh',   'Pune',      '2022-09-19', 'ananya.verma@acmecorp.com',    '+91-98330-55814', 'DEAVW3104N'),
    ('E105', 'Siddharth Menon', 'Finance',     'Financial Analyst',          'E110', 'Priya Kulkarni',   'Mumbai',    '2023-07-03', 'siddharth.menon@acmecorp.com', '+91-98450-11298', 'EFSMX6745P'),
    ('E106', 'Neha Kapoor',     'People Ops',  'HR Business Partner',        'E110', 'Priya Kulkarni',   'Delhi NCR', '2021-11-22', 'neha.kapoor@acmecorp.com',     '+91-98711-66203', 'FGNKP2289Q'),
    ('E107', 'Karthik Subram',  'IT Support',  'IT Systems Administrator',   'E108', 'Kavita Nair',      'Chennai',   '2020-08-14', 'karthik.subram@acmecorp.com',  '+91-98402-88345', 'GHKTS5510R'),
    ('E108', 'Kavita Nair',     'Engineering', 'VP of Engineering',          NULL,   'Executive Board',  'Bengaluru', '2019-04-02', 'kavita.nair@acmecorp.com',     '+91-98860-20911', 'HJKVN7732S'),
    ('E109', 'Rohan Deshmukh',  'Product',     'Director of Product',        NULL,   'Executive Board',  'Mumbai',    '2020-02-17', 'rohan.deshmukh@acmecorp.com',  '+91-98204-99401', 'JKRDM1198T'),
    ('E110', 'Priya Kulkarni',  'Operations',  'Head of People & Finance',   NULL,   'Executive Board',  'Pune',      '2019-10-07', 'priya.kulkarni@acmecorp.com',  '+91-98220-41209', 'KLPKL8841V')
ON CONFLICT (employee_id) DO NOTHING;

-- Seed leave balances (Mandatory: E102 = 12 annual, 7 sick, 4 casual remaining)
INSERT INTO leave_balances (employee_id, annual_total, annual_used, sick_total, sick_used, casual_total, casual_used) VALUES
    ('E101', 20, 5,  10, 1, 6, 1),
    ('E102', 20, 8,  10, 3, 6, 2),
    ('E103', 20, 10, 10, 2, 6, 3),
    ('E104', 20, 4,  10, 0, 6, 2),
    ('E105', 20, 6,  10, 4, 6, 1),
    ('E106', 20, 7,  10, 1, 6, 0),
    ('E107', 20, 12, 10, 2, 6, 4),
    ('E108', 20, 3,  10, 0, 6, 1),
    ('E109', 20, 9,  10, 2, 6, 2),
    ('E110', 20, 11, 10, 1, 6, 3)
ON CONFLICT (employee_id) DO NOTHING;

-- Seed IT assets (Mandatory: E102 -> AST-002, ThinkPad X1 Carbon Gen 11, warranty_expired)
INSERT INTO it_assets (asset_id, employee_id, device_type, model, serial_number, assigned_date, warranty_expiry, status) VALUES
    ('AST-001', 'E101', 'Laptop',  'MacBook Pro 14 M3 Pro',     'C02Z91AXMD6R', '2024-03-18', '2027-03-18', 'active'),
    ('AST-002', 'E102', 'Laptop',  'ThinkPad X1 Carbon Gen 11', 'PF4X92K1M02',  '2022-06-05', '2025-06-05', 'warranty_expired'),
    ('AST-003', 'E103', 'Laptop',  'Dell Latitude 7440',        'DL7440IN901',  '2023-01-15', '2026-01-15', 'warranty_expired'),
    ('AST-004', 'E104', 'Laptop',  'MacBook Pro 16 M2 Pro',     'C02W83BYLK9P', '2023-09-20', '2026-09-20', 'warranty_expired'),
    ('AST-005', 'E105', 'Laptop',  'ThinkPad T14 Gen 4',        'PF4T14N8821',  '2023-07-08', '2026-07-08', 'active'),
    ('AST-006', 'E106', 'Laptop',  'HP EliteBook 840 G10',      '5CG3291LMP',   '2024-01-12', '2027-01-12', 'active'),
    ('AST-007', 'E107', 'Laptop',  'Dell Precision 5680',       'DP5680IT007',  '2024-05-01', '2027-05-01', 'active'),
    ('AST-008', 'E108', 'Laptop',  'MacBook Pro 14 M3 Max',     'C02A11MXV08',  '2024-04-10', '2027-04-10', 'active'),
    ('AST-009', 'E109', 'Laptop',  'MacBook Air 15 M3',         'C02M33AIR09',  '2024-08-22', '2027-08-22', 'active'),
    ('AST-010', 'E110', 'Laptop',  'ThinkPad X1 Carbon Gen 12', 'PF5X1C12P10',  '2024-11-05', '2027-11-05', 'active'),
    ('AST-011', 'E101', 'Monitor', 'Dell UltraSharp U2723QE',   'CN0U2723A11',  '2024-03-18', '2027-03-18', 'active'),
    ('AST-012', 'E102', 'Monitor', 'LG UltraFine 27UN850',      'LG27U850B12',  '2023-02-10', '2026-02-10', 'active')
ON CONFLICT (asset_id) DO NOTHING;

-- Seed sample historical tickets
INSERT INTO tickets (employee_id, category, subject, description, priority, status) VALUES
    ('E103', 'IT', 'VPN certificate renewal', 'WireGuard VPN client certificate expires at end of month and needs rotation.', 'medium', 'in_progress'),
    ('E105', 'HR', 'Meal expense reimbursement inquiry', 'Follow-up on November client dinner receipt submission.', 'low', 'open')
ON CONFLICT DO NOTHING;
