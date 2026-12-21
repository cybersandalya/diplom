import { useEffect, useState } from "react";
import {
  ChartGantt,
  Play,
  Pause,
  RotateCcw,
  Trophy,
  Download,
  BarChart3,
} from "lucide-react";
import {
  keys,
  services,
  labels,
  rules,
  csv,
  type Scenario,
  type Result,
} from "./model";

const number = (n: number) =>
  n.toLocaleString("ru-RU", { maximumFractionDigits: 2 });
const code = (id: number) => "#" + String(id).padStart(2, "0");

export default function Charts({
  results,
  input,
}: {
  results: Result[];
  input: Scenario;
}) {
  const [picked, pick] = useState<number>();
  const [time, seek] = useState(0);
  const [playing, play] = useState(false);
  const [extra, expand] = useState(false);
  const [speed, changeSpeed] = useState(5);
  const [focus, explain] = useState("");
  const end = Math.max(...results.map((r) => r.metrics.finish));
  const step = Math.ceil(end / 10);
  const scale = step * 10;
  const best = Math.min(...results.map((r) => r.metrics.weighted));
  const worst = Math.max(...results.map((r) => r.metrics.weighted));
  const job = (id: number) => input.jobs.find((j) => j.id === id)!;
  const fields = Object.keys(labels).slice(0, extra ? undefined : 7);
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(
      () => seek((t) => Math.min(end, t + speed / 20)),
      50,
    );
    return () => clearInterval(timer);
  }, [playing, speed, end]);
  useEffect(() => {
    if (time >= end) play(false);
  }, [time, end]);
  return (
    <>
      <section className="card">
        <div className="sectionHead flex items-center justify-between flex-wrap gap-3">
          <h2>
            <ChartGantt />
            Диаграмма Ганта
          </h2>
          <div className="flex items-center legend flex-wrap">
            {keys.map((s) => (
              <span key={s}>
                <i style={{ background: services[s].color }} />
                {s === "VM" ? "ВМ" : s === "Git" ? "Git" : s}
              </span>
            ))}
          </div>
        </div>
        <div className="overflow-x-auto">
          <div className="plot">
            <div className="axis">
              {Array.from({ length: 11 }, (_, i) => (
                <span key={i} style={{ left: i * 10 + "%" }}>
                  {i * step}
                  {i === 10 ? " с" : ""}
                </span>
              ))}
            </div>
            <div className="bodyPlot">
              {results.map((r) => (
                <div className="track" key={r.name}>
                  <button
                    className="algo"
                    title={rules[r.name]}
                    onClick={() => explain(focus === r.name ? "" : r.name)}
                  >
                    {r.name}
                  </button>
                  <div className="lanes">
                    {Array.from({ length: input.workers }, (_, w) => (
                      <div className="lane" key={w}>
                        <small>W{w + 1}</small>
                        {r.schedule
                          .filter((b) => b.worker === w + 1)
                          .map((b) => {
                            const j = job(b.id);
                            const width = ((b.end - b.start) / scale) * 100;
                            const info = [
                              r.name,
                              code(b.id),
                              services[j.service].name,
                              b.start + "–" + b.end + " с",
                              "ожидание " + b.wait + " с",
                              b.late ? "SLA нарушен" : "SLA выполнен",
                            ].join(" · ");
                            return (
                              <button
                                key={j.id}
                                className={
                                  "blockJob " +
                                  (picked === j.id ? "picked" : "")
                                }
                                onClick={() =>
                                  pick(picked === j.id ? undefined : j.id)
                                }
                                aria-label={info}
                                title={info}
                                style={{
                                  left: (b.start / scale) * 100 + "%",
                                  width: width + "%",
                                  background: services[j.service].color,
                                  opacity:
                                    picked && picked !== j.id
                                      ? 0.24
                                      : (time > 0 || playing) && time < b.start
                                        ? 0.32
                                        : 1,
                                }}
                              >
                                {width >= 4 ? code(j.id) : ""}
                              </button>
                            );
                          })}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
              <div className="markerArea">
                <div
                  className="marker"
                  style={{ left: (time / scale) * 100 + "%" }}
                />
              </div>
            </div>
          </div>
        </div>
        <div className="controls flex gap-3 items-center">
          <button
            className="play"
            aria-label={playing ? "Пауза" : "Воспроизвести"}
            onClick={() => {
              if (time >= end) seek(0);
              play(!playing);
            }}
          >
            {playing ? <Pause /> : <Play fill="currentColor" />}
          </button>
          <button
            className="icon"
            aria-label="В начало"
            onClick={() => {
              seek(0);
              play(false);
            }}
          >
            <RotateCcw />
          </button>
          <span className="clock">
            {Math.floor(time)} / {end} с
          </span>
          <input
            aria-label="Модельное время"
            type="range"
            min="0"
            max={end}
            value={time}
            onChange={(e) => {
              play(false);
              seek(+e.target.value);
            }}
          />
          <select
            aria-label="Скорость воспроизведения"
            value={speed}
            onChange={(e) => changeSpeed(+e.target.value)}
          >
            {[1, 5, 10, 25, 100, 500].map((v) => (
              <option key={v} value={v}>
                {v}×
              </option>
            ))}
          </select>
        </div>
        {focus && (
          <div className="note">
            <b>{focus}</b> · {rules[focus]}
          </div>
        )}
        {picked && (
          <div className="note">
            <button
              className="link float-right"
              onClick={() => pick(undefined)}
            >
              Снять выделение
            </button>
            <b>
              {code(picked)} · {services[job(picked).service].name}
            </b>{" "}
            · поступление {job(picked).arrival} с · приоритет{" "}
            {job(picked).priority} · {job(picked).cpu} vCPU · {job(picked).ram}{" "}
            ГиБ · SLA {job(picked).sla} с
            <div className="flex gap-6 flex-wrap mt-2">
              {results.map((r) => {
                const b = r.schedule.find((b) => b.id === picked)!;
                return (
                  <div key={r.name}>
                    <b>{r.name}</b> · W{b.worker} · {b.start}–{b.end} с<br />
                    Ожидание {b.wait} с{" "}
                    {b.late && <strong className="red"> · SLA!</strong>}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>
      <section className="card">
        <div className="sectionHead flex items-center justify-between flex-wrap gap-2">
          <h2>
            <BarChart3 />
            Метрики алгоритмов
          </h2>
          <div className="flex items-center gap-4">
            <button className="link" onClick={() => expand(!extra)}>
              {extra ? "Свернуть" : "Все метрики"}
            </button>
            <button className="btn small" onClick={() => csv(results, input)}>
              <Download />
              Экспорт CSV
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table>
            <thead>
              <tr>
                <th>Алгоритм</th>
                {fields.map((k) => (
                  <th key={k}>{labels[k]}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.name}>
                  <td>
                    <b>{r.name}</b>
                    {best === r.metrics.weighted && (
                      <Trophy
                        aria-label="Минимум взвешенного ожидания"
                        className="win"
                      />
                    )}
                  </td>
                  {fields.map((k) => (
                    <td
                      key={k}
                      className={k === "weighted" ? "primaryMetric" : ""}
                    >
                      {k === "weighted" ? (
                        <div className="meter">
                          <div>
                            <i
                              style={{
                                width:
                                  (r.metrics.weighted / (worst || 1)) * 100 +
                                  "%",
                                background:
                                  best === r.metrics.weighted
                                    ? "#11a47f"
                                    : "#7299f8",
                              }}
                            />
                          </div>
                          <b>{number(r.metrics[k])}</b>
                        </div>
                      ) : (
                        number(r.metrics[k])
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="caption">
          Кубок отмечает минимум взвешенного ожидания в этом прогоне. Среднее,
          медиана, P95 и максимум относятся к ожиданию.
        </div>
      </section>
    </>
  );
}
