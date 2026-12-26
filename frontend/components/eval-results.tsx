import { allergenName, count, day } from "@/lib/format";
import type { EvalCase, EvalRun, EvalScore } from "@/lib/types";

const cost = (usd: number | null) => (usd === null ? "Unknown" : `$${usd.toFixed(2)}`);

function Figure({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="panel flex flex-col p-4">
      <dt className="text-soft">{label}</dt>
      <dd>
        <span className="block font-display text-3xl font-semibold tabular-nums">{value}</span>
        <span className="block text-base leading-tight text-soft">{note}</span>
      </dd>
    </div>
  );
}

function Numbers({ score }: { score: EvalScore }) {
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <Figure label="Passed" value={`${score.passed}/${score.runs}`} note="by our strict rules" />
      <Figure
        label="Violations"
        value={String(score.violations)}
        note="of diet, allergy, budget or consent"
      />
      <Figure
        label="Answer time"
        value={`${score.p50_seconds} s`}
        note={`median, 95% within ${score.p95_seconds}\u00a0s`}
      />
      <Figure label="Model cost" value={cost(score.usd)} note="for all requests, at list price" />
    </dl>
  );
}

function Groups({ scores }: { scores: EvalScore[] }) {
  return (
    <ul className="panel divide-y divide-line px-4">
      {scores.map((s) => (
        <li key={s.title} className="flex flex-wrap items-baseline gap-x-4 py-2.5">
          <span className="min-w-0 grow basis-64 font-semibold">{s.title}</span>
          <span className="text-soft tabular-nums">
            {s.passed}/{s.runs} passed, {count(s.violations, "violation")}, median {s.p50_seconds} s
          </span>
        </li>
      ))}
    </ul>
  );
}

function Case({ item }: { item: EvalCase }) {
  const who = [item.city, item.diet, ...item.allergens.map((a) => `no ${allergenName(a)}`)];
  return (
    <li className="flex gap-3 py-3">
      <svg
        viewBox="0 0 18 18"
        className={`mt-1 size-4.5 shrink-0 ${item.passed ? "text-leaf" : "text-alert"}`}
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        role="img"
        aria-label={item.passed ? "Passed" : "Failed"}
      >
        <path d={item.passed ? "M3 9l4 5 8-10" : "M4 4l10 10M14 4L4 14"} />
      </svg>
      <div className="min-w-0">
        <p className="wrap-anywhere">“{item.text}”</p>
        <p className="text-base text-soft">
          {who.join(", ")}. {item.seconds} s in total. Case {item.id}
        </p>
        {item.failed_checks.map((check) => (
          <p key={check} className="text-base text-alert">
            Failed: {check}
          </p>
        ))}
      </div>
    </li>
  );
}

/** One saved run: its numbers, then every case. */
export function EvalResults({ run }: { run: EvalRun }) {
  const failed = run.cases.filter((c) => !c.passed);
  const passed = run.cases.filter((c) => c.passed);
  return (
    <>
      <Numbers score={run.intents} />
      {run.intents.passed_dataset !== null && (
        <p>
          By the dataset&apos;s own expectations alone, {run.intents.passed_dataset} of{" "}
          {run.intents.runs} pass.
        </p>
      )}
      <Groups scores={[...run.groups, ...(run.extra ? [run.extra] : [])]} />
      <div>
        <h3 className="text-2xl">
          {failed.length ? count(failed.length, "failed request") : "No failed requests"}
        </h3>
        <ul className="divide-y divide-line">
          {failed.map((item) => (
            <Case key={item.id} item={item} />
          ))}
        </ul>
      </div>
      <details>
        <summary className="min-h-11 w-fit rounded-lg py-2 font-display text-2xl font-semibold">
          Show {count(passed.length, "passed request")}
        </summary>
        <ul className="divide-y divide-line">
          {passed.map((item) => (
            <Case key={item.id} item={item} />
          ))}
        </ul>
      </details>
      <div className="grid gap-1 text-base text-soft">
        {run.not_run.length > 0 && (
          <p className="wrap-anywhere">
            Not run, so neither passed nor failed: {run.not_run.join(", ")}.
          </p>
        )}
        <p className="wrap-anywhere">
          {run.model}, {day(run.started)}, commit {run.commit}. Read from evals/results/{run.file}
        </p>
      </div>
    </>
  );
}
