#!/usr/bin/env bash
# End to end through the containers (just up-all): offboarding, deleting and model settings.
#
#   1. a team lead with two people under it, hired with no manager named: everyone but the co-CEO
#      reports to someone, so the lead goes under the co-CEO
#   2. the person offboards the lead: its people move up, and they hear about it (a message from
#      the person, delivered once through the collaboration inbox)
#   3. the offboarded lead leaves the chart, cannot be resumed, and its pop-up says so
#   4. the person deletes it for good
#   5. a model is added in Settings (Azure AI Foundry, a dummy key): the gateway stores the key
#      encrypted, the API never returns it, an employee may now ask for it, and it can be removed
#
# Run from the repo root:  just e2e
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as they are

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TENANT="0193a7c4-0000-7000-8000-00000000d3e0"
WEB="http://127.0.0.1:7000/api/v1"
RUN="$RANDOM$RANDOM"
SECRET="e2e-dummy-key-$RUN-WXYZ"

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
status_of() { curl -s -o /dev/null -w "%{http_code}" -X "$1" "$WEB$2" -H "x-wfk-actor: e2e" -H "content-type: application/json" ${3:+-d "$3"}; }
field() { grep -o "\"$1\": *\"[^\"]*\"" | head -1 | sed 's/.*: *"\(.*\)"/\1/'; }
person_in_org() { api GET /org | grep -o "{\"id\":\"$1\"[^}]*}"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
wait_for() {  # wait_for <what> <command...>: retry for up to 90 s
  local what="$1"; shift
  for _ in $(seq 1 90); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done
  fail "$what"
}

echo "1. a team lead and its people; no manager named means the co-CEO"
CEO=$(api GET /org | grep -o '"id":"[^"]*","name":"[^"]*","title":"[^"]*","department_id":[^,]*,"manager_id":[^,]*,"is_co_ceo":true' | field id || true)
[ -n "$CEO" ] || fail "no co-CEO (run organization.sh first)"
LEAD="lead-$RUN"; A="member-a-$RUN"; B="member-b-$RUN"
api POST /org/hires "{\"id\":\"$LEAD\",\"name\":\"Lee\",\"title\":\"Team Lead\",\"role\":\"Leads a team.\",\"model\":\"local-mock\"}" \
  | grep -q "\"manager_id\":\"$CEO\"" || fail "the lead is not under the co-CEO"
for M in "$A" "$B"; do
  api POST /org/hires "{\"id\":\"$M\",\"name\":\"Member\",\"title\":\"Analyst\",\"manager_id\":\"$LEAD\",\"role\":\"Works.\",\"model\":\"local-mock\"}" \
    | grep -q "\"manager_id\":\"$LEAD\"" || fail "$M not under the lead"
done
echo "   $LEAD under $CEO, with $A and $B"

echo "2. the person offboards the lead; the team moves up and hears about it"
OUT=$(api POST "/employees/$LEAD/offboard" '{"reason":"Moving to another company."}')
echo "$OUT" | grep -q '"status":"offboarded"' || fail "not offboarded: $OUT"
echo "$OUT" | grep -q "\"$A\"" || fail "$A not among those told"
echo "$OUT" | grep -q "\"$CEO\"" || fail "the co-CEO (the lead's lead) not told"
person_in_org "$A" | grep -q "\"manager_id\":\"$CEO\"" || fail "$A did not move to the co-CEO"
told() { api GET "/conversations?participant=$A" | grep -q "Lee (Team Lead) has left the company"; }
wait_for "$A was never told" told
api GET "/conversations?participant=$A" | grep -q "You now report to $CEO" || fail "$A not told who they report to now"
echo "   $A and $B now report to $CEO and got a message from the person"

echo "3. gone from the chart, cannot come back, the pop-up says so"
person_in_org "$LEAD" >/dev/null && fail "the offboarded lead is still in the chart"
[ "$(status_of POST "/employees/$LEAD/resume" '{}')" = 409 ] || fail "an offboarded employee was resumed"
api GET "/employees/$LEAD/profile" | grep -q '"status":"offboarded"' || fail "the pop-up does not say offboarded"
echo "   $LEAD: offboarded, resume refused"

echo "4. the person deletes the lead for good"
[ "$(status_of DELETE "/employees/$A")" = 409 ] || fail "deleted someone not offboarded"
[ "$(status_of DELETE "/employees/$LEAD")" = 200 ] || fail "delete failed"
[ "$(status_of GET "/employees/$LEAD")" = 404 ] || fail "the lead is still there"
echo "   $LEAD deleted"

echo "5. a model added in Settings"
NAME="foundry-$RUN"
ADDED=$(api POST /models "{\"name\":\"$NAME\",\"provider\":\"azure_ai_foundry\",\"provider_model\":\"gpt-4o\",\"api_base\":\"https://e2e-$RUN.services.ai.azure.com/models\",\"secret\":\"$SECRET\"}")
echo "$ADDED" | grep -q '"key_hint":"WXYZ"' || fail "model not added: $ADDED"
api GET /models | grep -q "\"name\":\"$NAME\"" || fail "the new model is not listed"
api GET /models | grep -q "$SECRET" && fail "the API returned the key"
curl -s http://127.0.0.1:7024/model/info -H "Authorization: Bearer sk-wfk-local" | grep -q "$SECRET" \
  && fail "the gateway returned the key"
docker exec wfk-postgres-1 psql -U wfk -d litellm_db -tAc 'SELECT litellm_params::text FROM "LiteLLM_ProxyModelTable"' \
  | grep -q "$SECRET" && fail "the key is stored in clear in the gateway's database"
docker exec wfk-postgres-1 psql -U wfk -d models_db -tAc 'SELECT * FROM models' | grep -q "$SECRET" \
  && fail "the key reached models_db"
api POST "/models/$NAME/test" | grep -q '"ok":false' || fail "a dummy key answered"
REQ=$(grpc RequestModelChange "{$(as_employee "$A"),\"idempotency_key\":{\"value\":\"e2e-mr-$RUN\"},\"employee_id\":\"$A\",\"model\":\"$NAME\",\"reason\":\"Needs the bigger model.\"}")
echo "$REQ" | grep -q "\"toModel\": \"$NAME\"" || fail "an employee could not ask for the new model: $REQ"
[ "$(status_of DELETE /models/claude-haiku)" = 409 ] || fail "a built-in model was removed"
[ "$(status_of DELETE "/models/$NAME")" = 200 ] || fail "could not remove the model"
api GET /models | grep -q "\"name\":\"$NAME\"" && fail "the removed model is still listed"
echo "   $NAME added (key encrypted in the gateway, never returned), asked for, removed"

api POST "/employees/$A/offboard" '{}' >/dev/null
api POST "/employees/$B/offboard" '{}' >/dev/null
api DELETE "/employees/$A" >/dev/null
api DELETE "/employees/$B" >/dev/null

echo "PASS: offboarding and model settings"
