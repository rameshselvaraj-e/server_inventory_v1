from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, Response
import mysql.connector
from mysql.connector import Error
from datetime import date, datetime
import os, io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

app = Flask(__name__)

# ─── SECRET KEY ───────────────────────────────────────────────────────────────
# Flask uses this to sign session cookies (required for flash() messages).
# NEVER hardcode this in source code — load from environment variable instead.
#
# Set it once on your server / machine:
#
#   Linux / macOS (.bashrc or .bash_profile):
#     export FLASK_SECRET_KEY="bb8175e8ec55f76cb1d0a7f510e78c1b1ef2ba4e5852c493aa85aceb80ac3751"
#
#   Windows CMD:
#     set FLASK_SECRET_KEY=bb8175e8ec55f76cb1d0a7f510e78c1b1ef2ba4e5852c493aa85aceb80ac3751
#
#   Windows PowerShell:
#     $env:FLASK_SECRET_KEY="bb8175e8ec55f76cb1d0a7f510e78c1b1ef2ba4e5852c493aa85aceb80ac3751"
#
#   .env file (load with python-dotenv):
#     FLASK_SECRET_KEY=bb8175e8ec55f76cb1d0a7f510e78c1b1ef2ba4e5852c493aa85aceb80ac3751
#
# Generate a new strong key any time:
#   python3 -c "import secrets; print(secrets.token_hex(32))"
#
_secret = os.environ.get('FLASK_SECRET_KEY')
if not _secret:
    import warnings, secrets as _sec
    warnings.warn(
        "\n[InfraVault] FLASK_SECRET_KEY is not set. "
        "Using a random key — sessions reset on every restart. "
        "Set FLASK_SECRET_KEY before deploying to production.",
        stacklevel=2
    )
    _secret = _sec.token_hex(32)   # safe for dev; breaks sessions on restart

app.secret_key = _secret

# ─── DB CONFIG ────────────────────────────────────────────────────────────────
DB_CONFIG = {
    'host':     os.environ.get('DB_HOST',     'localhost'),
    'database': os.environ.get('DB_NAME',     'server_inventory'),
    'user':     os.environ.get('DB_USER',     'itadmin'),
    'password': os.environ.get('DB_PASSWORD', 'Itadmin@123'),
    'port':     int(os.environ.get('DB_PORT', 3306)),
    'autocommit': True
}

def get_db():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        print(f"DB Connection error: {e}")
        return None

def query(sql, params=None, fetchone=False):
    """
    Execute a SQL statement.
    - SELECT + fetchone=True  → dict or {}   (never None)
    - SELECT + fetchone=False → list          (never None)
    - INSERT/UPDATE/DELETE    → lastrowid int (or None on error)
    """
    conn = get_db()
    if not conn:
        # DB unreachable: return safe empty values so callers don't crash
        return {} if fetchone else []
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params or ())
        if sql.strip().upper().startswith('SELECT'):
            result = cursor.fetchone() if fetchone else cursor.fetchall()
            # fetchone returns None when 0 rows match — normalise to {}
            return result if result is not None else ({} if fetchone else [])
        conn.commit()
        return cursor.lastrowid
    except Error as e:
        print(f"Query error: {e}")
        return {} if fetchone else []
    finally:
        conn.close()

# ═══════════════════════════════════════════════════════════════════════════════
# PHYSICAL INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/physical')
def physical_list():
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    sql = "SELECT * FROM physical_inventory WHERE 1=1"
    params = []
    if search:
        sql += " AND (hostname LIKE %s OR ip_address LIKE %s OR asset_tag LIKE %s OR manufacturer LIKE %s)"
        params += [f'%{search}%'] * 4
    if status:
        sql += " AND status=%s"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    rows = query(sql, params)
    return render_template('physical/list.html', rows=rows, search=search, status=status)

@app.route('/physical/add', methods=['GET','POST'])
def physical_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO physical_inventory
            (hostname,asset_tag,server_type,manufacturer,model,serial_number,cpu,cpu_cores,
             ram_gb,storage,datacenter,rack_location,ip_address,os,status,purchase_date,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['hostname'],f['asset_tag'],f['server_type'],f['manufacturer'],f['model'],
             f['serial_number'],f['cpu'],f.get('cpu_cores') or None,f.get('ram_gb') or None,
             f['storage'],f['datacenter'],f['rack_location'],f['ip_address'],f['os'],
             f['status'],f.get('purchase_date') or None,f['notes']))
        flash('Physical server added successfully!', 'success')
        return redirect(url_for('physical_list'))
    return render_template('physical/form.html', row=None, action='Add')

@app.route('/physical/edit/<int:id>', methods=['GET','POST'])
def physical_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE physical_inventory SET
            hostname=%s,asset_tag=%s,server_type=%s,manufacturer=%s,model=%s,serial_number=%s,
            cpu=%s,cpu_cores=%s,ram_gb=%s,storage=%s,datacenter=%s,rack_location=%s,
            ip_address=%s,os=%s,status=%s,purchase_date=%s,notes=%s WHERE id=%s""",
            (f['hostname'],f['asset_tag'],f['server_type'],f['manufacturer'],f['model'],
             f['serial_number'],f['cpu'],f.get('cpu_cores') or None,f.get('ram_gb') or None,
             f['storage'],f['datacenter'],f['rack_location'],f['ip_address'],f['os'],
             f['status'],f.get('purchase_date') or None,f['notes'],id))
        flash('Physical server updated!', 'success')
        return redirect(url_for('physical_list'))
    row = query("SELECT * FROM physical_inventory WHERE id=%s", (id,), fetchone=True)
    return render_template('physical/form.html', row=row, action='Edit')

@app.route('/physical/delete/<int:id>', methods=['POST'])
def physical_delete(id):
    query("DELETE FROM physical_inventory WHERE id=%s", (id,))
    flash('Physical server deleted.', 'warning')
    return redirect(url_for('physical_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# VIRTUAL INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/virtual')
def virtual_list():
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    sql = "SELECT * FROM virtual_inventory WHERE 1=1"
    params = []
    if search:
        sql += " AND (vm_name LIKE %s OR ip_address LIKE %s OR host_server LIKE %s OR owner LIKE %s)"
        params += [f'%{search}%'] * 4
    if status:
        sql += " AND status=%s"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    rows = query(sql, params)
    return render_template('virtual/list.html', rows=rows, search=search, status=status)

@app.route('/virtual/add', methods=['GET','POST'])
def virtual_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO virtual_inventory
            (vm_name,host_server,hypervisor,vcpu,ram_gb,storage_gb,ip_address,os,environment,status,owner,project,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['vm_name'],f['host_server'],f['hypervisor'],f.get('vcpu') or None,
             f.get('ram_gb') or None,f.get('storage_gb') or None,f['ip_address'],
             f['os'],f['environment'],f['status'],f['owner'],f['project'],f['notes']))
        flash('Virtual machine added!', 'success')
        return redirect(url_for('virtual_list'))
    return render_template('virtual/form.html', row=None, action='Add')

@app.route('/virtual/edit/<int:id>', methods=['GET','POST'])
def virtual_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE virtual_inventory SET
            vm_name=%s,host_server=%s,hypervisor=%s,vcpu=%s,ram_gb=%s,storage_gb=%s,
            ip_address=%s,os=%s,environment=%s,status=%s,owner=%s,project=%s,notes=%s WHERE id=%s""",
            (f['vm_name'],f['host_server'],f['hypervisor'],f.get('vcpu') or None,
             f.get('ram_gb') or None,f.get('storage_gb') or None,f['ip_address'],
             f['os'],f['environment'],f['status'],f['owner'],f['project'],f['notes'],id))
        flash('Virtual machine updated!', 'success')
        return redirect(url_for('virtual_list'))
    row = query("SELECT * FROM virtual_inventory WHERE id=%s", (id,), fetchone=True)
    return render_template('virtual/form.html', row=row, action='Edit')

@app.route('/virtual/delete/<int:id>', methods=['POST'])
def virtual_delete(id):
    query("DELETE FROM virtual_inventory WHERE id=%s", (id,))
    flash('Virtual machine deleted.', 'warning')
    return redirect(url_for('virtual_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# LICENSE INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/license')
def license_list():
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    sql = "SELECT * FROM license_inventory WHERE 1=1"
    params = []
    if search:
        sql += " AND (software_name LIKE %s OR vendor LIKE %s OR assigned_to LIKE %s)"
        params += [f'%{search}%'] * 3
    if status:
        sql += " AND status=%s"
        params.append(status)
    sql += " ORDER BY expiry_date ASC"
    rows = query(sql, params)
    return render_template('license/list.html', rows=rows, search=search, status=status)

@app.route('/license/add', methods=['GET','POST'])
def license_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO license_inventory
            (software_name,vendor,license_type,license_key,quantity,used_count,assigned_to,
             purchase_date,expiry_date,cost,support_contact,notes,status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['software_name'],f['vendor'],f['license_type'],f['license_key'],
             f.get('quantity') or 1,f.get('used_count') or 0,f['assigned_to'],
             f.get('purchase_date') or None,f.get('expiry_date') or None,
             f.get('cost') or None,f['support_contact'],f['notes'],f['status']))
        flash('License added!', 'success')
        return redirect(url_for('license_list'))
    return render_template('license/form.html', row=None, action='Add')

@app.route('/license/edit/<int:id>', methods=['GET','POST'])
def license_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE license_inventory SET
            software_name=%s,vendor=%s,license_type=%s,license_key=%s,quantity=%s,used_count=%s,
            assigned_to=%s,purchase_date=%s,expiry_date=%s,cost=%s,support_contact=%s,
            notes=%s,status=%s WHERE id=%s""",
            (f['software_name'],f['vendor'],f['license_type'],f['license_key'],
             f.get('quantity') or 1,f.get('used_count') or 0,f['assigned_to'],
             f.get('purchase_date') or None,f.get('expiry_date') or None,
             f.get('cost') or None,f['support_contact'],f['notes'],f['status'],id))
        flash('License updated!', 'success')
        return redirect(url_for('license_list'))
    row = query("SELECT * FROM license_inventory WHERE id=%s", (id,), fetchone=True)
    return render_template('license/form.html', row=row, action='Edit')

@app.route('/license/delete/<int:id>', methods=['POST'])
def license_delete(id):
    query("DELETE FROM license_inventory WHERE id=%s", (id,))
    flash('License deleted.', 'warning')
    return redirect(url_for('license_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# WARRANTY INFO
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/warranty')
def warranty_list():
    search   = request.args.get('search', '').strip()
    status   = request.args.get('status', '')
    provider = request.args.get('provider', '')
    wtype    = request.args.get('wtype', '')

    sql    = "SELECT * FROM warranty_info WHERE 1=1"
    params = []
    if search:
        sql += (" AND (device_name LIKE %s OR manufacturer LIKE %s OR asset_tag LIKE %s"
                " OR serial_number LIKE %s OR provider LIKE %s OR contract_number LIKE %s)")
        params += ['%' + search + '%'] * 6
    if status:
        sql += " AND status=%s"; params.append(status)
    if provider:
        sql += " AND provider LIKE %s"; params.append('%' + provider + '%')
    if wtype:
        sql += " AND warranty_type LIKE %s"; params.append('%' + wtype + '%')
    sql += " ORDER BY end_date ASC"
    rows = query(sql, params)

    def _s(sql, p=None): return (query(sql, p, fetchone=True) or {}).get('c', 0)

    dash = {
        # KPI counts
        'total':          _s("SELECT COUNT(*) c FROM warranty_info"),
        'active':         _s("SELECT COUNT(*) c FROM warranty_info WHERE status='active'"),
        'expired':        _s("SELECT COUNT(*) c FROM warranty_info WHERE status='expired'"),
        'extended':       _s("SELECT COUNT(*) c FROM warranty_info WHERE status='extended'"),
        'voided':         _s("SELECT COUNT(*) c FROM warranty_info WHERE status='voided'"),
        # Expiry alerts (relative to today)
        'expiring_30':    _s("SELECT COUNT(*) c FROM warranty_info WHERE status='active' AND end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)"),
        'expiring_90':    _s("SELECT COUNT(*) c FROM warranty_info WHERE status='active' AND end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 90 DAY)"),
        'already_expired':_s("SELECT COUNT(*) c FROM warranty_info WHERE end_date < CURDATE() AND status='active'"),
        # Cost
        'total_cost':     _s("SELECT COALESCE(SUM(cost),0) c FROM warranty_info WHERE status!='voided'"),
        # Breakdowns
        'by_provider':   query("SELECT COALESCE(provider,'Unknown') provider, COUNT(*) cnt FROM warranty_info GROUP BY provider ORDER BY cnt DESC LIMIT 8") or [],
        'by_type':       query("SELECT COALESCE(warranty_type,'Unknown') wtype, COUNT(*) cnt FROM warranty_info GROUP BY warranty_type ORDER BY cnt DESC LIMIT 8") or [],
        'by_level':      query("SELECT COALESCE(support_level,'Unknown') lvl, COUNT(*) cnt FROM warranty_info GROUP BY support_level ORDER BY cnt DESC LIMIT 6") or [],
        # Expiring soon list (next 90 days, active only)
        'expiring_list': query(
            "SELECT device_name, asset_tag, manufacturer, provider, end_date, support_contact, status,"
            " DATEDIFF(end_date, CURDATE()) AS days_left"
            " FROM warranty_info"
            " WHERE status='active' AND end_date <= DATE_ADD(CURDATE(), INTERVAL 90 DAY)"
            " ORDER BY end_date ASC LIMIT 10"
        ) or [],
        # Distinct filter options
        'providers': query("SELECT DISTINCT provider FROM warranty_info WHERE provider IS NOT NULL AND provider!='' ORDER BY provider") or [],
        'wtypes':    query("SELECT DISTINCT warranty_type FROM warranty_info WHERE warranty_type IS NOT NULL AND warranty_type!='' ORDER BY warranty_type") or [],
    }
    from datetime import date as _date, datetime as _dt

    today = _date.today()

    def _to_date(val):
        """Safely coerce a value to datetime.date or return None."""
        if val is None:
            return None
        if isinstance(val, _date):          # already a date / datetime
            return val if not isinstance(val, _dt) else val.date()
        if isinstance(val, str) and val:    # string from some MySQL drivers
            try:
                return _dt.strptime(val[:10], '%Y-%m-%d').date()
            except ValueError:
                return None
        return None

    # Enrich each row with pre-computed, template-safe values
    enriched = []
    for r in (rows or []):
        row      = dict(r)                  # make mutable copy
        end      = _to_date(row.get('end_date'))
        start    = _to_date(row.get('start_date'))
        row['end_date']   = end
        row['start_date'] = start

        if end:
            delta = (end - today).days
            row['days_left'] = delta
            row['end_date_str'] = end.strftime('%Y-%m-%d')
            if delta < 0:
                row['expiry_class'] = 'days-overdue'
                row['expiry_label'] = 'Overdue'
                row['tr_class']     = 'war-tr-overdue'
                row['td_date_class']= 'war-date-overdue'
            elif delta <= 30:
                row['expiry_class'] = 'days-critical'
                row['expiry_label'] = f'{delta}d'
                row['tr_class']     = 'war-tr-critical'
                row['td_date_class']= ''
            elif delta <= 90:
                row['expiry_class'] = 'days-warning'
                row['expiry_label'] = f'{delta}d'
                row['tr_class']     = ''
                row['td_date_class']= ''
            else:
                row['expiry_class'] = 'days-ok'
                row['expiry_label'] = f'{delta}d'
                row['tr_class']     = 'war-tr-expired' if row.get('status') == 'expired' else ''
                row['td_date_class']= ''
        else:
            row['days_left']     = None
            row['end_date_str']  = ''
            row['expiry_class']  = ''
            row['expiry_label']  = '—'
            row['tr_class']      = 'war-tr-expired' if row.get('status') == 'expired' else ''
            row['td_date_class'] = ''

        enriched.append(row)

    return render_template('warranty/list.html',
                           rows=enriched,
                           search=search, status=status,
                           provider=provider, wtype=wtype,
                           dash=dash)

@app.route('/warranty/add', methods=['GET','POST'])
def warranty_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO warranty_info
            (asset_tag,device_name,manufacturer,model,serial_number,warranty_type,provider,
             start_date,end_date,support_level,support_contact,ticket_url,contract_number,cost,notes,status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['asset_tag'],f['device_name'],f['manufacturer'],f['model'],f['serial_number'],
             f['warranty_type'],f['provider'],f.get('start_date') or None,f.get('end_date') or None,
             f['support_level'],f['support_contact'],f['ticket_url'],f['contract_number'],
             f.get('cost') or None,f['notes'],f['status']))
        flash('Warranty record added!', 'success')
        return redirect(url_for('warranty_list'))
    return render_template('warranty/form.html', row=None, action='Add')

@app.route('/warranty/edit/<int:id>', methods=['GET','POST'])
def warranty_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE warranty_info SET
            asset_tag=%s,device_name=%s,manufacturer=%s,model=%s,serial_number=%s,warranty_type=%s,
            provider=%s,start_date=%s,end_date=%s,support_level=%s,support_contact=%s,ticket_url=%s,
            contract_number=%s,cost=%s,notes=%s,status=%s WHERE id=%s""",
            (f['asset_tag'],f['device_name'],f['manufacturer'],f['model'],f['serial_number'],
             f['warranty_type'],f['provider'],f.get('start_date') or None,f.get('end_date') or None,
             f['support_level'],f['support_contact'],f['ticket_url'],f['contract_number'],
             f.get('cost') or None,f['notes'],f['status'],id))
        flash('Warranty updated!', 'success')
        return redirect(url_for('warranty_list'))
    row = query("SELECT * FROM warranty_info WHERE id=%s", (id,), fetchone=True)
    return render_template('warranty/form.html', row=row, action='Edit')

@app.route('/warranty/delete/<int:id>', methods=['POST'])
def warranty_delete(id):
    query("DELETE FROM warranty_info WHERE id=%s", (id,))
    flash('Warranty record deleted.', 'warning')
    return redirect(url_for('warranty_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# VENDOR INFO
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/vendor')
def vendor_list():
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    sql = "SELECT * FROM vendor_info WHERE 1=1"
    params = []
    if search:
        sql += " AND (vendor_name LIKE %s OR category LIKE %s OR contact_name LIKE %s)"
        params += [f'%{search}%'] * 3
    if status:
        sql += " AND status=%s"
        params.append(status)
    sql += " ORDER BY vendor_name ASC"
    rows = query(sql, params)
    return render_template('vendor/list.html', rows=rows, search=search, status=status)

@app.route('/vendor/add', methods=['GET','POST'])
def vendor_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO vendor_info
            (vendor_name,category,contact_name,contact_email,contact_phone,account_manager,
             am_email,am_phone,website,address,contract_start,contract_end,payment_terms,
             account_number,notes,status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['vendor_name'],f['category'],f['contact_name'],f['contact_email'],f['contact_phone'],
             f['account_manager'],f['am_email'],f['am_phone'],f['website'],f['address'],
             f.get('contract_start') or None,f.get('contract_end') or None,
             f['payment_terms'],f['account_number'],f['notes'],f['status']))
        flash('Vendor added!', 'success')
        return redirect(url_for('vendor_list'))
    return render_template('vendor/form.html', row=None, action='Add')

@app.route('/vendor/edit/<int:id>', methods=['GET','POST'])
def vendor_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE vendor_info SET
            vendor_name=%s,category=%s,contact_name=%s,contact_email=%s,contact_phone=%s,
            account_manager=%s,am_email=%s,am_phone=%s,website=%s,address=%s,
            contract_start=%s,contract_end=%s,payment_terms=%s,account_number=%s,
            notes=%s,status=%s WHERE id=%s""",
            (f['vendor_name'],f['category'],f['contact_name'],f['contact_email'],f['contact_phone'],
             f['account_manager'],f['am_email'],f['am_phone'],f['website'],f['address'],
             f.get('contract_start') or None,f.get('contract_end') or None,
             f['payment_terms'],f['account_number'],f['notes'],f['status'],id))
        flash('Vendor updated!', 'success')
        return redirect(url_for('vendor_list'))
    row = query("SELECT * FROM vendor_info WHERE id=%s", (id,), fetchone=True)
    return render_template('vendor/form.html', row=row, action='Edit')

@app.route('/vendor/delete/<int:id>', methods=['POST'])
def vendor_delete(id):
    query("DELETE FROM vendor_info WHERE id=%s", (id,))
    flash('Vendor deleted.', 'warning')
    return redirect(url_for('vendor_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# GPU INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/gpu')
def gpu_list():
    # ── search inputs ────────────────────────────────────────────────────────
    search        = request.args.get('search', '').strip()        # global table search
    owner_q       = request.args.get('owner_q', '').strip()       # dashboard: owner
    serial_q      = request.args.get('serial_q', '').strip()      # dashboard: serial number
    server_q      = request.args.get('server_q', '').strip()      # dashboard: host server
    status_filter = request.args.get('status', '')

    # ── inventory table rows (global search + status) ────────────────────────
    sql    = "SELECT * FROM gpu_inventory WHERE 1=1"
    params = []
    if search:
        sql += (" AND (gpu_name LIKE %s OR manufacturer LIKE %s OR model LIKE %s"
                " OR host_server LIKE %s OR assigned_to LIKE %s OR serial_number LIKE %s)")
        params += ['%' + search + '%'] * 6
    if status_filter:
        sql += " AND status=%s"
        params.append(status_filter)
    sql += " ORDER BY created_at DESC"
    rows = query(sql, params)

    # ── build dashboard WHERE from owner / serial / server inputs ────────────
    d_conds  = ['1=1']
    d_params = []
    if owner_q:
        d_conds.append("assigned_to LIKE %s")
        d_params.append('%' + owner_q + '%')
    if serial_q:
        d_conds.append("serial_number LIKE %s")
        d_params.append('%' + serial_q + '%')
    if server_q:
        d_conds.append("host_server LIKE %s")
        d_params.append('%' + server_q + '%')
    dw = "WHERE " + " AND ".join(d_conds)
    dp = d_params if d_params else None

    def _q(s, p=None): return query(s, p, fetchone=True) or {}

    # ── dashboard KPI summary (filtered) ────────────────────────────────────
    kpi = _q(
        "SELECT COUNT(*) AS total,"
        " COALESCE(SUM(vram_gb),0) AS total_vram,"
        " COUNT(DISTINCT assigned_to) AS owner_count,"
        " COUNT(DISTINCT model) AS model_count,"
        " COUNT(DISTINCT host_server) AS server_count,"
        " SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active,"
        " SUM(CASE WHEN status='faulty' THEN 1 ELSE 0 END) AS faulty"
        " FROM gpu_inventory " + dw, dp
    )

    # ── per-owner breakdown ───────────────────────────────────────────────────
    owner_rows = query(
        "SELECT"
        "  COALESCE(assigned_to,'Unassigned') AS owner,"
        "  COUNT(*)                           AS total_gpus,"
        "  SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active_gpus,"
        "  SUM(CASE WHEN status='faulty' THEN 1 ELSE 0 END) AS faulty_gpus,"
        "  COALESCE(SUM(vram_gb),0)           AS total_vram,"
        "  GROUP_CONCAT(DISTINCT model        ORDER BY model      SEPARATOR ', ') AS models,"
        "  GROUP_CONCAT(DISTINCT host_server  ORDER BY host_server SEPARATOR ', ') AS servers,"
        "  GROUP_CONCAT(DISTINCT manufacturer ORDER BY manufacturer SEPARATOR ', ') AS manufacturers"
        " FROM gpu_inventory " + dw +
        " GROUP BY assigned_to ORDER BY total_gpus DESC LIMIT 12",
        dp
    ) or []

    # ── per-serial detail ─────────────────────────────────────────────────────
    serial_rows = query(
        "SELECT"
        "  serial_number, gpu_name, manufacturer, model,"
        "  host_server, assigned_to, vram_gb, status,"
        "  driver_version, slot_position"
        " FROM gpu_inventory " + dw +
        " ORDER BY manufacturer, model LIMIT 50",
        dp
    ) or []

    # ── per-server breakdown ──────────────────────────────────────────────────
    server_rows = query(
        "SELECT"
        "  COALESCE(host_server,'No Host') AS server,"
        "  COUNT(*)                         AS total_gpus,"
        "  SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active_gpus,"
        "  COALESCE(SUM(vram_gb),0)         AS total_vram,"
        "  GROUP_CONCAT(DISTINCT manufacturer ORDER BY manufacturer SEPARATOR ', ') AS manufacturers,"
        "  GROUP_CONCAT(DISTINCT model        ORDER BY model        SEPARATOR ', ') AS models,"
        "  GROUP_CONCAT(DISTINCT assigned_to  ORDER BY assigned_to  SEPARATOR ', ') AS owners"
        " FROM gpu_inventory " + dw +
        " GROUP BY host_server ORDER BY total_gpus DESC LIMIT 12",
        dp
    ) or []

    # ── autocomplete hint lists ───────────────────────────────────────────────
    all_owners  = query("SELECT DISTINCT COALESCE(assigned_to,'') v FROM gpu_inventory WHERE assigned_to IS NOT NULL AND assigned_to!='' ORDER BY v") or []
    all_serials = query("SELECT DISTINCT COALESCE(serial_number,'') v FROM gpu_inventory WHERE serial_number IS NOT NULL AND serial_number!='' ORDER BY v") or []
    all_servers = query("SELECT DISTINCT COALESCE(host_server,'') v FROM gpu_inventory WHERE host_server IS NOT NULL AND host_server!='' ORDER BY v") or []

    return render_template(
        'gpu/list.html',
        rows=rows, search=search, status=status_filter,
        owner_q=owner_q, serial_q=serial_q, server_q=server_q,
        kpi=kpi,
        owner_rows=owner_rows,
        serial_rows=serial_rows,
        server_rows=server_rows,
        all_owners=all_owners,
        all_serials=all_serials,
        all_servers=all_servers,
    )

# ─── GPU EXCEL EXPORT ─────────────────────────────────────────────────────────
@app.route('/gpu/export')
def gpu_export():
    # respect same search/filter params as the dashboard
    search        = request.args.get('search', '').strip()
    owner_q       = request.args.get('owner_q', '').strip()
    serial_q      = request.args.get('serial_q', '').strip()
    server_q      = request.args.get('server_q', '').strip()
    status_filter = request.args.get('status', '')

    sql    = "SELECT * FROM gpu_inventory WHERE 1=1"
    params = []
    if search:
        sql += (" AND (gpu_name LIKE %s OR manufacturer LIKE %s OR model LIKE %s"
                " OR host_server LIKE %s OR assigned_to LIKE %s OR serial_number LIKE %s)")
        params += ['%' + search + '%'] * 6
    if owner_q:
        sql += " AND assigned_to LIKE %s"
        params.append('%' + owner_q + '%')
    if serial_q:
        sql += " AND serial_number LIKE %s"
        params.append('%' + serial_q + '%')
    if server_q:
        sql += " AND host_server LIKE %s"
        params.append('%' + server_q + '%')
    if status_filter:
        sql += " AND status=%s"
        params.append(status_filter)
    sql += " ORDER BY manufacturer, model, gpu_name"
    rows = query(sql, params) or []

    # ── Build workbook ────────────────────────────────────────────────────────
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "GPU Inventory"

    # colour palette
    HDR_BG   = "1E2A3A"   # dark navy header
    HDR_FG   = "FFFFFF"
    ALT_BG   = "F0F4F8"   # light row stripe
    NVIDIA   = "76B900"
    AMD      = "ED1C24"
    INTEL    = "0071C5"
    GREEN    = "3FB950"
    YELLOW   = "D29922"
    RED      = "F85149"
    MUTED    = "8B949E"

    def hdr_cell(cell, val):
        cell.value = val
        cell.font      = Font(bold=True, color=HDR_FG, size=10, name="Calibri")
        cell.fill      = PatternFill("solid", fgColor=HDR_BG)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = Border(
            bottom=Side(style="medium", color="58A6FF"),
            right =Side(style="thin",   color="30363D"),
        )

    def data_cell(cell, val, row_idx, align="left", bold=False, color=None):
        cell.value     = val
        cell.font      = Font(color=color or "1A1A2E", size=9, bold=bold, name="Calibri")
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=False)
        bg = ALT_BG if row_idx % 2 == 0 else "FFFFFF"
        cell.fill      = PatternFill("solid", fgColor=bg)
        cell.border    = Border(
            bottom=Side(style="hair", color="D0D7DE"),
            right =Side(style="hair", color="D0D7DE"),
        )

    # ── Title block ───────────────────────────────────────────────────────────
    ws.merge_cells("A1:O1")
    title_cell = ws["A1"]
    title_cell.value     = "GPU Inventory Report"
    title_cell.font      = Font(bold=True, size=16, color=HDR_FG, name="Calibri")
    title_cell.fill      = PatternFill("solid", fgColor=HDR_BG)
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 32

    ws.merge_cells("A2:O2")
    sub = ws["A2"]
    filters = []
    if owner_q:  filters.append(f"Owner: {owner_q}")
    if serial_q: filters.append(f"Serial: {serial_q}")
    if server_q: filters.append(f"Server: {server_q}")
    if status_filter: filters.append(f"Status: {status_filter}")
    sub.value     = (f"Exported: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  "
                     f"Total rows: {len(rows)}"
                     + (f"  |  Filters: {', '.join(filters)}" if filters else ""))
    sub.font      = Font(italic=True, size=9, color="58A6FF", name="Calibri")
    sub.fill      = PatternFill("solid", fgColor="0D1117")
    sub.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 16

    ws.row_dimensions[3].height = 4  # spacer

    # ── Column headers (row 4) ────────────────────────────────────────────────
    headers = [
        ("#",          5),
        ("GPU Name",   20),
        ("Manufacturer",14),
        ("Model",      22),
        ("Serial Number",20),
        ("VRAM (GB)",  10),
        ("CUDA Cores", 11),
        ("Tensor Cores",12),
        ("TDP (W)",     9),
        ("Host Server", 18),
        ("Slot",        10),
        ("Purpose",     16),
        ("Environment", 13),
        ("Owner",       16),
        ("Status",      12),
    ]
    ws.row_dimensions[4].height = 28
    for col_idx, (hdr, width) in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx)
        hdr_cell(cell, hdr)
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # status → colour map
    status_colors = {
        "active":        GREEN,
        "inactive":      MUTED,
        "faulty":        RED,
        "maintenance":   YELLOW,
        "decommissioned": MUTED,
    }
    mfr_colors = {"NVIDIA": NVIDIA, "AMD": AMD, "Intel": INTEL}

    # ── Data rows ─────────────────────────────────────────────────────────────
    for r_idx, row in enumerate(rows, start=1):
        excel_row = r_idx + 4      # offset: 3 header rows + 1 spacer + header
        ws.row_dimensions[excel_row].height = 18

        vals = [
            (str(row["id"]),                     "center", False, None),
            (row.get("gpu_name") or "",          "left",   True,  "1A1A2E"),
            (row.get("manufacturer") or "",      "center", True,
                mfr_colors.get(row.get("manufacturer",""), MUTED)),
            (row.get("model") or "",             "left",   False, None),
            (row.get("serial_number") or "",     "left",   False, "0071C5"),
            (row.get("vram_gb") or "",           "center", False, None),
            (row.get("cuda_cores") or "",        "center", False, None),
            (row.get("tensor_cores") or "",      "center", False, None),
            (row.get("tdp_watts") or "",         "center", False, None),
            (row.get("host_server") or "",       "left",   False, None),
            (row.get("slot_position") or "",     "center", False, None),
            (row.get("purpose") or "",           "left",   False, None),
            (row.get("environment") or "",       "center", False, None),
            (row.get("assigned_to") or "",       "left",   False, None),
            (row.get("status") or "",            "center", True,
                status_colors.get(row.get("status",""), MUTED)),
        ]
        for col_idx, (val, align, bold, color) in enumerate(vals, start=1):
            cell = ws.cell(row=excel_row, column=col_idx)
            data_cell(cell, val, r_idx, align, bold, color)

    # ── Summary sheet ─────────────────────────────────────────────────────────
    ws2 = wb.create_sheet("Summary")
    ws2.column_dimensions["A"].width = 22
    ws2.column_dimensions["B"].width = 14

    sum_title = ws2["A1"]
    sum_title.value     = "GPU Summary"
    sum_title.font      = Font(bold=True, size=13, color=HDR_FG, name="Calibri")
    sum_title.fill      = PatternFill("solid", fgColor=HDR_BG)
    ws2.merge_cells("A1:B1")
    ws2.row_dimensions[1].height = 26

    summary_data = [
        ("Total GPUs",      len(rows)),
        ("Active",          sum(1 for r in rows if r.get("status") == "active")),
        ("Faulty",          sum(1 for r in rows if r.get("status") == "faulty")),
        ("Maintenance",     sum(1 for r in rows if r.get("status") == "maintenance")),
        ("Inactive",        sum(1 for r in rows if r.get("status") == "inactive")),
        ("Decommissioned",  sum(1 for r in rows if r.get("status") == "decommissioned")),
        ("",                ""),
        ("Total VRAM (GB)", sum(r.get("vram_gb") or 0 for r in rows)),
        ("Unique Owners",   len(set(r.get("assigned_to","") for r in rows if r.get("assigned_to")))),
        ("Unique Models",   len(set(r.get("model","") for r in rows if r.get("model")))),
        ("Unique Servers",  len(set(r.get("host_server","") for r in rows if r.get("host_server")))),
        ("",                ""),
        ("NVIDIA GPUs",     sum(1 for r in rows if r.get("manufacturer") == "NVIDIA")),
        ("AMD GPUs",        sum(1 for r in rows if r.get("manufacturer") == "AMD")),
        ("Intel GPUs",      sum(1 for r in rows if r.get("manufacturer") == "Intel")),
    ]
    for i, (label, val) in enumerate(summary_data, start=2):
        lc = ws2.cell(row=i, column=1, value=label)
        vc = ws2.cell(row=i, column=2, value=val)
        if label:
            lc.font = Font(bold=True, size=10, name="Calibri", color="24292F")
            vc.font = Font(size=10, name="Calibri",
                           color=(GREEN if "Active" in label
                                  else RED   if "Faulty" in label
                                  else NVIDIA if "NVIDIA" in label
                                  else AMD    if "AMD"    in label
                                  else INTEL  if "Intel"  in label
                                  else "1A1A2E"))
            vc.alignment = Alignment(horizontal="center")
            bg = ALT_BG if i % 2 == 0 else "FFFFFF"
            for cell in [lc, vc]:
                cell.fill   = PatternFill("solid", fgColor=bg)
                cell.border = Border(bottom=Side(style="hair", color="D0D7DE"))
        ws2.row_dimensions[i].height = 18

    # ── Freeze panes + auto-filter on main sheet ──────────────────────────────
    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}4"

    # ── Stream to browser ─────────────────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    fname = f"gpu_inventory_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return Response(
        buf.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"}
    )

@app.route('/gpu/add', methods=['GET','POST'])
def gpu_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO gpu_inventory
            (gpu_name,asset_tag,manufacturer,model,serial_number,vram_gb,tdp_watts,slot_type,
             cuda_cores,tensor_cores,host_server,slot_position,ip_address,purpose,driver_version,
             firmware_version,environment,status,purchase_date,assigned_to,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['gpu_name'],f['asset_tag'],f['manufacturer'],f['model'],f['serial_number'],
             f.get('vram_gb') or None,f.get('tdp_watts') or None,f['slot_type'],
             f.get('cuda_cores') or None,f.get('tensor_cores') or None,
             f['host_server'],f['slot_position'],f['ip_address'],f['purpose'],
             f['driver_version'],f['firmware_version'],f['environment'],f['status'],
             f.get('purchase_date') or None,f['assigned_to'],f['notes']))
        flash('GPU record added successfully!', 'success')
        return redirect(url_for('gpu_list'))
    return render_template('gpu/form.html', row=None, action='Add')

@app.route('/gpu/edit/<int:id>', methods=['GET','POST'])
def gpu_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE gpu_inventory SET
            gpu_name=%s,asset_tag=%s,manufacturer=%s,model=%s,serial_number=%s,vram_gb=%s,
            tdp_watts=%s,slot_type=%s,cuda_cores=%s,tensor_cores=%s,host_server=%s,
            slot_position=%s,ip_address=%s,purpose=%s,driver_version=%s,firmware_version=%s,
            environment=%s,status=%s,purchase_date=%s,assigned_to=%s,notes=%s WHERE id=%s""",
            (f['gpu_name'],f['asset_tag'],f['manufacturer'],f['model'],f['serial_number'],
             f.get('vram_gb') or None,f.get('tdp_watts') or None,f['slot_type'],
             f.get('cuda_cores') or None,f.get('tensor_cores') or None,
             f['host_server'],f['slot_position'],f['ip_address'],f['purpose'],
             f['driver_version'],f['firmware_version'],f['environment'],f['status'],
             f.get('purchase_date') or None,f['assigned_to'],f['notes'],id))
        flash('GPU record updated!', 'success')
        return redirect(url_for('gpu_list'))
    row = query("SELECT * FROM gpu_inventory WHERE id=%s", (id,), fetchone=True)
    return render_template('gpu/form.html', row=row, action='Edit')

@app.route('/gpu/delete/<int:id>', methods=['POST'])
def gpu_delete(id):
    query("DELETE FROM gpu_inventory WHERE id=%s", (id,))
    flash('GPU record deleted.', 'warning')
    return redirect(url_for('gpu_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# STORAGE INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/storage')
def storage_list():
    search = request.args.get('search', '')
    status = request.args.get('status', '')
    storage_type = request.args.get('storage_type', '')
    sql = "SELECT * FROM storage_inventory WHERE 1=1"
    params = []
    if search:
        sql += " AND (device_name LIKE %s OR manufacturer LIKE %s OR model LIKE %s OR host_server LIKE %s OR array_name LIKE %s)"
        params += [f'%{search}%'] * 5
    if status:
        sql += " AND status=%s"
        params.append(status)
    if storage_type:
        sql += " AND storage_type=%s"
        params.append(storage_type)
    sql += " ORDER BY created_at DESC"
    rows = query(sql, params)
    return render_template('storage/list.html', rows=rows, search=search, status=status, storage_type=storage_type)

@app.route('/storage/add', methods=['GET','POST'])
def storage_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO storage_inventory
            (device_name,asset_tag,storage_type,manufacturer,model,serial_number,capacity_tb,
             interface,form_factor,rpm,host_server,array_name,raid_group,mount_point,
             ip_address,filesystem,used_tb,iops,throughput_gbps,environment,status,
             purchase_date,assigned_to,notes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['device_name'],f['asset_tag'],f['storage_type'],f['manufacturer'],f['model'],
             f['serial_number'],f.get('capacity_tb') or None,f['interface'],f['form_factor'],
             f.get('rpm') or None,f['host_server'],f['array_name'],f['raid_group'],
             f['mount_point'],f['ip_address'],f['filesystem'],
             f.get('used_tb') or None,f.get('iops') or None,f.get('throughput_gbps') or None,
             f['environment'],f['status'],f.get('purchase_date') or None,
             f['assigned_to'],f['notes']))
        flash('Storage device added successfully!', 'success')
        return redirect(url_for('storage_list'))
    return render_template('storage/form.html', row=None, action='Add')

@app.route('/storage/edit/<int:id>', methods=['GET','POST'])
def storage_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE storage_inventory SET
            device_name=%s,asset_tag=%s,storage_type=%s,manufacturer=%s,model=%s,serial_number=%s,
            capacity_tb=%s,interface=%s,form_factor=%s,rpm=%s,host_server=%s,array_name=%s,
            raid_group=%s,mount_point=%s,ip_address=%s,filesystem=%s,used_tb=%s,iops=%s,
            throughput_gbps=%s,environment=%s,status=%s,purchase_date=%s,
            assigned_to=%s,notes=%s WHERE id=%s""",
            (f['device_name'],f['asset_tag'],f['storage_type'],f['manufacturer'],f['model'],
             f['serial_number'],f.get('capacity_tb') or None,f['interface'],f['form_factor'],
             f.get('rpm') or None,f['host_server'],f['array_name'],f['raid_group'],
             f['mount_point'],f['ip_address'],f['filesystem'],
             f.get('used_tb') or None,f.get('iops') or None,f.get('throughput_gbps') or None,
             f['environment'],f['status'],f.get('purchase_date') or None,
             f['assigned_to'],f['notes'],id))
        flash('Storage device updated!', 'success')
        return redirect(url_for('storage_list'))
    row = query("SELECT * FROM storage_inventory WHERE id=%s", (id,), fetchone=True)
    return render_template('storage/form.html', row=row, action='Edit')

@app.route('/storage/delete/<int:id>', methods=['POST'])
def storage_delete(id):
    query("DELETE FROM storage_inventory WHERE id=%s", (id,))
    flash('Storage device deleted.', 'warning')
    return redirect(url_for('storage_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# PARTS INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/parts')
def parts_list():
    search   = request.args.get('search','').strip()
    status   = request.args.get('status','')
    category = request.args.get('category','')
    sql      = "SELECT * FROM parts_inventory WHERE 1=1"
    params   = []
    if search:
        sql += (" AND (part_name LIKE %s OR part_number LIKE %s OR manufacturer LIKE %s"
                " OR model LIKE %s OR asset_tag LIKE %s OR assigned_server LIKE %s"
                " OR serial_number LIKE %s)")
        params += ['%'+search+'%']*7
    if status:
        sql += " AND status=%s"; params.append(status)
    if category:
        sql += " AND category=%s"; params.append(category)
    sql += " ORDER BY category, part_name"
    rows = query(sql, params)

    def _q(s,p=None): return query(s,p,fetchone=True) or {}
    stats = {
        'total':     (_q("SELECT COUNT(*) c FROM parts_inventory") or {}).get('c', 0),
        'in_stock':  (_q("SELECT COUNT(*) c FROM parts_inventory WHERE status='in_stock'") or {}).get('c', 0),
        'in_use':    (_q("SELECT COUNT(*) c FROM parts_inventory WHERE status='in_use'") or {}).get('c', 0),
        'low_stock': (_q("SELECT COUNT(*) c FROM parts_inventory WHERE quantity <= quantity_min AND status='in_stock'") or {}).get('c', 0),
        'total_value': (_q("SELECT COALESCE(SUM(total_cost),0) c FROM parts_inventory WHERE status!='disposed'") or {}).get('c', 0),
        'by_cat':    query("SELECT category, COUNT(*) cnt, COALESCE(SUM(quantity),0) qty FROM parts_inventory GROUP BY category ORDER BY cnt DESC") or [],
    }
    return render_template('parts/list.html', rows=rows, search=search,
                           status=status, category=category, stats=stats)

@app.route('/parts/add', methods=['GET','POST'])
def parts_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO parts_inventory
            (part_name,part_number,asset_tag,category,manufacturer,model,serial_number,
             description,quantity,quantity_min,unit_cost,total_cost,location,bin_number,
             compatible_with,assigned_server,vendor,purchase_date,warranty_expiry,
             condition_state,status,notes)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['part_name'],f['part_number'],f['asset_tag'],f['category'],
             f['manufacturer'],f['model'],f['serial_number'],f['description'],
             f.get('quantity') or 1,f.get('quantity_min') or 1,
             f.get('unit_cost') or None,f.get('total_cost') or None,
             f['location'],f['bin_number'],f['compatible_with'],f['assigned_server'],
             f['vendor'],f.get('purchase_date') or None,f.get('warranty_expiry') or None,
             f['condition_state'],f['status'],f['notes']))
        flash('Part added successfully!','success')
        return redirect(url_for('parts_list'))
    return render_template('parts/form.html', row=None, action='Add')

@app.route('/parts/edit/<int:id>', methods=['GET','POST'])
def parts_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE parts_inventory SET
            part_name=%s,part_number=%s,asset_tag=%s,category=%s,manufacturer=%s,
            model=%s,serial_number=%s,description=%s,quantity=%s,quantity_min=%s,
            unit_cost=%s,total_cost=%s,location=%s,bin_number=%s,compatible_with=%s,
            assigned_server=%s,vendor=%s,purchase_date=%s,warranty_expiry=%s,
            condition_state=%s,status=%s,notes=%s WHERE id=%s""",
            (f['part_name'],f['part_number'],f['asset_tag'],f['category'],
             f['manufacturer'],f['model'],f['serial_number'],f['description'],
             f.get('quantity') or 1,f.get('quantity_min') or 1,
             f.get('unit_cost') or None,f.get('total_cost') or None,
             f['location'],f['bin_number'],f['compatible_with'],f['assigned_server'],
             f['vendor'],f.get('purchase_date') or None,f.get('warranty_expiry') or None,
             f['condition_state'],f['status'],f['notes'],id))
        flash('Part updated!','success')
        return redirect(url_for('parts_list'))
    row = query("SELECT * FROM parts_inventory WHERE id=%s",(id,),fetchone=True)
    return render_template('parts/form.html', row=row, action='Edit')

@app.route('/parts/delete/<int:id>', methods=['POST'])
def parts_delete(id):
    query("DELETE FROM parts_inventory WHERE id=%s",(id,))
    flash('Part deleted.','warning')
    return redirect(url_for('parts_list'))

# ═══════════════════════════════════════════════════════════════════════════════
# CABLE INVENTORY
# ═══════════════════════════════════════════════════════════════════════════════
@app.route('/cables')
def cable_list():
    search     = request.args.get('search','').strip()
    status     = request.args.get('status','')
    cable_type = request.args.get('cable_type','')
    sql        = "SELECT * FROM cable_inventory WHERE 1=1"
    params     = []
    if search:
        sql += (" AND (cable_name LIKE %s OR cable_type LIKE %s OR manufacturer LIKE %s"
                " OR asset_tag LIKE %s OR from_device LIKE %s OR to_device LIKE %s"
                " OR datacenter LIKE %s OR color LIKE %s)")
        params += ['%'+search+'%']*8
    if status:
        sql += " AND status=%s"; params.append(status)
    if cable_type:
        sql += " AND cable_type=%s"; params.append(cable_type)
    sql += " ORDER BY cable_type, cable_name"
    rows = query(sql, params)

    def _q(s,p=None): return query(s,p,fetchone=True) or {}
    stats = {
        'total':     (_q("SELECT COUNT(*) c FROM cable_inventory") or {}).get('c', 0),
        'in_stock':  (_q("SELECT COUNT(*) c FROM cable_inventory WHERE status='in_stock'") or {}).get('c', 0),
        'in_use':    (_q("SELECT COUNT(*) c FROM cable_inventory WHERE status='in_use'") or {}).get('c', 0),
        'total_qty': (_q("SELECT COALESCE(SUM(quantity),0) c FROM cable_inventory WHERE status!='disposed'") or {}).get('c', 0),
        'total_value': (_q("SELECT COALESCE(SUM(unit_cost*quantity),0) c FROM cable_inventory WHERE status!='disposed'") or {}).get('c', 0),
        'by_type':   query("SELECT cable_type, COUNT(*) cnt, COALESCE(SUM(quantity),0) qty FROM cable_inventory GROUP BY cable_type ORDER BY cnt DESC LIMIT 8") or [],
    }
    return render_template('cables/list.html', rows=rows, search=search,
                           status=status, cable_type=cable_type, stats=stats)

@app.route('/cables/add', methods=['GET','POST'])
def cable_add():
    if request.method == 'POST':
        f = request.form
        query("""INSERT INTO cable_inventory
            (cable_name,cable_type,asset_tag,color,length_m,speed_gbps,
             connector_a,connector_b,manufacturer,part_number,serial_number,
             quantity,quantity_min,unit_cost,location,bin_number,
             from_device,to_device,from_port,to_port,
             datacenter,rack_location,vendor,purchase_date,
             condition_state,status,notes)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (f['cable_name'],f['cable_type'],f['asset_tag'],f['color'],
             f.get('length_m') or None,f.get('speed_gbps') or None,
             f['connector_a'],f['connector_b'],f['manufacturer'],f['part_number'],
             f['serial_number'],f.get('quantity') or 1,f.get('quantity_min') or 1,
             f.get('unit_cost') or None,f['location'],f['bin_number'],
             f['from_device'],f['to_device'],f['from_port'],f['to_port'],
             f['datacenter'],f['rack_location'],f['vendor'],
             f.get('purchase_date') or None,f['condition_state'],f['status'],f['notes']))
        flash('Cable added successfully!','success')
        return redirect(url_for('cable_list'))
    return render_template('cables/form.html', row=None, action='Add')

@app.route('/cables/edit/<int:id>', methods=['GET','POST'])
def cable_edit(id):
    if request.method == 'POST':
        f = request.form
        query("""UPDATE cable_inventory SET
            cable_name=%s,cable_type=%s,asset_tag=%s,color=%s,length_m=%s,speed_gbps=%s,
            connector_a=%s,connector_b=%s,manufacturer=%s,part_number=%s,serial_number=%s,
            quantity=%s,quantity_min=%s,unit_cost=%s,location=%s,bin_number=%s,
            from_device=%s,to_device=%s,from_port=%s,to_port=%s,
            datacenter=%s,rack_location=%s,vendor=%s,purchase_date=%s,
            condition_state=%s,status=%s,notes=%s WHERE id=%s""",
            (f['cable_name'],f['cable_type'],f['asset_tag'],f['color'],
             f.get('length_m') or None,f.get('speed_gbps') or None,
             f['connector_a'],f['connector_b'],f['manufacturer'],f['part_number'],
             f['serial_number'],f.get('quantity') or 1,f.get('quantity_min') or 1,
             f.get('unit_cost') or None,f['location'],f['bin_number'],
             f['from_device'],f['to_device'],f['from_port'],f['to_port'],
             f['datacenter'],f['rack_location'],f['vendor'],
             f.get('purchase_date') or None,f['condition_state'],f['status'],f['notes'],id))
        flash('Cable updated!','success')
        return redirect(url_for('cable_list'))
    row = query("SELECT * FROM cable_inventory WHERE id=%s",(id,),fetchone=True)
    return render_template('cables/form.html', row=row, action='Edit')

@app.route('/cables/delete/<int:id>', methods=['POST'])
def cable_delete(id):
    query("DELETE FROM cable_inventory WHERE id=%s",(id,))
    flash('Cable deleted.','warning')
    return redirect(url_for('cable_list'))


# ─── INVENTORY DASHBOARDS (home page + drill-down + CSV export) ───────────────
from dashboards import register_dashboards
register_dashboards(app, query)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
