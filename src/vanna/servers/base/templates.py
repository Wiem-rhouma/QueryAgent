"""
HTML templates for Vanna Agents servers.
Modified: dark design + auth + persistent DB connection + admin train panel + Chart.js results panel.
"""


def get_vanna_component_script(
    dev_mode: bool = False,
    static_path: str = "/static",
    cdn_url: str = "https://img.vanna.ai/vanna-components.js",
) -> str:
    if dev_mode:
        return f'<script type="module" src="{static_path}/vanna-components.js"></script>'
    return f'<script type="module" src="{cdn_url}"></script>'


def get_index_html(
    dev_mode: bool = False,
    static_path: str = "/static",
    cdn_url: str = "https://img.vanna.ai/vanna-components.js",
    api_base_url: str = "",
) -> str:
    component_script = get_vanna_component_script(dev_mode, static_path, cdn_url)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>QueryAgent</title>
  <link href="https://fonts.googleapis.com/css2?family=Syne:wght@400;600;700;800&family=DM+Sans:wght@300;400;500&display=swap" rel="stylesheet"/>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
  {component_script}
  <style>
    *,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
    :root{{--ink:#0d0f14;--accent:#4361ee;--accent2:#7b2ff7;--success:#06d6a0;--danger:#ef233c;--white:#fff}}
    html,body{{height:100%;font-family:'DM Sans',sans-serif;background:var(--ink);color:var(--white);overflow:hidden}}

    /* Background */
    .bg{{position:fixed;inset:0;z-index:0;background:radial-gradient(ellipse 80% 60% at 20% 10%,#1a1060 0%,transparent 60%),radial-gradient(ellipse 60% 50% at 80% 90%,#0a2a5e 0%,transparent 55%),var(--ink)}}
    .orb{{position:absolute;border-radius:50%;filter:blur(80px);opacity:.3;animation:drift 12s ease-in-out infinite alternate}}
    .orb-1{{width:500px;height:500px;background:#4361ee;top:-150px;left:-100px}}
    .orb-2{{width:350px;height:350px;background:#7b2ff7;bottom:-100px;right:-80px;animation-delay:-4s}}
    @keyframes drift{{from{{transform:translate(0,0) scale(1)}}to{{transform:translate(30px,20px) scale(1.08)}}}}
    .grid-lines{{position:fixed;inset:0;z-index:0;pointer-events:none;background-image:linear-gradient(rgba(255,255,255,.025) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.025) 1px,transparent 1px);background-size:60px 60px}}

    /* Navbar */
    .navbar{{position:fixed;top:0;left:0;right:0;height:60px;background:rgba(13,15,20,.85);backdrop-filter:blur(20px);border-bottom:1px solid rgba(255,255,255,.07);display:flex;align-items:center;padding:0 28px;gap:16px;z-index:100}}
    .brand{{display:flex;align-items:center;gap:10px;text-decoration:none}}
    .brand-icon{{width:34px;height:34px;background:linear-gradient(135deg,var(--accent),var(--accent2));border-radius:8px;display:grid;place-items:center}}
    .brand-icon svg{{width:18px;height:18px;color:#fff}}
    .brand-name{{font-family:'Syne',sans-serif;font-weight:800;font-size:17px;color:#fff}}
    .nav-spacer{{flex:1}}
    .db-indicator{{display:none;align-items:center;gap:8px;padding:5px 12px;background:rgba(6,214,160,.1);border:1px solid rgba(6,214,160,.25);border-radius:100px;font-size:12px;color:var(--success)}}
    .db-indicator.visible{{display:flex}}
    .db-dot{{width:6px;height:6px;background:var(--success);border-radius:50%;animation:pulse 2s infinite}}
    @keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:.4}}}}
    .user-pill{{display:none;align-items:center;gap:10px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);border-radius:100px;padding:6px 14px 6px 8px}}
    .user-pill.visible{{display:flex}}
    .user-avatar{{width:26px;height:26px;background:linear-gradient(135deg,var(--accent),var(--accent2));border-radius:50%;display:grid;place-items:center;font-family:'Syne',sans-serif;font-size:11px;font-weight:700}}
    .user-name{{font-size:13px;color:rgba(255,255,255,.8)}}
    .role-badge{{font-size:10px;font-weight:600;padding:2px 8px;border-radius:100px;letter-spacing:.05em;text-transform:uppercase}}
    .role-badge.admin{{background:rgba(67,97,238,.25);color:#a5b4fc;border:1px solid rgba(67,97,238,.3)}}
    .role-badge.user{{background:rgba(6,214,160,.15);color:#6ee7b7;border:1px solid rgba(6,214,160,.25)}}
    .btn-logout{{background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:8px;color:rgba(255,255,255,.5);padding:6px 14px;font-size:13px;font-family:'DM Sans',sans-serif;cursor:pointer;transition:all .2s;display:none}}
    .btn-logout.visible{{display:block}}
    .btn-logout:hover{{background:rgba(239,35,60,.1);border-color:rgba(239,35,60,.3);color:#ff8096}}

    .page{{position:relative;z-index:1;height:100vh;display:flex;flex-direction:column;padding-top:60px}}

    /* ── CARDS (login + db form) ── */
    .screen{{flex:1;display:flex;align-items:center;justify-content:center;padding:24px}}
    .card{{width:100%;max-width:440px;background:rgba(255,255,255,.04);backdrop-filter:blur(24px);border:1px solid rgba(255,255,255,.08);border-radius:20px;padding:40px 36px}}
    .card-title{{font-family:'Syne',sans-serif;font-size:24px;font-weight:700;margin-bottom:6px}}
    .card-sub{{font-size:14px;color:rgba(255,255,255,.4);margin-bottom:32px}}

    /* Role tabs */
    .role-tabs{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:28px}}
    .role-tab{{padding:14px 10px;border-radius:12px;border:1px solid rgba(255,255,255,.1);background:rgba(255,255,255,.03);cursor:pointer;text-align:center;transition:all .2s}}
    .role-tab:hover{{border-color:rgba(255,255,255,.2)}}
    .role-tab.active{{border-color:var(--accent);background:rgba(67,97,238,.15)}}
    .role-tab-icon{{font-size:20px;margin-bottom:5px}}
    .role-tab-name{{font-family:'Syne',sans-serif;font-size:13px;font-weight:600;color:rgba(255,255,255,.8)}}
    .role-tab-desc{{font-size:11px;color:rgba(255,255,255,.35);margin-top:2px}}
    .role-tab.active .role-tab-name{{color:#a5b4fc}}

    /* Fields */
    .form-group{{margin-bottom:16px}}
    .form-row{{display:grid;grid-template-columns:2fr 1fr;gap:12px}}
    label{{display:block;font-size:11px;font-weight:500;color:rgba(255,255,255,.4);letter-spacing:.06em;text-transform:uppercase;margin-bottom:8px}}
    .input-wrap{{position:relative}}
    .input-wrap svg{{position:absolute;left:14px;top:50%;transform:translateY(-50%);width:15px;height:15px;color:rgba(255,255,255,.2);pointer-events:none}}
    .field{{width:100%;padding:13px 14px 13px 40px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);border-radius:12px;color:var(--white);font-size:14px;font-family:'DM Sans',sans-serif;outline:none;transition:border-color .2s}}
    .field-plain{{padding-left:14px!important}}
    .field::placeholder{{color:rgba(255,255,255,.2)}}
    .field:focus{{border-color:var(--accent);background:rgba(67,97,238,.08)}}
    .field.green:focus{{border-color:var(--success);background:rgba(6,214,160,.05)}}

    /* Feedback */
    .msg{{display:none;align-items:center;gap:8px;padding:11px 14px;border-radius:10px;font-size:13px;margin-bottom:14px}}
    .msg.error{{background:rgba(239,35,60,.1);border:1px solid rgba(239,35,60,.25);color:#ff8096}}
    .msg.success{{background:rgba(6,214,160,.1);border:1px solid rgba(6,214,160,.25);color:var(--success)}}
    .msg.show{{display:flex}}

    /* Buttons */
    .btn{{width:100%;padding:15px;border:none;border-radius:12px;font-family:'Syne',sans-serif;font-size:15px;font-weight:700;cursor:pointer;transition:transform .2s,box-shadow .2s;margin-top:6px}}
    .btn:disabled{{background:rgba(255,255,255,.1)!important;color:rgba(255,255,255,.3)!important;cursor:not-allowed;transform:none!important;box-shadow:none!important}}
    .btn-accent{{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;box-shadow:0 8px 32px rgba(67,97,238,.4)}}
    .btn-accent:hover{{transform:translateY(-2px);box-shadow:0 16px 40px rgba(67,97,238,.5)}}
    .btn-green{{background:linear-gradient(135deg,var(--success),#04b889);color:#0d0f14;box-shadow:0 8px 32px rgba(6,214,160,.3)}}
    .btn-green:hover{{transform:translateY(-2px);box-shadow:0 16px 40px rgba(6,214,160,.4)}}

    .demo-hint{{margin-top:24px;padding:13px;background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.07);border-radius:10px;font-size:12px;color:rgba(255,255,255,.3);line-height:1.6}}
    .demo-hint strong{{color:rgba(255,255,255,.5)}}

    /* Schema preview box */
    .schema-box{{margin-top:14px;padding:12px;background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.07);border-radius:10px;font-family:'Courier New',monospace;font-size:11px;color:rgba(255,255,255,.5);max-height:100px;overflow-y:auto;line-height:1.6;display:none}}
    .schema-box.show{{display:block}}

    /* ── APP panel ── */
    #appPanel{{display:none;flex:1;flex-direction:column;overflow:hidden;min-height:0}}
    #appPanel.visible{{display:flex}}

    .app-tabs{{display:flex;gap:4px;padding:12px 20px 0;flex-shrink:0;align-items:center}}
    .app-tab{{padding:9px 20px;border-radius:10px 10px 0 0;font-family:'Syne',sans-serif;font-size:13px;font-weight:600;cursor:pointer;border:1px solid rgba(255,255,255,.08);border-bottom:none;background:rgba(255,255,255,.03);color:rgba(255,255,255,.4);transition:all .2s}}
    .app-tab:hover{{background:rgba(255,255,255,.06);color:rgba(255,255,255,.7)}}
    .app-tab.active{{background:rgba(255,255,255,.07);color:#fff;border-color:rgba(255,255,255,.12)}}
    .tab-spacer{{flex:1}}

    .btn-change-db{{padding:7px 16px;background:rgba(6,214,160,.1);border:1px solid rgba(6,214,160,.25);border-radius:8px;color:var(--success);font-size:12px;font-family:'DM Sans',sans-serif;font-weight:500;cursor:pointer;transition:all .2s;display:none}}
    .btn-change-db.visible{{display:block}}
    .btn-change-db:hover{{background:rgba(6,214,160,.2)}}

    .tab-content{{display:none;flex:1;overflow:hidden;padding:0 20px 20px;min-height:0}}
    .tab-content.active{{display:flex;flex-direction:column}}
    vanna-chat{{flex:1;display:block;border-radius:0 12px 12px 12px;overflow:hidden;box-shadow:0 0 0 1px rgba(255,255,255,.07),0 32px 80px rgba(0,0,0,.5);min-height:0}}

    /* Train panel */
    .train-panel{{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:16px}}
    .train-panel::-webkit-scrollbar{{width:5px}}
    .train-panel::-webkit-scrollbar-thumb{{background:rgba(255,255,255,.1);border-radius:10px}}
    .train-type-tabs{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
    .ttype{{padding:14px;border-radius:12px;border:1px solid rgba(255,255,255,.08);background:rgba(255,255,255,.03);cursor:pointer;text-align:center;transition:all .2s}}
    .ttype:hover{{border-color:rgba(255,255,255,.15)}}
    .ttype.active{{border-color:var(--success);background:rgba(6,214,160,.1)}}
    .t-icon{{font-size:22px;margin-bottom:6px}}
    .t-name{{font-family:'Syne',sans-serif;font-size:13px;font-weight:600;color:rgba(255,255,255,.7)}}
    .t-desc{{font-size:11px;color:rgba(255,255,255,.3);margin-top:3px}}
    .ttype.active .t-name{{color:var(--success)}}
    .train-form{{background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.07);border-radius:16px;padding:24px;display:flex;flex-direction:column;gap:14px}}
    .train-input{{width:100%;padding:12px 14px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:10px;color:#fff;font-size:14px;font-family:'DM Sans',sans-serif;outline:none;transition:border-color .2s}}
    .train-input:focus{{border-color:var(--success)}}
    .train-input::placeholder{{color:rgba(255,255,255,.2)}}
    .train-textarea{{width:100%;padding:12px 14px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);border-radius:10px;color:#fff;font-size:13px;font-family:'Courier New',monospace;outline:none;resize:vertical;min-height:130px;transition:border-color .2s;line-height:1.6}}
    .train-textarea:focus{{border-color:var(--success)}}
    .train-textarea::placeholder{{color:rgba(255,255,255,.2)}}
    .btn-train{{padding:13px 28px;background:linear-gradient(135deg,var(--success),#04b889);border:none;border-radius:10px;color:#0d0f14;font-family:'Syne',sans-serif;font-size:14px;font-weight:700;cursor:pointer;transition:transform .2s,box-shadow .2s;box-shadow:0 8px 24px rgba(6,214,160,.3);align-self:flex-start}}
    .btn-train:hover{{transform:translateY(-2px)}}
    .btn-train:disabled{{background:rgba(255,255,255,.1);color:rgba(255,255,255,.3);cursor:not-allowed;transform:none;box-shadow:none}}
    .train-fb{{padding:12px 16px;border-radius:10px;font-size:13px;display:none}}
    .train-fb.success{{display:flex;gap:8px;background:rgba(6,214,160,.12);border:1px solid rgba(6,214,160,.25);color:var(--success)}}
    .train-fb.error{{display:flex;gap:8px;background:rgba(239,35,60,.1);border:1px solid rgba(239,35,60,.25);color:#ff8096}}
    .train-history{{background:rgba(255,255,255,.02);border:1px solid rgba(255,255,255,.06);border-radius:12px;padding:18px}}
    .train-history h3{{font-family:'Syne',sans-serif;font-size:12px;font-weight:600;color:rgba(255,255,255,.4);margin-bottom:12px;letter-spacing:.05em;text-transform:uppercase}}
    .history-item{{padding:10px 12px;background:rgba(255,255,255,.03);border-radius:8px;border-left:3px solid var(--accent);font-size:12px;color:rgba(255,255,255,.6);line-height:1.5;margin-bottom:8px}}
    .h-type{{font-size:10px;font-weight:600;text-transform:uppercase;color:rgba(255,255,255,.3);margin-bottom:3px}}
    .history-empty{{font-size:13px;color:rgba(255,255,255,.2);text-align:center;padding:16px}}

    /* ── Custom Results Panel (Chart.js) ────────────────────────────────────── */
    #btnShowResults{{padding:7px 16px;background:rgba(67,97,238,.15);border:1px solid rgba(67,97,238,.3);border-radius:8px;color:#a5b4fc;font-size:12px;font-family:'DM Sans',sans-serif;font-weight:500;cursor:pointer;transition:all .2s;display:none}}
    #btnShowResults.visible{{display:block}}
    #btnShowResults:hover{{background:rgba(67,97,238,.25)}}

    #resultsPanel{{margin-top:16px;background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);border-radius:16px;padding:20px;display:none;flex-shrink:0;max-height:60vh;overflow-y:auto}}
    #resultsPanel.visible{{display:block}}
    #resultsPanel::-webkit-scrollbar{{width:6px}}
    #resultsPanel::-webkit-scrollbar-thumb{{background:rgba(255,255,255,.1);border-radius:10px}}

    .results-header{{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;gap:12px;flex-wrap:wrap}}
    .results-title{{font-family:'Syne',sans-serif;font-size:15px;font-weight:700;color:#fff;margin-bottom:3px}}
    .results-meta{{font-size:12px;color:rgba(255,255,255,.4)}}
    .results-actions{{display:flex;gap:8px}}

    .btn-results{{padding:7px 14px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);border-radius:8px;color:rgba(255,255,255,.8);font-size:12px;font-family:'DM Sans',sans-serif;cursor:pointer;transition:all .2s}}
    .btn-results:hover{{background:rgba(255,255,255,.1)}}
    .btn-results.csv{{background:rgba(6,214,160,.1);border-color:rgba(6,214,160,.25);color:var(--success)}}
    .btn-results.csv:hover{{background:rgba(6,214,160,.2)}}

    .results-table-wrap{{max-height:260px;overflow:auto;border:1px solid rgba(255,255,255,.07);border-radius:10px;margin-bottom:14px}}
    .results-table-wrap::-webkit-scrollbar{{width:6px;height:6px}}
    .results-table-wrap::-webkit-scrollbar-thumb{{background:rgba(255,255,255,.1);border-radius:10px}}
    .results-table{{width:100%;border-collapse:collapse;font-size:13px;color:rgba(255,255,255,.85)}}
    .results-table thead{{background:rgba(67,97,238,.15);position:sticky;top:0}}
    .results-table th,.results-table td{{padding:9px 14px;text-align:left;border-bottom:1px solid rgba(255,255,255,.06)}}
    .results-table th{{font-family:'Syne',sans-serif;font-weight:600;font-size:11px;color:#a5b4fc;text-transform:uppercase;letter-spacing:.05em;white-space:nowrap}}
    .results-table tbody tr:hover{{background:rgba(255,255,255,.03)}}

    .chart-type-row{{display:flex;gap:6px;margin-bottom:12px;flex-wrap:wrap}}
    .chart-type-btn{{padding:7px 14px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);border-radius:8px;color:rgba(255,255,255,.6);font-size:12px;font-family:'DM Sans',sans-serif;cursor:pointer;transition:all .2s}}
    .chart-type-btn:hover{{background:rgba(255,255,255,.08);color:#fff}}
    .chart-type-btn.active{{background:rgba(67,97,238,.2);border-color:var(--accent);color:#a5b4fc}}

    .chart-container{{background:rgba(0,0,0,.25);border:1px solid rgba(255,255,255,.05);border-radius:10px;padding:14px;height:300px;position:relative}}
    .chart-empty{{display:flex;align-items:center;justify-content:center;height:100%;color:rgba(255,255,255,.3);font-size:13px;text-align:center}}

    /* Hide Vanna's auto-generated buggy chart — we replace it with our panel */
    vanna-chat::part(chart),
    plotly-chart{{display:none!important}}
  </style>
</head>
<body>
<div class="bg"><div class="orb orb-1"></div><div class="orb orb-2"></div></div>
<div class="grid-lines"></div>

<!-- Navbar -->
<nav class="navbar">
  <a class="brand" href="/">
    <div class="brand-icon">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/><path d="M11 8v6M8 11h6"/>
      </svg>
    </div>
    <span class="brand-name">QueryAgent</span>
  </a>
  <div class="nav-spacer"></div>
  <div class="db-indicator" id="dbIndicator">
    <span class="db-dot"></span>
    <span id="dbNameLabel">-</span>
  </div>
  <div class="user-pill" id="userPill">
    <div class="user-avatar" id="userAvatar">?</div>
    <span class="user-name" id="userName"></span>
    <span class="role-badge" id="roleBadge">user</span>
  </div>
  <button id="btnShowResults" onclick="toggleResults()">📊 Show Results</button>
  <button class="btn-change-db" id="btnChangeDb" onclick="showDbForm()">⚙️ Change Database</button>
  <button class="btn-logout" id="logoutBtn" onclick="doLogout()">Sign out</button>
</nav>

<div class="page">

  <!-- ── SCREEN 1: LOGIN ── -->
  <div class="screen" id="loginScreen">
    <div class="card">
      <div class="card-title">Welcome back</div>
      <div class="card-sub">Sign in to your workspace</div>
      <div class="role-tabs">
        <div class="role-tab active" onclick="selectRole('admin',this)">
          <div class="role-tab-icon">🛡️</div>
          <div class="role-tab-name">Admin</div>
          <div class="role-tab-desc">Full access + training</div>
        </div>
        <div class="role-tab" onclick="selectRole('user',this)">
          <div class="role-tab-icon">💬</div>
          <div class="role-tab-name">User</div>
          <div class="role-tab-desc">Ask questions only</div>
        </div>
      </div>
      <div class="form-group">
        <label>Username</label>
        <div class="input-wrap">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
          <input class="field" type="text" id="loginUsername" placeholder="Enter your username"/>
        </div>
      </div>
      <div class="form-group">
        <label>Password</label>
        <div class="input-wrap">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          <input class="field" type="password" id="loginPassword" placeholder="Enter your password" onkeydown="if(event.key==='Enter')doLogin()"/>
        </div>
      </div>
      <div class="msg error" id="loginError">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
        <span id="loginErrorText">Invalid credentials</span>
      </div>
      <button class="btn btn-accent" onclick="doLogin()">Sign In</button>
      <div class="demo-hint"><strong>Demo:</strong> admin / admin123 &nbsp;·&nbsp; user / user123</div>
    </div>
  </div>

  <!-- ── SCREEN 2: DB CONNECTION FORM ── -->
  <div class="screen" id="dbScreen" style="display:none">
    <div class="card" style="max-width:500px">
      <div class="card-title">Connect your database</div>
      <div class="card-sub" id="dbFormSub">Connect a database to get started. This is saved automatically.</div>

      <div class="form-group form-row">
        <div>
          <label>Host</label>
          <input class="field field-plain green" type="text" id="dbHost" placeholder="localhost" value="localhost"/>
        </div>
        <div>
          <label>Port</label>
          <input class="field field-plain green" type="number" id="dbPort" placeholder="5432" value="5432"/>
        </div>
      </div>
      <div class="form-group">
        <label>Database name</label>
        <input class="field field-plain green" type="text" id="dbName" placeholder="e.g. pagila, mydb, sales..."/>
      </div>
      <div class="form-group">
        <label>Username</label>
        <input class="field field-plain green" type="text" id="dbUser" placeholder="postgres"/>
      </div>
      <div class="form-group">
        <label>Password</label>
        <input class="field field-plain green" type="password" id="dbPassword" placeholder="••••••••" onkeydown="if(event.key==='Enter')doConnect()"/>
      </div>

      <div class="msg error" id="dbError"><span id="dbErrorText"></span></div>
      <div class="msg success" id="dbSuccess"><span id="dbSuccessText"></span></div>
      <div class="schema-box" id="schemaPreview"></div>

      <button class="btn btn-green" id="btnConnect" onclick="doConnect()">🔌 Connect & Load Schema</button>
    </div>
  </div>

  <!-- ── SCREEN 3: APP (chat + train) ── -->
  <div id="appPanel">
    <div class="app-tabs">
      <div class="app-tab active" onclick="switchTab('chat',this)">💬 Chat</div>
      <div class="app-tab" id="trainTab" style="display:none" onclick="switchTab('train',this)">🧠 Train Agent</div>
      <div class="tab-spacer"></div>
    </div>

    <!-- Chat tab -->
    <div class="tab-content active" id="tabChat">
      <vanna-chat id="vannaChatEl"
        api-base="{api_base_url}"
        sse-endpoint="{api_base_url}/api/vanna/v2/chat_sse"
        ws-endpoint="{api_base_url}/api/vanna/v2/chat_websocket"
        poll-endpoint="{api_base_url}/api/vanna/v2/chat_poll"
        starting-state="maximized"
        theme="dark">
      </vanna-chat>

      <!-- Custom results panel (Chart.js) -->
      <div id="resultsPanel">
        <div class="results-header">
          <div>
            <div class="results-title">📊 Last Query Results</div>
            <div class="results-meta" id="resultsMeta">—</div>
          </div>
          <div class="results-actions">
            <button class="btn-results csv" onclick="downloadCSV()">📥 Download CSV</button>
            <button class="btn-results" onclick="hideResults()">✕ Close</button>
          </div>
        </div>

        <div class="results-table-wrap" id="resultsTableWrap"></div>

        <div class="chart-type-row" id="chartTypeRow">
          <button class="chart-type-btn active" data-chart="bar"      onclick="setChartType('bar')">📊 Bar</button>
          <button class="chart-type-btn"        data-chart="line"     onclick="setChartType('line')">📈 Line</button>
          <button class="chart-type-btn"        data-chart="pie"      onclick="setChartType('pie')">🥧 Pie</button>
          <button class="chart-type-btn"        data-chart="doughnut" onclick="setChartType('doughnut')">🍩 Doughnut</button>
          <button class="chart-type-btn"        data-chart="area"     onclick="setChartType('area')">📉 Area</button>
          <button class="chart-type-btn"        data-chart="scatter"  onclick="setChartType('scatter')">⚬ Scatter</button>
        </div>

        <div class="chart-container">
          <canvas id="resultsChart"></canvas>
          <div class="chart-empty" id="chartEmpty" style="display:none">No numeric data to chart</div>
        </div>
      </div>
    </div>

    <!-- Train tab (admin only) -->
    <div class="tab-content" id="tabTrain">
      <div class="train-panel">
        <div class="train-type-tabs">
          <div class="ttype active" onclick="selectTType('sql',this)">
            <div class="t-icon">📝</div><div class="t-name">SQL Example</div><div class="t-desc">Question → SQL pair</div>
          </div>
          <div class="ttype" onclick="selectTType('documentation',this)">
            <div class="t-icon">📖</div><div class="t-name">Documentation</div><div class="t-desc">Business rules & context</div>
          </div>
        </div>
        <div class="train-form">
          <div id="qField">
            <label>Natural Language Question</label>
            <input type="text" class="train-input" id="trainQ" placeholder='e.g. "How many films are in the database?"'/>
          </div>
          <div>
            <label id="contentLbl">SQL Query</label>
            <textarea class="train-textarea" id="trainContent" placeholder="SELECT COUNT(*) FROM film;"></textarea>
          </div>
          <div class="train-fb" id="trainFb"></div>
          <button class="btn-train" id="trainBtn" onclick="submitTrain()">➕ Add Training Data</button>
        </div>
        <div class="train-history">
          <h3>📋 Added this session</h3>
          <div id="historyList"><div class="history-empty">Nothing added yet</div></div>
        </div>
      </div>
    </div>
  </div>

</div>

<script>
  // ── State ──────────────────────────────────────────────────────────────────
  let authToken      = null;
  let userRole       = null;
  let selectedRole   = 'admin';
  let currentTType   = 'sql';
  let trainHistory   = [];
  let isChangingDb   = false;

  // Results panel state
  let currentResults   = null;
  let currentChart     = null;
  let currentChartType = 'bar';

  // ── Login ──────────────────────────────────────────────────────────────────
  function selectRole(role, el) {{
    selectedRole = role;
    document.querySelectorAll('.role-tab').forEach(t=>t.classList.remove('active'));
    el.classList.add('active');
  }}

  async function doLogin() {{
    const username = document.getElementById('loginUsername').value.trim();
    const password = document.getElementById('loginPassword').value;
    const errEl    = document.getElementById('loginError');
    errEl.classList.remove('show');

    if (!username||!password) {{
      document.getElementById('loginErrorText').textContent='Please fill in all fields';
      errEl.classList.add('show'); return;
    }}

    try {{
      const res  = await fetch('/api/auth/login',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{username,password,role:selectedRole}})}});
      const data = await res.json();
      if (res.ok && data.token) {{
        authToken = data.token;
        userRole  = data.role;
        localStorage.setItem('qa_token',    data.token);
        localStorage.setItem('qa_role',     data.role);
        localStorage.setItem('qa_username', data.username);
        await afterLogin(data.username, data.role, data.token);
      }} else {{
        document.getElementById('loginErrorText').textContent = data.detail||'Invalid credentials';
        errEl.classList.add('show');
      }}
    }} catch(e) {{
      document.getElementById('loginErrorText').textContent='Cannot reach server';
      errEl.classList.add('show');
    }}
  }}

  async function afterLogin(username, role, token) {{
    authToken = token; userRole = role;

    document.getElementById('userAvatar').textContent = username.charAt(0).toUpperCase();
    document.getElementById('userName').textContent   = username;
    const badge = document.getElementById('roleBadge');
    badge.textContent = role; badge.className = 'role-badge '+role;
    document.getElementById('userPill').classList.add('visible');
    document.getElementById('logoutBtn').classList.add('visible');

    const status = await fetch('/api/db/status').then(r=>r.json());

    if (status.connected) {{
      showDbInNavbar(status.database);
      showApp(role);
    }} else if (role === 'admin') {{
      showDbFormScreen(false);
    }} else {{
      showApp(role);
    }}
  }}

  // ── DB Connection form ────────────────────────────────────────────────────
  function showDbFormScreen(isChanging) {{
    isChangingDb = isChanging;
    document.getElementById('loginScreen').style.display  = 'none';
    document.getElementById('appPanel').style.display     = 'none';
    document.getElementById('dbScreen').style.display     = 'flex';
    document.getElementById('dbFormSub').textContent      = isChanging
      ? 'Update your database connection. Schema will be re-read automatically.'
      : 'Connect a database to get started. This is saved automatically.';
    document.getElementById('dbError').classList.remove('show');
    document.getElementById('dbSuccess').classList.remove('show');
    document.getElementById('schemaPreview').classList.remove('show');
    document.getElementById('appPanel').classList.remove('visible');
  }}

  function showDbForm() {{
    document.getElementById('appPanel').classList.remove('visible');
    document.getElementById('dbScreen').style.display = 'flex';
    showDbFormScreen(true);
  }}

  async function doConnect() {{
    authToken = authToken || localStorage.getItem('qa_token');

    const host     = document.getElementById('dbHost').value.trim();
    const port     = parseInt(document.getElementById('dbPort').value) || 5432;
    const database = document.getElementById('dbName').value.trim();
    const user     = document.getElementById('dbUser').value.trim();
    const password = document.getElementById('dbPassword').value;

    const errEl = document.getElementById('dbError');
    const sucEl = document.getElementById('dbSuccess');
    errEl.classList.remove('show');
    sucEl.classList.remove('show');

    if (!host || !database || !user) {{
      document.getElementById('dbErrorText').textContent = 'Please fill in all fields';
      errEl.classList.add('show');
      return;
    }}

    const btn = document.getElementById('btnConnect');
    btn.disabled = true;
    btn.textContent = 'Connecting...';

    try {{
      const res = await fetch('/api/db/connect', {{
        method: 'POST',
        headers: {{
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + authToken
        }},
        body: JSON.stringify({{ host, port, database, user, password }})
      }});
      const data = await res.json();

      if (data.success) {{
        document.getElementById('dbSuccessText').textContent = data.message;
        sucEl.classList.add('show');
        showDbInNavbar(database);
        setTimeout(() => showApp(userRole), 1500);
      }} else {{
        document.getElementById('dbErrorText').textContent = data.message || 'Connection failed';
        errEl.classList.add('show');
      }}
    }} catch(e) {{
      document.getElementById('dbErrorText').textContent = 'Cannot reach server: ' + e.message;
      errEl.classList.add('show');
    }} finally {{
      btn.disabled = false;
      btn.textContent = '🔌 Connect & Load Schema';
    }}
  }}

  function showDbInNavbar(dbName) {{
    document.getElementById('dbNameLabel').textContent = dbName;
    document.getElementById('dbIndicator').classList.add('visible');
  }}

  // ── Show app ───────────────────────────────────────────────────────────────
  function showApp(role) {{
    document.getElementById('loginScreen').style.display = 'none';
    document.getElementById('dbScreen').style.display   = 'none';
    document.getElementById('appPanel').classList.add('visible');
    document.getElementById('appPanel').style.display   = 'flex';

    if (role==='admin') {{
      document.getElementById('trainTab').style.display  = 'flex';
      document.getElementById('btnChangeDb').classList.add('visible');
    }}

    document.getElementById('btnShowResults').classList.add('visible');

    const chat = document.getElementById('vannaChatEl');
    customElements.whenDefined('vanna-chat').then(()=>{{
      chat.setCustomHeaders && chat.setCustomHeaders({{'Authorization':'Bearer '+authToken}});
    }});
  }}

  // ── Tabs ───────────────────────────────────────────────────────────────────
  function switchTab(tab, el) {{
    document.querySelectorAll('.app-tab').forEach(t=>t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t=>t.classList.remove('active'));
    el.classList.add('active');
    document.getElementById('tab'+tab.charAt(0).toUpperCase()+tab.slice(1)).classList.add('active');
  }}

  // ── Train ──────────────────────────────────────────────────────────────────
  function selectTType(type, el) {{
    currentTType = type;
    document.querySelectorAll('.ttype').forEach(t=>t.classList.remove('active'));
    el.classList.add('active');
    const qf=document.getElementById('qField');
    const cl=document.getElementById('contentLbl');
    const ca=document.getElementById('trainContent');
    if (type==='sql') {{
      qf.style.display='block'; cl.textContent='SQL Query';
      ca.placeholder='SELECT COUNT(*) FROM film;';
    }} else {{
      qf.style.display='none'; cl.textContent='Documentation / Business Rules';
      ca.placeholder='e.g. Revenue means the amount column in the payment table.';
    }}
    document.getElementById('trainFb').className='train-fb';
  }}

  async function submitTrain() {{
    const question = document.getElementById('trainQ').value.trim();
    const content  = document.getElementById('trainContent').value.trim();
    const btn      = document.getElementById('trainBtn');
    const fb       = document.getElementById('trainFb');
    fb.className   = 'train-fb';

    if (!content) {{ fb.className='train-fb error'; fb.textContent='Please fill in the content'; return; }}
    if (currentTType==='sql'&&!question) {{ fb.className='train-fb error'; fb.textContent='Please enter the question'; return; }}

    btn.disabled=true; btn.textContent='Adding...';
    try {{
      const res  = await fetch('/api/vanna/train',{{
        method:'POST',
        headers:{{'Content-Type':'application/json','Authorization':'Bearer '+authToken}},
        body:JSON.stringify({{type:currentTType,question,content}})
      }});
      const data = await res.json();
      if (res.ok) {{
        fb.className='train-fb success'; fb.textContent='✅ '+data.message;
        trainHistory.unshift({{type:currentTType,question,content,time:new Date().toLocaleTimeString()}});
        document.getElementById('historyList').innerHTML = trainHistory.map(h=>`
          <div class="history-item">
            <div class="h-type">${{h.type}} · ${{h.time}}</div>
            ${{h.question?'<b>'+h.question+'</b><br>':''}}
            <span style="opacity:.6;font-family:monospace">${{h.content.substring(0,80)}}${{h.content.length>80?'...':''}}</span>
          </div>`).join('');
        document.getElementById('trainQ').value='';
        document.getElementById('trainContent').value='';
      }} else {{
        fb.className='train-fb error'; fb.textContent='❌ '+(data.detail||'Failed');
      }}
    }} catch(e) {{
      fb.className='train-fb error'; fb.textContent='❌ Cannot reach server';
    }} finally {{
      btn.disabled=false; btn.textContent='➕ Add Training Data';
    }}
  }}

  // ── Logout ─────────────────────────────────────────────────────────────────
  function doLogout() {{
    localStorage.removeItem('qa_token');
    localStorage.removeItem('qa_role');
    localStorage.removeItem('qa_username');
    location.reload();
  }}

  // ── Auto-login on page load ────────────────────────────────────────────────
  window.addEventListener('DOMContentLoaded', async () => {{
    const token    = localStorage.getItem('qa_token');
    const role     = localStorage.getItem('qa_role')||'user';
    const username = localStorage.getItem('qa_username')||'user';
    if (token) await afterLogin(username, role, token);
  }});

  // ── Results panel + Chart.js ──────────────────────────────────────────────
  async function toggleResults() {{
    const panel = document.getElementById('resultsPanel');
    if (panel.classList.contains('visible')) {{
      hideResults();
      return;
    }}
    await fetchAndShowResults();
  }}

  function hideResults() {{
    document.getElementById('resultsPanel').classList.remove('visible');
    if (currentChart) {{ currentChart.destroy(); currentChart = null; }}
  }}

  async function fetchAndShowResults() {{
    try {{
      const res = await fetch('/api/last-result', {{
        headers: {{ 'Authorization': 'Bearer ' + authToken }}
      }});
      if (res.status === 404) {{
        alert('No query results yet. Ask a question in the chat first.');
        return;
      }}
      const data = await res.json();
      if (!data.available) return;

      currentResults = data;
      renderResultsTable(data);
      document.getElementById('resultsMeta').textContent =
        '"' + (data.question || '(no question)') + '" · ' + data.row_count + ' rows · ' + data.columns.length + ' columns';
      document.getElementById('resultsPanel').classList.add('visible');
      renderChart();
    }} catch (e) {{
      alert('Failed to load results: ' + e.message);
    }}
  }}

  function renderResultsTable(data) {{
    const wrap = document.getElementById('resultsTableWrap');
    if (!data.rows.length) {{
      wrap.innerHTML = '<div style="padding:40px;text-align:center;color:rgba(255,255,255,.3)">No rows</div>';
      return;
    }}
    let html = '<table class="results-table"><thead><tr>';
    data.columns.forEach(c => {{ html += '<th>' + escapeHtml(c) + '</th>'; }});
    html += '</tr></thead><tbody>';
    data.rows.slice(0, 100).forEach(r => {{
      html += '<tr>';
      data.columns.forEach(c => {{ html += '<td>' + escapeHtml(String(r[c] === null || r[c] === undefined ? '' : r[c])) + '</td>'; }});
      html += '</tr>';
    }});
    html += '</tbody></table>';
    if (data.rows.length > 100) {{
      html += '<div style="padding:10px;text-align:center;color:rgba(255,255,255,.3);font-size:12px">Showing first 100 of ' + data.rows.length + ' rows</div>';
    }}
    wrap.innerHTML = html;
  }}

  function escapeHtml(s) {{
    return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }}

  function setChartType(type) {{
    currentChartType = type;
    document.querySelectorAll('.chart-type-btn').forEach(b => b.classList.remove('active'));
    document.querySelector('.chart-type-btn[data-chart="' + type + '"]').classList.add('active');
    renderChart();
  }}

  function renderChart() {{
    if (!currentResults || !currentResults.rows.length) return;
    const cols  = currentResults.columns;
    const rows  = currentResults.rows;
    const empty = document.getElementById('chartEmpty');
    const canvas = document.getElementById('resultsChart');

    const sample = rows[0];
    const labelCol = cols.find(c => typeof sample[c] === 'string') || cols[0];
    const valueCols = cols.filter(c => typeof sample[c] === 'number');

    if (valueCols.length === 0) {{
      if (currentChart) {{ currentChart.destroy(); currentChart = null; }}
      canvas.style.display = 'none';
      empty.style.display = 'flex';
      return;
    }}

    canvas.style.display = 'block';
    empty.style.display = 'none';

    const labels = rows.map(r => String(r[labelCol]));
    const palette = (i) => {{
      const hues = [220, 270, 160, 35, 0, 190, 320, 50];
      return 'hsl(' + hues[i % hues.length] + ', 70%, 60%)';
    }};

    let chartConfig;

    if (currentChartType === 'scatter') {{
      if (valueCols.length < 2) {{
        const yCol = valueCols[0];
        chartConfig = {{
          type: 'scatter',
          data: {{
            datasets: [{{
              label: yCol,
              data: rows.map((r, i) => ({{ x: i, y: r[yCol] }})),
              backgroundColor: palette(0),
            }}]
          }}
        }};
      }} else {{
        chartConfig = {{
          type: 'scatter',
          data: {{
            datasets: [{{
              label: valueCols[0] + ' vs ' + valueCols[1],
              data: rows.map(r => ({{ x: r[valueCols[0]], y: r[valueCols[1]] }})),
              backgroundColor: palette(0),
            }}]
          }}
        }};
      }}
    }} else if (currentChartType === 'pie' || currentChartType === 'doughnut') {{
      const yCol = valueCols[0];
      chartConfig = {{
        type: currentChartType,
        data: {{
          labels: labels.slice(0, 12),
          datasets: [{{
            label: yCol,
            data: rows.slice(0, 12).map(r => r[yCol]),
            backgroundColor: rows.slice(0, 12).map((_, i) => palette(i)),
            borderColor: '#0d0f14',
            borderWidth: 2,
          }}]
        }}
      }};
    }} else {{
      const isArea = currentChartType === 'area';
      const realType = isArea ? 'line' : currentChartType;
      chartConfig = {{
        type: realType,
        data: {{
          labels,
          datasets: valueCols.map((c, i) => ({{
            label: c,
            data: rows.map(r => r[c]),
            backgroundColor: isArea ? palette(i) + '40' : palette(i),
            borderColor: palette(i),
            borderWidth: 2,
            fill: isArea,
            tension: 0.3,
          }}))
        }}
      }};
    }}

    chartConfig.options = {{
      responsive: true,
      maintainAspectRatio: false,
      plugins: {{
        legend: {{
          labels: {{ color: 'rgba(255,255,255,.7)', font: {{ family: 'DM Sans', size: 12 }} }}
        }},
        tooltip: {{
          backgroundColor: '#0d0f14',
          borderColor: 'rgba(255,255,255,.1)',
          borderWidth: 1,
          titleColor: '#fff',
          bodyColor: 'rgba(255,255,255,.8)',
        }}
      }},
      scales: (currentChartType === 'pie' || currentChartType === 'doughnut') ? undefined : {{
        x: {{
          ticks: {{ color: 'rgba(255,255,255,.5)', maxRotation: 45, minRotation: 0, font: {{ size: 11 }} }},
          grid: {{ color: 'rgba(255,255,255,.04)' }}
        }},
        y: {{
          ticks: {{ color: 'rgba(255,255,255,.5)', font: {{ size: 11 }} }},
          grid: {{ color: 'rgba(255,255,255,.04)' }}
        }}
      }}
    }};

    if (currentChart) {{ currentChart.destroy(); }}
    currentChart = new Chart(canvas.getContext('2d'), chartConfig);
  }}

  function downloadCSV() {{
    if (!currentResults) return;
    const cols = currentResults.columns;
    const rows = currentResults.rows;
    const question = currentResults.question || 'query';

    const escape = (v) => {{
      const s = (v === null || v === undefined) ? '' : String(v);
      if (s.includes(',') || s.includes('"') || s.includes('\\n')) {{
        return '"' + s.replace(/"/g, '""') + '"';
      }}
      return s;
    }};
    let csv = cols.join(',') + '\\n';
    rows.forEach(r => {{
      csv += cols.map(c => escape(r[c])).join(',') + '\\n';
    }});

    const blob = new Blob([csv], {{ type: 'text/csv;charset=utf-8;' }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    const safeName = question.replace(/[^a-z0-9]+/gi, '_').toLowerCase().slice(0, 40);
    a.href = url;
    a.download = 'queryagent_' + safeName + '_' + Date.now() + '.csv';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }}
</script>
</body>
</html>"""


# Backward compatibility
INDEX_HTML = get_index_html()