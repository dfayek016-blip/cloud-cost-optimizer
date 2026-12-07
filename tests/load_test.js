// Load test: paste into the browser console on the dashboard page while signed in.
// Sends 1000 authorised requests to GET /reports, 10 at a time, and prints the results.
// (Run from the browser because CloudShell in this account has no internet access.)
(async () => {
  const URL = "https://ug2z1xwx31.execute-api.eu-north-1.amazonaws.com/reports";
  const token = sessionStorage.getItem("id_token");
  const TOTAL = 1000, WORKERS = 10;
  const codes = {}, lat = [];
  let next = 0;
  const t0 = performance.now();
  async function worker() {
    while (next < TOTAL) {
      next++;
      const s = performance.now();
      let code = 0;
      try {
        const r = await fetch(URL, { headers: { Authorization: "Bearer " + token }, cache: "no-store" });
        code = r.status;
        await r.text();
      } catch (e) {}
      lat.push(performance.now() - s);
      codes[code] = (codes[code] || 0) + 1;
    }
  }
  console.log("Sending " + TOTAL + " requests, " + WORKERS + " at a time...");
  await Promise.all(Array.from({ length: WORKERS }, worker));
  const total = (performance.now() - t0) / 1000;
  lat.sort((a, b) => a - b);
  console.log("Status codes: " + JSON.stringify(codes));
  console.log("Total time: " + total.toFixed(1) + " s | Throughput: " + (TOTAL / total).toFixed(1) + " requests/second");
  console.log("Latency ms: avg " + (lat.reduce((a, b) => a + b, 0) / lat.length).toFixed(0) +
    " | p50 " + lat[Math.floor(lat.length / 2)].toFixed(0) +
    " | p95 " + lat[Math.floor(lat.length * 0.95)].toFixed(0) +
    " | max " + lat[lat.length - 1].toFixed(0));
})();
