import { useEffect, useState } from "react";
import { Download, Cpu } from "lucide-react";

type Snapshot = {
  distributed: boolean;
  counts: Record<string, number>;
  slots: {
    slot: number;
    online: boolean;
    age: number | null;
    request: number | null;
    cpu: number;
    ram: number;
  }[];
  cpu: number;
  ram: number;
  limit: number | null;
  policy: string | null;
};

export default function Monitor() {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    let timer: number;
    async function load() {
      try {
        const res = await fetch("/api/admin/monitor", {
          signal: abort.signal,
          cache: "no-store",
        });
        if (!res.ok) throw Error();
        const data = await res.json();
        if (!abort.signal.aborted) {
          setSnapshot(data);
          setFailed(false);
        }
      } catch {
        if (!abort.signal.aborted) setFailed(true);
      } finally {
        if (!abort.signal.aborted) timer = window.setTimeout(load, 2000);
      }
    }
    load();
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, []);
  return (
    <>
      <div className="heading">
        <div>
          <h1>Мониторинг очереди</h1>
          <p>Модельные резервы Mock · обновление каждые 2 с</p>
        </div>
        <a className="btn" href="/api/admin/assignments.csv" download>
          <Download />
          Назначения CSV
        </a>
      </div>
      {failed ? (
        <div className="alert red" role="alert">
          Нет доступа к данным. Проверяем подключение…
        </div>
      ) : !snapshot ? (
        <p>Загружаем состояние пула…</p>
      ) : (
        <>
          <section className="panel dispatch">
            <h2>
              <Cpu />
              {snapshot.distributed
                ? "Отдельные процессы"
                : "Потоки API"} · {snapshot.policy ?? "нет запуска"}
            </h2>
            <p>
              Зарезервировано {snapshot.cpu} / 8 vCPU · {snapshot.ram}{" "}
              {snapshot.limit ? "/ " + snapshot.limit : ""} ГиБ
            </p>
            <div className="grid gap-4 md:grid-cols-2 mt-4">
              {snapshot.slots.map((w) => (
                <article className="panel" key={w.slot}>
                  <h2>
                    W{w.slot}{" "}
                    <span className={"tag " + (w.online ? "good" : "FAILED")}>
                      {w.online ? "Доступен" : "Недоступен"}
                    </span>
                  </h2>
                  <p>
                    {w.request
                      ? "Заявка IF-" +
                        String(w.request).padStart(4, "0") +
                        " · " +
                        w.cpu +
                        " vCPU · " +
                        w.ram +
                        " ГиБ"
                      : "Нет резервов"}
                  </p>
                  {snapshot.distributed && (
                    <small>
                      {w.age === null
                        ? "Ожидание регистрации"
                        : "Последний сигнал " + w.age + " с назад"}
                    </small>
                  )}
                </article>
              ))}
            </div>
          </section>
          <section className="panel dispatch">
            <h2>Все заявки стенда</h2>
            <div className="flex flex-wrap gap-3">
              {Object.entries({
                PENDING_APPROVAL: "На согласовании",
                QUEUED: "В очереди",
                RUNNING: "В работе",
                COMPLETED: "Выполнены",
                FAILED: "Ошибки",
                CANCELLED: "Отменены",
                REJECTED: "Отклонены",
              }).map(([k, label]) => (
                <span className={"tag " + k} key={k}>
                  {label} · {snapshot.counts[k] ?? 0}
                </span>
              ))}
            </div>
          </section>
        </>
      )}
    </>
  );
}
