import datetime

from google.protobuf import timestamp_pb2 as _timestamp_pb2
from wfk.common.v1 import common_pb2 as _common_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ConversationKind(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    CONVERSATION_KIND_UNSPECIFIED: _ClassVar[ConversationKind]
    CONVERSATION_KIND_DIRECT: _ClassVar[ConversationKind]
    CONVERSATION_KIND_CALL: _ClassVar[ConversationKind]
    CONVERSATION_KIND_STANDUP: _ClassVar[ConversationKind]
CONVERSATION_KIND_UNSPECIFIED: ConversationKind
CONVERSATION_KIND_DIRECT: ConversationKind
CONVERSATION_KIND_CALL: ConversationKind
CONVERSATION_KIND_STANDUP: ConversationKind

class Participant(_message.Message):
    __slots__ = ("id", "kind")
    ID_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    id: str
    kind: str
    def __init__(self, id: _Optional[str] = ..., kind: _Optional[str] = ...) -> None: ...

class Message(_message.Message):
    __slots__ = ("conversation_id", "seq", "message_id", "author", "author_kind", "kind", "text", "created_at")
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    SEQ_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_ID_FIELD_NUMBER: _ClassVar[int]
    AUTHOR_FIELD_NUMBER: _ClassVar[int]
    AUTHOR_KIND_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    CREATED_AT_FIELD_NUMBER: _ClassVar[int]
    conversation_id: str
    seq: int
    message_id: str
    author: str
    author_kind: str
    kind: str
    text: str
    created_at: _timestamp_pb2.Timestamp
    def __init__(self, conversation_id: _Optional[str] = ..., seq: _Optional[int] = ..., message_id: _Optional[str] = ..., author: _Optional[str] = ..., author_kind: _Optional[str] = ..., kind: _Optional[str] = ..., text: _Optional[str] = ..., created_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class Conversation(_message.Message):
    __slots__ = ("conversation_id", "kind", "topic", "status", "started_by", "participants", "turns", "max_turns", "last_seq", "last_message", "created_at", "updated_at")
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    STARTED_BY_FIELD_NUMBER: _ClassVar[int]
    PARTICIPANTS_FIELD_NUMBER: _ClassVar[int]
    TURNS_FIELD_NUMBER: _ClassVar[int]
    MAX_TURNS_FIELD_NUMBER: _ClassVar[int]
    LAST_SEQ_FIELD_NUMBER: _ClassVar[int]
    LAST_MESSAGE_FIELD_NUMBER: _ClassVar[int]
    CREATED_AT_FIELD_NUMBER: _ClassVar[int]
    UPDATED_AT_FIELD_NUMBER: _ClassVar[int]
    conversation_id: str
    kind: ConversationKind
    topic: str
    status: str
    started_by: str
    participants: _containers.RepeatedCompositeFieldContainer[Participant]
    turns: int
    max_turns: int
    last_seq: int
    last_message: Message
    created_at: _timestamp_pb2.Timestamp
    updated_at: _timestamp_pb2.Timestamp
    def __init__(self, conversation_id: _Optional[str] = ..., kind: _Optional[_Union[ConversationKind, str]] = ..., topic: _Optional[str] = ..., status: _Optional[str] = ..., started_by: _Optional[str] = ..., participants: _Optional[_Iterable[_Union[Participant, _Mapping]]] = ..., turns: _Optional[int] = ..., max_turns: _Optional[int] = ..., last_seq: _Optional[int] = ..., last_message: _Optional[_Union[Message, _Mapping]] = ..., created_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., updated_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class SendMessageRequest(_message.Message):
    __slots__ = ("tenant", "idempotency_key", "to", "text")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    TO_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    idempotency_key: _common_pb2.IdempotencyKey
    to: str
    text: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., idempotency_key: _Optional[_Union[_common_pb2.IdempotencyKey, _Mapping]] = ..., to: _Optional[str] = ..., text: _Optional[str] = ...) -> None: ...

class SendMessageResponse(_message.Message):
    __slots__ = ("message",)
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    message: Message
    def __init__(self, message: _Optional[_Union[Message, _Mapping]] = ...) -> None: ...

class PostMessageRequest(_message.Message):
    __slots__ = ("tenant", "idempotency_key", "conversation_id", "text")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    TEXT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    idempotency_key: _common_pb2.IdempotencyKey
    conversation_id: str
    text: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., idempotency_key: _Optional[_Union[_common_pb2.IdempotencyKey, _Mapping]] = ..., conversation_id: _Optional[str] = ..., text: _Optional[str] = ...) -> None: ...

class PostMessageResponse(_message.Message):
    __slots__ = ("message",)
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    message: Message
    def __init__(self, message: _Optional[_Union[Message, _Mapping]] = ...) -> None: ...

class ListConversationsRequest(_message.Message):
    __slots__ = ("tenant", "participant", "kind", "limit")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    PARTICIPANT_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    participant: str
    kind: ConversationKind
    limit: int
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., participant: _Optional[str] = ..., kind: _Optional[_Union[ConversationKind, str]] = ..., limit: _Optional[int] = ...) -> None: ...

class ListConversationsResponse(_message.Message):
    __slots__ = ("conversations",)
    CONVERSATIONS_FIELD_NUMBER: _ClassVar[int]
    conversations: _containers.RepeatedCompositeFieldContainer[Conversation]
    def __init__(self, conversations: _Optional[_Iterable[_Union[Conversation, _Mapping]]] = ...) -> None: ...

class GetConversationRequest(_message.Message):
    __slots__ = ("tenant", "conversation_id", "after_seq", "limit")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    AFTER_SEQ_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    conversation_id: str
    after_seq: int
    limit: int
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., conversation_id: _Optional[str] = ..., after_seq: _Optional[int] = ..., limit: _Optional[int] = ...) -> None: ...

class GetConversationResponse(_message.Message):
    __slots__ = ("conversation", "messages")
    CONVERSATION_FIELD_NUMBER: _ClassVar[int]
    MESSAGES_FIELD_NUMBER: _ClassVar[int]
    conversation: Conversation
    messages: _containers.RepeatedCompositeFieldContainer[Message]
    def __init__(self, conversation: _Optional[_Union[Conversation, _Mapping]] = ..., messages: _Optional[_Iterable[_Union[Message, _Mapping]]] = ...) -> None: ...

class ReadInboxRequest(_message.Message):
    __slots__ = ("tenant",)
    TENANT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ...) -> None: ...

class ReadInboxResponse(_message.Message):
    __slots__ = ("messages",)
    MESSAGES_FIELD_NUMBER: _ClassVar[int]
    messages: _containers.RepeatedCompositeFieldContainer[Message]
    def __init__(self, messages: _Optional[_Iterable[_Union[Message, _Mapping]]] = ...) -> None: ...

class AskColleagueRequest(_message.Message):
    __slots__ = ("tenant", "idempotency_key", "colleague", "question", "conversation_id", "topic")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    COLLEAGUE_FIELD_NUMBER: _ClassVar[int]
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    TOPIC_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    idempotency_key: _common_pb2.IdempotencyKey
    colleague: str
    question: str
    conversation_id: str
    topic: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., idempotency_key: _Optional[_Union[_common_pb2.IdempotencyKey, _Mapping]] = ..., colleague: _Optional[str] = ..., question: _Optional[str] = ..., conversation_id: _Optional[str] = ..., topic: _Optional[str] = ...) -> None: ...

class AskColleagueResponse(_message.Message):
    __slots__ = ("conversation_id", "answer", "turns_left")
    CONVERSATION_ID_FIELD_NUMBER: _ClassVar[int]
    ANSWER_FIELD_NUMBER: _ClassVar[int]
    TURNS_LEFT_FIELD_NUMBER: _ClassVar[int]
    conversation_id: str
    answer: str
    turns_left: int
    def __init__(self, conversation_id: _Optional[str] = ..., answer: _Optional[str] = ..., turns_left: _Optional[int] = ...) -> None: ...

class StandupReport(_message.Message):
    __slots__ = ("employee_id", "title", "done", "next", "blockers", "idle")
    EMPLOYEE_ID_FIELD_NUMBER: _ClassVar[int]
    TITLE_FIELD_NUMBER: _ClassVar[int]
    DONE_FIELD_NUMBER: _ClassVar[int]
    NEXT_FIELD_NUMBER: _ClassVar[int]
    BLOCKERS_FIELD_NUMBER: _ClassVar[int]
    IDLE_FIELD_NUMBER: _ClassVar[int]
    employee_id: str
    title: str
    done: str
    next: str
    blockers: str
    idle: bool
    def __init__(self, employee_id: _Optional[str] = ..., title: _Optional[str] = ..., done: _Optional[str] = ..., next: _Optional[str] = ..., blockers: _Optional[str] = ..., idle: _Optional[bool] = ...) -> None: ...

class NextStep(_message.Message):
    __slots__ = ("owner", "action", "task_id")
    OWNER_FIELD_NUMBER: _ClassVar[int]
    ACTION_FIELD_NUMBER: _ClassVar[int]
    TASK_ID_FIELD_NUMBER: _ClassVar[int]
    owner: str
    action: str
    task_id: str
    def __init__(self, owner: _Optional[str] = ..., action: _Optional[str] = ..., task_id: _Optional[str] = ...) -> None: ...

class Standup(_message.Message):
    __slots__ = ("standup_id", "department_id", "status", "led_by", "started_by", "discussion_s", "assign_next_steps", "reports", "where_we_are", "where_we_go", "next_steps", "risks", "error", "created_at", "finished_at")
    STANDUP_ID_FIELD_NUMBER: _ClassVar[int]
    DEPARTMENT_ID_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    LED_BY_FIELD_NUMBER: _ClassVar[int]
    STARTED_BY_FIELD_NUMBER: _ClassVar[int]
    DISCUSSION_S_FIELD_NUMBER: _ClassVar[int]
    ASSIGN_NEXT_STEPS_FIELD_NUMBER: _ClassVar[int]
    REPORTS_FIELD_NUMBER: _ClassVar[int]
    WHERE_WE_ARE_FIELD_NUMBER: _ClassVar[int]
    WHERE_WE_GO_FIELD_NUMBER: _ClassVar[int]
    NEXT_STEPS_FIELD_NUMBER: _ClassVar[int]
    RISKS_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    CREATED_AT_FIELD_NUMBER: _ClassVar[int]
    FINISHED_AT_FIELD_NUMBER: _ClassVar[int]
    standup_id: str
    department_id: str
    status: str
    led_by: str
    started_by: str
    discussion_s: int
    assign_next_steps: bool
    reports: _containers.RepeatedCompositeFieldContainer[StandupReport]
    where_we_are: str
    where_we_go: str
    next_steps: _containers.RepeatedCompositeFieldContainer[NextStep]
    risks: _containers.RepeatedScalarFieldContainer[str]
    error: str
    created_at: _timestamp_pb2.Timestamp
    finished_at: _timestamp_pb2.Timestamp
    def __init__(self, standup_id: _Optional[str] = ..., department_id: _Optional[str] = ..., status: _Optional[str] = ..., led_by: _Optional[str] = ..., started_by: _Optional[str] = ..., discussion_s: _Optional[int] = ..., assign_next_steps: _Optional[bool] = ..., reports: _Optional[_Iterable[_Union[StandupReport, _Mapping]]] = ..., where_we_are: _Optional[str] = ..., where_we_go: _Optional[str] = ..., next_steps: _Optional[_Iterable[_Union[NextStep, _Mapping]]] = ..., risks: _Optional[_Iterable[str]] = ..., error: _Optional[str] = ..., created_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., finished_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class StartStandupRequest(_message.Message):
    __slots__ = ("tenant", "idempotency_key", "department_id", "discussion_s", "assign_next_steps")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    DEPARTMENT_ID_FIELD_NUMBER: _ClassVar[int]
    DISCUSSION_S_FIELD_NUMBER: _ClassVar[int]
    ASSIGN_NEXT_STEPS_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    idempotency_key: _common_pb2.IdempotencyKey
    department_id: str
    discussion_s: int
    assign_next_steps: bool
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., idempotency_key: _Optional[_Union[_common_pb2.IdempotencyKey, _Mapping]] = ..., department_id: _Optional[str] = ..., discussion_s: _Optional[int] = ..., assign_next_steps: _Optional[bool] = ...) -> None: ...

class StartStandupResponse(_message.Message):
    __slots__ = ("standup",)
    STANDUP_FIELD_NUMBER: _ClassVar[int]
    standup: Standup
    def __init__(self, standup: _Optional[_Union[Standup, _Mapping]] = ...) -> None: ...

class GetStandupRequest(_message.Message):
    __slots__ = ("tenant", "standup_id")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    STANDUP_ID_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    standup_id: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., standup_id: _Optional[str] = ...) -> None: ...

class GetStandupResponse(_message.Message):
    __slots__ = ("standup",)
    STANDUP_FIELD_NUMBER: _ClassVar[int]
    standup: Standup
    def __init__(self, standup: _Optional[_Union[Standup, _Mapping]] = ...) -> None: ...

class ListStandupsRequest(_message.Message):
    __slots__ = ("tenant", "limit")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    limit: int
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., limit: _Optional[int] = ...) -> None: ...

class ListStandupsResponse(_message.Message):
    __slots__ = ("standups",)
    STANDUPS_FIELD_NUMBER: _ClassVar[int]
    standups: _containers.RepeatedCompositeFieldContainer[Standup]
    def __init__(self, standups: _Optional[_Iterable[_Union[Standup, _Mapping]]] = ...) -> None: ...

class EndStandupDiscussionRequest(_message.Message):
    __slots__ = ("tenant", "standup_id")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    STANDUP_ID_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    standup_id: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., standup_id: _Optional[str] = ...) -> None: ...

class EndStandupDiscussionResponse(_message.Message):
    __slots__ = ("standup",)
    STANDUP_FIELD_NUMBER: _ClassVar[int]
    standup: Standup
    def __init__(self, standup: _Optional[_Union[Standup, _Mapping]] = ...) -> None: ...

class Standing(_message.Message):
    __slots__ = ("payroll_usd", "model_cost_usd", "people", "unpaid", "idle", "recommended", "where_we_stand", "strong", "concerns", "by")
    class RecommendedEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: int
        def __init__(self, key: _Optional[str] = ..., value: _Optional[int] = ...) -> None: ...
    PAYROLL_USD_FIELD_NUMBER: _ClassVar[int]
    MODEL_COST_USD_FIELD_NUMBER: _ClassVar[int]
    PEOPLE_FIELD_NUMBER: _ClassVar[int]
    UNPAID_FIELD_NUMBER: _ClassVar[int]
    IDLE_FIELD_NUMBER: _ClassVar[int]
    RECOMMENDED_FIELD_NUMBER: _ClassVar[int]
    WHERE_WE_STAND_FIELD_NUMBER: _ClassVar[int]
    STRONG_FIELD_NUMBER: _ClassVar[int]
    CONCERNS_FIELD_NUMBER: _ClassVar[int]
    BY_FIELD_NUMBER: _ClassVar[int]
    payroll_usd: str
    model_cost_usd: str
    people: int
    unpaid: int
    idle: int
    recommended: _containers.ScalarMap[str, int]
    where_we_stand: str
    strong: _containers.RepeatedScalarFieldContainer[str]
    concerns: _containers.RepeatedScalarFieldContainer[str]
    by: str
    def __init__(self, payroll_usd: _Optional[str] = ..., model_cost_usd: _Optional[str] = ..., people: _Optional[int] = ..., unpaid: _Optional[int] = ..., idle: _Optional[int] = ..., recommended: _Optional[_Mapping[str, int]] = ..., where_we_stand: _Optional[str] = ..., strong: _Optional[_Iterable[str]] = ..., concerns: _Optional[_Iterable[str]] = ..., by: _Optional[str] = ...) -> None: ...

class WeeklyReview(_message.Message):
    __slots__ = ("review_id", "week_start", "week_end", "status", "started_by", "people", "standing", "error", "created_at", "finished_at")
    REVIEW_ID_FIELD_NUMBER: _ClassVar[int]
    WEEK_START_FIELD_NUMBER: _ClassVar[int]
    WEEK_END_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    STARTED_BY_FIELD_NUMBER: _ClassVar[int]
    PEOPLE_FIELD_NUMBER: _ClassVar[int]
    STANDING_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    CREATED_AT_FIELD_NUMBER: _ClassVar[int]
    FINISHED_AT_FIELD_NUMBER: _ClassVar[int]
    review_id: str
    week_start: _timestamp_pb2.Timestamp
    week_end: _timestamp_pb2.Timestamp
    status: str
    started_by: str
    people: int
    standing: Standing
    error: str
    created_at: _timestamp_pb2.Timestamp
    finished_at: _timestamp_pb2.Timestamp
    def __init__(self, review_id: _Optional[str] = ..., week_start: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., week_end: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., status: _Optional[str] = ..., started_by: _Optional[str] = ..., people: _Optional[int] = ..., standing: _Optional[_Union[Standing, _Mapping]] = ..., error: _Optional[str] = ..., created_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., finished_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class WorkItem(_message.Message):
    __slots__ = ("task_id", "title", "status", "output")
    TASK_ID_FIELD_NUMBER: _ClassVar[int]
    TITLE_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    OUTPUT_FIELD_NUMBER: _ClassVar[int]
    task_id: str
    title: str
    status: str
    output: str
    def __init__(self, task_id: _Optional[str] = ..., title: _Optional[str] = ..., status: _Optional[str] = ..., output: _Optional[str] = ...) -> None: ...

class Highlight(_message.Message):
    __slots__ = ("task_id", "worth")
    TASK_ID_FIELD_NUMBER: _ClassVar[int]
    WORTH_FIELD_NUMBER: _ClassVar[int]
    task_id: str
    worth: str
    def __init__(self, task_id: _Optional[str] = ..., worth: _Optional[str] = ...) -> None: ...

class WeeklyReport(_message.Message):
    __slots__ = ("review_id", "employee_id", "name", "title", "department_id", "manager_id", "is_co_ceo", "model", "weekly_salary_usd", "finished", "failed", "open", "runs", "completed_runs", "failed_runs", "tokens", "model_cost_usd", "run_hours", "capped", "idle", "case_summary", "highlights", "justified", "why", "struck", "case_fallback", "recommended_by", "recommendation", "recommendation_reason", "recommendation_automatic", "verdict", "verdict_note", "decided_by", "decided_at")
    REVIEW_ID_FIELD_NUMBER: _ClassVar[int]
    EMPLOYEE_ID_FIELD_NUMBER: _ClassVar[int]
    NAME_FIELD_NUMBER: _ClassVar[int]
    TITLE_FIELD_NUMBER: _ClassVar[int]
    DEPARTMENT_ID_FIELD_NUMBER: _ClassVar[int]
    MANAGER_ID_FIELD_NUMBER: _ClassVar[int]
    IS_CO_CEO_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    WEEKLY_SALARY_USD_FIELD_NUMBER: _ClassVar[int]
    FINISHED_FIELD_NUMBER: _ClassVar[int]
    FAILED_FIELD_NUMBER: _ClassVar[int]
    OPEN_FIELD_NUMBER: _ClassVar[int]
    RUNS_FIELD_NUMBER: _ClassVar[int]
    COMPLETED_RUNS_FIELD_NUMBER: _ClassVar[int]
    FAILED_RUNS_FIELD_NUMBER: _ClassVar[int]
    TOKENS_FIELD_NUMBER: _ClassVar[int]
    MODEL_COST_USD_FIELD_NUMBER: _ClassVar[int]
    RUN_HOURS_FIELD_NUMBER: _ClassVar[int]
    CAPPED_FIELD_NUMBER: _ClassVar[int]
    IDLE_FIELD_NUMBER: _ClassVar[int]
    CASE_SUMMARY_FIELD_NUMBER: _ClassVar[int]
    HIGHLIGHTS_FIELD_NUMBER: _ClassVar[int]
    JUSTIFIED_FIELD_NUMBER: _ClassVar[int]
    WHY_FIELD_NUMBER: _ClassVar[int]
    STRUCK_FIELD_NUMBER: _ClassVar[int]
    CASE_FALLBACK_FIELD_NUMBER: _ClassVar[int]
    RECOMMENDED_BY_FIELD_NUMBER: _ClassVar[int]
    RECOMMENDATION_FIELD_NUMBER: _ClassVar[int]
    RECOMMENDATION_REASON_FIELD_NUMBER: _ClassVar[int]
    RECOMMENDATION_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    VERDICT_FIELD_NUMBER: _ClassVar[int]
    VERDICT_NOTE_FIELD_NUMBER: _ClassVar[int]
    DECIDED_BY_FIELD_NUMBER: _ClassVar[int]
    DECIDED_AT_FIELD_NUMBER: _ClassVar[int]
    review_id: str
    employee_id: str
    name: str
    title: str
    department_id: str
    manager_id: str
    is_co_ceo: bool
    model: str
    weekly_salary_usd: str
    finished: _containers.RepeatedCompositeFieldContainer[WorkItem]
    failed: _containers.RepeatedCompositeFieldContainer[WorkItem]
    open: _containers.RepeatedCompositeFieldContainer[WorkItem]
    runs: int
    completed_runs: int
    failed_runs: int
    tokens: int
    model_cost_usd: str
    run_hours: float
    capped: bool
    idle: bool
    case_summary: str
    highlights: _containers.RepeatedCompositeFieldContainer[Highlight]
    justified: str
    why: str
    struck: int
    case_fallback: bool
    recommended_by: str
    recommendation: str
    recommendation_reason: str
    recommendation_automatic: bool
    verdict: str
    verdict_note: str
    decided_by: str
    decided_at: _timestamp_pb2.Timestamp
    def __init__(self, review_id: _Optional[str] = ..., employee_id: _Optional[str] = ..., name: _Optional[str] = ..., title: _Optional[str] = ..., department_id: _Optional[str] = ..., manager_id: _Optional[str] = ..., is_co_ceo: _Optional[bool] = ..., model: _Optional[str] = ..., weekly_salary_usd: _Optional[str] = ..., finished: _Optional[_Iterable[_Union[WorkItem, _Mapping]]] = ..., failed: _Optional[_Iterable[_Union[WorkItem, _Mapping]]] = ..., open: _Optional[_Iterable[_Union[WorkItem, _Mapping]]] = ..., runs: _Optional[int] = ..., completed_runs: _Optional[int] = ..., failed_runs: _Optional[int] = ..., tokens: _Optional[int] = ..., model_cost_usd: _Optional[str] = ..., run_hours: _Optional[float] = ..., capped: _Optional[bool] = ..., idle: _Optional[bool] = ..., case_summary: _Optional[str] = ..., highlights: _Optional[_Iterable[_Union[Highlight, _Mapping]]] = ..., justified: _Optional[str] = ..., why: _Optional[str] = ..., struck: _Optional[int] = ..., case_fallback: _Optional[bool] = ..., recommended_by: _Optional[str] = ..., recommendation: _Optional[str] = ..., recommendation_reason: _Optional[str] = ..., recommendation_automatic: _Optional[bool] = ..., verdict: _Optional[str] = ..., verdict_note: _Optional[str] = ..., decided_by: _Optional[str] = ..., decided_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class StartWeeklyReviewRequest(_message.Message):
    __slots__ = ("tenant", "idempotency_key", "week_end")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    WEEK_END_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    idempotency_key: _common_pb2.IdempotencyKey
    week_end: _timestamp_pb2.Timestamp
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., idempotency_key: _Optional[_Union[_common_pb2.IdempotencyKey, _Mapping]] = ..., week_end: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class StartWeeklyReviewResponse(_message.Message):
    __slots__ = ("review",)
    REVIEW_FIELD_NUMBER: _ClassVar[int]
    review: WeeklyReview
    def __init__(self, review: _Optional[_Union[WeeklyReview, _Mapping]] = ...) -> None: ...

class GetWeeklyReviewRequest(_message.Message):
    __slots__ = ("tenant", "review_id")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    REVIEW_ID_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    review_id: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., review_id: _Optional[str] = ...) -> None: ...

class GetWeeklyReviewResponse(_message.Message):
    __slots__ = ("review", "reports")
    REVIEW_FIELD_NUMBER: _ClassVar[int]
    REPORTS_FIELD_NUMBER: _ClassVar[int]
    review: WeeklyReview
    reports: _containers.RepeatedCompositeFieldContainer[WeeklyReport]
    def __init__(self, review: _Optional[_Union[WeeklyReview, _Mapping]] = ..., reports: _Optional[_Iterable[_Union[WeeklyReport, _Mapping]]] = ...) -> None: ...

class ListWeeklyReviewsRequest(_message.Message):
    __slots__ = ("tenant", "limit")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    LIMIT_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    limit: int
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., limit: _Optional[int] = ...) -> None: ...

class ListWeeklyReviewsResponse(_message.Message):
    __slots__ = ("reviews",)
    REVIEWS_FIELD_NUMBER: _ClassVar[int]
    reviews: _containers.RepeatedCompositeFieldContainer[WeeklyReview]
    def __init__(self, reviews: _Optional[_Iterable[_Union[WeeklyReview, _Mapping]]] = ...) -> None: ...

class DecideReportRequest(_message.Message):
    __slots__ = ("tenant", "review_id", "employee_id", "verdict", "note")
    TENANT_FIELD_NUMBER: _ClassVar[int]
    REVIEW_ID_FIELD_NUMBER: _ClassVar[int]
    EMPLOYEE_ID_FIELD_NUMBER: _ClassVar[int]
    VERDICT_FIELD_NUMBER: _ClassVar[int]
    NOTE_FIELD_NUMBER: _ClassVar[int]
    tenant: _common_pb2.TenantContext
    review_id: str
    employee_id: str
    verdict: str
    note: str
    def __init__(self, tenant: _Optional[_Union[_common_pb2.TenantContext, _Mapping]] = ..., review_id: _Optional[str] = ..., employee_id: _Optional[str] = ..., verdict: _Optional[str] = ..., note: _Optional[str] = ...) -> None: ...

class DecideReportResponse(_message.Message):
    __slots__ = ("report", "paused")
    REPORT_FIELD_NUMBER: _ClassVar[int]
    PAUSED_FIELD_NUMBER: _ClassVar[int]
    report: WeeklyReport
    paused: bool
    def __init__(self, report: _Optional[_Union[WeeklyReport, _Mapping]] = ..., paused: _Optional[bool] = ...) -> None: ...
