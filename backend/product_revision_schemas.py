from typing import Annotated, Literal
from pydantic import Field, StrictBool, StrictInt
from .schemas import Input, Identifier, IdInput, Empty, Name, Money

Revision = Annotated[StrictInt,Field(ge=0)]
Bps = Annotated[StrictInt,Field(ge=0,le=2000)]


class SavingsTerms(Input):
    annualBps: Bps
    earlyBps: Bps
    completionBonusBps: Annotated[StrictInt,Field(ge=0,le=500)] = 0
    minimum: Money
    maximum: Money


class CardTerms(Input):
    rateBps: Annotated[StrictInt,Field(ge=0,le=3000)]
    monthlyCap: Annotated[StrictInt,Field(ge=0,le=100000)]
    minimumPayment: Money
    categories: Annotated[list[Literal['food','transport','shopping','living','other']],Field(max_length=5)]


class ProductKey(Input):
    family: Literal['savings','card']
    productId: Identifier


class ProductRevisionInput(ProductKey):
    registryRevision: Revision
    effectiveDate: Annotated[str,Field(strict=True,pattern=r'^\d{4}-\d{2}-\d{2}$')]
    availableForNew: StrictBool
    reason: Annotated[str,Field(strict=True,min_length=1,max_length=300,pattern=r'\S')]
    savings: SavingsTerms | None = None
    card: CardTerms | None = None


class ProductRevisionCancel(Input):
    revisionId: Identifier
    registryRevision: Revision
    reason: Annotated[str,Field(strict=True,min_length=1,max_length=300,pattern=r'\S')]


INPUTS={'product-admin-list':Empty,'product-admin-detail':ProductKey,'product-revision-preview':ProductRevisionInput,
        'product-revision-confirm':IdInput,'product-revision-cancel-preview':ProductRevisionCancel,'product-revision-cancel-confirm':IdInput}
