"""
dashboards.py — Inventory dashboards for InfraVault
====================================================
Home page  (/)                      -> one card per inventory type, with live counts
Drill-down (/dashboard/<category>)  -> KPIs + breakdown charts + results table
Export     (/dashboard/<category>/export) -> CSV of the current view

Everything is driven by the DASH config below.  To add a breakdown, add one
dict to a category's "dims" list.  To fix a column name, change it in ONE place.

Hooked into app.py with:
    from dashboards import register_dashboards
    register_dashboards(app, query)
"""
import csv
import io
from datetime import date

from flask import Response, abort, render_template, request, url_for

PALETTE = ['#58a6ff', '#3fb950', '#d29922', '#bc8cff', '#f85149',
           '#20c997', '#ffa657', '#17a2b8', '#ec6cb9', '#a5d6ff']
GREY = '#6e7681'


# ─── SQL expression builders ────────────────────────────────────────────────
# NOTE: no literal % characters anywhere (LOCATE instead of LIKE) so these are
# safe to combine with mysql-connector's %s parameter substitution.

def _clean(col):
    """Trimmed value, blank/NULL shown as 'Unknown'."""
    return f"COALESCE(NULLIF(TRIM({col}), ''), 'Unknown')"


def _cond(col, needle):
    # '=hp' means exact match, anything else means "contains"
    if needle.startswith('='):
        return f"LOWER(TRIM({col})) = '{needle[1:]}'"
    return f"LOCATE('{needle}', LOWER({col})) > 0"


def _family(col, rules):
    """Group free-text values into families, e.g. 'Ubuntu 22.04' -> 'Linux'."""
    whens = ' '.join(
        'WHEN ' + ' OR '.join(_cond(col, n) for n in needles) + f" THEN '{label}'"
        for label, needles in rules)
    return (f"CASE WHEN {col} IS NULL OR TRIM({col}) = '' THEN 'Unknown' "
            f"{whens} ELSE TRIM({col}) END")


def _expiry(col):
    return (f"CASE WHEN {col} IS NULL THEN 'No date' "
            f"WHEN {col} < CURDATE() THEN 'Expired' "
            f"WHEN {col} <= DATE_ADD(CURDATE(), INTERVAL 30 DAY) THEN 'Within 30 days' "
            f"WHEN {col} <= DATE_ADD(CURDATE(), INTERVAL 90 DAY) THEN 'Within 90 days' "
            f"WHEN {col} <= DATE_ADD(CURDATE(), INTERVAL 365 DAY) THEN 'Within 1 year' "
            f"ELSE 'Over 1 year' END")


EXPIRY_ORDER = ['Expired', 'Within 30 days', 'Within 90 days',
                'Within 1 year', 'Over 1 year', 'No date']

OS_FAMILY = _family('os', [
    ('Windows',     ['windows', '=win']),
    ('VMware ESXi', ['esxi', 'vmware']),
    ('Linux',       ['linux', 'rhel', 'red hat', 'centos', 'ubuntu', 'debian', 'suse',
                     'rocky', 'alma', 'fedora', 'kali', '=sles']),
    ('BSD',         ['bsd']),
    ('Unix',        ['aix', 'solaris', 'hp-ux']),
])

OS_DISTRO = _family('os', [
    ('Windows Server', ['windows server', 'win server']),
    ('Windows',        ['windows']),
    ('Ubuntu',         ['ubuntu']),
    ('RHEL',           ['rhel', 'red hat']),
    ('CentOS',         ['centos']),
    ('Rocky Linux',    ['rocky']),
    ('AlmaLinux',      ['alma']),
    ('Oracle Linux',   ['oracle linux']),
    ('Debian',         ['debian']),
    ('SUSE',           ['suse', '=sles']),
    ('VMware ESXi',    ['esxi', 'vmware']),
])


def _mfr(col):
    """Normalise manufacturer spellings: 'HP', 'Hewlett Packard' -> 'HPE'."""
    return _family(col, [
        ('Dell',            ['dell']),
        ('HPE',             ['hpe', 'hewlett', 'proliant', '=hp']),
        ('Lenovo',          ['lenovo']),
        ('Supermicro',      ['supermicro', 'super micro']),
        ('Cisco',           ['cisco']),
        ('Fujitsu',         ['fujitsu']),
        ('Huawei',          ['huawei']),
        ('Inspur',          ['inspur']),
        ('Gigabyte',        ['gigabyte']),
        ('ASUS',            ['asus']),
        ('NVIDIA',          ['nvidia', 'mellanox']),
        ('AMD',             ['amd']),
        ('Intel',           ['intel']),
        ('Samsung',         ['samsung']),
        ('Seagate',         ['seagate']),
        ('Western Digital', ['western digital', '=wd']),
        ('NetApp',          ['netapp']),
        ('Pure Storage',    ['pure storage']),
        ('Microsoft',       ['microsoft']),
        ('VMware',          ['vmware']),
        ('Red Hat',         ['red hat']),
    ])


# ─── Category configuration ─────────────────────────────────────────────────
# title/icon/color  : how the card and page look
# table             : MySQL table
# search_cols       : columns the search box looks in
# kpis              : (label, SQL aggregate, format)  format: int | dec | money | pct
# dims              : breakdowns.  key = URL-safe id, expr = SQL expression
#                     optional: order=[...] fixed order, limit=N bars
# preview           : two dim keys summarised on the home card
# columns           : (header, column, kind)  kind: text | mono | num | money | status | date
# qty_col           : if set, bars are sized by SUM(qty_col) (units) not row count

DASH = {
    'physical': dict(
        title='Physical Servers', icon='▣', color='#58a6ff', unit='servers',
        table='physical_inventory', order_by='hostname',
        list_endpoint='physical_list', edit_endpoint='physical_edit', add_endpoint='physical_add',
        search_hint='hostname, IP, model, serial, OS, datacenter, rack…',
        search_cols=['hostname', 'asset_tag', 'manufacturer', 'model', 'serial_number',
                     'ip_address', 'datacenter', 'rack_location', 'os', 'cpu'],
        kpis=[('Servers', 'COUNT(*)', 'int'),
              ('CPU cores', 'COALESCE(SUM(cpu_cores),0)', 'int'),
              ('RAM (GB)', 'COALESCE(SUM(ram_gb),0)', 'int'),
              ("Datacenters", "COUNT(DISTINCT NULLIF(TRIM(datacenter), ''))", 'int')],
        dims=[
            dict(key='os_family',  label='OS Family (Windows / Linux …)', expr=OS_FAMILY),
            dict(key='os_distro',  label='OS Distribution',               expr=OS_DISTRO),
            dict(key='os',         label='OS Version (as entered)',       expr=_clean('os')),
            dict(key='vendor',     label='Manufacturer (Dell / HPE / Lenovo / Supermicro …)',
                 expr=_mfr('manufacturer')),
            dict(key='model',      label='Model',                         expr=_clean('model')),
            dict(key='datacenter', label='Location / Datacenter',         expr=_clean('datacenter')),
            dict(key='rack',       label='Rack Location',                 expr=_clean('rack_location')),
            dict(key='type',       label='Server Type',                   expr=_clean('server_type')),
            dict(key='status',     label='Status',                        expr=_clean('status')),
        ],
        preview=['os_family', 'vendor'],
        columns=[('Hostname', 'hostname', 'mono'), ('Asset Tag', 'asset_tag', 'mono'),
                 ('Manufacturer', 'manufacturer', 'text'), ('Model', 'model', 'text'),
                 ('OS', 'os', 'text'), ('Cores', 'cpu_cores', 'num'), ('RAM GB', 'ram_gb', 'num'),
                 ('Datacenter', 'datacenter', 'text'), ('Rack', 'rack_location', 'mono'),
                 ('IP', 'ip_address', 'mono'), ('Status', 'status', 'status')],
    ),

    'virtual': dict(
        title='Virtual Servers', icon='◫', color='#3fb950', unit='VMs',
        table='virtual_inventory', order_by='vm_name',
        list_endpoint='virtual_list', edit_endpoint='virtual_edit', add_endpoint='virtual_add',
        search_hint='VM name, IP, host, owner, project, OS…',
        search_cols=['vm_name', 'host_server', 'hypervisor', 'ip_address', 'os',
                     'owner', 'project'],
        kpis=[('VMs', 'COUNT(*)', 'int'),
              ('vCPU', 'COALESCE(SUM(vcpu),0)', 'int'),
              ('RAM (GB)', 'COALESCE(SUM(ram_gb),0)', 'int'),
              ('Storage (GB)', 'COALESCE(SUM(storage_gb),0)', 'int')],
        dims=[
            dict(key='os_family',   label='OS Family',        expr=OS_FAMILY),
            dict(key='os_distro',   label='OS Distribution',  expr=OS_DISTRO),
            dict(key='hypervisor',  label='Hypervisor',       expr=_clean('hypervisor')),
            dict(key='environment', label='Environment',      expr=_clean('environment')),
            dict(key='host',        label='Host Server',      expr=_clean('host_server')),
            dict(key='owner',       label='Owner / Team',     expr=_clean('owner')),
            dict(key='project',     label='Project',          expr=_clean('project')),
            dict(key='status',      label='Status',           expr=_clean('status')),
        ],
        preview=['os_family', 'environment'],
        columns=[('VM Name', 'vm_name', 'mono'), ('Host', 'host_server', 'mono'),
                 ('Hypervisor', 'hypervisor', 'text'), ('OS', 'os', 'text'),
                 ('vCPU', 'vcpu', 'num'), ('RAM GB', 'ram_gb', 'num'),
                 ('Disk GB', 'storage_gb', 'num'), ('IP', 'ip_address', 'mono'),
                 ('Environment', 'environment', 'text'), ('Owner', 'owner', 'text'),
                 ('Status', 'status', 'status')],
    ),

    'warranty': dict(
        title='Warranty', icon='◎', color='#f85149', unit='warranties',
        table='warranty_info', order_by='end_date',
        list_endpoint='warranty_list', edit_endpoint='warranty_edit', add_endpoint='warranty_add',
        search_hint='device, asset tag, serial, provider, contract…',
        search_cols=['device_name', 'asset_tag', 'manufacturer', 'model', 'serial_number',
                     'provider', 'contract_number', 'warranty_type'],
        kpis=[('Records', 'COUNT(*)', 'int'),
              ('Expiring in 90 days',
               'COALESCE(SUM(end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 90 DAY)),0)', 'int'),
              ('Already expired', 'COALESCE(SUM(end_date < CURDATE()),0)', 'int'),
              ('Total cost', 'COALESCE(SUM(cost),0)', 'money')],
        dims=[
            dict(key='expiry',   label='Expiry Window', expr=_expiry('end_date'), order=EXPIRY_ORDER),
            dict(key='provider', label='Provider',      expr=_clean('provider')),
            dict(key='vendor',   label='Manufacturer',  expr=_mfr('manufacturer')),
            dict(key='type',     label='Warranty Type', expr=_clean('warranty_type')),
            dict(key='level',    label='Support Level', expr=_clean('support_level')),
            dict(key='model',    label='Model',         expr=_clean('model')),
            dict(key='status',   label='Status',        expr=_clean('status')),
        ],
        preview=['expiry', 'provider'],
        columns=[('Device', 'device_name', 'mono'), ('Asset Tag', 'asset_tag', 'mono'),
                 ('Manufacturer', 'manufacturer', 'text'), ('Model', 'model', 'text'),
                 ('Serial', 'serial_number', 'mono'), ('Provider', 'provider', 'text'),
                 ('Type', 'warranty_type', 'text'), ('Support', 'support_level', 'text'),
                 ('Ends', 'end_date', 'date'), ('Cost', 'cost', 'money'),
                 ('Status', 'status', 'status')],
    ),

    'license': dict(
        title='Licenses', icon='◉', color='#d29922', unit='licenses',
        table='license_inventory', order_by='expiry_date',
        list_endpoint='license_list', edit_endpoint='license_edit', add_endpoint='license_add',
        search_hint='software, vendor, license type, assigned to…',
        search_cols=['software_name', 'vendor', 'license_type', 'assigned_to', 'support_contact'],
        kpis=[('Licenses', 'COUNT(*)', 'int'),
              ('Seats in use', 'COALESCE(SUM(used_count),0)', 'int'),
              ('Utilisation', 'ROUND(100*COALESCE(SUM(used_count),0)/NULLIF(SUM(quantity),0),0)', 'pct'),
              ('Total cost', 'COALESCE(SUM(cost),0)', 'money')],
        dims=[
            dict(key='expiry',   label='Expiry Window', expr=_expiry('expiry_date'), order=EXPIRY_ORDER),
            dict(key='vendor',   label='Vendor',        expr=_clean('vendor')),
            dict(key='type',     label='License Type',  expr=_clean('license_type')),
            dict(key='software', label='Software',      expr=_clean('software_name')),
            dict(key='owner',    label='Assigned To',   expr=_clean('assigned_to')),
            dict(key='status',   label='Status',        expr=_clean('status')),
        ],
        preview=['expiry', 'vendor'],
        columns=[('Software', 'software_name', 'text'), ('Vendor', 'vendor', 'text'),
                 ('Type', 'license_type', 'text'), ('Seats', 'quantity', 'num'),
                 ('Used', 'used_count', 'num'), ('Assigned To', 'assigned_to', 'text'),
                 ('Expires', 'expiry_date', 'date'), ('Cost', 'cost', 'money'),
                 ('Status', 'status', 'status')],
    ),

    'vendor': dict(
        title='Vendors', icon='◐', color='#bc8cff', unit='vendors',
        table='vendor_info', order_by='vendor_name',
        list_endpoint='vendor_list', edit_endpoint='vendor_edit', add_endpoint='vendor_add',
        search_hint='vendor, contact, account manager, category…',
        search_cols=['vendor_name', 'category', 'contact_name', 'contact_email',
                     'account_manager', 'account_number'],
        kpis=[('Vendors', 'COUNT(*)', 'int'),
              ('Active', "COALESCE(SUM(status='active'),0)", 'int'),
              ('Contracts ending in 90 days',
               'COALESCE(SUM(contract_end BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 90 DAY)),0)', 'int'),
              ('Categories', "COUNT(DISTINCT NULLIF(TRIM(category), ''))", 'int')],
        dims=[
            dict(key='category', label='Category',        expr=_clean('category')),
            dict(key='status',   label='Status',          expr=_clean('status')),
            dict(key='contract', label='Contract Expiry', expr=_expiry('contract_end'), order=EXPIRY_ORDER),
            dict(key='terms',    label='Payment Terms',   expr=_clean('payment_terms')),
            dict(key='manager',  label='Account Manager', expr=_clean('account_manager')),
        ],
        preview=['category', 'status'],
        columns=[('Vendor', 'vendor_name', 'text'), ('Category', 'category', 'text'),
                 ('Contact', 'contact_name', 'text'), ('Email', 'contact_email', 'text'),
                 ('Phone', 'contact_phone', 'mono'), ('Account Mgr', 'account_manager', 'text'),
                 ('Contract Ends', 'contract_end', 'date'), ('Status', 'status', 'status')],
    ),

    'gpu': dict(
        title='GPU', icon='◧', color='#20c997', unit='GPUs',
        table='gpu_inventory', order_by='gpu_name',
        list_endpoint='gpu_list', edit_endpoint='gpu_edit', add_endpoint='gpu_add',
        search_hint='GPU name, model, serial, server, owner…',
        search_cols=['gpu_name', 'asset_tag', 'manufacturer', 'model', 'serial_number',
                     'host_server', 'assigned_to', 'purpose'],
        kpis=[('GPUs', 'COUNT(*)', 'int'),
              ('Total VRAM (GB)', 'COALESCE(SUM(vram_gb),0)', 'int'),
              ('Servers', "COUNT(DISTINCT NULLIF(TRIM(host_server), ''))", 'int'),
              ('Owners', "COUNT(DISTINCT NULLIF(TRIM(assigned_to), ''))", 'int'),
              ('Power (kW)', 'ROUND(COALESCE(SUM(tdp_watts),0)/1000,1)', 'dec')],
        dims=[
            dict(key='vendor',      label='Manufacturer (NVIDIA / AMD / Intel)', expr=_mfr('manufacturer')),
            dict(key='model',       label='GPU Model',     expr=_clean('model')),
            dict(key='vram',        label='VRAM Size',
                 expr="CASE WHEN vram_gb IS NULL THEN 'Unknown' ELSE CONCAT(vram_gb, ' GB') END"),
            dict(key='server',      label='Server Name',   expr=_clean('host_server')),
            dict(key='owner',       label='Owner / Team',  expr=_clean('assigned_to')),
            dict(key='purpose',     label='Purpose',       expr=_clean('purpose')),
            dict(key='environment', label='Environment',   expr=_clean('environment')),
            dict(key='status',      label='Status',        expr=_clean('status')),
        ],
        preview=['vendor', 'model'],
        columns=[('GPU', 'gpu_name', 'mono'), ('Manufacturer', 'manufacturer', 'text'),
                 ('Model', 'model', 'text'), ('Serial', 'serial_number', 'mono'),
                 ('VRAM GB', 'vram_gb', 'num'), ('Server', 'host_server', 'mono'),
                 ('Owner', 'assigned_to', 'text'), ('Environment', 'environment', 'text'),
                 ('Status', 'status', 'status')],
    ),

    'storage': dict(
        title='Storage', icon='▤', color='#17a2b8', unit='devices',
        table='storage_inventory', order_by='device_name',
        list_endpoint='storage_list', edit_endpoint='storage_edit', add_endpoint='storage_add',
        search_hint='device, model, serial, array, host, mount point…',
        search_cols=['device_name', 'asset_tag', 'manufacturer', 'model', 'serial_number',
                     'host_server', 'array_name', 'mount_point', 'assigned_to'],
        kpis=[('Devices', 'COUNT(*)', 'int'),
              ('Capacity (TB)', 'COALESCE(SUM(capacity_tb),0)', 'dec'),
              ('Used (TB)', 'COALESCE(SUM(used_tb),0)', 'dec'),
              ('Utilisation', 'ROUND(100*COALESCE(SUM(used_tb),0)/NULLIF(SUM(capacity_tb),0),0)', 'pct')],
        dims=[
            dict(key='type',        label='Storage Type',   expr=_clean('storage_type')),
            dict(key='vendor',      label='Manufacturer',   expr=_mfr('manufacturer')),
            dict(key='raid',        label='RAID Group',     expr=_clean('raid_group')),
            dict(key='filesystem',  label='Filesystem',     expr=_clean('filesystem')),
            dict(key='interface',   label='Interface',      expr=_clean('interface')),
            dict(key='array',       label='Array / Host',
                 expr="COALESCE(NULLIF(TRIM(array_name), ''), NULLIF(TRIM(host_server), ''), 'Unknown')"),
            dict(key='environment', label='Environment',    expr=_clean('environment')),
            dict(key='status',      label='Status',         expr=_clean('status')),
        ],
        preview=['type', 'vendor'],
        columns=[('Device', 'device_name', 'mono'), ('Type', 'storage_type', 'text'),
                 ('Manufacturer', 'manufacturer', 'text'), ('Model', 'model', 'text'),
                 ('Capacity TB', 'capacity_tb', 'num'), ('Used TB', 'used_tb', 'num'),
                 ('RAID', 'raid_group', 'mono'), ('Host', 'host_server', 'mono'),
                 ('Array', 'array_name', 'mono'), ('Environment', 'environment', 'text'),
                 ('Status', 'status', 'status')],
    ),

    'cables': dict(
        title='Cables', icon='⌁', color='#ec6cb9', unit='cable types', qty_col='quantity',
        table='cable_inventory', order_by='cable_type, cable_name',
        list_endpoint='cable_list', edit_endpoint='cable_edit', add_endpoint='cable_add',
        search_hint='cable name, type, color, from/to device, datacenter…',
        search_cols=['cable_name', 'cable_type', 'asset_tag', 'color', 'manufacturer',
                     'part_number', 'from_device', 'to_device', 'datacenter', 'location'],
        kpis=[('Cable types', 'COUNT(*)', 'int'),
              ('Total units', 'COALESCE(SUM(quantity),0)', 'int'),
              ('Units in use', "COALESCE(SUM(CASE WHEN status='in_use' THEN quantity ELSE 0 END),0)", 'int'),
              ('Low stock', "COALESCE(SUM(quantity <= quantity_min AND status='in_stock'),0)", 'int'),
              ('Stock value', 'COALESCE(SUM(unit_cost*quantity),0)', 'money')],
        dims=[
            dict(key='cable_type', label='Cable Type',      expr=_clean('cable_type')),
            dict(key='color',      label='Color',           expr=_clean('color')),
            dict(key='length',     label='Length',
                 expr=("CASE WHEN length_m IS NULL THEN 'Unknown' WHEN length_m <= 1 THEN 'Up to 1 m' "
                       "WHEN length_m <= 3 THEN '1 to 3 m' WHEN length_m <= 10 THEN '3 to 10 m' "
                       "ELSE 'Over 10 m' END"),
                 order=['Up to 1 m', '1 to 3 m', '3 to 10 m', 'Over 10 m', 'Unknown']),
            dict(key='speed',      label='Speed',
                 expr=("CASE WHEN speed_gbps IS NULL THEN 'N/A' WHEN speed_gbps <= 1 THEN '1G' "
                       "WHEN speed_gbps <= 10 THEN '10G' WHEN speed_gbps <= 25 THEN '25G' "
                       "WHEN speed_gbps <= 40 THEN '40G' ELSE '100G+' END"),
                 order=['1G', '10G', '25G', '40G', '100G+', 'N/A']),
            dict(key='vendor',     label='Manufacturer',    expr=_mfr('manufacturer')),
            dict(key='datacenter', label='Datacenter',      expr=_clean('datacenter')),
            dict(key='location',   label='Storage Location', expr=_clean('location')),
            dict(key='condition',  label='Condition',       expr=_clean('condition_state')),
            dict(key='status',     label='Status',          expr=_clean('status')),
        ],
        preview=['cable_type', 'datacenter'],
        columns=[('Cable', 'cable_name', 'text'), ('Type', 'cable_type', 'text'),
                 ('Color', 'color', 'text'), ('Length m', 'length_m', 'num'),
                 ('Speed G', 'speed_gbps', 'num'), ('Manufacturer', 'manufacturer', 'text'),
                 ('Qty', 'quantity', 'num'), ('Datacenter', 'datacenter', 'text'),
                 ('Location', 'location', 'text'), ('Status', 'status', 'status')],
    ),

    'parts': dict(
        title='Spare Parts', icon='◈', color='#ffa657', unit='part types', qty_col='quantity',
        table='parts_inventory', order_by='category, part_name',
        list_endpoint='parts_list', edit_endpoint='parts_edit', add_endpoint='parts_add',
        search_hint='part name, part number, serial, manufacturer, server…',
        search_cols=['part_name', 'part_number', 'asset_tag', 'manufacturer', 'model',
                     'serial_number', 'location', 'assigned_server', 'vendor'],
        kpis=[('Part types', 'COUNT(*)', 'int'),
              ('Total units', 'COALESCE(SUM(quantity),0)', 'int'),
              ('Low stock', "COALESCE(SUM(quantity <= quantity_min AND status='in_stock'),0)", 'int'),
              ('Stock value', 'COALESCE(SUM(total_cost),0)', 'money')],
        dims=[
            dict(key='category',  label='Category',        expr=_clean('category')),
            dict(key='vendor',    label='Manufacturer',    expr=_mfr('manufacturer')),
            dict(key='location',  label='Location',        expr=_clean('location')),
            dict(key='supplier',  label='Supplier',        expr=_clean('vendor')),
            dict(key='server',    label='Assigned Server', expr=_clean('assigned_server')),
            dict(key='condition', label='Condition',       expr=_clean('condition_state')),
            dict(key='status',    label='Status',          expr=_clean('status')),
        ],
        preview=['category', 'location'],
        columns=[('Part', 'part_name', 'text'), ('Category', 'category', 'text'),
                 ('Manufacturer', 'manufacturer', 'text'), ('Model', 'model', 'text'),
                 ('Part No.', 'part_number', 'mono'), ('Qty', 'quantity', 'num'),
                 ('Min', 'quantity_min', 'num'), ('Location', 'location', 'text'),
                 ('Bin', 'bin_number', 'mono'), ('Condition', 'condition_state', 'text'),
                 ('Status', 'status', 'status')],
    ),
}

TONES = {
    'good': ['active', 'running', 'in_stock', 'in stock', 'new'],
    'info': ['in_use', 'in use', 'extended', 'used', 'refurbished'],
    'warn': ['maintenance', 'suspended', 'pending_renewal', 'degraded', 'reserved', 'ordered'],
    'bad':  ['faulty', 'expired', 'stopped', 'voided', 'blacklisted', 'damaged'],
}
_TONE_LOOKUP = {v: tone for tone, vals in TONES.items() for v in vals}


def _tone(value):
    return _TONE_LOOKUP.get(str(value).strip().lower(), 'mute')


# ─── Registration ───────────────────────────────────────────────────────────

def register_dashboards(app, query):
    """Attach the home page + dashboards to the Flask app."""

    # ---- helpers ----------------------------------------------------------
    def _url(cat, q, filters, endpoint='dashboard'):
        args = {}
        if q:
            args['q'] = q
        for k, v in filters.items():
            args['f_' + k] = v
        return url_for(endpoint, cat=cat, **args)

    def _dim_map(cfg):
        return {d['key']: d for d in cfg['dims']}

    def _parse_filters(cfg):
        out = {}
        for key in _dim_map(cfg):
            val = request.args.get('f_' + key)
            if val:
                out[key] = val
        return out

    def _where(cfg, q, filters, skip=None):
        conds, params = [], []
        if q:
            conds.append('(' + ' OR '.join(f'{c} LIKE %s' for c in cfg['search_cols']) + ')')
            params += ['%' + q + '%'] * len(cfg['search_cols'])
        dm = _dim_map(cfg)
        for key, val in filters.items():
            if key == skip or key not in dm:
                continue
            conds.append(f"({dm[key]['expr']}) = %s")
            params.append(val)
        return ('WHERE ' + ' AND '.join(conds)) if conds else '', params

    def _num(v):
        try:
            return float(v) if v is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    def _fmt(v, kind):
        n = _num(v)
        if kind == 'money':
            return f'${n:,.0f}'
        if kind == 'pct':
            return f'{n:.0f}%'
        if kind == 'dec':
            return f'{n:,.1f}'
        return f'{int(round(n)):,}'

    def _scalar(sql, params=None):
        row = query(sql, params or None, fetchone=True) or {}
        return int(_num(row.get('c', 0)))

    def _kpis(cfg, where, params):
        exprs = ', '.join(f'{e} AS k{i}' for i, (_l, e, _f) in enumerate(cfg['kpis']))
        row = query(f"SELECT {exprs} FROM {cfg['table']} {where}", params or None, fetchone=True) or {}
        return [{'label': label, 'value': _fmt(row.get(f'k{i}'), fmt)}
                for i, (label, _e, fmt) in enumerate(cfg['kpis'])]

    def _breakdown(cfg, dim, where, params, filters, cat, q):
        qty = f"COALESCE(SUM({cfg['qty_col']}),0)" if cfg.get('qty_col') else 'COUNT(*)'
        raw = query(
            f"SELECT {dim['expr']} AS lbl, COUNT(*) AS cnt, {qty} AS qty "
            f"FROM {cfg['table']} {where} GROUP BY lbl ORDER BY qty DESC, lbl",
            params or None) or []
        rows = [{'label': str(r['lbl']), 'value': int(_num(r['qty'])), 'records': int(_num(r['cnt']))}
                for r in raw]

        if dim.get('order'):
            order = dim['order']
            rows.sort(key=lambda r: order.index(r['label']) if r['label'] in order else len(order))

        limit = dim.get('limit', 10)
        if len(rows) > limit:
            rest = rows[limit - 1:]
            rows = rows[:limit - 1] + [{'label': f'Other ({len(rest)} more)',
                                        'value': sum(r['value'] for r in rest),
                                        'records': sum(r['records'] for r in rest),
                                        'other': True}]

        total = sum(r['value'] for r in rows) or 1
        top = max([r['value'] for r in rows] or [1]) or 1
        for i, r in enumerate(rows):
            r['pct'] = round(100.0 * r['value'] / total)
            r['bar'] = max(2, round(100.0 * r['value'] / top)) if r['value'] else 0
            r['color'] = GREY if r.get('other') or r['label'] in ('Unknown', 'No date', 'N/A') \
                else PALETTE[i % len(PALETTE)]
            if r.get('other'):
                r['href'], r['active'] = None, False
            else:
                is_active = filters.get(dim['key']) == r['label']
                new_filters = {k: v for k, v in filters.items() if k != dim['key']}
                if not is_active:
                    new_filters[dim['key']] = r['label']
                r['href'], r['active'] = _url(cat, q, new_filters), is_active
        return rows

    def _donut(rows):
        total = sum(r['value'] for r in rows)
        if not total:
            return 'conic-gradient(#30363d 0% 100%)'
        acc, parts = 0.0, []
        for r in rows:
            start, acc = acc, acc + r['value'] * 100.0 / total
            parts.append(f"{r['color']} {start:.2f}% {acc:.2f}%")
        return 'conic-gradient(' + ', '.join(parts) + ')'

    def _cell(v, kind):
        if v is None or v == '':
            return {'kind': 'empty', 'text': '—'}
        if kind in ('num', 'money'):
            try:
                n = float(v)
                text = (f'${n:,.2f}' if kind == 'money'
                        else (f'{int(n):,}' if n == int(n) else f'{n:,.2f}'))
            except (TypeError, ValueError):
                text = str(v)
            return {'kind': kind, 'text': text}
        if kind == 'status':
            return {'kind': 'status', 'text': str(v).replace('_', ' '), 'tone': _tone(v)}
        return {'kind': kind, 'text': str(v)}

    def _get_cfg(cat):
        cfg = DASH.get(cat)
        if cfg is None:
            abort(404)
        return cfg

    # ---- home page --------------------------------------------------------
    @app.route('/')
    def index():
        q = request.args.get('q', '').strip()
        cards = []
        for cat, cfg in DASH.items():
            where, params = _where(cfg, q, {})
            count = _scalar(f"SELECT COUNT(*) c FROM {cfg['table']} {where}", params)
            total = count if not q else _scalar(f"SELECT COUNT(*) c FROM {cfg['table']}")
            dm = _dim_map(cfg)
            previews = []
            for key in cfg['preview']:
                rows = [r for r in _breakdown(cfg, dm[key], where, params, {}, cat, q)
                        if r.get('href')][:3]
                previews.append({'label': dm[key]['label'].split(' (')[0], 'rows': rows})
            cards.append({
                'cat': cat, 'title': cfg['title'], 'icon': cfg['icon'], 'color': cfg['color'],
                'unit': cfg['unit'], 'count': f'{count:,}', 'total': f'{total:,}',
                'kpis': _kpis(cfg, where, params)[1:3],
                'previews': previews, 'href': _url(cat, q, {}),
            })
        return render_template('index.html', cards=cards, q=q)

    # ---- category dashboard ----------------------------------------------
    @app.route('/dashboard/<cat>')
    def dashboard(cat):
        cfg = _get_cfg(cat)
        q = request.args.get('q', '').strip()
        filters = _parse_filters(cfg)
        dm = _dim_map(cfg)
        where, params = _where(cfg, q, filters)

        dims = []
        for d in cfg['dims']:
            w, p = _where(cfg, q, filters, skip=d['key'])   # a dimension ignores its own filter
            rows = _breakdown(cfg, d, w, p, filters, cat, q)
            dims.append({'key': d['key'], 'label': d['label'], 'rows': rows,
                         'total': f"{sum(r['value'] for r in rows):,}",
                         'donut': _donut(rows), 'active': filters.get(d['key'])})

        cols = cfg['columns']
        select_cols = ', '.join(c for _h, c, _k in cols)
        total = _scalar(f"SELECT COUNT(*) c FROM {cfg['table']} {where}", params)
        raw = query(f"SELECT id, {select_cols} FROM {cfg['table']} {where} "
                    f"ORDER BY {cfg['order_by']} LIMIT 200", params or None) or []
        table = [{'id': r['id'], 'cells': [_cell(r.get(c), k) for _h, c, k in cols]} for r in raw]

        chips = [{'label': dm[k]['label'].split(' (')[0], 'value': v,
                  'href': _url(cat, q, {kk: vv for kk, vv in filters.items() if kk != k})}
                 for k, v in filters.items()]
        nav = [{'cat': c, 'title': cf['title'], 'icon': cf['icon'], 'active': c == cat,
                'href': _url(c, q, {})} for c, cf in DASH.items()]

        return render_template(
            'dashboard/detail.html',
            cat=cat, cfg=cfg, q=q, kpis=_kpis(cfg, where, params), dims=dims,
            table=table, columns=[h for h, _c, _k in cols], total=f'{total:,}',
            shown=len(table), chips=chips, nav=nav,
            hidden=[('f_' + k, v) for k, v in filters.items()],
            has_filter=bool(q or filters),
            clear_url=_url(cat, '', {}),
            export_url=_url(cat, q, filters, endpoint='dashboard_export'))

    # ---- CSV export ------------------------------------------------------
    @app.route('/dashboard/<cat>/export')
    def dashboard_export(cat):
        cfg = _get_cfg(cat)
        q = request.args.get('q', '').strip()
        where, params = _where(cfg, q, _parse_filters(cfg))
        cols = cfg['columns']
        raw = query(f"SELECT {', '.join(c for _h, c, _k in cols)} FROM {cfg['table']} {where} "
                    f"ORDER BY {cfg['order_by']} LIMIT 50000", params or None) or []
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([h for h, _c, _k in cols])
        for r in raw:
            writer.writerow(['' if r.get(c) is None else r.get(c) for _h, c, _k in cols])
        fname = f"{cat}_report_{date.today():%Y%m%d}.csv"
        return Response('\ufeff' + buf.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': f'attachment; filename={fname}'})
