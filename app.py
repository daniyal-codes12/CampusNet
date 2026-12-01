"""CampusNet backend: Flask + SQLite.
Run with:  python app.py      (then open http://127.0.0.1:5000)
Other commands:  python app.py reset-admin   (sets a new admin password)
"""
import csv, io, ipaddress, os, platform, re, secrets, sqlite3, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, Response, g, jsonify, redirect, request, send_from_directory, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
FRONT = os.path.join(BASE, 'frontend')
TYPES = ['Workstation', 'Server', 'Router', 'Switch', 'Access Point', 'Printer']
STATUSES = ['Online', 'Offline', 'Unknown']
MAC_RE = re.compile(r'^([0-9A-F]{2}:){5}[0-9A-F]{2}$')
DEFAULT_PREFS = {'theme': 'light', 'alerts': True, 'offline': True, 'weekly': False}


def db_path():
    return os.environ.get('CAMPUSNET_DB') or os.path.join(BASE, 'campusnet.db')


def _secret():
    p = os.path.join(BASE, '.secret_key')
    if not os.path.exists(p):
        with open(p, 'w') as f:
            f.write(secrets.token_hex(32))
    with open(p) as f:
        return f.read().strip()


app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=os.environ.get('CAMPUSNET_SECRET') or _secret(),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=64 * 1024)


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


# ---------------------------------------------------------------- database
def db():
    if 'db' not in g:
        g.db = sqlite3.connect(db_path())
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop('db', None)
    if d:
        d.close()


def rows(sql, a=()):
    return [dict(r) for r in db().execute(sql, a).fetchall()]


def row(sql, a=()):
    r = db().execute(sql, a).fetchone()
    return dict(r) if r else None


def run(sql, a=()):
    c = db().execute(sql, a)
    db().commit()
    return c


def log(msg, level='info', source='system', demo=0, ts=None):
    run('INSERT INTO activity(ts,message,level,source,is_demo) VALUES(?,?,?,?,?)', (ts or now(), msg, level, source, demo))


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL, email TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'IT Administrator');
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  location TEXT NOT NULL, head TEXT NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, name TEXT NOT NULL, ip TEXT UNIQUE NOT NULL, mac TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL, dept_id INTEGER NOT NULL REFERENCES departments(id), status TEXT NOT NULL DEFAULT 'Unknown',
  last_seen TEXT, is_demo INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, ts TEXT NOT NULL, message TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'info',
  source TEXT NOT NULL DEFAULT 'system', is_demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS ping_history(id INTEGER PRIMARY KEY, ts TEXT NOT NULL, target TEXT NOT NULL, reachable INTEGER NOT NULL, rtt_ms REAL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def seed_demo(con):
    """Demo campus data (is_demo=1). These statuses are NOT live results."""
    depts = [('CS', 'Computer Science', 'Block A, Floor 2', 'Dr. Amina Rahman'), ('ENG', 'Engineering', 'Block B', 'Prof. Daniel Okafor'),
             ('BUS', 'Business School', 'Block C', 'Dr. Laura Chen'), ('SCI', 'Natural Sciences', 'Block D', 'Dr. Omar Haddad'),
             ('LIB', 'Library', 'Central Library', 'Ms. Priya Nair'), ('ADM', 'Administration', 'Admin Building', 'Mr. John Walker'),
             ('MED', 'Medical Sciences', 'Block E', 'Prof. Sara Lind'), ('ART', 'Arts & Humanities', 'Block F', 'Dr. Miguel Alvarez')]
    ids = [con.execute('INSERT INTO departments(code,name,location,head,is_demo) VALUES(?,?,?,?,1)', d).lastrowid for d in depts]
    ab = {'Workstation': 'PC', 'Server': 'SRV', 'Router': 'RTR', 'Switch': 'SW', 'Access Point': 'AP', 'Printer': 'PRN'}
    h = lambda n: format(n & 255, '02X')
    t0 = datetime.now(timezone.utc)
    for i in range(1, 251):
        typ = TYPES[[0, 0, 0, 3, 4, 1, 5][i % 7]]
        k = (i + (i >> 3)) % 8
        off = i % 8 == 3 and i < 240
        seen = t0 - (timedelta(days=2 + i % 5) if off else timedelta(minutes=i % 50))
        con.execute('INSERT INTO devices(name,ip,mac,type,dept_id,status,last_seen,is_demo,created_at) VALUES(?,?,?,?,?,?,?,1,?)',
                    (f'{depts[k][0]}-{ab[typ]}-{i:03d}', f'10.{i % 8 + 10}.{i >> 4}.{i % 200 + 10}', f'00:1A:2B:{h(i >> 8)}:{h(i)}:{h(i * 37)}',
                     typ, ids[k], 'Offline' if off else 'Online', seen.isoformat(timespec='seconds'), seen.isoformat(timespec='seconds')))
    for i, (m, lv) in enumerate([('Core switch firmware check completed', 'info'), ('CS-PC-014 went offline', 'warning'),
                                 ('New access point added in Block B', 'info'), ('High latency on library uplink', 'warning'),
                                 ('Backup server synchronised', 'info'), ('ENG-SW-032 came back online', 'info')]):
        con.execute('INSERT INTO activity(ts,message,level,source,is_demo) VALUES(?,?,?,?,1)',
                    ((t0 - timedelta(hours=3.5 * (i + 1))).isoformat(timespec='seconds'), m, lv, 'demo'))


def init_db():
    con = sqlite3.connect(db_path())
    con.executescript(SCHEMA)
    if not con.execute('SELECT 1 FROM users').fetchone():
        pw = os.environ.get('CAMPUSNET_ADMIN_PASSWORD') or secrets.token_urlsafe(9)
        con.execute('INSERT INTO users(username,password_hash,full_name,email) VALUES(?,?,?,?)',
                    ('admin', generate_password_hash(pw), 'Campus Admin', 'admin@campus.example'))
        if not os.environ.get('CAMPUSNET_ADMIN_PASSWORD'):
            print(f'\n*** First run: admin login  username=admin  password={pw}  (change it in Settings) ***\n')
        if not os.environ.get('CAMPUSNET_NO_DEMO'):
            seed_demo(con)
    con.commit()
    con.close()


# ---------------------------------------------------------------- errors & auth
class ApiError(Exception):
    def __init__(self, msg, code=400):
        self.msg, self.code = msg, code


@app.errorhandler(ApiError)
def api_error(e):
    return jsonify(error=e.msg), e.code


@app.errorhandler(sqlite3.IntegrityError)
def integrity(e):
    m = str(e)
    msg = ('A device with this IP address already exists.' if 'devices.ip' in m else
           'A device with this MAC address already exists.' if 'devices.mac' in m else
           'This department ID already exists.' if 'departments.code' in m else 'That change conflicts with existing data.')
    return jsonify(error=msg), 409


@app.errorhandler(HTTPException)
def http_error(e):
    return (jsonify(error=e.description), e.code) if request.path.startswith('/api/') else e


@app.errorhandler(Exception)
def unexpected(e):
    app.logger.exception(e)
    return jsonify(error='Unexpected server error.'), 500


def login_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if 'uid' not in session:
            raise ApiError('Please sign in.', 401)
        return f(*a, **k)
    return wrapper


@app.before_request
def json_only():  # JSON-only writes also block cross-site form posts (CSRF)
    if request.path.startswith('/api/') and request.method in ('POST', 'PUT') and not request.is_json:
        raise ApiError('Send JSON with Content-Type: application/json.', 415)


def body():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise ApiError('Invalid JSON body.')
    return d


FAILS = {}


@app.post('/api/login')
def login():
    d, ip = body(), request.remote_addr
    n, t = FAILS.get(ip, (0, 0))
    if n >= 5 and time.time() - t < 60:
        raise ApiError('Too many failed attempts. Wait a minute and try again.', 429)
    u = row('SELECT * FROM users WHERE username=?', (str(d.get('username', '')).strip(),))
    if not u or not check_password_hash(u['password_hash'], str(d.get('password', ''))):
        FAILS[ip] = (n + 1 if time.time() - t < 60 else 1, time.time())
        log(f'Failed sign-in attempt from {ip}', 'warning', 'auth')
        raise ApiError('Incorrect username or password.', 401)
    FAILS.pop(ip, None)
    session.clear()
    session['uid'] = u['id']
    log(f"Admin {u['username']} signed in", 'info', 'auth')
    return jsonify(ok=True)


@app.post('/api/logout')
def logout():
    session.clear()
    return jsonify(ok=True)


def prefs():
    p = dict(DEFAULT_PREFS)
    for r in rows('SELECT key,value FROM settings'):
        p[r['key']] = r['value'] == '1' if isinstance(DEFAULT_PREFS.get(r['key']), bool) else r['value']
    return p


@app.get('/api/me')
@login_required
def me():
    u = row('SELECT username,full_name,email,role FROM users WHERE id=?', (session['uid'],))
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec='seconds')
    u['prefs'] = prefs()
    u['alerts_24h'] = row("SELECT COUNT(*) c FROM activity WHERE level='warning' AND is_demo=0 AND ts>=?", (since,))['c']
    return jsonify(u)


# ---------------------------------------------------------------- validation helpers
def valid_ip(s):
    if not re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', s):
        return False
    try:
        ipaddress.IPv4Address(s)
        return True
    except ValueError:
        return False


def text(d, key, label, lo=1, hi=80):
    v = str(d.get(key, '')).strip()
    if not lo <= len(v) <= hi:
        raise ApiError(f'{label} must be {lo}-{hi} characters.')
    return v


def clean_device(d):
    name = text(d, 'name', 'Device name', 1, 60)
    ip = str(d.get('ip', '')).strip()
    if not valid_ip(ip):
        raise ApiError('Enter a valid IPv4 address, e.g. 10.0.0.15.')
    mac = str(d.get('mac', '')).strip().upper().replace('-', ':')
    if not MAC_RE.match(mac):
        raise ApiError('MAC address must look like 00:1A:2B:3C:4D:5E.')
    if d.get('type') not in TYPES:
        raise ApiError('Choose a valid device type.')
    status = d.get('status', 'Unknown')
    if status not in STATUSES:
        raise ApiError('Choose a valid status.')
    dept = row('SELECT id FROM departments WHERE code=?', (str(d.get('dept', '')).strip(),))
    if not dept:
        raise ApiError('Choose an existing department.')
    return name, ip, mac, d['type'], dept['id'], status


def intarg(name, default, lo, hi):
    try:
        return min(hi, max(lo, int(request.args.get(name, default))))
    except ValueError:
        return default


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc).isoformat(timespec='seconds')
    except ValueError:
        raise ApiError('Invalid date filter.')


DEV_SQL = ('SELECT d.id,d.name,d.ip,d.mac,d.type,dp.code AS dept,dp.name AS dept_name,d.status,d.last_seen,d.is_demo '
           'FROM devices d JOIN departments dp ON dp.id=d.dept_id')


# ---------------------------------------------------------------- devices
@app.get('/api/devices')
@login_required
def devices_list():
    where, args = [], []
    qs = request.args.get('q', '').strip().lower()
    if qs:
        like = '%' + qs.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        where.append("(LOWER(d.name) LIKE ? ESCAPE '\\' OR d.ip LIKE ? ESCAPE '\\' OR LOWER(d.mac) LIKE ? ESCAPE '\\')")
        args += [like] * 3
    if request.args.get('dept'):
        where.append('dp.code=?'); args.append(request.args['dept'])
    if request.args.get('status'):
        where.append('d.status=?'); args.append(request.args['status'])
    w = ' WHERE ' + ' AND '.join(where) if where else ''
    per, page = intarg('per_page', 25, 1, 100), intarg('page', 1, 1, 10 ** 6)
    total = row('SELECT COUNT(*) c FROM devices d JOIN departments dp ON dp.id=d.dept_id' + w, args)['c']
    items = rows(DEV_SQL + w + ' ORDER BY d.id DESC LIMIT ? OFFSET ?', args + [per, (page - 1) * per])
    return jsonify(items=items, total=total, page=page, per_page=per)


@app.post('/api/devices')
@login_required
def device_add():
    n, ip, mac, t, dept, st = clean_device(body())
    c = run('INSERT INTO devices(name,ip,mac,type,dept_id,status,last_seen,created_at) VALUES(?,?,?,?,?,?,?,?)',
            (n, ip, mac, t, dept, st, now() if st == 'Online' else None, now()))
    log(f'Device {n} ({ip}) added', 'info', 'user')
    return jsonify(row(DEV_SQL + ' WHERE d.id=?', (c.lastrowid,))), 201


def device_or_404(i):
    d = row(DEV_SQL + ' WHERE d.id=?', (i,))
    if not d:
        raise ApiError('Device not found.', 404)
    return d


@app.put('/api/devices/<int:i>')
@login_required
def device_edit(i):
    device_or_404(i)
    n, ip, mac, t, dept, st = clean_device(body())
    run('UPDATE devices SET name=?,ip=?,mac=?,type=?,dept_id=?,status=? WHERE id=?', (n, ip, mac, t, dept, st, i))
    log(f'Device {n} updated', 'info', 'user')
    return jsonify(device_or_404(i))


@app.delete('/api/devices/<int:i>')
@login_required
def device_delete(i):
    d = device_or_404(i)
    run('DELETE FROM devices WHERE id=?', (i,))
    log(f"Device {d['name']} deleted", 'warning', 'user')
    return jsonify(ok=True)


# ---------------------------------------------------------------- departments
DEPT_SQL = ('SELECT dp.id,dp.code,dp.name,dp.location,dp.head,dp.is_demo,COUNT(d.id) AS devices FROM departments dp '
            'LEFT JOIN devices d ON d.dept_id=dp.id')


def clean_dept(d):
    code = str(d.get('code', '')).strip().upper()
    if not re.fullmatch(r'[A-Z0-9_-]{2,10}', code):
        raise ApiError('Department ID must be 2-10 letters, numbers, - or _.')
    return code, text(d, 'name', 'Department name'), text(d, 'location', 'Location'), text(d, 'head', 'Department head')


@app.get('/api/departments')
@login_required
def dept_list():
    return jsonify(items=rows(DEPT_SQL + ' GROUP BY dp.id ORDER BY dp.name'))


@app.post('/api/departments')
@login_required
def dept_add():
    v = clean_dept(body())
    c = run('INSERT INTO departments(code,name,location,head) VALUES(?,?,?,?)', v)
    log(f'Department {v[1]} added', 'info', 'user')
    return jsonify(row(DEPT_SQL + ' WHERE dp.id=? GROUP BY dp.id', (c.lastrowid,))), 201


def dept_or_404(i):
    d = row(DEPT_SQL + ' WHERE dp.id=? GROUP BY dp.id', (i,))
    if not d or d['id'] is None:
        raise ApiError('Department not found.', 404)
    return d


@app.put('/api/departments/<int:i>')
@login_required
def dept_edit(i):
    dept_or_404(i)
    v = clean_dept(body())
    run('UPDATE departments SET code=?,name=?,location=?,head=? WHERE id=?', v + (i,))
    log(f'Department {v[1]} updated', 'info', 'user')
    return jsonify(dept_or_404(i))


@app.delete('/api/departments/<int:i>')
@login_required
def dept_delete(i):
    d = dept_or_404(i)
    if d['devices']:
        raise ApiError(f"Cannot delete: {d['devices']} devices still belong to this department.", 409)
    run('DELETE FROM departments WHERE id=?', (i,))
    log(f"Department {d['name']} deleted", 'warning', 'user')
    return jsonify(ok=True)


# ---------------------------------------------------------------- stats, activity
@app.get('/api/stats')
@login_required
def stats():
    c = row("SELECT COUNT(*) total, COALESCE(SUM(status='Online'),0) online, COALESCE(SUM(status='Offline'),0) offline, "
            "COALESCE(SUM(status='Unknown'),0) unknown, COALESCE(SUM(is_demo),0) demo FROM devices")
    grp = ("SELECT {k} AS label, COUNT(d.id) count, COALESCE(SUM(d.status='Online'),0) online, COALESCE(SUM(d.status='Offline'),0) offline "
           "FROM {f} GROUP BY {g} ORDER BY {o}")
    by_dept = rows(grp.format(k="dp.code||' - '||dp.name", f='departments dp LEFT JOIN devices d ON d.dept_id=dp.id', g='dp.id', o='dp.name'))
    by_type = rows(grp.format(k='d.type', f='devices d', g='d.type', o='d.type'))
    known = c['online'] + c['offline']
    return jsonify(total=c['total'], online=c['online'], offline=c['offline'], unknown=c['unknown'], demo_devices=c['demo'],
                   departments=row('SELECT COUNT(*) c FROM departments')['c'], by_dept=by_dept, by_type=by_type,
                   health=round(100 * c['online'] / known) if known else None,
                   recent=rows(DEV_SQL + ' ORDER BY d.id DESC LIMIT 5'),
                   activity=rows('SELECT ts,message,level,source,is_demo FROM activity ORDER BY ts DESC LIMIT 6'))


def activity_query():
    where, args = [], []
    if request.args.get('from'):
        where.append('ts>=?'); args.append(parse_ts(request.args['from']))
    if request.args.get('to'):
        where.append('ts<?'); args.append(parse_ts(request.args['to']))
    w = ' WHERE ' + ' AND '.join(where) if where else ''
    return 'SELECT ts,message,level,source,is_demo FROM activity' + w + ' ORDER BY ts DESC', args


@app.get('/api/activity')
@login_required
def activity_list():
    sql, args = activity_query()
    return jsonify(items=rows(sql + ' LIMIT ?', args + [intarg('limit', 100, 1, 500)]))


# ---------------------------------------------------------------- real ping (system ping command)
def run_ping(ip):
    system = platform.system()
    if system == 'Windows':
        cmd = ['ping', '-n', '1', '-w', '2000', ip]
    elif system == 'Darwin':
        cmd = ['ping', '-c', '1', '-t', '3', ip]
    else:
        cmd = ['ping', '-c', '1', '-W', '2', ip]
    try:  # list arguments, no shell: the validated IP cannot inject commands
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
    except FileNotFoundError:
        raise ApiError('The ping command is not available on this server.', 503)
    except subprocess.TimeoutExpired:
        return dict(reachable=False, rtt_ms=None)
    out = (p.stdout or '') + (p.stderr or '')
    if p.returncode != 0 and re.search(r'not permitted|permission denied|unknown host|name or service|socket', out, re.I):
        raise ApiError('The ping command could not run: ' + out.strip()[:160], 502)
    ok = p.returncode == 0 and (system != 'Windows' or 'TTL=' in out.upper())
    m = re.search(r'time[=<]\s*([\d.]+)\s*ms', out, re.I)
    return dict(reachable=ok, rtt_ms=round(float(m.group(1)), 1) if ok and m else None)


def checked_ping(ip):
    if not valid_ip(ip):
        raise ApiError('Enter a valid IPv4 address, e.g. 10.0.0.1.')
    a = ipaddress.IPv4Address(ip)
    if a.is_unspecified or a.is_multicast or ip == '255.255.255.255':
        raise ApiError('That address cannot be pinged.')
    r = run_ping(ip)
    run('INSERT INTO ping_history(ts,target,reachable,rtt_ms) VALUES(?,?,?,?)', (now(), ip, int(r['reachable']), r['rtt_ms']))
    log(f"Ping {ip}: " + (f"reply in {r['rtt_ms']} ms" if r['reachable'] and r['rtt_ms'] else 'reply received' if r['reachable'] else 'no reply'),
        'info' if r['reachable'] else 'warning', 'ping')
    return r


@app.post('/api/ping')
@login_required
def ping_ip():
    ip = str(body().get('ip', '')).strip()
    return jsonify(ip=ip, **checked_ping(ip))


@app.post('/api/devices/<int:i>/ping')
@login_required
def ping_device(i):
    d = device_or_404(i)
    r = checked_ping(d['ip'])
    if r['reachable']:
        run("UPDATE devices SET status='Online', last_seen=? WHERE id=?", (now(), i))
    else:
        run("UPDATE devices SET status='Offline' WHERE id=?", (i,))
    return jsonify(device=device_or_404(i), **r)


@app.get('/api/ping/history')
@login_required
def ping_history():
    return jsonify(items=rows('SELECT ts,target,reachable,rtt_ms FROM ping_history ORDER BY id DESC LIMIT 20'))


# ---------------------------------------------------------------- IPv4 subnet calculator
def parse_prefix(s):
    s = str(s).strip().lstrip('/')
    if re.fullmatch(r'\d{1,2}', s) and int(s) <= 32:
        return int(s)
    if valid_ip(s):
        b = format(int(ipaddress.IPv4Address(s)), '032b')
        if re.fullmatch(r'1*0*', b):
            return b.count('1')
    raise ApiError('Invalid subnet mask. Use /24, 24 or 255.255.255.0.')


@app.post('/api/subnet')
@login_required
def subnet():
    d = body()
    ip = str(d.get('ip', '')).strip()
    if not valid_ip(ip):
        raise ApiError('Invalid IP address. Use four numbers from 0 to 255, e.g. 192.168.1.10.')
    p = parse_prefix(d.get('mask', ''))
    n = ipaddress.IPv4Network(f'{ip}/{p}', strict=False)
    first, last, hosts = ((n[0], n[-1], 2 if p == 31 else 1) if p >= 31 else (n[1], n[-2], n.num_addresses - 2))
    return jsonify(network=str(n.network_address), mask=str(n.netmask), prefix=p, wildcard=str(n.hostmask),
                   broadcast=str(n.broadcast_address), first=str(first), last=str(last), hosts=hosts)


# ---------------------------------------------------------------- CSV export
def cell(v):  # stop spreadsheet formula injection
    s = '' if v is None else str(v)
    return "'" + s if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s


@app.get('/api/export/<kind>.csv')
@login_required
def export(kind):
    if kind == 'devices':
        hdr = ['Name', 'IP', 'MAC', 'Type', 'Department', 'Status', 'Last seen (UTC)', 'Demo data']
        data = [[r['name'], r['ip'], r['mac'], r['type'], r['dept'], r['status'], r['last_seen'], 'yes' if r['is_demo'] else 'no']
                for r in rows(DEV_SQL + ' ORDER BY d.id')]
    elif kind == 'departments':
        hdr = ['ID', 'Name', 'Location', 'Head', 'Devices', 'Demo data']
        data = [[r['code'], r['name'], r['location'], r['head'], r['devices'], 'yes' if r['is_demo'] else 'no'] for r in rows(DEPT_SQL + ' GROUP BY dp.id ORDER BY dp.name')]
    elif kind == 'dept_stats':
        hdr = ['Department', 'Devices', 'Online', 'Offline']
        data = [[r['label'], r['count'], r['online'], r['offline']] for r in stats().json['by_dept']]
    elif kind == 'activity':
        sql, args = activity_query()
        hdr = ['Time (UTC)', 'Event', 'Level', 'Source', 'Demo data']
        data = [[r['ts'], r['message'], r['level'], r['source'], 'yes' if r['is_demo'] else 'no'] for r in rows(sql, args)]
    else:
        raise ApiError('Unknown export.', 404)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(hdr)
    w.writerows([[cell(c) for c in r] for r in data])
    return Response(buf.getvalue(), mimetype='text/csv', headers={'Content-Disposition': f'attachment; filename={kind}.csv'})


# ---------------------------------------------------------------- settings
@app.get('/api/settings')
@login_required
def settings_get():
    return jsonify(profile=row('SELECT username,full_name,email,role FROM users WHERE id=?', (session['uid'],)), prefs=prefs())


@app.put('/api/settings')
@login_required
def settings_put():
    d = body()
    p, pr = d.get('profile') or {}, d.get('prefs') or {}
    name, role = text(p, 'full_name', 'Name', 1, 60), text(p, 'role', 'Role', 1, 60)
    email = str(p.get('email', '')).strip()
    if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise ApiError('Enter a valid email address.')
    if pr.get('theme') not in ('light', 'dark'):
        raise ApiError('Theme must be light or dark.')
    pw = d.get('password')
    if pw:
        u = row('SELECT password_hash FROM users WHERE id=?', (session['uid'],))
        if not check_password_hash(u['password_hash'], str(pw.get('current', ''))):
            raise ApiError('Current password is incorrect.')
        if len(str(pw.get('new', ''))) < 8:
            raise ApiError('New password must be at least 8 characters.')
        run('UPDATE users SET password_hash=? WHERE id=?', (generate_password_hash(pw['new']), session['uid']))
        log('Admin password changed', 'warning', 'auth')
    run('UPDATE users SET full_name=?,email=?,role=? WHERE id=?', (name, email, role, session['uid']))
    for k in DEFAULT_PREFS:
        v = pr.get(k, DEFAULT_PREFS[k])
        run('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)', (k, v if k == 'theme' else ('1' if v else '0')))
    return jsonify(ok=True)


@app.delete('/api/demo')
@login_required
def remove_demo():
    a = run('DELETE FROM devices WHERE is_demo=1').rowcount
    run('DELETE FROM activity WHERE is_demo=1')
    run('DELETE FROM departments WHERE is_demo=1 AND id NOT IN (SELECT dept_id FROM devices)')
    log(f'Demo data removed ({a} devices)', 'warning', 'user')
    return jsonify(removed_devices=a)


# ---------------------------------------------------------------- frontend files
@app.get('/')
def root():
    return redirect('/index.html')


@app.get('/<path:p>')
def frontend(p):
    if p.endswith('.html') and p != 'login.html' and 'uid' not in session:
        return redirect('/login.html')
    r = send_from_directory(FRONT, p)
    if p.endswith('.html'):
        r.headers['Cache-Control'] = 'no-store'
    return r


init_db()

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'reset-admin':
        pw = secrets.token_urlsafe(9)
        con = sqlite3.connect(db_path())
        con.execute("UPDATE users SET password_hash=? WHERE username='admin'", (generate_password_hash(pw),))
        con.commit()
        print(f'Admin password reset. username=admin  password={pw}')
    else:
        app.run(host='127.0.0.1', port=int(os.environ.get('PORT', 5000)), debug=os.environ.get('FLASK_DEBUG') == '1')
