"""Read-only, explicit KRW source evidence. No model inference or ledger writes."""
import csv
import hashlib
import re
import unicodedata

from .business_records import ADVICE_REFERENCE

VERSION = "explicit-remittance-v1.6"
NUMBER = r"(?:[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})"
WON = re.compile(rf"(?<![0-9A-Za-z,.+/\-\u2212])(?P<amount>{NUMBER})[ \t]*원")
LABELLED = re.compile(rf"(?<![가-힣A-Za-z])(?:이번[ \t]*)?(?:배분[ \t]*(?:금액|액)?|정산액)[ \t]*(?:[:=]|은|는)?[ \t]*(?P<amount>{NUMBER})[ \t]*원")
CELL = re.compile(rf"[ \t]*₩?[ \t]*(?P<amount>{NUMBER})[ \t]*원?[ \t]*")
GUARD = re.compile(r"취소|제외|빼고|말고|않|가정|예시|견적|잠정|미확정|예정|각각|(?:인|일)[ \t]*경우|경우에|이면|되면|조건[ \t]*[:：]|마이너스|음수|[\u2212$€¥]|\b(?:USD|EUR|JPY|CNY)\b", re.I)
UNSUPPORTED_UNIT = re.compile(r"[0-9][ \t]*[만억천백][ \t]*(?:[0-9]|원)")
NON_ALLOCATION = re.compile(r"미배분|미수|미납|청구(?:액|금액)|원금|잔액|세액|부가세|세금|할인|수수료|이전|기존|과거|예전|참고|누적|지난|이미|기[ \t]*배분")
PAST_LABEL = re.compile(r"(?:미|이전|기존|과거|예전|누적|지난|이미|기)[ \t:：=·()\[\]-]*$")
TABLE_INVOICE_HEADERS = {"청구서번호", "청구번호", "청구서", "invoiceid", "invoiceno", "invoice"}
TABLE_TOTAL_LABELS = {"합계", "배분합계", "총배분액"}
TABLE_AMOUNT_HEADERS = {"배분액", "배분금액", "배분금액원", "배분액원", "정산액", "정산액원",
                        "이번입금배분액", "이번입금배분액원", "이번배분액", "이번배분액원",
                        "이번배분금액", "이번배분금액원", "이번정산액", "이번정산액원",
                        "allocatedkrw", "allocationkrw", "amountkrw"}


def source_key(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def _header(value):
    return re.sub(r"[\s()\[\]_:：-]", "", unicodedata.normalize("NFKC", value).casefold())


def _money(match, text, offset=0):
    start = match.start("amount") + offset
    if start and (text[start-1].isnumeric() or text[start-1] in "만억천백"):
        return None
    value = int(match["amount"].replace(",", ""))
    return value if 0 < value <= 100000000 else None


def _trim_markdown_cells(cells, delimiter):
    if delimiter != "|" or not cells:
        return cells
    start = int(not cells[0].strip())
    end = len(cells) - int(not cells[-1].strip())
    return cells[start:end]


def analyze(text):
    source = text.strip()
    lines = []
    offset = 0
    for index, line in enumerate(source.splitlines(keepends=True), 1):
        body = line.rstrip("\r\n")
        lines.append({"text": body, "start": offset, "end": offset+len(body), "line": index})
        offset += len(line)
    result = {"sourceSHA256": source_key(source), "parserVersion": VERSION, "offsetUnit": "unicode-codepoint",
              "requiresReview": True, "sourceText": source, "suggestions": [], "tableTotals": [], "warnings": [], "canApply": False}

    def span(first, last=None):
        last = last or first
        return {"start": first["start"], "end": last["end"], "lineStart": first["line"], "lineEnd": last["line"],
                "quote": source[first["start"]:last["end"]]}

    def warn(code, message, line=None):
        if len(result["warnings"]) < 20:
            result["warnings"].append({"code": code, "message": message, **({"source": span(line)} if line else {})})

    if GUARD.search(source) or UNSUPPORTED_UNIT.search(source):
        warn("conditional-source", "취소·조건·예시·지원하지 않는 통화/단위가 있는 원문은 직접 검토해 주세요.")
        return result

    def add(identifier, amount, first, last=None, method="explicit-pair", header=None):
        result["suggestions"].append({"invoiceId": identifier, "amount": amount, "method": method, "source": span(first, last),
                                       **({"headerSource": span(header)} if header else {})})

    table = None
    consumed = set()
    for index, line in enumerate(lines):
        if index in consumed:
            continue
        raw = line["text"]
        if not raw.strip():
            table = None
            continue
        header_options = []
        for delimiter in ("\t", "|", ",", ";"):
            if delimiter not in raw:
                continue
            try:
                cells = _trim_markdown_cells(next(csv.reader([raw], delimiter=delimiter, strict=True)), delimiter)
            except csv.Error:
                continue
            headers = [_header(cell) for cell in cells]
            invoice_columns = [i for i, value in enumerate(headers) if value in TABLE_INVOICE_HEADERS]
            if not invoice_columns or len(cells) < 2:
                continue
            amount_columns = [i for i, value in enumerate(headers) if value in TABLE_AMOUNT_HEADERS]
            header_options.append((delimiter, len(cells), invoice_columns, amount_columns))
        if header_options:
            delimiter, columns, invoice_columns, amount_columns = header_options[0]
            if len(header_options) == len(invoice_columns) == len(amount_columns) == 1:
                table = {"delimiter": delimiter, "columns": columns, "invoice": invoice_columns[0], "amount": amount_columns[0],
                         "header": line, "subtotal": 0, "closed": False}
            else:
                table = {"delimiter": delimiter, "blocked": True}
                warn("unsupported-table-columns", "표에 청구서 번호와 명시된 배분액 열이 각각 하나씩 있어야 합니다.", line)
            consumed.add(index)
            continue
        if table and all(char in " |:-\t" for char in raw):
            consumed.add(index)
            continue
        if table:
            if table.get("blocked"):
                if ADVICE_REFERENCE.search(raw) and table["delimiter"] in raw:
                    consumed.add(index)
                    continue
                table = None
                continue
            physical_lines = (source[lines[i]["start"]:lines[i+1]["start"] if i+1 < len(lines) else len(source)]
                              for i in range(index,len(lines)))
            reader = csv.reader(physical_lines, delimiter=table["delimiter"], strict=True)
            malformed = False
            try:
                cells = _trim_markdown_cells(next(reader), table["delimiter"])
            except csv.Error:
                cells = []
                malformed = True
            last_index = index + max(1, reader.line_num) - 1
            last = lines[last_index]
            if last_index > index:
                consumed.update(range(index,last_index+1))
            references = list(ADVICE_REFERENCE.finditer(source[line["start"]:last["end"]]))
            if len(cells) == table["columns"] and not table["closed"]:
                identifier = cells[table["invoice"]].strip()
                ref = ADVICE_REFERENCE.fullmatch(identifier)
                money = CELL.fullmatch(cells[table["amount"]])
                amount = int(money["amount"].replace(",", "")) if money else 0
                if not references and _header(identifier) in TABLE_TOTAL_LABELS:
                    if not amount or amount != table["subtotal"]:
                        warn("table-total-mismatch", "표의 이번 배분액 합계가 항목의 합과 일치하는지 확인해 주세요.", line)
                    else:
                        result["tableTotals"].append({"amount": amount, "source": span(line, last)})
                    table["closed"] = True
                    consumed.add(index)
                    continue
                if len(references) == 1 and ref and 0 < amount <= 100000000:
                    add(identifier, amount, line, last, method="allocation-column", header=table["header"])
                    table["subtotal"] += amount
                    consumed.add(index)
                    continue
            if references or malformed or table["delimiter"] in raw:
                warn("unsupported-table-row", "배분액 열 또는 표의 항목 수를 확인해 주세요.", line)
                consumed.add(index)
                continue
            table = None

    for index, line in enumerate(lines):
        if index in consumed:continue
        references = list(ADVICE_REFERENCE.finditer(line["text"]))
        for position, reference in enumerate(references):
            end = references[position+1].start() if position+1 < len(references) else len(line["text"])
            chunk = line["text"][reference.end():end]
            labelled = [item for item in LABELLED.finditer(chunk) if not PAST_LABEL.search(chunk[:item.start()])]
            amounts = labelled or ([] if NON_ALLOCATION.search(chunk) else list(WON.finditer(chunk)))
            if len(amounts) == 1:
                amount = _money(amounts[0], source, line["start"]+reference.end())
                if amount:
                    first = {**line, "start": line["start"]+reference.start(), "end": line["start"]+end}
                    add(reference["invoice"], amount, first, method="labelled-amount" if labelled else "explicit-pair")
                    continue
            if len(references) == 1 and not amounts:
                last = line
                for following in lines[index+1:index+3]:
                    if not following["text"].strip() or ADVICE_REFERENCE.search(following["text"]) or following["end"]-line["start"] > 240:
                        break
                    last = following
                block = source[line["start"]:last["end"]]
                labelled = [item for item in LABELLED.finditer(block) if not PAST_LABEL.search(block[:item.start()])]
                if len(labelled) == 1:
                    amount = _money(labelled[0], source, line["start"])
                    if amount:
                        add(reference["invoice"], amount, line, last, "labelled-block")
                        continue
            warn("ambiguous-amount", "청구서에 대응하는 배분액을 하나로 확인하지 못했습니다.", line)
    identifiers = [row["invoiceId"] for row in result["suggestions"]]
    if len(identifiers) != len(set(identifiers)):
        warn("duplicate-invoice", "같은 청구서가 반복됩니다. 원문을 직접 검토해 주세요.")
    if not 2 <= len(identifiers) <= 10:
        warn("candidate-count", "명시적으로 대응하는 배분 후보 2~10건을 확인해 주세요.")
    result["canApply"] = not result["warnings"]
    if not result["canApply"]:
        result["tableTotals"] = []
    result["suggestions"] = result["suggestions"][:10]
    return result


def bind_review(text, selected, expected_sha):
    result = analyze(text)
    if result["sourceSHA256"] != expected_sha:
        raise ValueError("송금 안내 원문이 바뀌었습니다. 다시 분석하거나 직접 검토해 주세요.")
    if not result["canApply"]:
        raise ValueError("원문 배분 후보를 확인할 수 없습니다. 직접 검토한 항목으로 입력해 주세요.")
    allowed = {(row["invoiceId"], row["amount"]): row for row in result["suggestions"]}
    keys = [(row["invoiceId"], row["amount"]) for row in selected]
    if len(keys) != len(set(keys)) or any(key not in allowed for key in keys):
        raise ValueError("검토한 배분액이 원문의 명시된 후보와 다릅니다. 수정한 항목은 직접 검토로 입력해 주세요.")
    review = {"parserVersion": VERSION, "sourceSHA256": result["sourceSHA256"], "offsetUnit": result["offsetUnit"],
              "selected": [allowed[key] for key in keys], "notSelected": [value for key, value in allowed.items() if key not in keys]}
    if result["tableTotals"]:
        review["tableTotals"] = result["tableTotals"]
    return review
