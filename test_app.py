"""Backend tests. Run from the project folder:  python -m unittest discover -s tests -v
The system ping command is MOCKED here, so these tests do not prove real pings work on your machine."""
import os, sys, tempfile, unittest
from types import SimpleNamespace
from unittest.mock import patch

TMP = tempfile.mkdtemp()
os.environ.update(CAMPUSNET_DB=os.path.join(TMP, 't.db'), CAMPUSNET_ADMIN_PASSWORD='test-pass-123', CAMPUSNET_SECRET='x')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as campus  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.c = campus.app.test_client()

    def login(self):
        r = self.c.post('/api/login', json={'username': 'admin', 'password': 'test-pass-123'})
        self.assertEqual(r.status_code, 200)

    def device(self, **kw):
        d = dict(name='LAB-PC-1', ip='172.16.5.10', mac='aa:bb:cc:dd:ee:01', type='Workstation', dept='CS', status='Unknown')
        d.update(kw)
        return d


class Auth(Base):
    def test_api_requires_login(self):
        self.assertEqual(self.c.get('/api/devices').status_code, 401)

    def test_page_redirects_to_login(self):
        r = self.c.get('/index.html')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login.html', r.headers['Location'])
        self.assertEqual(self.c.get('/login.html').status_code, 200)

    def test_bad_and_good_login(self):
        self.assertEqual(self.c.post('/api/login', json={'username': 'admin', 'password': 'nope'}).status_code, 401)
        campus.FAILS.clear()
        self.login()
        self.assertEqual(self.c.get('/api/me').json['username'], 'admin')
        self.assertEqual(self.c.get('/index.html').status_code, 200)

    def test_form_post_rejected(self):
        self.assertEqual(self.c.post('/api/login', data={'username': 'a'}).status_code, 415)


class Devices(Base):
    def test_crud_and_validation(self):
        self.login()
        r = self.c.post('/api/devices', json=self.device())
        self.assertEqual(r.status_code, 201)
        i = r.json['id']
        self.assertEqual(r.json['mac'], 'AA:BB:CC:DD:EE:01')
        self.assertEqual(self.c.post('/api/devices', json=self.device(mac='aa:bb:cc:dd:ee:02')).status_code, 409)  # duplicate IP
        for bad in (dict(ip='999.1.1.1'), dict(mac='zz'), dict(name=' '), dict(type='Toaster'), dict(dept='NOPE'), dict(ip='1.1.1.1; ls')):
            self.assertEqual(self.c.post('/api/devices', json=self.device(**{**dict(ip='172.16.5.99', mac='aa:bb:cc:dd:ee:09'), **bad})).status_code, 400, bad)
        self.assertEqual(self.c.put(f'/api/devices/{i}', json=self.device(name='RENAMED')).json['name'], 'RENAMED')
        self.assertEqual(self.c.get('/api/devices?q=renamed').json['total'], 1)
        self.assertEqual(self.c.delete(f'/api/devices/{i}').status_code, 200)
        self.assertEqual(self.c.delete(f'/api/devices/{i}').status_code, 404)

    def test_search_filter_paging(self):
        self.login()
        r = self.c.get('/api/devices?per_page=10&page=2').json
        self.assertEqual(len(r['items']), 10)
        self.assertEqual(r['total'], self.c.get('/api/stats').json['total'])
        self.assertTrue(all(d['dept'] == 'LIB' for d in self.c.get('/api/devices?dept=LIB').json['items']))
        self.assertEqual(self.c.get('/api/devices?q=%25').json['total'], 0)  # % is literal, not a wildcard


class Departments(Base):
    def test_crud_and_delete_guard(self):
        self.login()
        r = self.c.post('/api/departments', json=dict(code='law', name='Law', location='Block L', head='Dr. X'))
        self.assertEqual(r.status_code, 201)
        i = r.json['id']
        self.assertEqual(r.json['code'], 'LAW')
        self.assertEqual(self.c.post('/api/departments', json=dict(code='LAW', name='x', location='x', head='x')).status_code, 409)
        self.assertEqual(self.c.post('/api/departments', json=dict(code='!', name='x', location='x', head='x')).status_code, 400)
        self.assertEqual(self.c.put(f'/api/departments/{i}', json=dict(code='LAW', name='Law School', location='L', head='Y')).json['name'], 'Law School')
        cs = next(d for d in self.c.get('/api/departments').json['items'] if d['code'] == 'CS')
        self.assertEqual(self.c.delete(f"/api/departments/{cs['id']}").status_code, 409)  # has devices
        self.assertEqual(self.c.delete(f'/api/departments/{i}').status_code, 200)


class Network(Base):
    def test_subnet(self):
        self.login()
        r = self.c.post('/api/subnet', json=dict(ip='192.168.10.130', mask='/26')).json
        self.assertEqual((r['network'], r['broadcast'], r['first'], r['last'], r['hosts']), ('192.168.10.128', '192.168.10.191', '192.168.10.129', '192.168.10.190', 62))
        self.assertEqual(self.c.post('/api/subnet', json=dict(ip='10.0.0.1', mask='255.255.0.0')).json['prefix'], 16)
        self.assertEqual(self.c.post('/api/subnet', json=dict(ip='10.0.0.1', mask='/31')).json['hosts'], 2)
        self.assertEqual(self.c.post('/api/subnet', json=dict(ip='10.0.0.1', mask='/32')).json['hosts'], 1)
        for bad in (dict(ip='300.1.1.1', mask='24'), dict(ip='10.0.0.1', mask='255.0.255.0'), dict(ip='10.0.0.1', mask='33')):
            self.assertEqual(self.c.post('/api/subnet', json=bad).status_code, 400, bad)

    def test_ping_validation_and_command(self):
        self.login()
        with patch('app.subprocess.run') as run:
            self.assertEqual(self.c.post('/api/ping', json={'ip': '8.8.8.8; rm -rf /'}).status_code, 400)
            self.assertEqual(self.c.post('/api/ping', json={'ip': '0.0.0.0'}).status_code, 400)
            run.assert_not_called()
            run.return_value = SimpleNamespace(returncode=0, stdout='64 bytes from 10.0.0.1: icmp_seq=1 ttl=64 time=3.21 ms', stderr='')
            r = self.c.post('/api/ping', json={'ip': '10.0.0.1'}).json
            self.assertEqual((r['reachable'], r['rtt_ms']), (True, 3.2))
            self.assertIsInstance(run.call_args[0][0], list)  # no shell string
            self.assertNotIn('shell', run.call_args[1])
            run.return_value = SimpleNamespace(returncode=1, stdout='100% packet loss', stderr='')
            self.assertFalse(self.c.post('/api/ping', json={'ip': '10.0.0.2'}).json['reachable'])
        self.assertGreaterEqual(len(self.c.get('/api/ping/history').json['items']), 2)

    def test_ping_missing_command_and_device_update(self):
        self.login()
        with patch('app.subprocess.run', side_effect=FileNotFoundError):
            self.assertEqual(self.c.post('/api/ping', json={'ip': '10.0.0.1'}).status_code, 503)
        d = self.c.post('/api/devices', json=self.device(ip='172.16.7.7', mac='aa:bb:cc:dd:ee:77')).json
        with patch('app.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout='time=1.0 ms', stderr='')):
            self.assertEqual(self.c.post(f"/api/devices/{d['id']}/ping", json={}).json['device']['status'], 'Online')
        with patch('app.subprocess.run', return_value=SimpleNamespace(returncode=1, stdout='', stderr='')):
            self.assertEqual(self.c.post(f"/api/devices/{d['id']}/ping", json={}).json['device']['status'], 'Offline')


class Reports(Base):
    def test_stats_activity_exports(self):
        self.login()
        s = self.c.get('/api/stats').json
        self.assertEqual(s['departments'] >= 8, True)
        self.assertEqual(s['total'], s['online'] + s['offline'] + s['unknown'])
        self.assertTrue(len(self.c.get('/api/activity').json['items']) > 0)
        self.assertEqual(self.c.get('/api/activity?from=garbage').status_code, 400)
        self.assertEqual(self.c.get('/api/activity?from=2999-01-01T00:00:00Z').json['items'], [])
        for k in ('devices', 'departments', 'dept_stats', 'activity'):
            r = self.c.get(f'/api/export/{k}.csv')
            self.assertEqual((r.status_code, r.mimetype), (200, 'text/csv'), k)
        self.assertEqual(self.c.get('/api/export/nope.csv').status_code, 404)

    def test_csv_formula_injection_guard(self):
        self.assertEqual(campus.cell('=1+1'), "'=1+1")
        self.assertEqual(campus.cell('plain'), 'plain')

    def test_settings_and_password(self):
        self.login()
        s = self.c.get('/api/settings').json
        body = dict(profile=dict(full_name='New Name', email='a@b.co', role='Admin'), prefs=dict(theme='dark', alerts=False, offline=True, weekly=True))
        self.assertEqual(self.c.put('/api/settings', json=body).status_code, 200)
        self.assertEqual(self.c.get('/api/settings').json['prefs']['theme'], 'dark')
        body['password'] = dict(current='wrong', new='longenough1')
        self.assertEqual(self.c.put('/api/settings', json=body).status_code, 400)
        body['profile']['email'] = 'bad'
        self.assertEqual(self.c.put('/api/settings', json=body).status_code, 400)


if __name__ == '__main__':
    unittest.main()
