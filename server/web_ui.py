"""Self-contained offline-first responsive Web ERP served over the School ERP LAN Server."""

from __future__ import annotations

from config.defaults import APP_NAME, APP_VERSION


def render_web_erp_html() -> str:
    """Return the complete zero-dependency HTML/CSS/JS School ERP browser application."""
    return _WEB_ERP_TEMPLATE.replace("__APP_NAME__", APP_NAME).replace("__APP_VERSION__", APP_VERSION)


_WEB_ERP_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__APP_NAME__ v__APP_VERSION__ — LAN Web Portal</title>
<style>
:root {
  --bg: #f4f7fb; --surface: #ffffff; --surface2: #f1f5f9; --text: #0f172a; --muted: #64748b;
  --border: #e2e8f0; --primary: #2563eb; --primary-h: #1d4ed8; --danger: #dc2626; --danger-h: #b91c1c;
  --success: #16a34a; --sidebar: #0f172a; --sidebar-text: #cbd5e1; --sidebar-hover: #1e293b;
}
body.dark {
  --bg: #0f172a; --surface: #1e293b; --surface2: #172033; --text: #e2e8f0; --muted: #94a3b8;
  --border: #334155; --primary: #3b82f6; --primary-h: #2563eb; --sidebar: #020617;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, -apple-system, "Segoe UI", Roboto, Ubuntu, sans-serif; background: var(--bg); color: var(--text); font-size: 14px; line-height: 1.45; }
button, input, select, textarea { font: inherit; color: inherit; }
.hidden { display: none !important; }

/* Login Screen */
#login-screen { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px; background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%); }
.login-card { width: 100%; max-width: 410px; background: var(--surface); border-radius: 14px; padding: 32px; box-shadow: 0 20px 50px rgba(0,0,0,.35); }
.login-card h1 { font-size: 22px; margin-bottom: 4px; }
.login-card p { color: var(--muted); margin-bottom: 20px; font-size: 13px; }
.field { margin-bottom: 14px; }
.field label { display: block; font-weight: 600; font-size: 12px; margin-bottom: 5px; color: var(--muted); }
.field input, .field select, .field textarea { width: 100%; padding: 9px 12px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }
.field input:focus, .field select:focus, .field textarea:focus { outline: none; border-color: var(--primary); }

/* App Shell */
#app-shell { display: flex; min-height: 100vh; }
aside#sidebar { width: 235px; background: var(--sidebar); color: var(--sidebar-text); flex-shrink: 0; display: flex; flex-direction: column; transition: transform .2s; }
.brand { padding: 18px 16px; border-bottom: 1px solid #1e293b; font-weight: 700; color: #fff; font-size: 15px; display: flex; justify-content: space-between; align-items: center; }
.brand small { font-weight: 500; color: #94a3b8; font-size: 11px; }
#nav-list { flex: 1; overflow-y: auto; padding: 8px; list-style: none; }
#nav-list li { padding: 9px 12px; border-radius: 7px; cursor: pointer; margin-bottom: 2px; font-size: 13px; }
#nav-list li:hover { background: var(--sidebar-hover); color: #fff; }
#nav-list li.active { background: var(--primary); color: #fff; font-weight: 600; }

main#main-wrap { flex: 1; display: flex; flex-direction: column; min-width: 0; }
header#topbar { background: var(--surface); border-bottom: 1px solid var(--border); padding: 10px 18px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; position: sticky; top: 0; z-index: 20; }
#menu-btn { display: none; }
.user-badge { font-weight: 600; margin-right: auto; font-size: 13px; }
.role-pill { background: var(--surface2); border: 1px solid var(--border); padding: 2px 8px; border-radius: 999px; font-size: 11px; margin-left: 6px; color: var(--primary); }
#content { padding: 20px; flex: 1; overflow-x: auto; max-width: 1400px; width: 100%; }

/* Buttons */
.btn { background: var(--primary); color: #fff; border: none; border-radius: 7px; padding: 8px 14px; font-weight: 600; cursor: pointer; font-size: 13px; }
.btn:hover { background: var(--primary-h); }
.btn-sec { background: var(--surface); color: var(--text); border: 1px solid var(--border); }
.btn-sec:hover { background: var(--surface2); }
.btn-danger { background: var(--danger); color: #fff; }
.btn-danger:hover { background: var(--danger-h); }
.btn-sm { padding: 5px 10px; font-size: 12px; }

/* Cards, Grids, Tables */
.view-hdr { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; }
.view-hdr h2 { font-size: 20px; }
.toolbar { display: flex; gap: 8px; flex-wrap: wrap; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
.card h3 { font-size: 15px; margin-bottom: 12px; }
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 12px; margin-bottom: 16px; }
.kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
.kpi .lbl { font-size: 12px; color: var(--muted); }
.kpi .val { font-size: 24px; font-weight: 700; margin-top: 4px; color: var(--primary); }
.form-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; align-items: end; margin-bottom: 10px; }
.tbl-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }
th { background: var(--surface2); font-weight: 600; color: var(--muted); font-size: 12px; }
tr:hover td { background: var(--surface2); }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; background: var(--surface2); }
.badge-ok { background: #dcfce7; color: #166534; }
.badge-warn { background: #fee2e2; color: #991b1b; }

/* Alert & Modal */
#toast { position: fixed; bottom: 18px; right: 18px; z-index: 99; padding: 11px 16px; border-radius: 8px; font-weight: 600; box-shadow: 0 8px 24px rgba(0,0,0,.22); max-width: 380px; }
#toast.ok { background: #16a34a; color: #fff; }
#toast.err { background: #dc2626; color: #fff; }
#login-err { background: #fee2e2; color: #991b1b; border: 1px solid #ef4444; padding: 8px 12px; border-radius: 7px; margin-bottom: 14px; font-size: 13px; }
.modal-bg { position: fixed; inset: 0; background: rgba(0,0,0,.5); display: flex; align-items: center; justify-content: center; z-index: 50; padding: 16px; }
.modal { background: var(--surface); border-radius: 12px; padding: 22px; width: 100%; max-width: 420px; }
.bar-row { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
.bar-track { flex: 1; background: var(--surface2); height: 14px; border-radius: 7px; overflow: hidden; }
.bar-fill { background: var(--primary); height: 100%; border-radius: 7px; }

@media (max-width: 820px) {
  #menu-btn { display: inline-block; }
  aside#sidebar { position: fixed; top: 0; bottom: 0; left: 0; z-index: 40; transform: translateX(-100%); }
  aside#sidebar.open { transform: translateX(0); }
}
</style>
</head>
<body>

<section id="login-screen">
  <form class="login-card" id="login-form">
    <h1>__APP_NAME__</h1>
    <p>LAN Multi-Device Portal &bull; v__APP_VERSION__</p>
    <div id="login-err" class="hidden"></div>
    <div class="field">
      <label for="u-in">Username</label>
      <input id="u-in" autocomplete="username" placeholder="admin" required />
    </div>
    <div class="field">
      <label for="p-in">Password</label>
      <input id="p-in" type="password" autocomplete="current-password" placeholder="Enter password" required />
    </div>
    <button class="btn" type="submit" style="width:100%">Sign In to School ERP</button>
  </form>
</section>

<div id="app-shell" class="hidden">
  <aside id="sidebar">
    <div class="brand"><span>__APP_NAME__</span><small>v__APP_VERSION__</small></div>
    <ul id="nav-list"></ul>
  </aside>
  <main id="main-wrap">
    <header id="topbar">
      <button class="btn btn-sec btn-sm" id="menu-btn" onclick="toggleSidebar()">Menu</button>
      <div class="user-badge" id="user-badge"></div>
      <button class="btn btn-sec btn-sm" onclick="openPwModal()">Change Password</button>
      <button class="btn btn-sec btn-sm" onclick="toggleFullscreen()">Full Screen</button>
      <button class="btn btn-sec btn-sm" onclick="toggleTheme()">Theme</button>
      <button class="btn btn-danger btn-sm" onclick="logout()">Sign Out</button>
    </header>
    <div id="content"></div>
  </main>
</div>

<div id="pw-modal" class="modal-bg hidden">
  <form class="modal" id="pw-form">
    <h3 style="margin-bottom:12px">Change Password</h3>
    <div class="field"><label>Current Password</label><input id="pw-old" type="password" required /></div>
    <div class="field"><label>New Password (min 10 chars, letter + number)</label><input id="pw-new" type="password" required /></div>
    <div class="field"><label>Confirm New Password</label><input id="pw-conf" type="password" required /></div>
    <div class="toolbar" style="justify-content:flex-end;margin-top:12px">
      <button type="button" class="btn btn-sec" onclick="closePwModal()">Cancel</button>
      <button type="submit" class="btn">Update Password</button>
    </div>
  </form>
</div>

<div id="toast" class="hidden"></div>

<script>
const S = { token: sessionStorage.getItem('erp_token') || '', user: null, view: 'dashboard', cache: {} };
const NAV = [
  ['dashboard', 'Dashboard', 'dashboard.view'],
  ['students', 'Students', 'student.view'],
  ['staff', 'Staff', 'staff.view'],
  ['academics', 'Classes & Sections', 'academic.setup'],
  ['subjects', 'Subjects', 'academic.setup'],
  ['timetable', 'Timetable', 'dashboard.view'],
  ['attendance', 'Attendance', 'attendance.mark'],
  ['exams', 'Exams', 'exam.manage'],
  ['fees', 'Fees & Day Book', 'fee.view'],
  ['leaves', 'Leave & Payroll', 'staff.view'],
  ['library', 'Library', 'library.manage'],
  ['transport', 'Transport', 'transport.manage'],
  ['inventory', 'Inventory', 'inventory.manage'],
  ['notices', 'Notices & Calendar', 'dashboard.view'],
  ['health', 'Health & Incidents', 'student.view'],
  ['reports', 'Reports & CSV', 'report.view'],
  ['backups', 'Backups', 'backup.run'],
  ['audit', 'Audit Log', 'audit.view'],
  ['users', 'Users', 'user.manage'],
  ['settings', 'Settings', 'settings.manage'],
];

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const inr = (p) => '₹ ' + (Number(p || 0) / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const today = () => new Date().toISOString().slice(0, 10);
const hasPerm = (p) => !p || (S.user && (S.user.permissions || []).includes(p));

let toastTimer = null;
function toast(msg, isErr = false) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = isErr ? 'err' : 'ok';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add('hidden'), 3500);
}

async function api(method, path, body = null) {
  const headers = { 'Content-Type': 'application/json' };
  if (S.token) headers['Authorization'] = 'Bearer ' + S.token;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}

function toggleSidebar() { document.getElementById('sidebar').classList.toggle('open'); }
function toggleTheme() { document.body.classList.toggle('dark'); }
function toggleFullscreen() {
  if (!document.fullscreenElement) document.documentElement.requestFullscreen?.();
  else document.exitFullscreen?.();
}
function openPwModal() { document.getElementById('pw-modal').classList.remove('hidden'); }
function closePwModal() { document.getElementById('pw-modal').classList.add('hidden'); document.getElementById('pw-form').reset(); }

function logout() {
  S.token = ''; S.user = null; sessionStorage.removeItem('erp_token');
  document.getElementById('app-shell').classList.add('hidden');
  document.getElementById('login-screen').classList.remove('hidden');
}

function renderNav() {
  const ul = document.getElementById('nav-list');
  ul.innerHTML = NAV.filter(([, , perm]) => hasPerm(perm)).map(([k, lbl]) =>
    `<li class="${S.view === k ? 'active' : ''}" onclick="go('${k}')">${esc(lbl)}</li>`
  ).join('');
}

async function go(key) {
  S.view = key;
  document.getElementById('sidebar').classList.remove('open');
  renderNav();
  const c = document.getElementById('content');
  c.innerHTML = '<div class="card">Loading...</div>';
  try {
    await VIEWS[key](c);
  } catch (e) {
    c.innerHTML = `<div class="card" style="border-color:var(--danger)"><strong>Error:</strong> ${esc(e.message)}</div>`;
  }
}

async function enterApp(user) {
  S.user = user;
  document.getElementById('login-screen').classList.add('hidden');
  document.getElementById('app-shell').classList.remove('hidden');
  document.getElementById('user-badge').innerHTML = `${esc(user.full_name)} <span class="role-pill">${esc(user.role_name)}</span>`;
  go('dashboard');
}

document.getElementById('login-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const err = document.getElementById('login-err');
  err.classList.add('hidden');
  try {
    const res = await api('POST', '/api/auth/login', {
      username: document.getElementById('u-in').value.trim(),
      password: document.getElementById('p-in').value,
    });
    S.token = res.access_token;
    sessionStorage.setItem('erp_token', S.token);
    document.getElementById('p-in').value = '';
    enterApp(res.user);
  } catch (ex) {
    err.textContent = ex.message;
    err.classList.remove('hidden');
  }
});

document.getElementById('pw-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const np = document.getElementById('pw-new').value;
  if (np !== document.getElementById('pw-conf').value) { toast('Passwords do not match', true); return; }
  try {
    await api('POST', '/api/auth/change-password', { old_password: document.getElementById('pw-old').value, new_password: np });
    toast('Password updated successfully');
    closePwModal();
  } catch (ex) { toast(ex.message, true); }
});

const VIEWS = {
  async dashboard(c) {
    const d = await api('GET', '/api/dashboard/summary');
    const maxS = Math.max(1, ...(d.class_strength || []).map(x => Number(x[1] || 0)));
    const bars = (d.class_strength || []).map(([lbl, cnt]) =>
      `<div class="bar-row"><div style="width:120px">${esc(lbl)}</div><div class="bar-track"><div class="bar-fill" style="width:${(cnt/maxS)*100}%"></div></div><div style="width:40px;text-align:right;font-weight:600">${cnt}</div></div>`
    ).join('') || '<p style="color:var(--muted)">No active enrollments yet.</p>';
    c.innerHTML = `
      <div class="view-hdr"><h2>Dashboard</h2><button class="btn btn-sec" onclick="go('dashboard')">Refresh</button></div>
      <div class="kpi-grid">
        <div class="kpi"><div class="lbl">Active Students</div><div class="val">${d.active_students}</div></div>
        <div class="kpi"><div class="lbl">Active Staff</div><div class="val">${d.active_staff}</div></div>
        <div class="kpi"><div class="lbl">Today's Collection</div><div class="val">${inr(d.today_collection_paise)}</div></div>
        <div class="kpi"><div class="lbl">Outstanding Dues</div><div class="val">${inr(d.total_due_paise)}</div></div>
        <div class="kpi"><div class="lbl">Open Library Loans</div><div class="val">${d.open_loans}</div></div>
        <div class="kpi"><div class="lbl">Low Stock Alerts</div><div class="val">${d.low_stock_items}</div></div>
      </div>
      <div class="card"><h3>Active Strength by Section</h3>${bars}</div>`;
  },

  async students(c) {
    const d = await api('GET', '/api/students');
    c.innerHTML = `
      <div class="view-hdr"><h2>Students (${d.items.length})</h2></div>
      <form class="card" id="f-add-st"><h3>+ Admit New Student</h3>
        <div class="form-row">
          <div class="field"><label>Admission No</label><input name="admission_no" placeholder="ADM-2026-001" required /></div>
          <div class="field"><label>First Name</label><input name="first_name" required /></div>
          <div class="field"><label>Last Name</label><input name="last_name" required /></div>
          <div class="field"><label>DOB</label><input name="dob" type="date" value="2015-01-01" required /></div>
          <div class="field"><label>Gender</label><select name="gender"><option>M</option><option>F</option><option>O</option></select></div>
          <button class="btn" type="submit">Admit Student</button>
        </div>
      </form>
      <div class="card tbl-wrap"><table><thead><tr><th>Adm No</th><th>Name</th><th>DOB</th><th>Gender</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${d.items.map(s => `<tr><td>${esc(s.admission_no)}</td><td><strong>${esc(s.full_name)}</strong></td><td>${esc(s.dob)}</td><td>${esc(s.gender)}</td><td><span class="badge ${s.status==='ACTIVE'?'badge-ok':'badge-warn'}">${esc(s.status)}</span></td>
          <td><button class="btn btn-sec btn-sm" onclick="act('/api/students/deactivate',{id:${s.id}},'students')">Deactivate</button>
              <button class="btn btn-danger btn-sm" onclick="delAct('/api/students/delete',{id:${s.id}},'students','student ${esc(s.full_name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="6">No students admitted yet.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-add-st', '/api/students', 'students', 'Student admitted');
  },

  async staff(c) {
    const d = await api('GET', '/api/staff');
    c.innerHTML = `
      <div class="view-hdr"><h2>Staff (${d.items.length})</h2></div>
      <form class="card" id="f-add-sf"><h3>+ Add Staff Member</h3>
        <div class="form-row">
          <div class="field"><label>Full Name</label><input name="full_name" required /></div>
          <div class="field"><label>Designation</label><input name="designation" value="Teacher" required /></div>
          <div class="field"><label>Department</label><input name="department" value="Academics" required /></div>
          <div class="field"><label>Phone</label><input name="phone" /></div>
          <div class="field"><label>Email</label><input name="email" /></div>
          <button class="btn" type="submit">Add Staff</button>
        </div>
      </form>
      <div class="card tbl-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Designation</th><th>Dept</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${d.items.map(s => `<tr><td>${esc(s.employee_code)}</td><td><strong>${esc(s.full_name)}</strong></td><td>${esc(s.designation)}</td><td>${esc(s.department)}</td><td><span class="badge ${s.is_active?'badge-ok':'badge-warn'}">${s.is_active?'ACTIVE':'INACTIVE'}</span></td>
          <td><button class="btn btn-sec btn-sm" onclick="act('/api/staff/deactivate',{id:${s.id}},'staff')">Deactivate</button>
              <button class="btn btn-danger btn-sm" onclick="delAct('/api/staff/delete',{id:${s.id}},'staff','staff ${esc(s.full_name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="6">No staff records.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-add-sf', '/api/staff', 'staff', 'Staff member added');
  },

  async academics(c) {
    const d = await api('GET', '/api/academics');
    c.innerHTML = `
      <div class="view-hdr"><h2>Academic Years, Classes & Sections</h2></div>
      <form class="card" id="f-ay"><h3>+ Academic Year</h3><div class="form-row">
        <div class="field"><label>Name</label><input name="name" placeholder="2026-27" required /></div>
        <div class="field"><label>Start</label><input name="start_date" type="date" value="2026-04-01" required /></div>
        <div class="field"><label>End</label><input name="end_date" type="date" value="2027-03-31" required /></div>
        <button class="btn" type="submit">Add Year</button></div></form>
      <form class="card" id="f-cls"><h3>+ Add Class</h3><div class="form-row">
        <div class="field"><label>Class Name</label><input name="name" placeholder="Class 1" required /></div>
        <div class="field"><label>Grade Order</label><input name="grade_order" type="number" value="1" required /></div>
        <button class="btn" type="submit">Add Class</button></div></form>
      <form class="card" id="f-sec"><h3>+ Add Section</h3><div class="form-row">
        <div class="field"><label>Class</label><select name="class_id">${d.classes.map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></div>
        <div class="field"><label>Section</label><input name="name" placeholder="A" required /></div>
        <div class="field"><label>Capacity</label><input name="capacity" type="number" value="40" required /></div>
        <button class="btn" type="submit">Add Section</button></div></form>
      <div class="card tbl-wrap"><h3>Sections</h3><table><thead><tr><th>ID</th><th>Class ID</th><th>Section</th><th>Capacity</th><th>Action</th></tr></thead><tbody>
        ${d.sections.map(s=>`<tr><td>${s.id}</td><td>${s.class_id}</td><td><strong>${esc(s.name)}</strong></td><td>${s.capacity}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/academics/sections/delete',{id:${s.id}},'academics','section ${esc(s.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="5">No sections yet.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-ay', '/api/academics/years', 'academics', 'Academic year created');
    bindForm('f-cls', '/api/academics/classes', 'academics', 'Class created');
    bindForm('f-sec', '/api/academics/sections', 'academics', 'Section created');
  },

  async subjects(c) {
    const d = await api('GET', '/api/academics');
    c.innerHTML = `
      <div class="view-hdr"><h2>Subjects (${d.subjects.length})</h2></div>
      <form class="card" id="f-sub"><div class="form-row">
        <div class="field"><label>Code</label><input name="code" placeholder="MATH" required /></div>
        <div class="field"><label>Subject Name</label><input name="name" placeholder="Mathematics" required /></div>
        <button class="btn" type="submit">+ Add Subject</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Action</th></tr></thead><tbody>
        ${d.subjects.map(s=>`<tr><td>${esc(s.code)}</td><td><strong>${esc(s.name)}</strong></td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/academics/subjects/delete',{id:${s.id}},'subjects','subject ${esc(s.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="3">No subjects yet.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-sub', '/api/academics/subjects', 'subjects', 'Subject added');
  },

  async timetable(c) {
    const a = await api('GET', '/api/academics');
    const secId = a.sections[0] ? a.sections[0].id : 0;
    const t = secId ? await api('GET', '/api/timetable?section_id=' + secId) : { items: [] };
    c.innerHTML = `
      <div class="view-hdr"><h2>Timetable</h2></div>
      <form class="card" id="f-tt"><h3>+ Assign Period Slot</h3><div class="form-row">
        <div class="field"><label>Section</label><select name="section_id">${a.sections.map(s=>`<option value="${s.id}">Section ${esc(s.name)} (#${s.id})</option>`).join('')}</select></div>
        <div class="field"><label>Subject</label><select name="subject_id">${a.subjects.map(s=>`<option value="${s.id}">${esc(s.name)}</option>`).join('')}</select></div>
        <div class="field"><label>Day (1=Mon..6=Sat)</label><input name="day_of_week" type="number" min="1" max="6" value="1" /></div>
        <div class="field"><label>Period</label><input name="period_no" type="number" min="1" max="8" value="1" /></div>
        <div class="field"><label>Room</label><input name="room" value="Room-101" /></div>
        <button class="btn" type="submit">Assign Slot</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Day</th><th>Period</th><th>Subject</th><th>Room</th><th>Action</th></tr></thead><tbody>
        ${t.items.map(s=>`<tr><td>Day ${s.day_of_week}</td><td>P${s.period_no}</td><td><strong>${esc(s.subject_name)}</strong></td><td>${esc(s.room)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/timetable/remove',{id:${s.id}},'timetable','slot')">Remove</button></td></tr>`).join('') || '<tr><td colspan="5">No timetable slots assigned.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-tt', '/api/timetable/assign', 'timetable', 'Timetable slot assigned');
  },

  async attendance(c) {
    const a = await api('GET', '/api/academics');
    c.innerHTML = `
      <div class="view-hdr"><h2>Daily Attendance</h2></div>
      <div class="card"><div class="form-row">
        <div class="field"><label>Section</label><select id="att-sec">${a.sections.map(s=>`<option value="${s.id}">Section ${esc(s.name)} (#${s.id})</option>`).join('')}</select></div>
        <div class="field"><label>Date</label><input id="att-dt" type="date" value="${today()}" /></div>
        <button class="btn" onclick="loadAtt()">Load Roster</button>
      </div></div>
      <div id="att-body"></div>`;
    if (a.sections.length) loadAtt();
  },

  async exams(c) {
    const d = await api('GET', '/api/exams');
    c.innerHTML = `
      <div class="view-hdr"><h2>Exams (${d.items.length})</h2></div>
      <form class="card" id="f-ex"><div class="form-row">
        <div class="field"><label>Exam Name</label><input name="name" placeholder="Half-Yearly 2026" required /></div>
        <div class="field"><label>Term</label><select name="term"><option>Term 1</option><option>Term 2</option><option>Final</option></select></div>
        <button class="btn" type="submit">+ Create Exam</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Name</th><th>Term</th><th>Action</th></tr></thead><tbody>
        ${d.items.map(e=>`<tr><td><strong>${esc(e.name)}</strong></td><td>${esc(e.term)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/exams/delete',{id:${e.id}},'exams','exam ${esc(e.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="3">No exams created.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-ex', '/api/exams', 'exams', 'Exam created');
  },

  async fees(c) {
    const [d, a, st] = await Promise.all([api('GET', '/api/fees'), api('GET', '/api/academics'), api('GET', '/api/students')]);
    c.innerHTML = `
      <div class="view-hdr"><h2>Fees & Day Book</h2></div>
      <form class="card" id="f-fs"><h3>+ Create Fee Structure</h3><div class="form-row">
        <div class="field"><label>Class</label><select name="class_id">${a.classes.map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></div>
        <div class="field"><label>Name</label><input name="name" placeholder="Annual Tuition" required /></div>
        <div class="field"><label>Amount (INR)</label><input name="inr" type="number" value="12000" required /></div>
        <button class="btn" type="submit">Create Structure</button></div></form>
      <form class="card" id="f-pay"><h3>Collect Fee Payment</h3><div class="form-row">
        <div class="field"><label>Student</label><select name="student_id">${st.items.map(s=>`<option value="${s.id}">${esc(s.admission_no)} - ${esc(s.full_name)}</option>`).join('')}</select></div>
        <div class="field"><label>Amount (INR)</label><input name="inr" type="number" value="5000" required /></div>
        <div class="field"><label>Mode</label><select name="mode"><option>CASH</option><option>UPI</option><option>BANK</option><option>CHEQUE</option></select></div>
        <button class="btn" type="submit">Collect Receipt</button></div></form>
      <div class="card tbl-wrap"><h3>Fee Structures</h3><table><thead><tr><th>Name</th><th>Heads</th><th>Total</th><th>Action</th></tr></thead><tbody>
        ${d.structures.map(s=>`<tr><td><strong>${esc(s.name)}</strong></td><td>${s.heads_count}</td><td>${inr(s.total_paise)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/fees/structures/delete',{id:${s.id}},'fees','structure ${esc(s.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="4">No structures yet.</td></tr>'}
      </tbody></table></div>
      <div class="card tbl-wrap"><h3>Today's Day Book (${d.day_book.length})</h3><table><thead><tr><th>Receipt No</th><th>Mode</th><th>Amount</th><th>Action</th></tr></thead><tbody>
        ${d.day_book.map(p=>`<tr><td><strong>${esc(p.receipt_no)}</strong></td><td>${esc(p.mode)}</td><td>${inr(p.amount_paise)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="revReceipt('${esc(p.receipt_no)}')">Reverse</button></td></tr>`).join('') || '<tr><td colspan="4">No receipts collected today.</td></tr>'}
      </tbody></table></div>`;
    document.getElementById('f-fs').onsubmit = async (e) => {
      e.preventDefault(); const fd = Object.fromEntries(new FormData(e.target));
      try { await api('POST', '/api/fees/structures', { class_id: Number(fd.class_id), name: fd.name, amount_paise: Number(fd.inr) * 100 }); toast('Fee structure created'); go('fees'); } catch (ex) { toast(ex.message, true); }
    };
    document.getElementById('f-pay').onsubmit = async (e) => {
      e.preventDefault(); const fd = Object.fromEntries(new FormData(e.target));
      try { const r = await api('POST', '/api/payments/collect', { student_id: Number(fd.student_id), amount_paise: Number(fd.inr) * 100, mode: fd.mode }); toast('Receipt issued: ' + r.receipt_no); go('fees'); } catch (ex) { toast(ex.message, true); }
    };
  },

  async leaves(c) {
    const [lv, sf] = await Promise.all([api('GET', '/api/leaves'), api('GET', '/api/staff')]);
    c.innerHTML = `
      <div class="view-hdr"><h2>Staff Leave & Payroll</h2></div>
      <form class="card" id="f-lv"><h3>+ Apply Staff Leave</h3><div class="form-row">
        <div class="field"><label>Staff</label><select name="staff_id">${sf.items.map(s=>`<option value="${s.id}">${esc(s.full_name)}</option>`).join('')}</select></div>
        <div class="field"><label>Type</label><select name="leave_type"><option>CL</option><option>SL</option><option>EL</option><option>UNPAID</option></select></div>
        <div class="field"><label>From</label><input name="start_date" type="date" value="${today()}" /></div>
        <div class="field"><label>To</label><input name="end_date" type="date" value="${today()}" /></div>
        <button class="btn" type="submit">Submit Leave</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Staff ID</th><th>Type</th><th>Dates</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${lv.items.map(r=>`<tr><td>#${r.staff_id}</td><td>${esc(r.leave_type)}</td><td>${esc(r.start_date)} to ${esc(r.end_date)}</td><td><span class="badge">${esc(r.status)}</span></td>
          <td><button class="btn btn-sec btn-sm" onclick="act('/api/leaves/decide',{id:${r.id},approve:true},'leaves')">Approve</button>
              <button class="btn btn-sec btn-sm" onclick="act('/api/leaves/decide',{id:${r.id},approve:false},'leaves')">Reject</button>
              <button class="btn btn-danger btn-sm" onclick="delAct('/api/leaves/delete',{id:${r.id}},'leaves','leave request')">Delete</button></td></tr>`).join('') || '<tr><td colspan="5">No leave requests.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-lv', '/api/leaves', 'leaves', 'Leave submitted');
  },

  async library(c) {
    const [d, st] = await Promise.all([api('GET', '/api/library'), api('GET', '/api/students')]);
    c.innerHTML = `
      <div class="view-hdr"><h2>Library Catalog & Loans</h2></div>
      <form class="card" id="f-bk"><h3>+ Add Book</h3><div class="form-row">
        <div class="field"><label>ISBN</label><input name="isbn" required /></div>
        <div class="field"><label>Title</label><input name="title" required /></div>
        <div class="field"><label>Author</label><input name="author" /></div>
        <div class="field"><label>Copies</label><input name="total_copies" type="number" value="1" /></div>
        <button class="btn" type="submit">Add Book</button></div></form>
      <div class="card tbl-wrap"><h3>Books (${d.books.length})</h3><table><thead><tr><th>ISBN</th><th>Title</th><th>Author</th><th>Avail/Total</th><th>Action</th></tr></thead><tbody>
        ${d.books.map(b=>`<tr><td>${esc(b.isbn)}</td><td><strong>${esc(b.title)}</strong></td><td>${esc(b.author)}</td><td>${b.available_copies}/${b.total_copies}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/library/books/delete',{id:${b.id}},'library','book ${esc(b.title)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="5">No books yet.</td></tr>'}
      </tbody></table></div>
      <div class="card tbl-wrap"><h3>Loans (${d.loans.length})</h3><table><thead><tr><th>Loan ID</th><th>Book</th><th>Student</th><th>Due</th><th>Status</th><th>Action</th></tr></thead><tbody>
        ${d.loans.map(l=>`<tr><td>#${l.id}</td><td>#${l.book_id}</td><td>#${l.student_id}</td><td>${esc(l.due_date)}</td><td>${esc(l.status)}</td>
          <td>${l.status==='ISSUED'?`<button class="btn btn-sec btn-sm" onclick="act('/api/library/return',{loan_id:${l.id}},'library')">Mark Returned</button>`:''}</td></tr>`).join('') || '<tr><td colspan="6">No loans.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-bk', '/api/library/books', 'library', 'Book added');
  },

  async transport(c) {
    const d = await api('GET', '/api/transport');
    c.innerHTML = `
      <div class="view-hdr"><h2>Transport Routes</h2></div>
      <form class="card" id="f-tr"><div class="form-row">
        <div class="field"><label>Route Name</label><input name="name" placeholder="Route 1 - North" required /></div>
        <div class="field"><label>Vehicle No</label><input name="vehicle_no" /></div>
        <div class="field"><label>Driver</label><input name="driver_name" /></div>
        <div class="field"><label>Capacity</label><input name="capacity" type="number" value="40" /></div>
        <button class="btn" type="submit">+ Add Route</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Route</th><th>Vehicle</th><th>Driver</th><th>Cap</th><th>Action</th></tr></thead><tbody>
        ${d.items.map(r=>`<tr><td><strong>${esc(r.name)}</strong></td><td>${esc(r.vehicle_no)}</td><td>${esc(r.driver_name)}</td><td>${r.capacity}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/transport/routes/delete',{id:${r.id}},'transport','route ${esc(r.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="5">No bus routes.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-tr', '/api/transport/routes', 'transport', 'Bus route added');
  },

  async inventory(c) {
    const d = await api('GET', '/api/inventory');
    c.innerHTML = `
      <div class="view-hdr"><h2>Inventory & Stock</h2></div>
      <form class="card" id="f-inv"><div class="form-row">
        <div class="field"><label>Item Code</label><input name="item_code" placeholder="LAB-01" required /></div>
        <div class="field"><label>Name</label><input name="name" required /></div>
        <div class="field"><label>Qty</label><input name="quantity" type="number" value="10" /></div>
        <div class="field"><label>Min Stock</label><input name="min_stock" type="number" value="5" /></div>
        <button class="btn" type="submit">+ Add Item</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>On Hand</th><th>Min</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${d.items.map(i=>`<tr><td>${esc(i.item_code)}</td><td><strong>${esc(i.name)}</strong></td><td>${i.quantity}</td><td>${i.min_stock}</td>
          <td><span class="badge ${i.quantity<=i.min_stock?'badge-warn':'badge-ok'}">${i.quantity<=i.min_stock?'LOW':'OK'}</span></td>
          <td><button class="btn btn-sec btn-sm" onclick="act('/api/inventory/adjust',{id:${i.id},delta_qty:1,reason:'Restock'},'inventory')">+1</button>
              <button class="btn btn-sec btn-sm" onclick="act('/api/inventory/adjust',{id:${i.id},delta_qty:-1,reason:'Issue'},'inventory')">-1</button>
              <button class="btn btn-danger btn-sm" onclick="delAct('/api/inventory/items/delete',{id:${i.id}},'inventory','item ${esc(i.name)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="6">No items.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-inv', '/api/inventory/items', 'inventory', 'Inventory item added');
  },

  async notices(c) {
    const [n, cal] = await Promise.all([api('GET', '/api/notices'), api('GET', '/api/calendar')]);
    c.innerHTML = `
      <div class="view-hdr"><h2>Notices & Academic Calendar</h2></div>
      <form class="card" id="f-nt"><h3>+ Publish Notice</h3><div class="form-row">
        <div class="field"><label>Title</label><input name="title" required /></div>
        <div class="field"><label>Audience</label><select name="audience"><option>ALL</option><option>STAFF</option><option>PARENTS</option><option>TEACHERS</option></select></div>
        <div class="field"><label>Message</label><input name="body" required /></div>
        <button class="btn" type="submit">Publish</button></div></form>
      <div class="card tbl-wrap"><h3>Notices</h3><table><thead><tr><th>Title</th><th>Audience</th><th>Message</th><th>Action</th></tr></thead><tbody>
        ${n.items.map(x=>`<tr><td><strong>${esc(x.title)}</strong></td><td>${esc(x.audience)}</td><td>${esc(x.body)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/notices/delete',{id:${x.id}},'notices','notice')">Delete</button></td></tr>`).join('') || '<tr><td colspan="4">No notices.</td></tr>'}
      </tbody></table></div>
      <form class="card" id="f-cal"><h3>+ Add Calendar Event</h3><div class="form-row">
        <div class="field"><label>Title</label><input name="title" required /></div>
        <div class="field"><label>Type</label><select name="event_type"><option>EVENT</option><option>HOLIDAY</option><option>EXAM</option><option>PTM</option></select></div>
        <div class="field"><label>Date</label><input name="start_date" type="date" value="${today()}" /></div>
        <button class="btn" type="submit">Add Event</button></div></form>
      <div class="card tbl-wrap"><h3>Calendar Events</h3><table><thead><tr><th>Date</th><th>Type</th><th>Title</th><th>Action</th></tr></thead><tbody>
        ${cal.items.map(x=>`<tr><td>${esc(x.start_date)}</td><td>${esc(x.event_type)}</td><td><strong>${esc(x.title)}</strong></td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/calendar/delete',{id:${x.id}},'notices','event')">Delete</button></td></tr>`).join('') || '<tr><td colspan="4">No events.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-nt', '/api/notices', 'notices', 'Notice published');
    bindForm('f-cal', '/api/calendar', 'notices', 'Calendar event added');
  },

  async health(c) {
    const [h, st] = await Promise.all([api('GET', '/api/health-records'), api('GET', '/api/students')]);
    c.innerHTML = `
      <div class="view-hdr"><h2>Student Health & Incidents (Encrypted)</h2></div>
      <form class="card" id="f-hl"><div class="form-row">
        <div class="field"><label>Student</label><select name="student_id">${st.items.map(s=>`<option value="${s.id}">${esc(s.admission_no)} - ${esc(s.full_name)}</option>`).join('')}</select></div>
        <div class="field"><label>Type</label><select name="record_type"><option>CHECKUP</option><option>INCIDENT</option><option>VACCINATION</option><option>ALLERGY</option></select></div>
        <div class="field"><label>Details</label><input name="summary" required /></div>
        <button class="btn" type="submit">+ Log Record</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Date</th><th>Student</th><th>Type</th><th>Details</th><th>Action</th></tr></thead><tbody>
        ${h.items.map(x=>`<tr><td>${esc(x.recorded_at)}</td><td><strong>${esc(x.student_name)}</strong></td><td>${esc(x.record_type)}</td><td>${esc(x.summary)}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/health-records/delete',{id:${x.id}},'health','health record')">Delete</button></td></tr>`).join('') || '<tr><td colspan="5">No records logged.</td></tr>'}
      </tbody></table></div>`;
    bindForm('f-hl', '/api/health-records', 'health', 'Encrypted health record saved');
  },

  async reports(c) {
    const d = await api('GET', '/api/reports');
    c.innerHTML = `
      <div class="view-hdr"><h2>Reports & CSV Export</h2></div>
      <div class="card"><div class="form-row">
        <div class="field"><label>Select Report</label><select id="rep-key">${d.reports.map(r=>`<option value="${esc(r.key)}">${esc(r.title)}</option>`).join('')}</select></div>
        <button class="btn" onclick="runRep()">Run Report</button>
        <button class="btn btn-sec" onclick="dlRepCsv()">Download CSV</button>
      </div></div>
      <div class="card tbl-wrap" id="rep-out">Select a report and click Run Report.</div>`;
  },

  async backups(c) {
    const d = await api('GET', '/api/backups');
    c.innerHTML = `
      <div class="view-hdr"><h2>Encrypted Backups</h2><button class="btn" onclick="act('/api/backups/create',{},'backups')">+ Create Encrypted Backup</button></div>
      <div class="card tbl-wrap"><table><thead><tr><th>Archive</th><th>Size (KB)</th><th>Action</th></tr></thead><tbody>
        ${d.items.map(b=>`<tr><td><strong>${esc(b.filename)}</strong></td><td>${b.size_kb}</td>
          <td><button class="btn btn-danger btn-sm" onclick="delAct('/api/backups/delete',{filename:'${esc(b.filename)}'},'backups','backup ${esc(b.filename)}')">Delete</button></td></tr>`).join('') || '<tr><td colspan="3">No backups yet.</td></tr>'}
      </tbody></table></div>`;
  },

  async audit(c) {
    const d = await api('GET', '/api/audit');
    c.innerHTML = `
      <div class="view-hdr"><h2>Audit Log (Append-Only)</h2><button class="btn btn-sec" onclick="go('audit')">Refresh</button></div>
      <div class="card tbl-wrap"><table><thead><tr><th>Timestamp</th><th>Action</th><th>Entity</th><th>ID</th><th>Client IP</th></tr></thead><tbody>
        ${d.items.map(a=>`<tr><td>${esc(a.created_at)}</td><td><strong>${esc(a.action)}</strong></td><td>${esc(a.entity_type)}</td><td>${esc(a.entity_id)}</td><td>${esc(a.client_ip||'local')}</td></tr>`).join('') || '<tr><td colspan="5">No audit entries.</td></tr>'}
      </tbody></table></div>`;
  },

  async users(c) {
    const d = await api('GET', '/api/users');
    c.innerHTML = `
      <div class="view-hdr"><h2>User Management</h2></div>
      <form class="card" id="f-usr"><h3>+ Create User</h3><div class="form-row">
        <div class="field"><label>Username</label><input name="username" required /></div>
        <div class="field"><label>Full Name</label><input name="full_name" required /></div>
        <div class="field"><label>Role</label><select name="role_code">${d.roles.map(r=>`<option value="${esc(r.code)}">${esc(r.name)}</option>`).join('')}</select></div>
        <div class="field"><label>Initial Password</label><input name="password" type="password" required /></div>
        <button class="btn" type="submit">Create User</button></div></form>
      <div class="card tbl-wrap"><table><thead><tr><th>Username</th><th>Full Name</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${d.users.map(u=>`<tr><td><strong>${esc(u.username)}</strong></td><td>${esc(u.full_name)}</td><td>${esc(u.role_name)}</td>
          <td><span class="badge ${u.is_active?'badge-ok':'badge-warn'}">${u.is_active?'ACTIVE':'DISABLED'}</span></td>
          <td><button class="btn btn-sec btn-sm" onclick="act('/api/users/toggle',{id:${u.id},is_active:${!u.is_active}},'users')">${u.is_active?'Disable':'Enable'}</button>
              <button class="btn btn-sec btn-sm" onclick="act('/api/users/unlock',{id:${u.id}},'users')">Unlock</button>
              <button class="btn btn-danger btn-sm" onclick="delAct('/api/users/delete',{id:${u.id}},'users','user ${esc(u.username)}')">Delete</button></td></tr>`).join('')}
      </tbody></table></div>`;
    bindForm('f-usr', '/api/users', 'users', 'User created');
  },

  async settings(c) {
    const d = await api('GET', '/api/settings');
    const st = d.settings || {};
    c.innerHTML = `
      <div class="view-hdr"><h2>School Settings</h2></div>
      <form class="card" id="f-set"><div class="form-row">
        <div class="field"><label>School Name</label><input name="school_name" value="${esc(st.school_name||'')}" required /></div>
        <div class="field"><label>Idle Auto-Lock (minutes)</label><input name="idle_timeout_minutes" type="number" value="${esc(st.idle_timeout_minutes||30)}" /></div>
        <button class="btn" type="submit">Save Settings</button></div></form>`;
    bindForm('f-set', '/api/settings', 'settings', 'Settings saved');
  },
};

function bindForm(id, url, reloadView, okMsg) {
  const f = document.getElementById(id);
  if (!f) return;
  f.onsubmit = async (e) => {
    e.preventDefault();
    const raw = Object.fromEntries(new FormData(f));
    try { await api('POST', url, raw); toast(okMsg); go(reloadView); } catch (ex) { toast(ex.message, true); }
  };
}

async function act(url, payload, reloadView) {
  try { await api('POST', url, payload); toast('Action completed'); go(reloadView); } catch (ex) { toast(ex.message, true); }
}

async function delAct(url, payload, reloadView, label) {
  if (!confirm('Permanently delete ' + label + '?')) return;
  try { await api('POST', url, payload); toast('Deleted ' + label); go(reloadView); } catch (ex) { toast(ex.message, true); }
}

async function revReceipt(receiptNo) {
  const reason = prompt('Mandatory audit reason to reverse receipt ' + receiptNo + ':');
  if (!reason) return;
  try { await api('POST', '/api/payments/cancel', { receipt_no: receiptNo, reason }); toast('Receipt reversed'); go('fees'); } catch (ex) { toast(ex.message, true); }
}

async function loadAtt() {
  const secId = document.getElementById('att-sec').value;
  const dt = document.getElementById('att-dt').value;
  const res = await api('GET', `/api/attendance/sheet?section_id=${secId}&date=${dt}`);
  S.cache.att = { secId: Number(secId), dt, ayId: res.academic_year_id, items: res.items };
  document.getElementById('att-body').innerHTML = `
    <div class="card tbl-wrap">
      <div class="toolbar" style="margin-bottom:10px">
        <button class="btn" onclick="saveAtt()">Save Attendance</button>
        <button class="btn btn-sec" onclick="act('/api/attendance/lock',{section_id:${secId},att_date:'${dt}'},'attendance')">Lock Day</button>
      </div>
      <table><thead><tr><th>Roll</th><th>Student</th><th>Status</th></tr></thead><tbody>
        ${res.items.map((r,i)=>`<tr><td>${esc(r.roll_no)}</td><td><strong>${esc(r.student_name)}</strong></td>
          <td><select id="att-st-${i}"><option ${r.status==='P'?'selected':''}>P</option><option ${r.status==='A'?'selected':''}>A</option><option ${r.status==='L'?'selected':''}>L</option></select></td></tr>`).join('') || '<tr><td colspan="3">No students enrolled in this section.</td></tr>'}
      </tbody></table></div>`;
}

async function saveAtt() {
  const a = S.cache.att; if (!a || !a.items.length) return;
  const entries = a.items.map((r, i) => ({ student_id: r.student_id, status: document.getElementById('att-st-' + i).value }));
  try { await api('POST', '/api/attendance/mark', { academic_year_id: a.ayId, section_id: a.secId, att_date: a.dt, entries }); toast('Attendance saved'); } catch (ex) { toast(ex.message, true); }
}

async function runRep() {
  const k = document.getElementById('rep-key').value;
  const d = await api('GET', '/api/reports?key=' + encodeURIComponent(k));
  S.cache.rep = d;
  document.getElementById('rep-out').innerHTML = `<table><thead><tr>${d.columns.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>
    ${d.rows.map(r=>`<tr>${r.map(v=>`<td>${esc(v)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${d.columns.length}">No rows.</td></tr>`}
  </tbody></table>`;
}

function dlRepCsv() {
  const d = S.cache.rep; if (!d) { toast('Run a report first', true); return; }
  const lines = [d.columns.join(','), ...d.rows.map(r => r.map(v => `"${String(v??'').replace(/"/g,'""')}"`).join(','))];
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' }));
  a.download = d.key + '.csv';
  a.click();
}

// Auto-restore session if token still valid
if (S.token) {
  api('GET', '/api/auth/me').then(r => enterApp(r.user)).catch(() => logout());
}
</script>
</body>
</html>
"""
