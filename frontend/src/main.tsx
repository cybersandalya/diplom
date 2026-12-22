import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  ChartNoAxesCombined,
  ListOrdered,
  BookOpen,
  SlidersHorizontal,
  Play,
  Plus,
  Trash2,
  RotateCcw,
  Dices,
  Server,
  Database,
  Boxes,
  GitBranch,
  Terminal,
  X,
  ArrowRight,
  Cpu,
  MemoryStick,
  Users,
  ListChecks,
} from "lucide-react";
import {
  initial,
  keys,
  services,
  rules,
  makeJob,
  generate,
  compare,
  type Job,
  type Scenario,
  type Result,
} from "./model";
import Charts from "./Charts";
import "@fontsource-variable/manrope";
import "./style.css";
import Portal from "./Portal";
import "./portal.css";

const params = {
  arrival: ["Приход, с", 0, 86400],
  priority: ["Приоритет", 1, 5],
  estimate: ["Прогноз, с", 1, 3600],
  cpu: ["vCPU", 1, 128],
  ram: ["ГиБ", 1, 128],
  sla: ["SLA, с", 1, 86400],
} as const;
const icons = [Server, Database, Boxes, GitBranch, Terminal];
const settings = {
  cpu: ["Общий пул vCPU", 1, 128],
  ram: ["RAM, ГиБ", 1, 128],
  max_wait: ["Порог ожидания, с", 1, 86400],
  reference: ["Масштаб времени, с", 1, 3600],
  alpha: ["α · Приоритет", 0, 10],
  beta: ["β · Ожидание", 0, 10],
  gamma: ["γ · Длительность", 0, 10],
  delta: ["δ · Нагрузка", 0, 10],
} as const;
const tabs = ["Сравнение", "Очередь", "Методика"];
function Lab({ scenario, back }: { scenario: Scenario; back: () => void }) {
  const [draft, setDraft] = useState(scenario);
  const [run, setRun] = useState<{ input: Scenario; results: Result[] }>();
  const [page, go] = useState(0);
  const [modal, open] = useState("");
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const [counter, increment] = useState(0);
  const { jobs } = draft;
  const dirty = draft !== run?.input;
  const change = (patch: Partial<Scenario>) => {
    setDraft({ ...draft, ...patch });
    warn("");
  };
  async function launch(input: Scenario) {
    for (const j of input.jobs) {
      for (const k of Object.keys(params) as (keyof typeof params)[]) {
        const [name, min, max] = params[k];
        if (!Number.isInteger(j[k]) || j[k] < min || j[k] > max) {
          warn(
            "Заявка #" +
              j.id +
              " · " +
              name +
              " — целое число от " +
              min +
              " до " +
              max,
          );
          return;
        }
      }
      if (j.cpu > input.settings.cpu || j.ram > input.settings.ram) {
        warn(
          "Заявка #" +
            j.id +
            " превышает лимит пула. Увеличьте лимит или уменьшите запрос.",
        );
        return;
      }
    }
    wait(true);
    warn("");
    try {
      const results = await compare(input);
      setRun({ input, results });
      increment((i) => i + 1);
      go(0);
      window.scrollTo(0, 0);
    } catch (e) {
      warn(
        e instanceof TypeError
          ? "Нет связи с FastAPI. Проверьте запуск сервера."
          : (e as Error).message,
      );
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    launch(scenario);
  }, []);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const n = (k: string) => Number(data.get(k));
    if (modal === "Параметры") {
      const config = { ...draft.settings };
      for (const k of Object.keys(settings) as (keyof typeof settings)[])
        config[k] = n(k);
      change({
        settings: config,
        workers: n("workers"),
        variation: n("variation"),
        seed: n("seed"),
      });
    } else {
      change({
        seed: n("seed"),
        jobs: generate(n("seed"), n("count"), n("interval")),
      });
      go(1);
    }
    open("");
  }
  function modify(id: number, patch: Partial<Job>) {
    change({ jobs: jobs.map((j) => (j.id === id ? { ...j, ...patch } : j)) });
  }
  function field(
    key: string,
    title: string,
    value: number,
    min: number,
    max: number,
    step = 1,
  ) {
    return (
      <label key={key}>
        {title}
        <input
          type="number"
          required
          name={key}
          min={min}
          max={max}
          step={step}
          defaultValue={value}
        />
      </label>
    );
  }
  const header =
    page === 0
      ? "Сравнение алгоритмов"
      : page === 1
        ? "Очередь заявок"
        : "Методика сравнения";
  return (
    <>
      <header>
        <div className="wrap flex items-center">
          <button className="brand" onClick={back} title="Вернуться в портал">
            <div>
              <Layers />
            </div>
            InfraFlow
          </button>
          <nav>
            {tabs.map((t, i) => {
              const Icon = [ChartNoAxesCombined, ListOrdered, BookOpen][i];
              return (
                <button
                  key={i}
                  className={page === i ? "current" : ""}
                  onClick={() => go(i)}
                >
                  <Icon />
                  {t}
                  {i === 1 && <em>{jobs.length}</em>}
                </button>
              );
            })}
          </nav>
          <button className="link ml-auto" onClick={back}>
            ← В портал
          </button>
        </div>
      </header>
      <main className="wrap">
        {scenario !== initial && draft.jobs === scenario.jobs && (
          <div className="note mb-4">
            Модель на основе заявок портала. Все заявки доступны с 0 с,
            длительности заданы профилями. Изменения не влияют на портал.
          </div>
        )}
        <div className="flex items-center justify-between flex-wrap gap-4 mb-5">
          <div>
            <h1>{header}</h1>
            {page < 2 && (
              <div className="summary">
                <button onClick={() => go(1)}>
                  <ListChecks />
                  Заявки <b>{jobs.length}</b>
                </button>
                <button onClick={() => open("Параметры")}>
                  <Users />
                  Исполнители <b>{draft.workers}</b>
                </button>
                <button onClick={() => open("Параметры")}>
                  <Cpu />
                  {draft.settings.cpu} vCPU
                </button>
                <button onClick={() => open("Параметры")}>
                  <MemoryStick />
                  {draft.settings.ram} ГиБ
                </button>
              </div>
            )}
          </div>
          {page < 2 && (
            <div className="flex gap-2 flex-wrap">
              <button className="btn" onClick={() => open("Параметры")}>
                <SlidersHorizontal />
                Параметры
              </button>
              <button
                className="btn blue"
                disabled={busy || !jobs.length}
                onClick={() => launch(draft)}
              >
                <Play fill="currentColor" />
                {busy ? "Расчёт…" : "Запустить сравнение"}
              </button>
            </div>
          )}
        </div>
        {error && (
          <div role="alert" className="alert red">
            {error}
          </div>
        )}
        {page === 0 &&
          (dirty && run ? (
            <div className="card note">
              Параметры изменились. Запустите сравнение для новой очереди.{" "}
              <button
                className="link"
                onClick={() => {
                  warn("");
                  setDraft(run.input);
                }}
              >
                Вернуть прошлый прогон
              </button>
            </div>
          ) : (
            run && <Charts key={counter} {...run} />
          ))}
        {page === 1 && (
          <>
            <section className="card p-5">
              <h2>
                <Plus />
                Добавить заявку
              </h2>
              <div className="catalog">
                {keys.map((s, i) => {
                  const Icon = icons[i];
                  return (
                    <button
                      key={s}
                      disabled={jobs.length >= 200}
                      onClick={() => {
                        const id = Math.max(0, ...jobs.map((j) => j.id)) + 1;
                        change({ jobs: [...jobs, makeJob(id, s)] });
                      }}
                    >
                      <Icon style={{ color: services[s].color }} />
                      <b>{services[s].name}</b>
                      <span>
                        {services[s].estimate} с · {services[s].cpu} vCPU ·{" "}
                        {services[s].ram} ГиБ
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>
            <section className="card">
              <div className="sectionHead flex items-center justify-between flex-wrap gap-2">
                <h2>
                  <ListOrdered />
                  Входные данные
                </h2>
                <div className="flex gap-2 flex-wrap">
                  <button
                    className="btn small"
                    onClick={() => {
                      setDraft(initial);
                      warn("");
                    }}
                  >
                    <RotateCcw />
                    Исходный пример
                  </button>
                  <button
                    className="btn small"
                    onClick={() => open("Генератор очереди")}
                  >
                    <Dices />
                    Сгенерировать
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="editor">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Услуга</th>
                      {Object.values(params).map(([label]) => (
                        <th key={label}>{label}</th>
                      ))}
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {jobs.map((j) => (
                      <tr key={j.id}>
                        <td>#{String(j.id).padStart(2, "0")}</td>
                        <td>
                          <span
                            className="dot"
                            style={{ background: services[j.service].color }}
                          />
                          {j.service}
                        </td>
                        {(Object.keys(params) as (keyof typeof params)[]).map(
                          (k) => {
                            const [label, min, max] = params[k];
                            return (
                              <td key={k}>
                                <input
                                  type="number"
                                  min={min}
                                  max={max}
                                  aria-label={label + " #" + j.id}
                                  value={j[k] || (min === 0 ? 0 : "")}
                                  required
                                  onChange={(e) =>
                                    modify(j.id, {
                                      [k]: Number(e.target.value),
                                    })
                                  }
                                />
                              </td>
                            );
                          },
                        )}
                        <td>
                          <button
                            className="icon"
                            aria-label={"Удалить #" + j.id}
                            onClick={() =>
                              change({ jobs: jobs.filter((i) => i !== j) })
                            }
                          >
                            <Trash2 />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="caption">
                До 200 заявок. Приоритет от 1 до 5, где 5 — самый высокий. SLA
                задаётся от поступления до завершения. Изменения хранятся до
                перезагрузки страницы.
              </div>
            </section>
          </>
        )}
        {page === 2 && (
          <section className="card guide">
            <h2>Одна очередь, пять независимых прогонов</h2>
            <p>
              Все исполнители делят общий пул CPU и RAM. При поступлении или
              завершении работ планировщик выбирает доступные заявки по одной,
              пока хватает ресурсов. Запущенные работы не прерываются. При
              равенстве решают время поступления и ID.
            </p>
            {Object.entries(rules).map(([k, v]) => (
              <div key={k}>
                <b>{k}</b>
                <span>{v}</span>
              </div>
            ))}
            <h2>Как читать результат</h2>
            <p>
              На диаграмме каждая полоса — занятость одного исполнителя. Нажмите
              на блок заявки, чтобы сравнить её ожидание во всех прогонах.
              Кнопка воспроизведения показывает ход модельного времени.
            </p>
            <p>
              <b>F = Σ(pᵢ × wᵢ) / Σpᵢ → min.</b> Время ожидания wᵢ равно
              разности между стартом и приходом. Приоритет pᵢ определяет вклад
              заявки в общую оценку.
            </p>
            <p>
              P = (p − 1) / 4. Для W и T ожидание и прогноз делятся на
              соответствующие масштабы и ограничиваются единицей. R —
              максимальный прирост квадрата доли занятого ресурса по CPU и RAM.
              Веса регулируются в параметрах.
            </p>
            <p>
              Все данные синтетические. Разброс меняет фактическую длительность
              относительно прогноза одинаково для всех пяти алгоритмов.
              Измеренное время выбора в микросекундах зависит от нагрузки ПК.
            </p>
            <button className="btn blue" onClick={() => go(1)}>
              Перейти к очереди
              <ArrowRight />
            </button>
          </section>
        )}
        <footer>InfraFlow · Синтетические данные · SimPy</footer>
      </main>
      {modal && (
        <dialog
          ref={(el) => {
            if (el && !el.open) el.showModal();
          }}
          onCancel={() => open("")}
        >
          <form onSubmit={submit}>
            <div className="flex justify-between items-center">
              <h2>{modal}</h2>
              <button
                className="icon"
                type="button"
                aria-label="Закрыть"
                onClick={() => open("")}
              >
                <X />
              </button>
            </div>
            <div className="fields">
              {modal === "Параметры" ? (
                <>
                  {field("workers", "Исполнители", draft.workers, 1, 4)}
                  {field(
                    "variation",
                    "Разброс времени, ±%",
                    draft.variation,
                    0,
                    90,
                  )}
                  {(Object.keys(settings) as (keyof typeof settings)[]).map(
                    (k) =>
                      field(
                        k,
                        settings[k][0],
                        draft.settings[k],
                        settings[k][1],
                        settings[k][2],
                        settings[k][1] === 0 ? 0.01 : 1,
                      ),
                  )}
                </>
              ) : (
                <>
                  {field("count", "Заявки", 20, 1, 200)}
                  {field("interval", "Средний интервал, с", 10, 0, 120)}
                </>
              )}
              {field("seed", "Seed", draft.seed, 0, 999999)}
            </div>
            <p>
              {modal === "Параметры"
                ? "Веса α и γ влияют на Weighted и Combined. Параметры β, δ и порог ожидания действуют только на Combined."
                : "Генератор заменит текущую очередь. При интервале 0 все заявки поступают одновременно."}
            </p>
            <button className="btn blue w-full justify-center">
              {modal === "Параметры" ? "Применить" : "Создать очередь"}
            </button>
          </form>
        </dialog>
      )}
    </>
  );
}
function App() {
  const [scenario, setScenario] = useState<Scenario>();
  return scenario ? (
    <Lab scenario={scenario} back={() => setScenario(undefined)} />
  ) : (
    <Portal compare={setScenario} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
