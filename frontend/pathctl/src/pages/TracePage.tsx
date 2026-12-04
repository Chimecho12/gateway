// 요청 추적(FR-PTH-03, NFR-USE-04). 인증 → 상태 → DLP → 확인서 → 송신(key_id, 릴레이) → 반입 판정 → 전달.
// 첫 화면(흐름도)에서 요청 한 건을 누르면 바로 여기로 오고, 판정 근거는 코드가 붙은 단계가 처음부터 열려 있다.
// 그래서 판정 근거까지는 많아야 세 번 고른다(메뉴 → 요청 → 단계). 원문은 없다.
import { useMemo, useState } from "react";
import { useToken } from "../../../shared/auth";
import { ErrorBanner, ExperimentBanner, experimentReasons } from "../../../shared/components/Banner";
import { CodeExplain, CodeList } from "../../../shared/components/CodeBadge";
import { DataTable } from "../../../shared/components/DataTable";
import { PageHead } from "../../../shared/components/Shell";
import { StageTrail, type TrailStep } from "../../../shared/components/StageTrail";
import { KeyValues, Loadable, Refresh } from "../../../shared/components/Status";
import { STAGE_NAMES, stageEvidence } from "../../../shared/components/VerdictEvidence";
import { describeError } from "../../../shared/api";
import { CLAIMS } from "../../../shared/claims";
import { RESULT_LABEL, toneOfResult } from "../../../shared/codes";
import { fmtMs, fmtTime, shortRef } from "../../../shared/format";
import { href, navigate } from "../../../shared/router";
import type { RequestList, TraceStep, TraceView, VerdictRecord } from "../../../shared/types/api";
import { useApi } from "../../../shared/useApi";

const HEX64 = /^[0-9a-f]{64}$/;

/** 화면에 보이는 단계 순서. egress_sent·egress_failed 는 '송신'에 묶는다. */
const DISPLAY: { key: string; name: string; stages: string[] }[] = [
  { key: "auth", name: "인증", stages: ["auth"] },
  { key: "posture", name: "단말 상태", stages: ["posture"] },
  { key: "format", name: "형식", stages: ["format"] },
  { key: "dlp", name: "DLP", stages: ["dlp"] },
  { key: "certificate", name: "확인서", stages: ["certificate"] },
  { key: "send", name: "송신", stages: ["send", "egress_sent", "egress_failed"] },
  { key: "import", name: "반입 판정", stages: ["import"] },
  { key: "deliver", name: "전달", stages: ["deliver"] },
];

export interface TraceRow extends TrailStep {
  steps: TraceStep[];
}

/** 텔레메트리 단계들을 화면 단계로 묶는다. 이벤트가 없는 단계는 '도달 안 함'이다. */
export function traceRows(steps: readonly TraceStep[]): TraceRow[] {
  return DISPLAY.map((d) => {
    const mine = steps.filter((s) => d.stages.includes(s.stage));
    const codes = [...new Set(mine.flatMap((s) => s.codes))];
    const result = mine.length === 0 ? "not_reached" : mine.some((s) => s.verdict === "block") ? "block" : (mine[mine.length - 1]?.verdict ?? "unknown");
    const extra: string[] = [];
    if (d.key === "send") {
      const s = mine.find((x) => x.key_id !== null || x.relay_id) ?? mine[0];
      if (s?.transport) extra.push(`경로 ${s.transport}`);
      if (s?.key_id !== null && s?.key_id !== undefined) extra.push(`key_id ${s.key_id}`);
      if (s?.relay_id) extra.push(`릴레이 ${s.relay_id}`);
      const resp = mine.find((x) => x.resp_kind)?.resp_kind;
      if (resp) extra.push(`응답 ${resp}`);
    }
    return { key: d.key, name: d.name, result, codes, extra, steps: mine };
  });
}

export function firstStage(rows: readonly TraceRow[]): string {
  return (
    rows.find((r) => r.codes.length > 0 || r.result === "block" || r.result === "hold" || r.result === "error")?.key ??
    [...rows].reverse().find((r) => r.result !== "not_reached")?.key ??
    "dlp"
  );
}

export function TraceList() {
  const state = useApi<RequestList>("/v1/pathmon/requests?limit=100", 5000);
  return (
    <>
      <PageHead
        title="요청 추적"
        lead={`요청을 고르면 단계별 결과·코드·통제 ID 와 판정 근거를 연다. ${CLAIMS.noRaw}`}
        right={<Refresh onClick={state.reload} updatedAt={state.updatedAt} loading={state.loading} />}
      />
      <Loadable state={state}>
        {(r) => (
          <div className="card">
            <DataTable
              rows={r.requests}
              rowKey={(q) => q.request_ref}
              onRowClick={(q) => navigate("trace", q.request_ref)}
              rowLabel={(q) => `요청 ${shortRef(q.request_ref)} 추적`}
              empty="pathmon 이 받은 요청이 아직 없다"
              columns={[
                { key: "t", header: "시각", render: (q) => fmtTime(q.ts) },
                { key: "r", header: "요청 참조값", render: (q) => <span className="mono">{shortRef(q.request_ref)}</span> },
                { key: "s", header: "마지막 단계", render: (q) => STAGE_NAMES[q.last_stage] ?? q.last_stage },
                { key: "v", header: "판정", render: (q) => <span className={`badge tone-${toneOfResult(q.verdict)}`}>{RESULT_LABEL[q.verdict] ?? q.verdict}</span> },
                { key: "c", header: "코드", render: (q) => <CodeList codes={q.codes} empty="-" /> },
                { key: "p", header: "경로", render: (q) => q.transport ?? "-" },
                { key: "d", header: "목적지", render: (q) => q.dest_id ?? "-" },
                { key: "pv", header: "정책 판", render: (q) => <span className="small mono">{q.policy_version ?? "-"}</span> },
              ]}
            />
          </div>
        )}
      </Loadable>
    </>
  );
}

function StepFacts({ row }: { row: TraceRow }) {
  if (row.steps.length === 0) return <p className="muted small">이 단계까지 오지 않았다(앞 단계에서 끝났거나 이 경로에 없는 단계).</p>;
  return (
    <>
      {row.steps.map((s, i) => (
        <KeyValues
          key={`${s.stage}-${i}`}
          items={[
            ["이벤트", `${STAGE_NAMES[s.stage] ?? s.stage} (${s.source})`],
            ["결과", RESULT_LABEL[s.verdict] ?? s.verdict],
            ["코드", <CodeList codes={s.codes} />],
            ["경로", s.transport ?? "-"],
            ["릴레이", s.relay_id ?? "-"],
            ["key_id", s.key_id ?? "-"],
            ["응답 종류", s.resp_kind ?? "-"],
            ["목적지", s.dest_id ?? "-"],
            ["정책 판", <span className="mono">{s.policy_version ?? "-"}</span>],
            ["지연", fmtMs(s.latency_ms)],
          ]}
        />
      ))}
    </>
  );
}

export function TraceDetail({ requestRef }: { requestRef: string }) {
  const valid = HEX64.test(requestRef);
  const token = useToken();
  const trace = useApi<TraceView>(valid ? `/v1/pathmon/requests/${requestRef}` : null);
  const record = useApi<VerdictRecord>(valid && token ? `/v1/verdicts/${requestRef}` : null);
  const rows = useMemo(() => traceRows(trace.data?.steps ?? []), [trace.data]);
  const [picked, setPicked] = useState<string | null>(null);
  const current = picked ?? firstStage(rows);
  const row = rows.find((r) => r.key === current);
  const sendStep = rows.find((r) => r.key === "send")?.steps[0];
  return (
    <>
      <PageHead title="요청 추적" lead={<a href={href("trace")}>요청 목록으로</a>} />
      {!valid ? <ErrorBanner message="요청 참조값은 64자리 16진수다." /> : null}
      {valid ? (
        <Loadable state={trace}>
          {(t) => (
            <>
              <ExperimentBanner
                reasons={experimentReasons({
                  path_mode: sendStep?.transport ?? null,
                  experimental: record.data?.experimental ?? sendStep?.transport === "ohttp-only",
                })}
              />
              <div className="card">
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="mono" title={t.request_ref}>
                    요청 {shortRef(t.request_ref, 16)}
                  </span>
                  <span className="small muted">이벤트 {t.steps.length}개</span>
                </div>
                <StageTrail label="요청 단계" steps={rows} selected={current} onSelect={setPicked} />
              </div>
              <div className="grid-2">
                <div className="card" data-testid="trace-evidence">
                  <h2>판정 근거: {row?.name ?? current}</h2>
                  {row ? <StepFacts row={row} /> : null}
                  {row && row.codes.length ? (
                    <>
                      <h3>코드 · 통제 ID</h3>
                      <CodeExplain codes={row.codes} />
                    </>
                  ) : null}
                </div>
                <div className="card">
                  <h2>판정 기록(control)</h2>
                  {!token ? (
                    <p className="small muted">판정 기록 상세(해시·규칙 ID·버전)는 관리망 control 에서 연 화면에서 관리자 토큰으로 본다.</p>
                  ) : record.error ? (
                    <p className="small muted">{describeError(record.error)}</p>
                  ) : record.data ? (
                    stageEvidence(record.data, current)
                  ) : (
                    <p className="muted">불러오는 중…</p>
                  )}
                </div>
              </div>
            </>
          )}
        </Loadable>
      ) : null}
    </>
  );
}
