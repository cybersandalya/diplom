export const services = {
  VM: {
    name: "Виртуальная машина",
    color: "#4677ea",
    estimate: 90,
    cpu: 4,
    ram: 6,
    sla: 180,
  },
  PostgreSQL: {
    name: "PostgreSQL",
    color: "#129e91",
    estimate: 30,
    cpu: 2,
    ram: 3,
    sla: 90,
  },
  Docker: {
    name: "Docker",
    color: "#8862d7",
    estimate: 45,
    cpu: 3,
    ram: 4,
    sla: 100,
  },
  Git: {
    name: "Git-репозиторий",
    color: "#de832c",
    estimate: 15,
    cpu: 1,
    ram: 1,
    sla: 75,
  },
  Linux: {
    name: "Linux",
    color: "#dc628a",
    estimate: 60,
    cpu: 2,
    ram: 2,
    sla: 120,
  },
};
export type Service = keyof typeof services;
export const keys = Object.keys(services) as Service[];
export function makeJob(
  id: number,
  service: Service,
  arrival = 0,
  priority = 3,
) {
  const { estimate, cpu, ram, sla } = services[service];
  return { id, service, arrival, priority, estimate, cpu, ram, sla };
}
export type Job = ReturnType<typeof makeJob>;
export const initial = {
  jobs: [
    makeJob(1, "VM", 0, 2),
    makeJob(2, "Linux", 0, 3),
    makeJob(3, "PostgreSQL", 0, 4),
    makeJob(4, "Git", 0, 2),
    makeJob(5, "Docker", 0, 5),
    makeJob(6, "VM", 10, 5),
    makeJob(7, "Docker", 15, 3),
    makeJob(8, "PostgreSQL", 20, 4),
    makeJob(9, "Linux", 28, 2),
    makeJob(10, "Git", 32, 3),
  ],
  settings: {
    cpu: 8,
    ram: 12,
    alpha: 1,
    beta: 1,
    gamma: 1,
    delta: 1,
    max_wait: 90,
    reference: 120,
  },
  workers: 2,
  variation: 0,
  seed: 42,
};
export type Scenario = typeof initial;
export type Block = {
  id: number;
  worker: number;
  start: number;
  end: number;
  wait: number;
  late: boolean;
};
export type Result = {
  name: string;
  metrics: Record<string, number>;
  schedule: Block[];
};
export const rules: Record<string, string> = {
  FIFO: "Самое раннее поступление среди доступных заявок.",
  SJF: "Минимальная прогнозируемая длительность работы.",
  Priority:
    "Максимальный приоритет от 1 до 5. При равенстве — порядок поступления.",
  Weighted:
    "Максимум αP − γT. Короткие срочные операции получают преимущество.",
  Combined:
    "Максимум αP + βW − γT − δR. Учитывает ожидание и прирост нагрузки. После порога ожидания первой идёт старейшая допустимая заявка.",
};
export const labels: Record<string, string> = {
  weighted: "Взвешенное ожидание, с",
  avg: "Среднее, с",
  median: "Медиана, с",
  p95: "P95, с",
  maximum: "Макс., с",
  violations: "Нарушения SLA",
  utilization: "Занятость, %",
  turnaround: "Обработка, с",
  throughput: "Заявок/мин",
  finish: "Финиш, с",
  decision_us: "Выбор, мкс",
};

export function generate(seed: number, count: number, interval: number) {
  let state = seed;
  const rand = () =>
    (state = (Math.imul(1664525, state) + 1013904223) >>> 0) / 4294967296;
  let t = 0;
  return Array.from({ length: count }, (_, i) => {
    if (i) t += Math.round(-Math.log(1 - rand()) * interval);
    return makeJob(
      i + 1,
      keys[Math.floor(rand() * keys.length)],
      t,
      1 + Math.floor(rand() * 5),
    );
  });
}
export async function compare(input: Scenario): Promise<Result[]> {
  const response = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!response.ok) {
    const data = await response.json();
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Проверьте границы числовых параметров очереди.",
    );
  }
  return response.json();
}
export function csv(results: Result[], input: Scenario) {
  const rows = [
    [
      "algorithm",
      ...Object.keys(labels),
      "id",
      "service",
      "arrival_s",
      "priority",
      "estimate_s",
      "cpu",
      "ram_gib",
      "sla_s",
      "worker",
      "start_s",
      "end_s",
      "wait_s",
      "late",
      "workers",
      "seed",
      "variation_pct",
      ...Object.keys(input.settings),
    ],
  ];
  results.forEach((r) =>
    r.schedule.forEach((b) => {
      const j = input.jobs.find((j) => j.id === b.id)!;
      rows.push(
        [
          r.name,
          ...Object.keys(labels).map((k) => r.metrics[k]),
          j.id,
          j.service,
          j.arrival,
          j.priority,
          j.estimate,
          j.cpu,
          j.ram,
          j.sla,
          b.worker,
          b.start,
          b.end,
          b.wait,
          b.late,
          input.workers,
          input.seed,
          input.variation,
          ...Object.values(input.settings),
        ].map(String),
      );
    }),
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\uFEFF" + rows.map((row) => row.join(";")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  a.download = "infraflow.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
