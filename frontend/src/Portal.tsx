import { useEffect, useState, type FormEvent } from "react";
import {
  Layers,
  LayoutGrid,
  Inbox,
  HardDrive,
  ClipboardCheck,
  ChartNoAxesCombined,
  LogOut,
  ArrowUpRight,
  ArrowLeft,
  ChevronRight,
  UserRound,
  Search,
  Clock3,
  Plus,
  RefreshCw,
  Check,
  Copy,
  Database,
  GitBranch,
  Box,
  Terminal,
  Server,
  ArrowRight,
  ShieldCheck,
  Play,
  Cpu,
} from "lucide-react";
import Monitor from "./Monitor";
import { initial, type Scenario, type Service } from "./model";

type Account = {
  email: string;
  id: number;
  role: "user" | "approver" | "admin";
};
type Tariff = {
  version: string;
  hourly_kopecks: number;
  cpu: number;
  ram_gib: number;
  disk_gib: number;
};
const rubles = (kopecks: number) =>
  (kopecks / 100).toLocaleString("ru-RU", {
    style: "currency",
    currency: "RUB",
  });
type Profile = {
  quote?: Tariff & { hours: number; total_kopecks: number };
  code: Service;
  title: string;
  options: string[];
  cpu: number;
  ram: number;
  estimate: number;
  sla: number;
  mode: string;
};
type PortalData = {
  tariff: Tariff;
  account: Account | null;
  dispatch: {
    batch: string;
    ids: number[];
    policy: string;
    ram: number;
  } | null;
  services: Profile[];
  priorities: Record<string, number>;
  database: string;
};
type Entry = {
  id: number;
  assignment?: {
    batch: string;
    slot: number;
    policy: string;
    ram_limit: number;
    position: number;
    started: string;
  };
  owner: number;
  email: string;
  profile: Profile & { priority: number };
  params: {
    project: string;
    name: string;
    environment: string;
    reason: string;
    option: string;
  };
  status: string;
  mode: string;
  created: string;
  queued: string | null;
  result?: {
    path?: string;
    message: string;
    tfvars?: Record<string, string | number>;
  };
  history: { status: string; note: string; actor: string; at: string }[];
};
const names: Record<string, string> = {
  CREATED: "Создана",
  QUEUED: "В очереди",
  PENDING_APPROVAL: "На согласовании",
  CANCELLED: "Отменена",
  REJECTED: "Отклонена",
  RUNNING: "Выполняется",
  COMPLETED: "Завершена",
  FAILED: "Ошибка",
};
const copy: Record<Service, string> = {
  VM: "Сервер из готового шаблона Ubuntu или Debian.",
  PostgreSQL: "Отдельная база данных для вашего проекта.",
  Docker: "Контейнер из разрешённого образа Nginx или Redis.",
  Git: "Пустой репозиторий с выбранной основной веткой.",
  Linux: "Среда разработки с Python или Node.js.",
};
const titles = [
  "Каталог услуг",
  "Мои заявки",
  "Мои ресурсы",
  "Согласование",
  "Новая заявка",
  "Карточка заявки",
  "Вход",
  "Регистрация",
  "Мониторинг",
];
const icons = [LayoutGrid, Inbox, HardDrive, ClipboardCheck];
const number = (n: number) => "IF-" + String(n).padStart(4, "0");
const when = (t: string) => new Date(t).toLocaleString("ru-RU");
const local = (s: Profile) => s.mode === "local_git";
const badge = (s: Profile, catalog = false) => (
  <span className={"tag " + (local(s) ? "good" : "")}>
    {local(s)
      ? "Локальный Git"
      : s.mode === "cloud_preview"
        ? "Cloud · расчёт"
        : catalog && s.code === "VM"
          ? "Mock / Cloud"
          : "Mock"}
  </span>
);
const status = (s: string) => <span className={"tag " + s}>{names[s]}</span>;
async function api(path: string, body?: object, key?: string) {
  const res = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-InfraFlow": "portal",
            ...(key ? { "Idempotency-Key": key } : {}),
          },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await res.json();
  if (!res.ok) throw Error(data.detail || "Ошибка запроса");
  return data;
}
function Artwork({ code }: { code: Service }) {
  const Icon = {
    VM: Server,
    PostgreSQL: Database,
    Docker: Box,
    Git: GitBranch,
    Linux: Terminal,
  }[code];
  return (
    <div className={"art " + code} aria-hidden="true">
      <div className="gridArt" />
      <div className="stamp">
        <Icon />
      </div>
      <svg
        className="iso"
        viewBox="0 0 160 110"
        fill="none"
        stroke="currentColor"
        strokeLinejoin="round"
        strokeWidth="1.7"
      >
        {code === "VM" &&
          [42, 22, 2].map((y) => (
            <g key={y} transform={"translate(0 " + y + ")"}>
              <path d="M25 25L80 2L134 25V41L80 64L25 41Z" fill="white" />
              <path d="M25 25L80 48L134 25M80 48V64" />
              <path
                d="M80 48L134 25V41L80 64Z"
                fill="currentColor"
                opacity=".23"
              />
              <path d="M32 36l14 6M51 44l4 2" strokeWidth="3" />
            </g>
          ))}
        {code === "PostgreSQL" &&
          [60, 36, 12].map((y) => (
            <g key={y} transform={"translate(0 " + y + ")"}>
              <path d="M40 11V34a40 12 0 0 0 80 0V11" fill="white" />
              <ellipse cx="80" cy="11" rx="40" ry="12" fill="white" />
              <ellipse
                cx="80"
                cy="11"
                rx="39"
                ry="11"
                fill="currentColor"
                opacity=".18"
              />
              <circle cx="55" cy="30" r="2" fill="currentColor" />
              <path d="M95 32l14 -4" />
            </g>
          ))}
        {code === "Docker" &&
          [
            [28, 47],
            [81, 47],
            [55, 6],
          ].map(([x, y]) => (
            <g key={x} transform={"translate(" + x + " " + y + ")"}>
              <path d="M0 13L25 0L50 13V41L25 54L0 41Z" fill="white" />
              <path d="M0 13L25 26L50 13M25 26V54" />
              <path
                d="M25 26L50 13V41L25 54Z"
                fill="currentColor"
                opacity=".25"
              />
              <path d="M6 22v15M12 25v15M18 28v15" />
            </g>
          ))}
        {code === "Git" && (
          <g>
            <rect
              x="45"
              y="20"
              width="70"
              height="70"
              rx="9"
              transform="rotate(45 80 55)"
              fill="white"
            />
            <path d="M65 23l32 32M80 39V75" strokeWidth="5" />
            {[
              [80, 39],
              [80, 75],
              [97, 55],
            ].map(([x, y]) => (
              <circle key={y} cx={x} cy={y} r={6} fill="currentColor" />
            ))}
          </g>
        )}
        {code === "Linux" && (
          <g transform="skewY(-9) translate(0 11)">
            <rect
              x="39"
              y="23"
              width="92"
              height="70"
              rx="7"
              fill="currentColor"
              opacity=".25"
            />
            <rect x="30" y="15" width="92" height="70" rx="7" fill="white" />
            <path d="M30 31H122M38 23h3m5 0h3m5 0h3" />
            <path d="M52 48l11 10-11 10m18 0h20" strokeWidth="4" />
          </g>
        )}
      </svg>
    </div>
  );
}

function DispatchPanel({
  active,
  own,
  busy,
  start,
  open,
}: {
  active: PortalData["dispatch"];
  own: Entry[];
  busy: boolean;
  start: (ids: number[], policy: string, ram: number) => void;
  open: (id: number) => void;
}) {
  const [policy, setPolicy] = useState("FIFO");
  const [ram, setRam] = useState(12);
  const pending = own.filter((o) => o.mode === "mock" && o.status === "QUEUED");
  const last = own
    .filter((o) => o.assignment)
    .sort((a, b) =>
      b.assignment!.started.localeCompare(a.assignment!.started),
    )[0]?.assignment;
  const batch = active?.batch ?? last?.batch;
  const picks = own
    .filter((o) => o.assignment && o.assignment.batch === batch)
    .sort((a, b) => a.assignment!.position - b.assignment!.position);
  if (!active && !pending.length && !last) return null;
  const running = picks.filter((o) => o.status === "RUNNING");
  const usage = (key: "ram" | "cpu") =>
    running.reduce((n, o) => n + o.profile[key], 0);
  const limit = active?.ram ?? ram;
  return (
    <section className="panel dispatch">
      <div className="dispatchHead">
        <div>
          <h2>
            <Cpu size={19} /> Фоновая очередь{" "}
            <span className="tag">Mock ×10</span>
          </h2>
          <small>
            {active
              ? active.policy +
                " · В работе " +
                running.length +
                " из 2 · " +
                usage("cpu") +
                "/8 vCPU · " +
                usage("ram") +
                "/" +
                limit +
                " ГиБ"
              : pending.length
                ? "Все ваши заявки Mock в очереди · 2 исполнителя · 8 vCPU"
                : "Последний запуск · " +
                  last?.policy +
                  " · " +
                  last?.ram_limit +
                  " ГиБ"}
          </small>
        </div>
        {!active && pending.length > 0 && (
          <div className="dispatchControls">
            <select
              aria-label="Алгоритм исполнения"
              value={policy}
              onChange={(e) => setPolicy(e.target.value)}
            >
              {["FIFO", "SJF", "Priority", "Weighted", "Combined"].map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <select
              aria-label="Общий лимит памяти"
              value={ram}
              onChange={(e) => setRam(Number(e.target.value))}
            >
              <option value={12}>12 ГиБ</option>
              <option value={6}>6 ГиБ</option>
            </select>
            <button
              className="btn blue"
              disabled={busy || pending.length > 50}
              onClick={() =>
                start(
                  pending.map((o) => o.id),
                  policy,
                  ram,
                )
              }
            >
              <Play size={15} />
              Запустить Mock ({pending.length})
            </button>
          </div>
        )}
      </div>
      {!active && pending.length > 50 && (
        <small>Один запуск рассчитан максимум на 50 заявок Mock.</small>
      )}
      {active && (
        <div className="slots">
          {[1, 2].map((n) => {
            const job = running.find((o) => o.assignment?.slot === n);
            return (
              <div key={n} className={job ? "working" : ""}>
                <b>W{n}</b>
                {job ? (
                  <button onClick={() => open(job.id)}>
                    {number(job.id)} · {job.params.name}
                    <small>
                      {job.profile.cpu} vCPU · {job.profile.ram} ГиБ ·{" "}
                      {job.profile.estimate / 10} с
                    </small>
                  </button>
                ) : (
                  <span>Свободен</span>
                )}
              </div>
            );
          })}
        </div>
      )}
      {picks.length > 0 && (
        <div className="picks">
          <span>Порядок запуска</span>
          {picks.map((o) => (
            <button
              key={o.id}
              className={"tag " + o.status}
              onClick={() => open(o.id)}
              title={o.params.name + " · " + names[o.status]}
            >
              {o.assignment!.position}. {number(o.id)} · W{o.assignment!.slot}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export default function Portal({
  compare,
}: {
  compare: (s: Scenario) => void;
}) {
  const [info, setInfo] = useState<PortalData>();
  const [orders, setOrders] = useState<Entry[]>([]);
  const [page, setPage] = useState(0);
  const [selected, select] = useState<Profile>();
  const [id, show] = useState(0);
  const [backPage, back] = useState(1);
  const [cloud, setCloud] = useState(false);
  const [hours, setHours] = useState("24");
  const [env, environment] = useState("DEV");
  const [search, query] = useState("");
  const [filter, filterBy] = useState("");
  const [key, rekey] = useState("");
  const [note, comment] = useState("");
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  const [copied, mark] = useState(false);
  const user = info?.account;
  const own = orders.filter((o) => o.owner === user?.id);
  const review = orders.filter(
    (o) => o.owner !== user?.id && o.status === "PENDING_APPROVAL",
  );
  const resources = own.filter((o) => o.result?.path);
  const queued = own
    .filter((o) => o.status === "QUEUED" && o.mode !== "cloud_preview")
    .sort((a, b) => a.queued!.localeCompare(b.queued!) || a.id - b.id);
  const entry = orders.find((o) => o.id === id);
  function go(p: number) {
    setPage(p);
    warn("");
    query("");
    filterBy("");
    comment("");
    mark(false);
    window.scrollTo(0, 0);
  }
  async function safe(fn: () => Promise<void>) {
    warn("");
    wait(true);
    try {
      await fn();
    } catch (e) {
      warn(
        e instanceof TypeError
          ? "Нет связи с порталом. Проверьте запуск API."
          : (e as Error).message,
      );
    } finally {
      wait(false);
    }
  }
  async function refresh() {
    const data: PortalData = await api("portal");
    setInfo(data);
    setOrders(data.account ? await api("orders") : []);
  }
  useEffect(() => {
    safe(refresh);
  }, []);
  const active = info?.dispatch ?? null;
  useEffect(() => {
    if (!active || busy) return;
    let disposed = false;
    let timer: number;
    async function poll() {
      try {
        const data: PortalData = await api("portal");
        const rows = data.account ? await api("orders") : [];
        if (!disposed) {
          setInfo(data);
          setOrders(rows);
          warn("");
          if (data.dispatch) timer = window.setTimeout(poll, 650);
        }
      } catch {
        if (!disposed) {
          warn("Не удалось обновить очередь. Повторяем подключение…");
          timer = window.setTimeout(poll, 2000);
        }
      }
    }
    timer = window.setTimeout(poll, 500);
    return () => {
      disposed = true;
      window.clearTimeout(timer);
    };
  }, [active?.batch, busy]);
  function openOrder(rid: number, from: number) {
    show(rid);
    back(from);
    go(5);
  }
  function start(s: Profile) {
    setCloud(false);
    setHours("24");
    select(s);
    environment("DEV");
    rekey(crypto.randomUUID());
    go(user ? 4 : 6);
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    safe(async () => {
      if (page === 4) {
        const res = await api(
          "orders",
          {
            ...data,
            service: selected!.code,
            ...(cloud
              ? { deployment_target: "cloud", hours: Number(hours) }
              : {}),
          },
          key,
        );
        await refresh();
        select(undefined);
        openOrder(res.id, 1);
      } else {
        await api("auth/" + (page === 6 ? "login" : "register"), data);
        await refresh();
        go(selected ? 4 : 0);
      }
    });
  }
  function act(action: string) {
    safe(async () => {
      await api("orders/" + id + "/" + action, { note });
      comment("");
      await refresh();
    });
  }
  function lab() {
    compare({
      ...initial,
      jobs: queued.map(({ id, profile: p }) => ({
        id,
        service: p.code,
        arrival: 0,
        priority: p.priority,
        estimate: p.estimate,
        cpu: p.cpu,
        ram: p.ram,
        sla: p.sla,
      })),
    });
  }
  const lists = [[], own, resources, review];
  const shown = (lists[page] || []).filter(
    (o) =>
      (!filter || o.status === filter) &&
      [o.params.name, o.params.project, o.profile.title, number(o.id), o.email]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const approval = ["STAGE", "PROD"].includes(env);
  const login = () => {
    select(undefined);
    go(6);
  };
  const nav = (p: number) => {
    select(undefined);
    go(p);
    if (user) safe(refresh);
  };
  return (
    <div className="portal">
      <aside>
        <div className="brand">
          <div>
            <Layers />
          </div>
          InfraFlow
        </div>
        <section>
          <small>Портал</small>
          {user?.role === "admin" && (
            <button onClick={() => nav(8)} className={page === 8 ? "on" : ""}>
              <Cpu />
              Мониторинг
            </button>
          )}
          {icons.map((Icon, i) =>
            i === 3 && (!user || user.role === "user") ? null : (
              <button
                key={i}
                onClick={() => nav(i)}
                className={
                  (page === 5 ? backPage : page === 4 ? 0 : page) === i
                    ? "on"
                    : ""
                }
              >
                <Icon />
                {titles[i]}
                {lists[i].length > 0 && <em>{lists[i].length}</em>}
              </button>
            ),
          )}
        </section>
        <section>
          <small>Исследование</small>
          <button onClick={() => compare(initial)}>
            <ChartNoAxesCombined />
            Планировщик <ArrowUpRight className="ml-auto" />
          </button>
        </section>
        <div className="asideEnd">
          <div className="flex items-center gap-2">
            <Database />
            {info?.database === "postgresql"
              ? "PostgreSQL"
              : info?.database === "sqlite"
                ? "SQLite"
                : "Подключение…"}
          </div>
          <span>Локальный стенд</span>
        </div>
      </aside>
      <div className="workspace">
        <div className="top">
          <div className="crumb">
            Самообслуживание
            <ChevronRight />
            <b>{titles[page]}</b>
          </div>
          {user ? (
            <div className="account">
              <div className="avatar">{user.email[0].toUpperCase()}</div>
              <div>
                <b>{user.email}</b>
                <small>
                  {
                    {
                      admin: "Администратор",
                      user: "Пользователь",
                      approver: "Согласующий",
                    }[user.role]
                  }
                </small>
              </div>
              <button
                title="Выйти"
                aria-label="Выйти"
                onClick={() =>
                  safe(async () => {
                    await api("auth/logout", {});
                    setOrders([]);
                    select(undefined);
                    go(0);
                    await refresh();
                  })
                }
              >
                <LogOut />
              </button>
            </div>
          ) : (
            <button className="btn small" onClick={login}>
              <UserRound />
              Войти
            </button>
          )}
        </div>
        <div className="surface" key={page}>
          {error && (
            <div className="alert red" role="alert">
              {error}{" "}
              <button className="link" onClick={() => safe(refresh)}>
                Обновить
              </button>
            </div>
          )}
          {page === 8 && user?.role === "admin" && <Monitor />}
          {page === 0 && (
            <>
              <div className="heading">
                <div>
                  <h1>Каталог услуг</h1>
                  <p>Выберите ресурс и задайте параметры для своего проекта.</p>
                </div>
                <label className="search">
                  <Search />
                  <input
                    placeholder="Найти услугу"
                    value={search}
                    onChange={(e) => query(e.target.value)}
                  />
                </label>
              </div>
              <div className="tiles">
                {info?.services
                  .filter((s) =>
                    (s.title + " " + s.code + " " + copy[s.code])
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )
                  .map((s) => (
                    <button
                      className="tile"
                      key={s.code}
                      onClick={() => start(s)}
                    >
                      <Artwork code={s.code} />
                      <div className="tileBody">
                        <h2>{s.title}</h2>
                        <p>
                          {s.code === "VM"
                            ? "Локальный Mock или расчёт Cloud для Terraform."
                            : copy[s.code]}
                        </p>
                        <div className="foot">
                          {badge(s, true)}
                          <span>
                            Заказать <ArrowRight />
                          </span>
                        </div>
                      </div>
                    </button>
                  ))}
              </div>
              {info && (
                <div className="helper">
                  <ShieldCheck />{" "}
                  {info.services.some(local)
                    ? "Git создаётся локально на сервере. Услуги с меткой Mock проходят проверку без выделения ресурсов."
                    : "Режим Mock. Заявки и решения сохраняются, инфраструктурные ресурсы не создаются."}
                </div>
              )}
            </>
          )}
          {(page === 6 || page === 7) && (
            <form onSubmit={submit} className="panel auth">
              <h1>{page === 6 ? "Вход в InfraFlow" : "Регистрация"}</h1>
              <p>
                {selected
                  ? "После входа откроется форма заказа «" +
                    selected.title +
                    "»."
                  : "Личный кабинет для управления заявками и ресурсами."}
              </p>
              <label>
                Электронная почта
                <input
                  type="email"
                  name="email"
                  autoComplete="email"
                  required
                />
              </label>
              <label>
                Пароль
                <input
                  type="password"
                  name="password"
                  autoComplete={
                    page === 6 ? "current-password" : "new-password"
                  }
                  minLength={10}
                  maxLength={128}
                  placeholder="От 10 символов"
                  required
                />
              </label>
              <button className="btn blue justify-center" disabled={busy}>
                {page === 6 ? "Войти" : "Зарегистрироваться"}
              </button>
              <button
                className="link"
                type="button"
                onClick={() => go(page === 6 ? 7 : 6)}
              >
                {page === 6 ? "Создать аккаунт" : "Уже есть аккаунт? Войти"}
              </button>
            </form>
          )}
          {page >= 1 && page <= 3 && (
            <>
              <div className="heading">
                <div>
                  <h1>{titles[page]}</h1>
                  <p>
                    {
                      [
                        "",
                        "От создания до результата — все ваши обращения.",
                        "Локальные репозитории после успешного выполнения.",
                        "Заявки других пользователей в STAGE и PROD.",
                      ][page]
                    }
                  </p>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  {user && (
                    <button
                      className="btn"
                      aria-label="Обновить список"
                      disabled={busy}
                      onClick={() => safe(refresh)}
                    >
                      <RefreshCw />
                    </button>
                  )}
                  {page === 1 && queued.length > 0 && (
                    <button
                      onClick={lab}
                      disabled={queued.length > 200}
                      className="btn"
                    >
                      <ChartNoAxesCombined />
                      Сравнить очередь ({queued.length})
                    </button>
                  )}
                  {page !== 3 && (
                    <button className="btn blue" onClick={() => nav(0)}>
                      <Plus />
                      Новая заявка
                    </button>
                  )}
                </div>
              </div>
              {!user ? (
                <div className="empty panel">
                  <UserRound />
                  Войдите, чтобы увидеть свои данные.
                  <button className="btn blue" onClick={login}>
                    Войти
                  </button>
                </div>
              ) : (
                <>
                  {page === 1 && (
                    <div className="stats">
                      {["", "PENDING_APPROVAL", "QUEUED", "COMPLETED"].map(
                        (s) => (
                          <button
                            key={s}
                            onClick={() => filterBy(s)}
                            className={filter === s ? "active" : ""}
                          >
                            <span>{names[s] || "Все заявки"}</span>
                            <b>
                              {own.filter((o) => !s || o.status === s).length}
                            </b>
                          </button>
                        ),
                      )}
                    </div>
                  )}
                  {page === 1 && (
                    <DispatchPanel
                      active={active}
                      own={own}
                      busy={busy}
                      open={(rid) => openOrder(rid, 1)}
                      start={(ids, policy, ram) =>
                        safe(async () => {
                          await api("dispatch", { ids, policy, ram });
                          await refresh();
                        })
                      }
                    />
                  )}
                  <div className="card">
                    <div className="tools">
                      <label className="search">
                        <Search />
                        <input
                          value={search}
                          onChange={(e) => query(e.target.value)}
                          placeholder="Номер, проект или имя"
                        />
                      </label>
                      {page === 1 && (
                        <select
                          aria-label="Статус"
                          value={filter}
                          onChange={(e) => filterBy(e.target.value)}
                        >
                          <option value="">Все статусы</option>
                          {Object.entries(names)
                            .filter(([k]) => k !== "CREATED")
                            .map(([k, v]) => (
                              <option key={k} value={k}>
                                {v}
                              </option>
                            ))}
                        </select>
                      )}
                    </div>
                    {shown.length === 0 ? (
                      <div className="empty">
                        <Inbox />
                        {search || filter
                          ? "Совпадений нет"
                          : page === 3
                            ? "Нет заявок на согласование"
                            : page === 2
                              ? "Нет выданных ресурсов"
                              : "Здесь появятся ваши заявки"}
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table>
                          <thead>
                            <tr>
                              {[
                                "Заявка",
                                "Услуга и проект",
                                "Среда",
                                "Статус",
                                "Создана",
                                "",
                              ].map((t) => (
                                <th key={t}>{t}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {shown.map((o) => (
                              <tr
                                key={o.id}
                                onClick={() => openOrder(o.id, page)}
                              >
                                <td>
                                  <button className="link">
                                    {number(o.id)}
                                  </button>
                                </td>
                                <td>
                                  <b>{o.params.name}</b>
                                  <small>
                                    {o.profile.code}
                                    {o.mode === "cloud_preview"
                                      ? " · Cloud"
                                      : ""}{" "}
                                    · {o.params.project}
                                  </small>
                                </td>
                                <td>{o.params.environment}</td>
                                <td>{status(o.status)}</td>
                                <td>{when(o.created)}</td>
                                <td>
                                  <ChevronRight />
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </>
              )}
            </>
          )}
          {page === 4 && selected && info && (
            <>
              <button className="back" onClick={() => nav(0)}>
                <ArrowLeft />
                Каталог услуг
              </button>
              <div className="heading">
                <h1>{selected.title}</h1>
                {cloud ? (
                  <span className="tag">Cloud · расчёт</span>
                ) : (
                  badge(selected)
                )}
              </div>
              <form className="orderGrid" onSubmit={submit}>
                <div className="panel formStack">
                  <h2>Параметры заявки</h2>
                  {selected.code === "VM" && (
                    <>
                      <label>
                        Размещение
                        <select
                          value={cloud ? "cloud" : "on_prem"}
                          onChange={(e) => setCloud(e.target.value === "cloud")}
                        >
                          <option value="on_prem">On-premise · Mock</option>
                          <option value="cloud">
                            Cloud · Terraform без провайдера
                          </option>
                        </select>
                      </label>
                      {cloud && (
                        <label>
                          Срок, часов
                          <input
                            type="number"
                            min={1}
                            max={744}
                            step={1}
                            required
                            value={hours}
                            onChange={(e) => setHours(e.target.value)}
                          />
                        </label>
                      )}
                    </>
                  )}
                  <label>
                    Название ресурса
                    <input
                      name="name"
                      required
                      pattern="[a-z][a-z0-9\-]{1,39}"
                      placeholder="crm-test-01"
                      title="От 2 до 40 строчных латинских букв, цифр или дефисов. Начните с буквы."
                    />
                  </label>
                  <label>
                    Проект
                    <input
                      name="project"
                      placeholder="Например, CRM"
                      minLength={2}
                      maxLength={64}
                      required
                    />
                  </label>
                  <label>
                    Окружение
                    <select
                      name="environment"
                      value={env}
                      onChange={(e) => environment(e.target.value)}
                    >
                      {Object.keys(info.priorities).map((k) => (
                        <option key={k}>{k}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    {
                      {
                        Git: "Основная ветка",
                        VM: "Операционная система",
                        PostgreSQL: "Версия СУБД",
                        Docker: "Образ",
                        Linux: "Профиль",
                      }[selected.code]
                    }
                    <select name="option">
                      {selected.options.map((o) => (
                        <option key={o}>{o}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Обоснование {approval ? "" : "(необязательно)"}
                    <textarea
                      name="reason"
                      placeholder="Для чего нужен ресурс?"
                      maxLength={500}
                      required={approval}
                      minLength={approval ? 5 : 0}
                    />
                  </label>
                </div>
                <div className="panel formStack">
                  <h2>Условия обработки</h2>
                  <dl>
                    {[
                      ["Приоритет", info.priorities[env] + " из 5"],
                      [
                        "Согласование",
                        approval ? "Требуется" : "Автоматически",
                      ],
                      ...(cloud
                        ? [
                            [
                              "Размер ВМ",
                              info.tariff.cpu +
                                " vCPU · " +
                                info.tariff.ram_gib +
                                " ГиБ · диск " +
                                info.tariff.disk_gib +
                                " ГиБ",
                            ],
                            [
                              "Учебный тариф",
                              rubles(info.tariff.hourly_kopecks) + " / ч",
                            ],
                            [
                              "Расчёт",
                              Number.isInteger(+hours) &&
                              +hours >= 1 &&
                              +hours <= 744
                                ? rubles(+hours * info.tariff.hourly_kopecks)
                                : "Укажите 1–744 ч",
                            ],
                          ]
                        : [
                            ["Прогноз", selected.estimate + " с"],
                            ["SLA", selected.sla + " с"],
                            [
                              "Профиль операции",
                              selected.cpu + " vCPU · " + selected.ram + " ГиБ",
                            ],
                          ]),
                    ].map(([k, v]) => (
                      <div key={k}>
                        <dt>{k}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                  <p>
                    {cloud
                      ? "В карточке заявки нажмите «Подготовить Terraform» и скачайте переменные. Учебная цена не связана с тарифами провайдера. Создания ВМ и списаний нет."
                      : local(selected)
                        ? "После постановки в очередь запустите создание репозитория из карточки."
                        : "В режиме Mock сохраняется заявка. Выделение ресурса имитируется."}{" "}
                    {!cloud && "Прогноз задан профилем услуги."}
                  </p>
                  <button className="btn blue justify-center" disabled={busy}>
                    Отправить заявку
                    <ArrowRight />
                  </button>
                </div>
              </form>
            </>
          )}
          {page === 5 && entry && (
            <>
              <button className="back" onClick={() => nav(backPage)}>
                <ArrowLeft />
                {titles[backPage]}
              </button>
              <div className="heading">
                <div>
                  <h1>
                    {number(entry.id)} · {entry.params.name}
                  </h1>
                  <p>
                    {entry.profile.title} · {entry.email}
                  </p>
                </div>
                <div className="flex gap-2 items-center">
                  {badge(entry.profile)}
                  {status(entry.status)}
                </div>
              </div>
              <div className="orderGrid">
                <div className="panel formStack">
                  <h2>Детали заявки</h2>
                  <dl>
                    {[
                      ["Проект", entry.params.project],
                      ["Окружение", entry.params.environment],
                      ["Конфигурация", entry.params.option],
                      ...(entry.profile.quote
                        ? [
                            ["Размещение", "Cloud · Terraform"],
                            [
                              "Размер ВМ",
                              entry.profile.quote.cpu +
                                " vCPU · " +
                                entry.profile.quote.ram_gib +
                                " ГиБ · диск " +
                                entry.profile.quote.disk_gib +
                                " ГиБ",
                            ],
                            [
                              "Учебная цена",
                              entry.profile.quote.hours +
                                " ч × " +
                                rubles(entry.profile.quote.hourly_kopecks) +
                                " = " +
                                rubles(entry.profile.quote.total_kopecks),
                            ],
                          ]
                        : []),
                      ["Приоритет", entry.profile.priority + " из 5"],
                      ...(entry.profile.quote
                        ? []
                        : [
                            [
                              "Прогноз / SLA",
                              entry.profile.estimate +
                                " с / " +
                                entry.profile.sla +
                                " с",
                            ],
                          ]),
                      ["Обоснование", entry.params.reason || "—"],
                    ].map(([k, v]) => (
                      <div key={k}>
                        <dt>{k}</dt>
                        <dd>{v}</dd>
                      </div>
                    ))}
                  </dl>
                  {entry.result && (
                    <div className="receipt">
                      <b>{entry.result.message}</b>
                      {entry.result.tfvars && (
                        <a
                          className="btn small"
                          download={"if-" + entry.id + ".tfvars.json"}
                          href={
                            "data:application/json;charset=utf-8," +
                            encodeURIComponent(
                              JSON.stringify(entry.result.tfvars, null, 2),
                            )
                          }
                        >
                          Скачать .tfvars.json
                        </a>
                      )}
                      {entry.result.path && (
                        <>
                          {entry.result.path.startsWith("./") && (
                            <small>
                              Путь относительно папки проекта на компьютере с
                              Docker.
                            </small>
                          )}
                          <code>{entry.result.path}</code>
                          <button
                            className="btn small"
                            onClick={() =>
                              safe(async () => {
                                await navigator.clipboard.writeText(
                                  entry.result!.path!,
                                );
                                mark(true);
                              })
                            }
                          >
                            {copied ? <Check /> : <Copy />}
                            {copied ? "Скопировано" : "Копировать адрес"}
                          </button>
                        </>
                      )}
                    </div>
                  )}
                  {entry.owner === user?.id &&
                    ["QUEUED", "PENDING_APPROVAL"].includes(entry.status) && (
                      <div className="flex flex-wrap gap-3">
                        {entry.status === "QUEUED" &&
                          !active?.ids.includes(entry.id) && (
                            <button
                              className="btn blue"
                              disabled={busy}
                              onClick={() => act("execute")}
                            >
                              {entry.mode === "cloud_preview"
                                ? "Подготовить Terraform"
                                : local(entry.profile)
                                  ? "Создать репозиторий"
                                  : "Выполнить в Mock"}
                            </button>
                          )}
                        <button
                          className="btn"
                          disabled={busy}
                          onClick={() => {
                            if (
                              confirm(
                                "Отменить заявку " + number(entry.id) + "?",
                              )
                            )
                              act("cancel");
                          }}
                        >
                          Отменить заявку
                        </button>
                      </div>
                    )}
                  {entry.owner !== user?.id &&
                    entry.status === "PENDING_APPROVAL" && (
                      <>
                        <label>
                          Комментарий к решению
                          <textarea
                            maxLength={500}
                            value={note}
                            onChange={(e) => comment(e.target.value)}
                            placeholder="Для отказа укажите причину"
                          />
                        </label>
                        <div className="flex gap-2">
                          <button
                            className="btn blue"
                            disabled={busy}
                            onClick={() => act("approve")}
                          >
                            Согласовать
                          </button>
                          <button
                            className="btn"
                            disabled={busy || !note.trim()}
                            onClick={() => act("reject")}
                          >
                            Отклонить
                          </button>
                        </div>
                      </>
                    )}
                </div>
                <div className="panel formStack">
                  <div className="flex items-center justify-between">
                    <h2>
                      <Clock3 />
                      История
                    </h2>
                    <button
                      className="icon"
                      title="Обновить"
                      disabled={busy}
                      onClick={() => safe(refresh)}
                    >
                      <RefreshCw />
                    </button>
                  </div>
                  {entry.history.map((h, i) => (
                    <div className="event" key={i}>
                      <b>{names[h.status]}</b>
                      <small>
                        {when(h.at)} · {h.actor}
                      </small>
                      {h.note && <p>{h.note}</p>}
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
