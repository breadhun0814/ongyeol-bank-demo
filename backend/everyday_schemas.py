from typing import Annotated, Literal
from pydantic import Field, StrictBool, StrictInt, field_validator
from .schemas import Input, Empty, Identifier, IdInput, Money, Name

DateText = Annotated[str, Field(strict=True, pattern=r"^\d{4}-\d{2}-\d{2}$")]


class CheckingOpen(Input):
    name: Name


class CheckingEdit(IdInput):
    revision: Annotated[StrictInt, Field(ge=1)]
    name: Name


class OwnMove(Input):
    fromAccountId: Identifier
    toAccountId: Identifier
    amount: Money
    memo: Annotated[str, Field(strict=True, max_length=40)] = ""


class BillPay(IdInput):
    accountId: Identifier
    scheduledDate: DateText | None = None


class GoalOpen(Input):
    name: Name
    target: Money
    targetDate: DateText


class GoalMove(IdInput):
    accountId: Identifier
    amount: Money
    direction: Literal["deposit", "withdraw"]


class GoalEdit(GoalOpen, IdInput):
    revision: Annotated[StrictInt, Field(ge=1)]


class GoalAutoStop(IdInput):
    revision: Annotated[StrictInt, Field(ge=0)]
    reason: Annotated[str, Field(strict=True, min_length=1, max_length=240)]

    @field_validator('reason')
    @classmethod
    def reason_text(cls, value):
        if not value.strip(): raise ValueError('사유를 입력해 주세요.')
        return value.strip()


class GoalAuto(GoalAutoStop):
    accountId: Identifier
    amount: Money
    firstDate: DateText
    remainingRuns: Annotated[StrictInt, Field(ge=1, le=60)]


class GoalAutoHistory(IdInput):
    beforeSequence: Annotated[StrictInt, Field(ge=1)] | None = None


class FinancialCalendar(Input):
    month: Annotated[str, Field(strict=True, pattern=r"^\d{4}-\d{2}$")] | None = None


class ReminderSettings(Input):
    enabled: StrictBool
    leadDays: Annotated[list[StrictInt], Field(min_length=1, max_length=3)]

    @field_validator('leadDays')
    @classmethod
    def valid_days(cls, values):
        if any(value not in {1,7,30} for value in values):
            raise ValueError('Supported reminder days are 1, 7 and 30.')
        return values


INPUTS = {
    "financial-calendar": FinancialCalendar,
    "checking-list": Empty, "checking-detail": IdInput, "checking-open-preview": CheckingOpen,
    "checking-open-confirm": IdInput, "checking-rename": CheckingEdit,
    "checking-default-preview": IdInput, "checking-default-confirm": IdInput,
    "checking-close-preview": IdInput, "checking-close-confirm": IdInput,
    "own-move-preview": OwnMove, "own-move-confirm": IdInput,
    "bill-list": Empty, "bill-import-preview": Empty, "bill-import-confirm": IdInput,
    "bill-pay-preview": BillPay, "bill-pay-confirm": IdInput,
    "bill-stop-preview": IdInput, "bill-stop-confirm": IdInput, "bill-receipt": IdInput,
    "goal-list": Empty, "goal-detail": IdInput, "goal-update": GoalEdit, "goal-open-preview": GoalOpen, "goal-open-confirm": IdInput,
    "goal-move-preview": GoalMove, "goal-move-confirm": IdInput,
    "goal-close-preview": IdInput, "goal-close-confirm": IdInput,
    "goal-auto-preview": GoalAuto, "goal-auto-confirm": IdInput,
    "goal-auto-stop-preview": GoalAutoStop, "goal-auto-stop-confirm": IdInput, "goal-auto-history": GoalAutoHistory,
    "maturity-list": Empty, "maturity-settings": ReminderSettings,
}

CONFIRMS = {key: key.replace("-confirm", "-preview") for key in INPUTS if key.endswith("-confirm")}
READ_ONLY = {"financial-calendar","checking-list", "checking-detail", "bill-list", "bill-receipt", "goal-list", "goal-detail", "goal-auto-history", "maturity-list"}
