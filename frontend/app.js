(() => {
  const PRODUCTION_API_URL = "https://stock-predictor-api.onrender.com";
  const LOCAL_API_URL = "http://127.0.0.1:8000";
  const STORAGE_KEY = "stock_predictor_api_url";

  function resolveInitialApiUrl() {
    const queryApi = new URLSearchParams(window.location.search).get("api");
    if (queryApi) return queryApi.replace(/\/+$/, "");
    if (window.PLE_API_URL) return String(window.PLE_API_URL).replace(/\/+$/, "");
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved) return saved.replace(/\/+$/, "");
    const host = window.location.hostname;
    if (host === "localhost" || host === "127.0.0.1" || host === "") {
      return LOCAL_API_URL;
    }
    return PRODUCTION_API_URL;
  }

  let apiBaseUrl = resolveInitialApiUrl();

  const statusPill = document.getElementById("health-status");
  const apiConfigForm = document.getElementById("api-config-form");
  const apiUrlInput = document.getElementById("api-url-input");
  const resetApiBtn = document.getElementById("reset-api-btn");
  const forecastForm = document.getElementById("forecast-form");
  const runForecastBtn = document.getElementById("run-forecast-btn");
  const kpiLive = document.getElementById("kpi-live");
  const priceCanvas = document.getElementById("price-canvas");
  const forecastTbody = document.getElementById("forecast-tbody");

  apiUrlInput.value = apiBaseUrl;

  function drawChart(data) {
    const ctx = priceCanvas.getContext("2d");
    const w = priceCanvas.width;
    const h = priceCanvas.height;
    ctx.fillStyle = "#081218";
    ctx.fillRect(0, 0, w, h);

    const hist = data.history || [];
    const fc = data.forecast || [];
    if (!hist.length || !fc.length) return;

    const allVals = [
      ...hist.map((p) => p.close),
      ...fc.map((p) => p.upper_2sigma),
      ...fc.map((p) => p.lower_2sigma),
    ];
    const minY = Math.min(...allVals) * 0.992;
    const maxY = Math.max(...allVals) * 1.008;
    const spanY = Math.max(1e-3, maxY - minY);
    const totalPts = hist.length + fc.length;
    const pad = { top: 24, right: 24, bottom: 32, left: 68 };

    const xOf = (idx) => pad.left + ((w - pad.left - pad.right) * idx) / Math.max(1, totalPts - 1);
    const yOf = (val) => pad.top + ((maxY - val) / spanY) * (h - pad.top - pad.bottom);

    // Y-axis gridlines
    ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = pad.top + ((h - pad.top - pad.bottom) * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(w - pad.right, y);
      ctx.stroke();
      const label = (maxY - (spanY * i) / 4).toFixed(2);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "12px monospace";
      ctx.fillText(label, 6, y + 4);
    }

    // Divider between history & forecast
    const splitX = xOf(hist.length - 1);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.4)";
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(splitX, pad.top);
    ctx.lineTo(splitX, h - pad.bottom);
    ctx.stroke();
    ctx.setLineDash([]);

    // 2-sigma confidence cone
    ctx.fillStyle = "rgba(52, 211, 153, 0.14)";
    ctx.beginPath();
    ctx.moveTo(splitX, yOf(hist[hist.length - 1].close));
    fc.forEach((pt, idx) => ctx.lineTo(xOf(hist.length + idx), yOf(pt.upper_2sigma)));
    for (let idx = fc.length - 1; idx >= 0; idx--) {
      ctx.lineTo(xOf(hist.length + idx), yOf(fc[idx].lower_2sigma));
    }
    ctx.closePath();
    ctx.fill();

    // 1-sigma confidence cone
    ctx.fillStyle = "rgba(52, 211, 153, 0.24)";
    ctx.beginPath();
    ctx.moveTo(splitX, yOf(hist[hist.length - 1].close));
    fc.forEach((pt, idx) => ctx.lineTo(xOf(hist.length + idx), yOf(pt.upper_1sigma)));
    for (let idx = fc.length - 1; idx >= 0; idx--) {
      ctx.lineTo(xOf(hist.length + idx), yOf(fc[idx].lower_1sigma));
    }
    ctx.closePath();
    ctx.fill();

    // Historical close line
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    hist.forEach((pt, idx) => {
      const x = xOf(idx);
      const y = yOf(pt.close);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // EMA-12 line
    ctx.strokeStyle = "#fbbf24";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    hist.forEach((pt, idx) => {
      if (pt.ema12 == null) return;
      const x = xOf(idx);
      const y = yOf(pt.ema12);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Forecast center trajectory
    ctx.strokeStyle = "#34d399";
    ctx.lineWidth = 2.8;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(splitX, yOf(hist[hist.length - 1].close));
    fc.forEach((pt, idx) => ctx.lineTo(xOf(hist.length + idx), yOf(pt.predicted_close)));
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = "#cbd5e1";
    ctx.font = "12px system-ui, sans-serif";
    ctx.fillText(`${data.symbol} — ${data.name}`, pad.left, h - 10);
  }

  function renderForecast(data) {
    kpiLive.replaceChildren();
    const signalClass =
      data.signal === "BULLISH"
        ? "signal-bull"
        : data.signal === "BEARISH"
          ? "signal-bear"
          : "signal-neutral";
    const signalIcon = data.signal === "BULLISH" ? "▲" : data.signal === "BEARISH" ? "▼" : "◆";

    const banner = document.createElement("div");
    banner.className = `signal-banner ${signalClass}`;
    const left = document.createElement("span");
    left.textContent = `${signalIcon} ${data.symbol} Signal: ${data.signal}`;
    const right = document.createElement("span");
    right.textContent = `${data.expected_return_pct >= 0 ? "+" : ""}${data.expected_return_pct}% projected`;
    banner.append(left, right);

    const grid = document.createElement("div");
    grid.className = "kpi-grid";
    const metrics = [
      ["Current Close", `$${Number(data.current_price).toLocaleString()}`],
      ["Projected Close", `$${Number(data.projected_price).toLocaleString()}`],
      ["EMA-12 / EMA-26", `${data.ema12} / ${data.ema26}`],
      ["RSI (14)", String(data.rsi_14)],
      ["Ann. Volatility", `${data.annualized_volatility_pct}%`],
      ["MACD Spread", String(data.macd_spread)],
    ];
    for (const [label, value] of metrics) {
      const box = document.createElement("div");
      box.className = "kpi";
      const l = document.createElement("span");
      l.className = "kpi-label";
      l.textContent = label;
      const v = document.createElement("strong");
      v.className = "kpi-value";
      v.textContent = value;
      box.append(l, v);
      grid.append(box);
    }

    kpiLive.append(banner, grid);
    drawChart(data);

    forecastTbody.replaceChildren();
    for (const row of data.forecast || []) {
      const tr = document.createElement("tr");
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = row.date;
      const tdPred = document.createElement("td");
      tdPred.textContent = `$${row.predicted_close.toLocaleString()}`;
      const tdLow = document.createElement("td");
      tdLow.textContent = `$${row.lower_1sigma.toLocaleString()}`;
      const tdHigh = document.createElement("td");
      tdHigh.textContent = `$${row.upper_1sigma.toLocaleString()}`;
      tr.append(th, tdPred, tdLow, tdHigh);
      forecastTbody.append(tr);
    }
  }

  async function runForecast() {
    if (!forecastForm.checkValidity()) {
      const invalid = forecastForm.querySelector(":invalid");
      if (invalid) invalid.focus();
      return;
    }
    const els = forecastForm.elements;
    const payload = {
      symbol: els.symbol.value.trim().toUpperCase() || "^DJI",
      horizon_days: Number(els.horizon_days.value),
      lookback_days: Number(els.lookback_days.value),
      volatility_multiplier: Number(els.volatility_multiplier.value),
    };

    runForecastBtn.disabled = true;
    runForecastBtn.textContent = "Forecasting…";
    try {
      const res = await fetch(`${apiBaseUrl}/api/forecast`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      renderForecast(data);
    } catch (err) {
      kpiLive.replaceChildren();
      const errBanner = document.createElement("div");
      errBanner.className = "signal-banner signal-bear";
      errBanner.textContent = `✕ Forecast failed: ${err.message}`;
      kpiLive.append(errBanner);
    } finally {
      runForecastBtn.disabled = false;
      runForecastBtn.textContent = "Generate Forecast";
    }
  }

  async function checkBackend() {
    statusPill.className = "status-pill status-pending";
    statusPill.textContent = "Checking API…";
    try {
      const res = await fetch(`${apiBaseUrl}/health`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const health = await res.json();
      statusPill.className = "status-pill status-ok";
      statusPill.textContent = `● Connected (${health.supported_symbols?.length || 0} tickers)`;
      await runForecast();
    } catch (err) {
      statusPill.className = "status-pill status-error";
      statusPill.textContent = `✕ Offline (${err.message})`;
    }
  }

  document.querySelectorAll("[data-symbol]").forEach((btn) => {
    btn.addEventListener("click", () => {
      forecastForm.elements.symbol.value = btn.dataset.symbol;
      runForecast();
    });
  });

  forecastForm.addEventListener("submit", (e) => {
    e.preventDefault();
    runForecast();
  });

  apiConfigForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const cleaned = apiUrlInput.value.trim().replace(/\/+$/, "");
    if (!cleaned) return;
    apiBaseUrl = cleaned;
    window.localStorage.setItem(STORAGE_KEY, apiBaseUrl);
    checkBackend();
  });

  resetApiBtn.addEventListener("click", () => {
    window.localStorage.removeItem(STORAGE_KEY);
    apiBaseUrl = resolveInitialApiUrl();
    apiUrlInput.value = apiBaseUrl;
    checkBackend();
  });

  checkBackend();
})();
