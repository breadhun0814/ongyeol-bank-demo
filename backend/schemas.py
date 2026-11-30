from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictBool, model_validator

Money = Annotated[StrictInt, Field(gt=0, le=100000000)]
Days = Annotated[StrictInt, Field(ge=1, le=365)]
Name = Annotated[str, Field(strict=True, min_length=1, max_length=40, pattern=r"\S")]
Identifier = Annotated[str, Field(strict=True, min_length=1, max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Empty(Input):
    pass


class InternalTransferInput(Input):
    accountNumber: Annotated[str, Field(pattern=r"^OG-DEMO-[A-Z0-9-]{4,30}$")]
    amount: Money
    sourceAccountId: Identifier = "DEMO-CHECKING"
    payeeId: Identifier | None = None
    memo: Annotated[str, Field(max_length=40)] = ""


class CardControlsInput(Input):
    online: StrictBool
    overseas: StrictBool
    perPayment: Annotated[StrictInt, Field(ge=1, le=10000000)]


class CardDisputeInput(Input):
    id: Identifier
    reason: Annotated[str, Field(min_length=1, max_length=300)]


class ExtraCardInput(Input):
    name: Name
    accountId: Identifier
    limit: Money


class ExtraCardUpdate(ExtraCardInput):
    id: Identifier
    locked: StrictBool


class ExtraCardPayment(Input):
    id: Identifier
    merchant: Name
    amount: Money


class ExtraCardClose(Input):
    id: Identifier
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class InternalScheduleInput(InternalTransferInput):
    firstDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    runs: Annotated[StrictInt, Field(ge=1, le=12)] = 1
    dayOfMonth: Annotated[StrictInt, Field(ge=1, le=31)] | None = None


class ProtectionInput(Input):
    enabled: StrictBool


class Login(Input):
    role: Literal["personal", "business", "staff", "admin"]
    password: str
    username: Identifier | None = None


class TransferFields(Input):
    recipient: Name
    amount: Money


class ScheduleInput(TransferFields):
    days: Days
    sourceAccountId: Identifier | None = None


class TransferInput(TransferFields):
    sourceAccountId: Identifier | None = None
    memo: Annotated[str, Field(strict=True, max_length=40)] = ""
    senderName: Annotated[str, Field(strict=True, max_length=20)] = ""
    payeeId: Identifier | None = None


class TransferLimitInput(Input):
    perTransfer: Money
    daily: Money


class IdInput(Input):
    id: Identifier


class PolicyPublishInput(IdInput):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=4000, pattern=r"\S")]
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=300, pattern=r"\S")]
    effective: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")] | None = None


class AudioTranscriptInput(Input):
    filename: Identifier
    content: Annotated[str, Field(strict=True, min_length=1, max_length=2796204)]


class RemittanceDraftInput(Input):
    currency: Literal["USD", "JPY", "EUR"]
    destination: Literal["US", "JP", "DE", "FR"]
    amountMinor: Money
    recipient: Name
    purpose: Literal["생활비", "학비", "가상 거래대금", "기타"]


class RecurringInput(TransferInput):
    unit: Literal["day", "week", "month"]
    interval: Annotated[StrictInt, Field(ge=1, le=12)]
    firstDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    remainingRuns: Annotated[StrictInt, Field(ge=1, le=60)]


class RecurringUpdate(RecurringInput):
    planId: Identifier


class PlanInput(Input):
    planId: Identifier


class PlanHistory(PlanInput):
    beforeOccurrence: Annotated[StrictInt, Field(gt=0)] | None = None


class BatchMatchTarget(Input):
    invoiceId: Identifier
    amount: Money


class WorkStep(Input):
    kind: Literal["transfer", "card", "balance-document", "transactions-document", "balance-query", "transactions-query", "settlement", "batch-settlement", "receivables-query", "settlement-report"]
    recipient: Name | None = None
    sourceAccountId: Identifier | None = None
    amount: Money | None = None
    locked: StrictBool | None = None
    period: Literal["all", "this-month", "last-month"] | None = None
    invoiceId: Identifier | None = None
    ids: Annotated[list[Identifier], Field(min_length=1, max_length=100)] | None = None
    selection: Literal["explicit", "matching-unprocessed"] | None = None
    overrideReason: Annotated[str, Field(strict=True, max_length=240)] | None = None
    settlementId: Identifier | None = None
    sourceStep: Annotated[StrictInt, Field(ge=1, le=6)] | None = None
    depositId: Identifier | None = None
    targets: Annotated[list[BatchMatchTarget], Field(min_length=2, max_length=10)] | None = None

    @model_validator(mode="after")
    def check_fields(self):
        personal = {"transfer", "card", "balance-document", "transactions-document", "balance-query", "transactions-query"}
        if self.kind not in personal:
            allowed = {
                "settlement": {"kind", "invoiceId", "ids", "selection", "overrideReason", "period"},
                "batch-settlement": {"kind", "depositId", "targets", "overrideReason"},
                "receivables-query": {"kind", "invoiceId"},
                "settlement-report": {"kind", "settlementId", "sourceStep"},
            }[self.kind]
            valid = all(value is None for key, value in self.model_dump().items() if key not in allowed)
            if self.kind == "settlement":
                valid = valid and self.invoiceId is not None and ((self.selection == "explicit" and self.ids is not None and self.period is None) or (self.selection == "matching-unprocessed" and self.ids is None and self.period is not None and not self.overrideReason))
            elif self.kind == "batch-settlement":
                valid = valid and self.depositId is not None and bool(self.targets) and len({target.invoiceId for target in self.targets}) == len(self.targets)
            elif self.kind == "settlement-report":
                valid = valid and ((self.sourceStep is not None) != (self.settlementId is not None))
            if not valid:
                raise ValueError("기업 업무 종류에 맞는 대상·선택 방식을 입력해 주세요.")
            return self
        if any(getattr(self, field) is not None for field in ("invoiceId", "ids", "selection", "overrideReason", "settlementId", "sourceStep", "depositId", "targets")):
            raise ValueError("개인 업무에는 기업 정산 필드를 입력할 수 없습니다.")
        if self.kind == "transfer":
            valid = self.recipient is not None and self.amount is not None and self.locked is None and self.period is None
        elif self.kind == "card":
            valid = self.locked is not None and self.recipient is None and self.amount is None and self.period is None
        else:
            valid = self.recipient is None and self.amount is None and self.locked is None and (self.period is not None if self.kind in {"transactions-document", "transactions-query"} else self.period is None)
        if self.kind != "transfer" and self.sourceAccountId is not None:
            valid = False
        if not valid:
            raise ValueError("업무 종류에 맞는 필드만 입력해야 합니다.")
        return self


class WorkInput(Input):
    name: Annotated[str, Field(strict=True, min_length=1, max_length=60, pattern=r"\S")]
    steps: Annotated[list[WorkStep], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def check_references(self):
        for index, step in enumerate(self.steps):
            if step.sourceStep is not None and not (step.sourceStep <= index and self.steps[step.sourceStep-1].kind in {"settlement", "batch-settlement"}):
                raise ValueError("정산 보고서는 앞선 정산 단계만 참조할 수 있습니다.")
        return self


class RevisionInput(IdInput):
    revision: Annotated[StrictInt, Field(gt=0)]


class WorkUpdate(WorkInput, RevisionInput):
    pass


class TemplateSave(RevisionInput):
    name: Annotated[str, Field(strict=True, min_length=1, max_length=60, pattern=r"\S")]


class ParseWork(Input):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=500, pattern=r"\S")]


class CancelInput(Input):
    scheduleId: Identifier


class ChatInput(Input):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=500, pattern=r"\S")]
    selected: Identifier | None = None


class TransferQueryInput(Input):
    month: Annotated[str, Field(pattern=r"^\d{4}-(?:0[1-9]|1[0-2])$")] | None = None
    recipient: Name | None = None
    min: Money | None = None
    max: Annotated[StrictInt, Field(ge=0, le=100000000)] | None = None


class AttachmentInput(Input):
    filename: Annotated[str, Field(strict=True, min_length=1, max_length=80)]
    mediaType: Literal["text/plain", "application/pdf", "image/png", "image/jpeg"]
    content: Annotated[str, Field(strict=True, min_length=1, max_length=1400000)]


class AttachmentReplaceInput(IdInput):
    attachment: AttachmentInput
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class EvidenceRequestInput(IdInput):
    request: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class EvidenceSubmitInput(IdInput):
    requestId: Identifier
    attachment: AttachmentInput


class SharedVoiceSegment(Input):
    index: Annotated[StrictInt, Field(ge=0, lt=100)]
    text: Annotated[str, Field(strict=True, min_length=1, max_length=1000, pattern=r"\S")]


class VoiceShareInput(Input):
    transcriptId: Identifier
    segments: Annotated[list[SharedVoiceSegment], Field(min_length=1, max_length=12)]
    includeOriginal: StrictBool = False
    reviewed: StrictBool = False


class TicketInput(Input):
    subject: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]
    transferId: Identifier | None = None
    attachments: Annotated[list[AttachmentInput], Field(max_length=3)] = Field(default_factory=list)
    voiceShare: VoiceShareInput | None = None


class StatementInput(Input):
    accountId: Identifier | None = None
    kind: Literal["balance", "transactions", "term-deposit"]
    month: Annotated[str, Field(pattern=r"^(?:\d{4}-(?:0[1-9]|1[0-2]))?$")] = ""
    depositId: Identifier | None = None

    @model_validator(mode='after')
    def checking_scope(self):
        if self.kind=='term-deposit' and self.accountId is not None:
            raise ValueError('Term deposit certificates use depositId.')
        return self


class ReplyInput(IdInput):
    attachmentRevision: Annotated[StrictInt, Field(ge=0)] | None = None
    disputeOutcome: Literal["승인 확인", "결제 이상 의심", "추가 확인 안내"] | None = None
    reply: Annotated[str, Field(strict=True, min_length=1, max_length=1000, pattern=r"\S")]


class ReplyDraftInput(IdInput):
    attachmentRevision: Annotated[StrictInt, Field(ge=0)] | None = None


class AssignmentInput(IdInput):
    assignee: Identifier | None


class ClockInput(Input):
    days: Days


class RuleInput(Input):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=240)]
    amountMode: Literal["exact", "partial", "carryover", "payer-carryover"] | None = None


class CorrectionInput(Input):
    settlementId: Identifier
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class CardLimitInput(Input):
    dailyLimit: Annotated[StrictInt, Field(gt=0, le=10000000)]


class SavingsOpenInput(Input):
    productId: Identifier
    amount: Money
    sourceAccountId: Identifier | None = None


class ProductIdInput(Input):
    productId: Identifier


class ProductCatalogInput(Input):
    query: Annotated[str, Field(strict=True, max_length=80)] = ""
    kind: Literal["all", "deposit", "installment"] = "all"
    months: Annotated[StrictInt, Field(ge=1, le=24)] | None = None
    goal: Literal["목돈", "단기", "장기", "여행", "습관"] | None = None
    amount: Money | None = None
    sort: Literal["recommended", "rate", "base-rate", "term"] = "recommended"
    benefit: Literal["all", "none", "bonus"] = "all"
    favoritesOnly: StrictBool = False


class ProductCompareInput(Input):
    productIds: list[Identifier] = Field(min_length=2, max_length=3)
    amount: Money | None = None


class ProductCalculateInput(SavingsOpenInput):
    earlyDays: Annotated[StrictInt, Field(ge=0, le=800)] | None = None


class ProductFavoriteInput(ProductIdInput):
    saved: StrictBool


class SavingsNicknameInput(Input):
    id: Identifier
    revision: Annotated[StrictInt, Field(ge=1)]
    nickname: Annotated[str, Field(strict=True, max_length=40)]


class SavingsLinkInput(Input):
    id: Identifier
    revision: Annotated[StrictInt, Field(ge=1)]
    accountId: Identifier
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class ScheduleUpdateInput(Input):
    id: Identifier
    revision: Annotated[StrictInt, Field(ge=1)]
    sourceAccountId: Identifier
    amount: Money
    scheduledDate: Annotated[str, Field(strict=True, pattern=r"^\d{4}-\d{2}-\d{2}$")]
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240, pattern=r"\S")]


class NavigationFavoritesInput(Input):
    revision: Annotated[StrictInt, Field(ge=0)]
    favorites: Annotated[list[Identifier], Field(max_length=6)]


class NavigationVisitInput(Input):
    menuId: Identifier


class CardPaymentInput(Input):
    channel: Literal["store", "online", "overseas"] = "store"
    merchant: Name
    amount: Money
    category: Literal["food", "transport", "shopping", "living", "other"]


class CardBenefitInput(Input):
    amount: Money
    category: Literal["food", "transport", "shopping", "living", "other"]
    productId: Identifier | None = None


class CardReissueInput(Input):
    customerId: Literal["customer-1", "customer-2"]


class PayeeInput(Input):
    name: Name
    alias: Annotated[str, Field(strict=True, max_length=40)] = ""
    bankName: Annotated[str, Field(strict=True, max_length=40)] = ""
    accountNumber: Annotated[str, Field(strict=True, max_length=40)] = ""
    memo: Annotated[str, Field(strict=True, max_length=40)] = ""


class PayeeUpdateInput(PayeeInput):
    id: Identifier
    revision: Annotated[StrictInt, Field(ge=1)]


class LedgerInput(Input):
    accountId: Identifier | None = None
    fromDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")] | None = None
    toDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")] | None = None
    minAmount: Annotated[StrictInt, Field(ge=0, le=100000000)] | None = None
    maxAmount: Annotated[StrictInt, Field(ge=0, le=100000000)] | None = None
    name: Annotated[str, Field(strict=True, max_length=40)] = ""
    kind: Literal["all", "transfer", "card", "savings", "own", "bill", "goal", "internal-transfer"] = "all"
    direction: Literal["all", "debit", "credit"] = "all"
    offset: Annotated[StrictInt, Field(ge=0, le=100000)] = 0
    version: Annotated[StrictInt, Field(gt=0)] | None = None


class PreferenceInput(Input):
    accountAlias: Name
    notifications: StrictBool


class AnnotationInput(IdInput):
    revision: Annotated[StrictInt, Field(ge=0)]
    alias: Annotated[str, Field(strict=True, max_length=40)] = ""
    category: Literal["food", "transport", "shopping", "living", "other"] | None = None


class AlertInput(Input):
    name: Name
    accountId: Identifier | None = None
    kind: Literal["balance-below", "large-outgoing", "internal-incoming"]
    threshold: Money
    sourceKind: Literal["all", "transfer", "card", "savings", "bill", "goal", "own"] = "all"
    enabled: StrictBool = True

    @model_validator(mode="after")
    def check_source(self):
        if self.kind != "large-outgoing" and self.sourceKind != "all":
            raise ValueError("출금 유형은 출금 알림에서만 선택할 수 있습니다.")
        return self


class AlertUpdate(AlertInput, RevisionInput):
    pass


class NoticeReadInput(Input):
    ids: Annotated[list[Identifier], Field(min_length=1, max_length=100)]


class FinancialSummaryInput(Input):
    period: Literal["this-month", "last-month"] = "this-month"
    horizon: Literal[7, 30, 90] = 30


class MatchInput(Input):
    ids: Annotated[list[Identifier], Field(min_length=1, max_length=100)]
    invoiceId: Identifier | None = None
    overrideReason: Annotated[str, Field(strict=True, max_length=240)] = ""
    amounts: Annotated[dict[Identifier, Money], Field(max_length=100)] = Field(default_factory=dict)


class BatchMatchInput(Input):
    depositId: Identifier
    targets: Annotated[list[BatchMatchTarget], Field(min_length=2, max_length=10)]
    overrideReason: Annotated[str, Field(strict=True, max_length=240)] = ""


class InvoiceInput(Input):
    invoiceId: Annotated[str, Field(pattern=r"^INV-[A-Z0-9][A-Z0-9-]{0,35}$")]
    customer: Name
    amount: Money
    due: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class AdviceCandidatesInput(Input):
    text: Annotated[str, Field(strict=True, min_length=1, max_length=1200, pattern=r"\S")]


class AdviceMailInput(Input):
    payload: Annotated[str, Field(strict=True, min_length=4, max_length=32768)]


class DepositInput(Input):
    payer: Name
    amount: Money
    invoice: Annotated[str, Field(strict=True, max_length=100)] = ""
    receivedDate: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]
    remittanceAdvice: Annotated[str, Field(strict=True, max_length=1200)] = ""
    reviewedAdviceLines: Annotated[str, Field(strict=True, max_length=1200)] = ""
    adviceSourceSHA256: Annotated[str, Field(strict=True, pattern=r"^(?:[a-f0-9]{64})?$")] = ""


class AIChatInput(ChatInput):
    requestId: Annotated[str, Field(pattern=r"^[a-zA-Z0-9-]{8,80}$")]
    parentId: Identifier | None = None


class AIResumeInput(Input):
    workflowId: Identifier
    approved: StrictBool


class AIRetryInput(Input):
    workflowId: Identifier


INPUTS = {
    "account-overview": Empty, "transfer-limit-preview": TransferLimitInput, "transfer-limit-confirm": IdInput,
    "payee-update": PayeeUpdateInput,
    "card-products": Empty, "card-benefit-quote": CardBenefitInput,
    "card-product-preview": ProductIdInput, "card-product-confirm": IdInput,
    "card-issue-preview": ProductIdInput, "card-issue-confirm": IdInput,
    "savings-account-detail": IdInput, "savings-nickname-update": SavingsNicknameInput,
    "product-catalog": ProductCatalogInput, "product-detail": ProductIdInput,
    "product-compare": ProductCompareInput, "product-calculate": ProductCalculateInput,
    "product-favorite": ProductFavoriteInput,
    "transfer-query": TransferQueryInput,
    "ai-ticket-draft": ReplyDraftInput,
    "stt-list": Empty, "stt-create": AudioTranscriptInput, "stt-audio": IdInput, "stt-retry": IdInput, "stt-ticket-audio": IdInput,
    "remittance-draft-create": RemittanceDraftInput, "remittance-draft-get": IdInput,
    "remittance-draft-preview": RemittanceDraftInput, "remittance-draft-confirm": IdInput,
    "attachment-read": IdInput, "attachment-replace": AttachmentReplaceInput,
    "ticket-evidence-request": EvidenceRequestInput, "ticket-evidence-submit": EvidenceSubmitInput,
    "alert-list": Empty, "alert-create": AlertInput, "alert-update": AlertUpdate, "alert-delete": RevisionInput,
    "transaction-details": IdInput, "transaction-annotate": AnnotationInput,
    "savings-open-preview": SavingsOpenInput, "savings-open-confirm": IdInput,
    "savings-close-preview": IdInput, "savings-close-confirm": IdInput,
    "invoice-preview": InvoiceInput, "invoice-confirm": IdInput,
    "deposit-preview": DepositInput, "deposit-confirm": IdInput,
    "advice-candidates": AdviceCandidatesInput,
    "advice-analyze": AdviceCandidatesInput,
    "advice-mail": AdviceMailInput,
    "financial-summary": FinancialSummaryInput,
    "preferences-update": PreferenceInput, "notifications-read": NoticeReadInput, "notifications-read-all": Empty, "login-history": Empty,
    "payee-create": PayeeInput, "payee-delete": IdInput, "ledger-search": LedgerInput,
    "card-limit-preview": CardLimitInput, "card-limit-confirm": IdInput,
    "card-lost-preview": Empty, "card-lost-confirm": IdInput,
    "card-replacement-preview": Empty, "card-replacement-confirm": IdInput,
    "card-reissue-preview": CardReissueInput, "card-reissue-confirm": IdInput,
    "card-payment-preview": CardPaymentInput, "card-payment-confirm": IdInput,
    "card-cancel-preview": IdInput, "card-cancel-confirm": IdInput,
    "rule-disable-preview": Empty, "rule-disable-confirm": IdInput,
    "policy-publish-preview": PolicyPublishInput, "policy-publish-confirm": IdInput,
    "settlement-correction-preview": CorrectionInput, "settlement-correction-confirm": IdInput,
    "work-create": WorkInput, "work-update": WorkUpdate, "work-list": Empty, "work-parse": ParseWork,
    "work-get": IdInput, "work-preview": RevisionInput, "work-confirm": IdInput, "work-cancel": RevisionInput,
    "template-save": TemplateSave, "template-run": RevisionInput, "template-update": WorkUpdate, "template-delete": RevisionInput,
    "recurring-preview": RecurringInput, "recurring-confirm": IdInput,
    "recurring-update-preview": RecurringUpdate, "recurring-update-confirm": IdInput,
    "recurring-stop-preview": PlanInput, "recurring-stop-confirm": IdInput,
    "recurring-history": PlanHistory,
    "savings-link-preview": SavingsLinkInput, "savings-link-confirm": IdInput,
    "schedule-detail": IdInput, "schedule-update-preview": ScheduleUpdateInput, "schedule-update-confirm": IdInput,
    "navigation-settings": Empty, "navigation-favorites": NavigationFavoritesInput,
    "navigation-visit": NavigationVisitInput, "navigation-recent-clear": Empty,
    "state": Empty, "transfer-preview": TransferInput, "transfer-confirm": IdInput,
    "internal-transfer-preview": InternalTransferInput, "internal-transfer-confirm": IdInput,
    "card-controls-preview": CardControlsInput, "card-controls-confirm": IdInput,
    "card-dispute-preview": CardDisputeInput, "card-dispute-confirm": IdInput,
    "extra-card-open-preview": ExtraCardInput, "extra-card-open-confirm": IdInput,
    "extra-card-update-preview": ExtraCardUpdate, "extra-card-update-confirm": IdInput,
    "extra-card-pay-preview": ExtraCardPayment, "extra-card-pay-confirm": IdInput,
    "extra-card-close-preview": ExtraCardClose, "extra-card-close-confirm": IdInput,
    "internal-schedule-preview": InternalScheduleInput, "internal-schedule-confirm": IdInput,
    "dispute-refund-preview": IdInput, "dispute-refund-confirm": IdInput,
    "internal-recipient-trust-preview": InternalTransferInput, "internal-recipient-trust-confirm": IdInput,
    "internal-protection-preview": ProtectionInput, "internal-protection-confirm": IdInput,
    "security-sessions": Empty, "security-revoke-all": Empty,
    "security-revoke-session": IdInput,
    "schedule-preview": ScheduleInput, "schedule-confirm": IdInput, "cancel-preview": CancelInput,
    "cancel-confirm": IdInput, "card-preview": Empty, "card-confirm": IdInput,
    "chat": ChatInput, "ticket": TicketInput, "receipt": IdInput, "statement": StatementInput,
    "clock": ClockInput, "reply": ReplyInput, "delay": Empty, "rule-test": RuleInput,
    "rule-approve": IdInput, "match-preview": MatchInput, "match-confirm": IdInput,
    "batch-match-preview": BatchMatchInput, "batch-match-confirm": IdInput, "advice-match-preview": IdInput,
    "rule-match-preview": IdInput,
    "assign-ticket": AssignmentInput,
    "ai-status": Empty, "ai-list": Empty, "ai-evaluation": Empty, "ai-chat": AIChatInput,
    "ai-resume": AIResumeInput, "ai-retry": AIRetryInput,
}

from .everyday_schemas import INPUTS as EVERYDAY_INPUTS, CONFIRMS as EVERYDAY_CONFIRMS, READ_ONLY as EVERYDAY_READ_ONLY
INPUTS.update(EVERYDAY_INPUTS)
from .product_revision_schemas import INPUTS as REVISION_INPUTS
INPUTS.update(REVISION_INPUTS)
from .funding_account_schemas import INPUTS as FUNDING_INPUTS
INPUTS.update(FUNDING_INPUTS)
from .bill_connection_schemas import INPUTS as BILL_CONNECTION_INPUTS,CONFIRMS as BILL_CONNECTION_CONFIRMS,READ_ONLY as BILL_CONNECTION_READ_ONLY
INPUTS.update(BILL_CONNECTION_INPUTS)
