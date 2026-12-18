import { useEffect, useState } from "react";

const POLL_MS = 2000;
const STREAM_URL = "http://localhost:5001/stream"; // annotated MJPEG from the pipeline (bonus live view)
const SWATCH = {
  black: "#111", white: "#f5f5f5", gray: "#9aa0a6", red: "#e53935", orange: "#fb8c00",
  yellow: "#fdd835", green: "#43a047", blue: "#1e88e5", purple: "#8e24aa", unknown: "#555",
};

export default function App() {
  const [summary, setSummary] = useState({ total: 0, by_color: [], by_type: [], by_direction: [] });
  const [events, setEvents] = useState([]);
  const [online, setOnline] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const [s, e] = await Promise.all([
          fetch("/api/summary").then((r) => r.json()),
          fetch("/api/events?limit=20").then((r) => r.json()),
        ]);
        if (alive) { setSummary(s); setEvents(e); setOnline(true); }
      } catch {
        if (alive) setOnline(false);
      }
    };
    load();
    const id = setInterval(load, POLL_MS); // live updates by polling the DB through the API
    return () => { alive = false; clearInterval(id); };
  }, []);

  const maxColor = Math.max(1, ...summary.by_color.map((c) => c.count));

  return (
    <div className="page">
      <header>
        <h1>Vehicle Analytics</h1>
        <span className={online ? "pill ok" : "pill bad"}>{online ? "LIVE" : "API offline"}</span>
      </header>

      <section className="grid">
        <div className="card stat">
          <div className="label">Total vehicles</div>
          <div className="big">{summary.total}</div>
          <div className="sub">
            {summary.by_direction.map((d) => `${d.label}: ${d.count}`).join("  |  ") || "waiting for data..."}
          </div>
        </div>

        <div className="card">
          <div className="label">By colour</div>
          {summary.by_color.length === 0 && <div className="sub">no events yet</div>}
          {summary.by_color.map((c) => (
            <div className="bar-row" key={c.label}>
              <span className="dot" style={{ background: SWATCH[c.label] || "#555" }} />
              <span className="name">{c.label}</span>
              <div className="bar"><div style={{ width: `${(c.count / maxColor) * 100}%`, background: SWATCH[c.label] || "#555" }} /></div>
              <span className="num">{c.count}</span>
            </div>
          ))}
        </div>

        <div className="card">
          <div className="label">By type</div>
          {summary.by_type.map((t) => (
            <div className="bar-row" key={t.label}>
              <span className="name wide">{t.label}</span>
              <span className="num">{t.count}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="grid two">
        <div className="card">
          <div className="label">Live view (bounding boxes + counting line)</div>
          <img className="video" src={STREAM_URL} alt="Live annotated stream (start the pipeline)" />
        </div>

        <div className="card">
          <div className="label">Latest events</div>
          <div className="scroll">
            <table>
              <thead><tr><th>#</th><th>Vehicle ID</th><th>Type</th><th>Colour</th><th>Dir</th><th>Time</th></tr></thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.id}>
                    <td>{e.id}</td>
                    <td>{e.vehicle_id}</td>
                    <td>{e.vehicle_type}</td>
                    <td><span className="dot" style={{ background: SWATCH[e.color] || "#555" }} /> {e.color}</td>
                    <td>{e.direction}</td>
                    <td>{new Date(e.event_time).toLocaleTimeString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
