"""SSLCommerz v4 client: session, validation, transaction query and refund.

Uses only the standard library. In "mock" mode no network call is made:
a local demo page plays the part of the gateway, so the whole flow can be
tried on a laptop without merchant credentials.
"""
import hashlib
import json
import logging
import uuid
from decimal import Decimal
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

log = logging.getLogger("payments.sslcommerz")

HOSTS = {"sandbox": "https://sandbox.sslcommerz.com", "live": "https://securepay.sslcommerz.com"}

# Demo charge rates used only in mock mode, to produce a realistic store_amount.
MOCK_METHODS = {
    "VISA-Dutch Bangla": ("Card", Decimal("2.50")),
    "MASTER-City Bank": ("Card", Decimal("2.50")),
    "BKASH-BKash": ("Mobile banking", Decimal("1.85")),
    "NAGAD-Nagad": ("Mobile banking", Decimal("1.50")),
    "DBBLMOBILEB-Dbbl Mobile Banking": ("Mobile banking", Decimal("1.75")),
    "IBBL-Islami Bank": ("Internet banking", Decimal("2.00")),
}


class GatewayError(Exception):
    pass


class SSLCommerz:
    def __init__(self, setting):
        self.setting = setting
        self.mode = setting.mode
        self.store_id = setting.store_id
        self.store_passwd = setting.store_password
        self.host = HOSTS.get(self.mode, "")

    @property
    def is_mock(self):
        return self.mode == "mock"

    # ---- low level
    def _get(self, path, params):
        params = {**params, "store_id": self.store_id, "store_passwd": self.store_passwd, "format": "json"}
        return self._call(Request(f"{self.host}{path}?{urlencode(params)}"))

    def _call(self, req):
        try:
            with urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (URLError, ValueError, TimeoutError) as exc:
            log.warning("SSLCommerz call failed: %s", exc)
            raise GatewayError(str(exc)) from exc

    # ---- API
    def create_session(self, payment, urls, customer):
        """Return the gateway page address for this payment."""
        if self.is_mock:
            return urls["mock"], f"MOCK-{uuid.uuid4().hex[:16]}"
        data = {
            "store_id": self.store_id, "store_passwd": self.store_passwd,
            "total_amount": f"{payment.amount:.2f}", "currency": payment.currency, "tran_id": payment.tran_id,
            "success_url": urls["success"], "fail_url": urls["fail"], "cancel_url": urls["cancel"],
            "ipn_url": urls["ipn"],
            "cus_name": customer["name"][:50], "cus_email": customer["email"], "cus_phone": customer["phone"],
            "cus_add1": customer.get("address", "Jolshiri Abashon"), "cus_city": "Dhaka", "cus_postcode": "1461",
            "cus_country": "Bangladesh",
            "shipping_method": "NO", "num_of_item": 1,
            "product_name": payment.description[:100], "product_category": payment.purpose,
            "product_profile": "non-physical-goods",
            "value_a": str(payment.pk), "value_b": payment.purpose,
        }
        req = Request(f"{self.host}/gwprocess/v4/api.php", data=urlencode(data).encode(), method="POST")
        res = self._call(req)
        if res.get("status") != "SUCCESS" or not res.get("GatewayPageURL"):
            raise GatewayError(res.get("failedreason") or "Gateway did not open a session")
        return res["GatewayPageURL"], res.get("sessionkey", "")

    def validate(self, val_id):
        """Order Validation API. Returns the gateway's JSON."""
        if self.is_mock:
            return self._mock_validate(val_id)
        return self._get("/validator/api/validationserverAPI.php", {"val_id": val_id, "v": 1})

    def query_by_tran_id(self, tran_id):
        """Transaction query API. Returns the latest element or {}."""
        if self.is_mock:
            from .models import Payment
            p = Payment.objects.filter(tran_id=tran_id).first()
            vid = (p.gateway_data or {}).get("mock_val_id") if p else None
            return self._mock_validate(vid) if vid else {"status": "PENDING"}
        res = self._get("/validator/api/merchantTransIDvalidationAPI.php", {"tran_id": tran_id})
        elements = res.get("element") or []
        valid = [e for e in elements if e.get("status") in ("VALID", "VALIDATED")]
        return (valid or elements or [{}])[0]

    def refund(self, bank_tran_id, amount, reference, remarks):
        if self.is_mock:
            return {"APIConnect": "DONE", "status": "success", "refund_ref_id": "MOCKREF" + uuid.uuid4().hex[:10]}
        return self._get("/validator/api/merchantTransIDvalidationAPI.php", {
            "bank_tran_id": bank_tran_id, "refund_amount": f"{amount:.2f}", "refund_remarks": remarks[:250],
            "refe_id": reference})

    def refund_status(self, refund_ref_id):
        if self.is_mock:
            return {"APIConnect": "DONE", "status": "refunded"}
        return self._get("/validator/api/merchantTransIDvalidationAPI.php", {"refund_ref_id": refund_ref_id})

    def verify_ipn_signature(self, post):
        """Check verify_sign of an IPN post (SSLCommerz md5 scheme)."""
        if self.is_mock:
            return True
        keys = (post.get("verify_key") or "").split(",")
        sign = post.get("verify_sign") or ""
        if not keys or not sign:
            return False
        data = {k: post.get(k, "") for k in keys}
        data["store_passwd"] = hashlib.md5(self.store_passwd.encode()).hexdigest()
        raw = "&".join(f"{k}={data[k]}" for k in sorted(data))
        return hashlib.md5(raw.encode()).hexdigest() == sign

    # ---- mock gateway
    def _mock_validate(self, val_id):
        from .models import Payment
        p = Payment.objects.filter(gateway_data__mock_val_id=val_id).first()
        if not p:
            return {"status": "INVALID_TRANSACTION"}
        method = p.gateway_data.get("mock_method", "VISA-Dutch Bangla")
        _label, rate = MOCK_METHODS.get(method, ("Card", Decimal("2.50")))
        store_amount = (p.amount * (Decimal(100) - rate) / Decimal(100)).quantize(Decimal("0.01"))
        return {
            "status": "VALID", "tran_id": p.tran_id, "val_id": val_id, "amount": f"{p.amount:.2f}",
            "store_amount": f"{store_amount:.2f}", "currency": "BDT", "currency_type": "BDT",
            "currency_amount": f"{p.amount:.2f}", "card_type": method, "card_brand": _label.upper(),
            "bank_tran_id": "MOCKBANK" + val_id[-8:], "risk_level": p.gateway_data.get("mock_risk", "0"),
            "risk_title": "Safe", "tran_date": "",
        }
