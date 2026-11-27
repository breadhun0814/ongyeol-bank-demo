from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    role: Mapped[str] = mapped_column(String)
    owner: Mapped[str] = mapped_column(String)
    name: Mapped[str] = mapped_column(String)


class AuthSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    expires: Mapped[int] = mapped_column(Integer)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("balance >= 0"),)
    owner: Mapped[str] = mapped_column(String, primary_key=True)
    balance: Mapped[int] = mapped_column(Integer)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    delayed: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)


class ForeignAccount(Base):
    __tablename__ = "foreign_accounts"
    __table_args__ = (CheckConstraint("balance_minor >= 0"),)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), primary_key=True)
    currency: Mapped[str] = mapped_column(String, primary_key=True)
    balance_minor: Mapped[int] = mapped_column(Integer)


class RemittanceDraft(Base):
    __tablename__ = "remittance_drafts"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class AudioTranscript(Base):
    __tablename__ = "audio_transcripts"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    body: Mapped[dict] = mapped_column(JSON)


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (CheckConstraint("amount > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = (CheckConstraint("amount > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class Notice(Base):
    __tablename__ = "notices"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class Message(Base):
    __tablename__ = "messages"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String, unique=True)
    audience: Mapped[str] = mapped_column(String, index=True)
    body: Mapped[dict] = mapped_column(JSON)


class Ticket(Base):
    __tablename__ = "tickets"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    transfer_id: Mapped[str | None] = mapped_column(ForeignKey("transfers.id"), nullable=True)
    assignee: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    body: Mapped[dict] = mapped_column(JSON)


class Organization(Base):
    __tablename__ = "organizations"
    owner: Mapped[str] = mapped_column(String, primary_key=True)
    rule: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (CheckConstraint("paid >= 0 AND paid <= amount"),)
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    amount: Mapped[int] = mapped_column(Integer)
    paid: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class Deposit(Base):
    __tablename__ = "deposits"
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class Settlement(Base):
    __tablename__ = "settlements"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), index=True)
    total: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class Preview(Base):
    __tablename__ = "previews"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)
    expires: Mapped[int] = mapped_column(Integer)


class Idempotency(Base):
    __tablename__ = "idempotency"
    __table_args__ = (UniqueConstraint("user_id", "key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    key: Mapped[str] = mapped_column(String)
    operation: Mapped[str] = mapped_column(String)
    fingerprint: Mapped[str] = mapped_column(String)
    result: Mapped[dict] = mapped_column(JSON)


class Meta(Base):
    __tablename__ = "metadata"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)


class AIWorkflow(Base):
    __tablename__ = "ai_workflows"
    __table_args__ = (UniqueConstraint("user_id", "request_id"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    request_id: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)


class RecurringPlan(Base):
    __tablename__ = "recurring_plans"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class RecurringExecution(Base):
    __tablename__ = "recurring_executions"
    __table_args__ = (UniqueConstraint("plan_id", "occurrence"), CheckConstraint("occurrence > 0"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("recurring_plans.id"), index=True)
    occurrence: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class RecurringChange(Base):
    __tablename__ = "recurring_changes"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("recurring_plans.id"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class WorkPlan(Base):
    __tablename__ = "work_plans"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class WorkTemplate(Base):
    __tablename__ = "work_templates"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class ReconciliationRule(Base):
    __tablename__ = "reconciliation_rules"
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class RuleChange(Base):
    __tablename__ = "rule_changes"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class SettlementCorrection(Base):
    __tablename__ = "settlement_corrections"
    __table_args__ = (UniqueConstraint("settlement_id"), CheckConstraint("amount > 0"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("organizations.owner"), index=True)
    settlement_id: Mapped[str] = mapped_column(ForeignKey("settlements.id"))
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class CardProfile(Base):
    __tablename__ = "card_profiles"
    __table_args__ = (CheckConstraint("daily_limit > 0 AND daily_limit <= 10000000"),)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), primary_key=True)
    daily_limit: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class CardPayment(Base):
    __tablename__ = "card_payments"
    __table_args__ = (CheckConstraint("amount > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class CardEvent(Base):
    __tablename__ = "card_events"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class Payee(Base):
    __tablename__ = "payees"
    __table_args__ = (UniqueConstraint("owner", "name"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    name: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)


class AccountPreference(Base):
    __tablename__ = "account_preferences"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)


class LoginEvent(Base):
    __tablename__ = "login_events"
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[dict] = mapped_column(JSON)


class TermDeposit(Base):
    __tablename__ = "term_deposits"
    __table_args__ = (CheckConstraint("principal > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    principal: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class SavingsEntry(Base):
    __tablename__ = "savings_entries"
    __table_args__ = (CheckConstraint("amount > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class TransactionAnnotation(Base):
    __tablename__ = "transaction_annotations"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), primary_key=True)
    source_key: Mapped[str] = mapped_column(String, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class NotificationRule(Base):
    __tablename__ = "notification_rules"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class NotificationEvent(Base):
    __tablename__ = "notification_events"
    __table_args__ = (UniqueConstraint("rule_id", "source_key"),)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("notification_rules.id"))
    source_key: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)


class TicketAttachment(Base):
    __tablename__ = "ticket_attachments"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), index=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    filename: Mapped[str] = mapped_column(String)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    body: Mapped[dict] = mapped_column(JSON)


class CheckingAccount(Base):
    __tablename__ = "checking_accounts"
    __table_args__ = (CheckConstraint("balance >= 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    balance: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class CashEntry(Base):
    __tablename__ = "cash_entries"
    __table_args__ = (CheckConstraint("amount > 0"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class BillInvoice(Base):
    __tablename__ = "bill_invoices"
    __table_args__ = (UniqueConstraint("owner", "reference"), CheckConstraint("amount > 0"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    reference: Mapped[str] = mapped_column(String)
    amount: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class SavingsGoal(Base):
    __tablename__ = "savings_goals"
    __table_args__ = (CheckConstraint("balance >= 0"), CheckConstraint("target > 0"))
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    balance: Mapped[int] = mapped_column(Integer)
    target: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class GoalAutoPlan(Base):
    __tablename__ = "goal_auto_plans"
    goal_id: Mapped[str] = mapped_column(ForeignKey("savings_goals.id"), primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)


class GoalAutoEvent(Base):
    __tablename__ = "goal_auto_events"
    __table_args__ = (UniqueConstraint("goal_id", "event_key"),)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    goal_id: Mapped[str] = mapped_column(ForeignKey("savings_goals.id"), index=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    event_key: Mapped[str] = mapped_column(String)
    body: Mapped[dict] = mapped_column(JSON)


class MaturityReminder(Base):
    __tablename__ = "maturity_reminders"
    __table_args__ = (UniqueConstraint("deposit_id", "lead_days"),)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.owner"), index=True)
    deposit_id: Mapped[str] = mapped_column(ForeignKey("term_deposits.id"), index=True)
    lead_days: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSON)
