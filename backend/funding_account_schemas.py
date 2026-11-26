from typing import Annotated,Literal
from pydantic import Field,StrictInt
from .schemas import Input,Identifier,Empty,IdInput


class FundingChange(Input):
    service:Literal['card','savings','schedule','recurring']
    accountId:Identifier
    revision:Annotated[StrictInt,Field(ge=0)]
    reason:Annotated[str,Field(strict=True,min_length=1,max_length=200,pattern=r'\S')]


INPUTS={'funding-settings':Empty,'funding-change-preview':FundingChange,'funding-change-confirm':IdInput}
