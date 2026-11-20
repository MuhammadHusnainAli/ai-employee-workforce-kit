#!/usr/bin/env bash
# End to end through the containers (just up-all): pay, model requests and weekly reports.
#
#   1. a co-CEO, a head of sales on a yearly salary and an intern on an hourly one
#   2. salaries show as weekly figures in the org chart, with each person's model
#   3. the intern asks for claude-sonnet; the head of sales is the approver, the intern cannot
#      approve its own request, and the head's approval switches the intern's model
#   4. the person asks for the weekly reports; every active employee is reviewed and the
#      company's standing (payroll, model cost) is computed
#   5. the person lets the intern go: the intern is paused (then resumed, to leave things tidy)
#
# The model is local-mock, so cases and recommendations come back unreadable and are flagged as
# such (the parsing and citation checks are covered by core-python's tests).
#
# Run from the repo root:  just e2e
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as they are

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TENANT="0193a7c4-0000-7000-8000-00000000d3e0"
WEB="http://127.0.0.1:7000/api/v1"
RUN="$RANDOM$RANDOM"

host_path() { (cd "$1" && (pwd -W 2>/dev/null || pwd)); }
PY_PROTOS="$(host_path "$ROOT/microservices/core-python/contracts/proto")"

grpc() {  # grpc <method> <json>: the workforce module, as an employee
  docker run --rm --network wfk_default -v "$PY_PROTOS:/protos" fullstorydev/grpcurl:v1.9.3 \
    -plaintext -import-path /protos -proto wfk/workforce_service/v1/workforce.proto -d "$2" \
    core-python:7001 "wfk.workforce_service.v1.WorkforceService/$1"
}
as_employee() {
  echo "\"tenant\":{\"tenant_id\":\"$TENANT\",\"employee_id\":\"$1\",\"actor\":{\"kind\":\"ACTOR_KIND_EMPLOYEE\",\"id\":\"$1\"}}"
}
api() {  # api <method> <path> [json]: the public API as the person
  local args=(-s -X "$1" "$WEB$2" -H "x-wfk-actor: e2e" -H "content-type: application/json")
  [ "$1" = POST ] && args+=(-H "idempotency-key: e2e-$RUN-$RANDOM")
  [ $# -ge 3 ] && args+=(-d "$3")
  curl "${args[@]}"
}
field() { grep -o "\"$1\": *\"[^\"]*\"" | head -1 | sed 's/.*: *"\(.*\)"/\1/'; }
person_in_org() {  # person_in_org <id>: that person's object from GET /org
  api GET /org | grep -o "{\"id\":\"$1\"[^}]*}"
}
fail() { echo "FAIL: $*" >&2; exit 1; }
wait_for() {  # wait_for <what> <command...>: retry for up to 120 s
  local what="$1"; shift
  for _ in $(seq 1 120); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  fail "$what"
}

echo "1. a co-CEO, a head of sales and an intern, with salaries"
api POST /org/departments '{"id":"sales","name":"Sales"}' >/dev/null
CEO=$(api GET /org | grep -o '"id":"[^"]*","name":"[^"]*","title":"[^"]*","department_id":[^,]*,"manager_id":[^,]*,"is_co_ceo":true' \
  | field id || true)
if [ -z "$CEO" ]; then
  CEO="co-ceo"
  api POST /org/hires "{\"id\":\"$CEO\",\"name\":\"Cora\",\"title\":\"Co-CEO\",\"is_co_ceo\":true,\"role\":\"Runs the company for the CEO.\",\"model\":\"local-mock\"}" \
    | grep -q '"is_co_ceo":true' || fail "could not hire the co-CEO"
fi
HEAD="pay-head-$RUN"
INTERN="pay-intern-$RUN"
api POST /org/hires "{\"id\":\"$HEAD\",\"name\":\"Sam\",\"title\":\"Head of Sales\",\"department_id\":\"sales\",\"department_head\":true,\"manager_id\":\"$CEO\",\"role\":\"Leads sales.\",\"model\":\"local-mock\",\"salary_usd\":\"78000\",\"salary_period\":\"year\"}" \
  | grep -q '"weekly_salary_usd":"1500.00"' || fail "head of sales: no weekly salary"
api POST /org/hires "{\"id\":\"$INTERN\",\"name\":\"Ivy\",\"title\":\"Sales Intern\",\"department_id\":\"sales\",\"manager_id\":\"$HEAD\",\"role\":\"Qualifies leads.\",\"model\":\"claude-haiku\",\"salary_usd\":\"12.50\",\"salary_period\":\"hour\"}" \
  | grep -q '"weekly_salary_usd":"500.00"' || fail "intern: no weekly salary"
echo "   $HEAD at \$1500/wk, $INTERN at \$500/wk"

echo "2. the org chart shows weekly salaries and models"
person_in_org "$INTERN" | grep -q '"model":"claude-haiku"' || fail "intern model not in the chart"
person_in_org "$INTERN" | grep -q '"weekly_salary_usd":"500.00"' || fail "intern pay not in the chart"
api POST "/org/people/$INTERN/salary" '{"salary_usd":"lots","salary_period":"hour"}' \
  | grep -q '"invalid_argument"' || fail "a nonsense salary was accepted"
echo "   chart: $INTERN thinks with claude-haiku, paid \$500/wk"

echo "3. the intern asks for claude-sonnet; the head of sales decides"
REQ=$(grpc RequestModelChange "{$(as_employee "$INTERN"),\"idempotency_key\":{\"value\":\"e2e-model-$RUN\"},\"employee_id\":\"$INTERN\",\"model\":\"claude-sonnet\",\"reason\":\"Long contracts need a stronger model.\"}")
REQ_ID=$(echo "$REQ" | field requestId)
[ -n "$REQ_ID" ] || fail "no model request"
echo "$REQ" | grep -q "\"approverId\": \"$HEAD\"" || fail "the head of sales is not the approver"
if grpc DecideModelRequest "{$(as_employee "$INTERN"),\"request_id\":\"$REQ_ID\",\"approved\":true}" >/dev/null 2>&1; then
  fail "the intern approved its own request"
fi
api GET "/model-requests?employee=$INTERN&status=pending" | grep -q "\"id\":\"$REQ_ID\"" \
  || fail "the request is not listed as pending"
grpc DecideModelRequest "{$(as_employee "$HEAD"),\"request_id\":\"$REQ_ID\",\"approved\":true,\"note\":\"Contracts are hard.\"}" \
  | grep -q '"model": "claude-sonnet"' || fail "approval did not publish a sonnet version"
person_in_org "$INTERN" | grep -q '"model":"claude-sonnet"' || fail "the chart still shows the old model"
echo "   $HEAD approved: $INTERN now thinks with claude-sonnet"

echo "4. the person asks for the weekly reports"
REVIEW=$(api POST /reviews | field id)
[ -n "$REVIEW" ] || fail "no weekly review (is another one still running?)"
review_done() { api GET "/reviews/$REVIEW" | grep -q '"status":"done"'; }
wait_for "the weekly review never finished" review_done
R=$(api GET "/reviews/$REVIEW")
echo "$R" | grep -q "\"employee_id\":\"$INTERN\"" || fail "no report for the intern"
echo "$R" | grep -q "\"employee_id\":\"$HEAD\"" || fail "no report for the head of sales"
echo "$R" | grep -q '"payroll_usd":"[1-9]' || fail "no payroll in the standing"
echo "$R" | grep -o "{\"employee_id\":\"$INTERN\"[^{]*" | grep -q '"weekly_salary_usd":"500.00"' \
  || fail "the intern's report lacks its salary"
echo "   review $REVIEW: every active employee reported, payroll computed"

echo "5. the person lets the intern go"
api POST "/reviews/$REVIEW/reports/$INTERN/decide" '{"verdict":"let_go","note":"No deals."}' \
  | grep -q '"paused":true' || fail "let go did not pause"
person_in_org "$INTERN" | grep -q '"status":"paused"' || fail "the intern is not paused"
api POST "/employees/$INTERN/resume" '{}' >/dev/null
person_in_org "$INTERN" | grep -q '"status":"active"' || fail "could not resume the intern"
echo "   $INTERN paused by the verdict, then resumed"

echo "PASS: pay and weekly reports"
