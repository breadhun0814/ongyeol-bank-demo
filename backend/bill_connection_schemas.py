from typing import Annotated,Literal
from pydantic import Field,StrictBool,StrictInt
from .schemas import Input,Empty,Identifier,IdInput,Money

DateText=Annotated[str,Field(strict=True,pattern=r'^\d{4}-\d{2}-\d{2}$')]
Reason=Annotated[str,Field(strict=True,min_length=1,max_length=240,pattern=r'\S')]
Version=Annotated[StrictInt,Field(ge=1)]


class ConnectionOpen(Input):
    billerId:Literal['ELECTRIC','TELECOM','HOUSING','WATER']
    customerNumber:Annotated[str,Field(strict=True,min_length=3,max_length=32,pattern=r'^[A-Za-z0-9-]+$')]
    alias:Annotated[str,Field(strict=True,max_length=40)]=''
    accountId:Identifier
    automatic:StrictBool=False
    monthlyLimit:Money
    registryRevision:Annotated[StrictInt,Field(ge=0)]
    reason:Reason


class ConnectionUpdate(IdInput):
    revision:Version
    alias:Annotated[str,Field(strict=True,max_length=40)]
    accountId:Identifier
    automatic:StrictBool
    monthlyLimit:Money
    reason:Reason


class ConnectionStop(IdInput):
    revision:Version
    reason:Reason


class BillSync(Input):
    connectionIds:Annotated[list[Identifier],Field(min_length=1,max_length=12)]
    month:Annotated[str,Field(strict=True,pattern=r'^\d{4}-(?:0[1-9]|1[0-2])$')]|None=None


class BillCSV(Input):
    filename:Annotated[str,Field(strict=True,min_length=1,max_length=80)]
    content:Annotated[str,Field(strict=True,min_length=1,max_length=87384)]


class BillCorrection(BillCSV):
    id:Identifier
    revision:Version
    reason:Reason


class BillSource(Input):
    sourceId:Annotated[str,Field(strict=True,pattern=r'^[a-f0-9]{64}$')]


INPUTS={'bill-connections':Empty,'bill-connection-open-preview':ConnectionOpen,'bill-connection-open-confirm':IdInput,
        'bill-connection-update-preview':ConnectionUpdate,'bill-connection-update-confirm':IdInput,
        'bill-connection-stop-preview':ConnectionStop,'bill-connection-stop-confirm':IdInput,
        'bill-sync-preview':BillSync,'bill-sync-confirm':IdInput,'bill-csv-preview':BillCSV,'bill-csv-confirm':IdInput,
        'bill-correction-preview':BillCorrection,'bill-correction-confirm':IdInput,
        'bill-correction-template':IdInput,'bill-csv-template':Empty,'bill-source-read':BillSource}
CONFIRMS={key:key.replace('-confirm','-preview') for key in INPUTS if key.endswith('-confirm')}
READ_ONLY={'bill-connections','bill-correction-template','bill-csv-template','bill-source-read'}
