"""Request-local reversible masking. Never serialize the vault to a client."""

import re
from collections import Counter
from ipaddress import IPv4Interface

from .models import RedactionVault

_TOKEN = re.compile(r"<(?:PHONE|ID_CARD|CREDIT_CODE|CIRCUIT_ID|GOV_IP|BANK_ACCT)_\d+>")

_AMOUNT = re.compile(
    r"(?:[¥￥$]|人民币|金额|报价|预算|总价|CNY|RMB|USD)\s*[:：]?\s*$", re.IGNORECASE
)
_PATTERN = re.compile(
    r"(?P<label>(?:电路|专线)(?:编号|代号|标识|ID|号)\s*[:：=]?\s*)(?P<value>[a-z0-9]+(?:[-_/][a-z0-9]+)*)"
    r"|(?P<CIRCUIT_ID>(?<![a-z0-9])[a-z]{2,6}-[a-z0-9]{2,8}-(?:MPLS(?:-VPN)?|OTN|SDWAN|IPRAN|VPN|PTN|MSTP|DIA|EPL)-[a-z0-9]+(?:-[a-z0-9]+)*)"
    r"|(?P<GOV_IP>(?<![\d.])(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168|59\.255)(?:\.\d{1,3}){2}(?:/\d{1,2})?(?!\d|\.\d|/\d))"
    r"|(?P<code>(?<![a-z0-9])(?=[a-z0-9]{0,17}\d)[a-z0-9]{18}(?![a-z0-9]))"
    r"|(?P<BANK_ACCT>(?<!\d)\d{16,20}(?!\d))"
    r"|(?P<PHONE>(?<!\d)(?:\+?86[- ]?)?(?:1[3-9]\d{9}|(?:0\d{2,3}|\(0\d{2,3}\))[- ]?\d{7,8})(?!\d))",
    re.IGNORECASE,
)


def _kind(match, prefix, suffix):
    kind = match.lastgroup
    if kind == "value":
        return "CIRCUIT_ID"
    if kind == "GOV_IP":
        try:
            IPv4Interface(match[0])
        except ValueError:
            return None
        if re.search(r"(?:条款|章节|第)\s*$", prefix) or re.match(
            r"\s*[章节条]", suffix
        ):
            return None
    if match[0].isdigit() and (
        _AMOUNT.search(prefix)
        or re.match(
            r"(?:\.\d+)?\s*(?:[万亿千]?元|人民币|美元|CNY|RMB|USD|[%％])",
            suffix,
            re.IGNORECASE,
        )
    ):
        return None
    if kind == "code":
        if re.search(r"(?:信用代码|信用码|税号)\s*[:：]?\s*$", prefix):
            return "CREDIT_CODE"
        if re.search(r"(?:账号|账户|卡号)\s*[:：]?\s*$", prefix):
            return "BANK_ACCT"
        if re.fullmatch(r"\d{17}[\dx]", match[0], re.IGNORECASE) and (
            re.match(
                r"\d{6}(?:18|19|20)\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])",
                match[0],
            )
            or "身份证" in prefix[-10:]
            or match[0][-1].upper() == "X"
            and match[0][:2] != "91"
        ):
            return "ID_CARD"
        if match[0].isdigit() and not match[0].startswith(("91", "92", "93")):
            return "BANK_ACCT"
        return "CREDIT_CODE"
    return kind


class GovEntPIIGuard:
    def redact(self, text):
        vault = RedactionVault()
        reserved = set(_TOKEN.findall(text))
        counters = Counter()
        seen = {}

        def replace(m):
            kind = _kind(
                m,
                text[max(0, m.start() - 32) : m.start()],
                text[m.end() : m.end() + 32],
            )
            if not kind:
                return m[0]
            value = m["value"] or m[0]
            key = kind, value
            if key not in seen:
                while True:
                    counters[kind] += 1
                    token = f"<{kind}_{counters[kind]}>"
                    if token not in reserved:
                        break
                seen[key] = token
                vault.replacements[token] = value
            return (m["label"] or "") + seen[key]

        return _PATTERN.sub(replace, text), vault

    def restore(self, text, vault):
        return _TOKEN.sub(lambda m: vault.replacements.get(m[0], m[0]), text)
