import './style.css';

document.querySelector('#app').innerHTML = `
  <canvas id="stars"></canvas>

  <div class="page-header">
    <h1>AI FRAUD DETECTION DASHBOARD</h1>
    <p class="subtitle">Real-time analytics and fraud pattern insights</p>
  </div>

  <div class="dashboard-layout">
    <!-- Stânga: tabel tranzacții -->
    <div class="left-panel container-glass">
      <h2>TRANSACTION LOG</h2>
      <table class="results-table">
        <thead>
          <tr>
            <th>TRANSACTION ID</th>
            <th>AMOUNT</th>
            <th>DATE</th>
            <th>TIME</th>
            <th>LOCATION</th>
            <th>STATUS</th>
          </tr>
        </thead>
        <tbody id="transactions-body">
          <tr><td colspan="6" style="opacity:0.7;">Loading data...</td></tr>
        </tbody>
      </table>
    </div>

    <!-- Dreapta: statistici laterale -->
    <div class="right-panel">
      <div class="analytics-card">
        <p class="metric-title">Fraud Detection Rate</p>
        <p id="fraud_rate" class="metric-value">--%</p>
      </div>
      <div class="analytics-card">
        <p class="metric-title">Number of frauds in an hour</p>
        <p id="frauds_last_1h" class="metric-value">--</p>
      </div>
    </div>
  </div>

  <!-- Statistici inferioare -->
  <div class="bottom-stats">
    <div class="analytics-card">
      <p class="metric-title">Time since the last fraud</p>
      <p id="time_since_last_fraud" class="metric-value">--</p>
    </div>
    <div class="analytics-card">
      <p class="metric-title">Number of transactions in an hour</p>
      <p id="total_last_1h" class="metric-value">--</p>
    </div>
  </div>

  <!-- Top Fraud Locations + Merchants -->
  <div class="bottom-stats">
    <div class="analytics-card">
      <p class="metric-title">Top 3 Fraudulent Locations</p>
      <div id="top_fraud_cities" class="metric-list">Loading...</div>
    </div>
    <div class="analytics-card">
      <p class="metric-title">Top 3 Risky Merchants</p>
      <div id="top_fraud_merchants" class="metric-list">Loading...</div>
    </div>
  </div>

`;

// ---------- FETCH TRANSACTIONS ----------
async function fetchTransactions() {
  try {
    const response = await fetch(http://192.168.1.137:8000/latest_transactions?_=${Date.now()});
    const data = await response.json();

    const list = data.latest_transactions || [];
    const tbody = document.getElementById('transactions-body');
    if (!tbody) return;

    if (!Array.isArray(list) || list.length === 0) {
      tbody.innerHTML = <tr><td colspan="6" style="opacity:0.6;">No transactions yet...</td></tr>;
      return;
    }

    tbody.innerHTML = list.map(t => `
      <tr class="${t.is_fraud === 'Fraud' ? 'fraud-row' : 'notfraud-row'}">
        <td>${t.trans_num}</td>
        <td>${t.amt}</td>
        <td>${t.trans_date}</td>
        <td>${t.trans_time}</td>
        <td>${t.city}, ${t.state}</td>
        <td>
          <span class="${t.is_fraud === 'Fraud' ? 'fraud-tag' : 'notfraud-tag'}">
            ${t.is_fraud}
          </span>
        </td>
      </tr>
    `).join('');

  } catch (err) {
    console.error("❌ Error fetching transactions:", err);
  }
}

// ---------- FETCH FRAUD + TRANSACTION STATS ----------
async function fetchStats() {
  try {
    const response = await fetch(http://192.168.1.137:8000/stats/frauds_in_1h?_=${Date.now()});
    const stats = await response.json();

    const fraudRate = stats.fraud_rate ? (stats.fraud_rate * 100).toFixed(1) + "%" : "--%";
    const fraudsLastHour = stats.frauds_last_1h ?? "--";
    const totalLastHour = stats.total_last_1h ?? "--";

    document.getElementById("fraud_rate").textContent = fraudRate;
    document.getElementById("frauds_last_1h").textContent = fraudsLastHour;
    document.getElementById("total_last_1h").textContent = totalLastHour;
  } catch (err) {
    console.error("❌ Error fetching stats:", err);
  }
}

// ---------- FETCH TIME SINCE LAST FRAUD ----------
async function fetchTimeSinceLastFraud() {
  try {
    const response = await fetch(http://192.168.1.137:8000/stats/time_since_last_fraud?_=${Date.now()});
    const data = await response.json();

    const display =
      data.time_since_last_fraud ||
      data.message ||
      "--";
    document.getElementById("time_since_last_fraud").textContent = display;
  } catch (err) {
    console.error("❌ Error fetching time since last fraud:", err);
  }
}

// ---------- FETCH TOP FRAUD CITIES ----------
async function fetchTopFraudCities() {
  try {
    const response = await fetch(http://192.168.1.137:8000/stats/top_fraud_cities?_=${Date.now()});
    const data = await response.json();
    const container = document.getElementById("top_fraud_cities");

    if (!data.top_fraud_cities || data.top_fraud_cities.length === 0) {
      container.innerHTML = "<p style='opacity:0.6;'>No data yet...</p>";
      return;
    }

    container.innerHTML = data.top_fraud_cities
      .map((c, i) => <p>${i + 1}. ${c.city}, ${c.state} — <span style="color:#ff4d4f;">${c.fraud_count}</span></p>)
      .join("");
  } catch (err) {
    console.error("❌ Error fetching top fraud cities:", err);
  }
}

// ---------- FETCH TOP FRAUD MERCHANTS ----------
async function fetchTopFraudMerchants() {
  try {
    const response = await fetch(http://192.168.1.137:8000/stats/top_fraud_merchants?_=${Date.now()});
    const data = await response.json();
    const container = document.getElementById("top_fraud_merchants");

    if (!data.top_fraud_merchants || data.top_fraud_merchants.length === 0) {
      container.innerHTML = "<p style='opacity:0.6;'>No data yet...</p>";
      return;
    }

    container.innerHTML = data.top_fraud_merchants
      .map((m, i) => <p>${i + 1}. ${m.merchant} — <span style="color:#ffb347;">${m.fraud_count}</span></p>)
      .join("");
  } catch (err) {
    console.error("❌ Error fetching top fraud merchants:", err);
  }
}

// ---------- INITIAL FETCH + AUTO REFRESH ----------
fetchTransactions();
fetchStats();
fetchTimeSinceLastFraud();
fetchTopFraudCities();
fetchTopFraudMerchants();

setInterval(fetchTransactions, 500);
setInterval(fetchStats, 1000);
setInterval(fetchTimeSinceLastFraud, 1000);
setInterval(fetchTopFraudCities, 1000);
setInterval(fetchTopFraudMerchants, 1000);


// ---------- HOVER EFFECTS ----------
document.querySelectorAll('.container-glass, .analytics-card').forEach(el => {
  el.addEventListener('mouseenter', () => el.classList.add('active-glow'));
  el.addEventListener('mouseleave', () => el.classList.remove('active-glow'));
});

// ---------- STARFIELD BACKGROUND ----------
const canvas = document.getElementById("stars");
const ctx = canvas.getContext("2d");

let stars = [];
const STAR_COUNT = 100;
const COLORS = [
  "rgba(80,80,255,0.8)",
  "rgba(150,100,255,0.8)",
  "rgba(255,255,255,0.9)"
];

function resizeCanvas() {
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
}
window.addEventListener("resize", resizeCanvas);
resizeCanvas();

function createStars() {
  stars = [];
  for (let i = 0; i < STAR_COUNT; i++) {
    stars.push({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      r: Math.random() * 2 + 0.5,
      color: COLORS[Math.floor(Math.random() * COLORS.length)],
      speed: Math.random() * 0.3 + 0.1
    });
  }
}

function drawStars() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (const s of stars) {
    ctx.beginPath();
    ctx.arc(s.x, s.y, s.r, 0, 2 * Math.PI);
    ctx.fillStyle = s.color;
    ctx.shadowBlur = 12;
    ctx.shadowColor = s.color;
    ctx.fill();
    ctx.closePath();
  }
}

function updateStars() {
  for (const s of stars) {
    s.y += s.speed;
    if (s.y > canvas.height) {
      s.y = -5;
      s.x = Math.random() * canvas.width;
    }
  }
}

function animateStars() {
  drawStars();
  updateStars();
  requestAnimationFrame(animateStars);
}

createStars();
animateStars();