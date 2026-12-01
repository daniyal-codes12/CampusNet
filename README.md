# CampusNet: University Campus Network Management System

Flask + SQLite backend with a plain HTML/CSS/JavaScript frontend. Admin login, device and department CRUD,
real ping (system `ping` command), IPv4 subnet calculator, activity log, reports and CSV export.

## Run in VS Code
1. Install Python 3.10+ and open the `CampusNet` folder in VS Code.
2. Open a terminal (Terminal > New Terminal) and create a virtual environment:
   - Windows: `python -m venv .venv` then `.venv\Scripts\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
3. `pip install -r requirements.txt`
4. `python app.py`
5. On first run the terminal prints the admin password. Copy it. Open http://127.0.0.1:5000 and sign in as `admin`.
   Change the password in Settings. Lost it? Run `python app.py reset-admin`.

Do not use Live Server: the pages need the Flask API. Chart.js and icons load from a CDN, so internet access is needed.

## Demo data vs real data
- First run loads **demo data** (8 departments, 250 devices, a few log entries). It is tagged "Demo" in the UI and
  marked in CSV exports. Demo device statuses and IPs are samples, not network results.
- **Real**: Network Monitoring pings, the Ping button on the Devices page, ping history, subnet results, and any
  records you add. Remove demo data in Settings, or start empty with `CAMPUSNET_NO_DEMO=1` before the first run.
- The Network Topology page is a sample diagram, not auto-discovered.
- Notification preferences are saved but no email is sent.

## Ping notes
The server runs `ping` as a list of arguments (no shell) after validating the IPv4 address. Results reflect the
machine running CampusNet. Firewalls may block ICMP, so "no reply" does not always mean the host is down.

## Tests
`python -m unittest discover -s tests -v`. These tests mock the `ping` command, so they check the code path, not your network.

## Structure
`app.py` backend and database setup | `frontend/` pages, `css/`, `js/` | `tests/` | `campusnet.db` created on first run.
Optional environment variables: `CAMPUSNET_ADMIN_PASSWORD`, `CAMPUSNET_DB`, `CAMPUSNET_NO_DEMO`, `PORT`.
This is built for local or trusted-network use (development server, plain HTTP). Put it behind HTTPS and a production server before exposing it.
