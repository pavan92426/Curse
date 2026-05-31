"""HTTP client for BuckWise API — reuses a single connection pool."""



from __future__ import annotations



import json

import os

from datetime import date

from typing import Any



import httpx



API_BASE = os.getenv("BUCKWISE_API_URL", "http://127.0.0.1:8000/api/v1")

TIMEOUT = 30.0





class ApiError(Exception):

    def __init__(self, message: str, status_code: int | None = None):

        super().__init__(message)

        self.status_code = status_code





def _detail_from_response(resp: httpx.Response) -> str:

    try:

        payload = resp.json()

        detail = payload.get("detail", resp.text)

    except Exception:

        detail = resp.text

    if isinstance(detail, (dict, list)):

        return json.dumps(detail)

    return str(detail)





class BuckWiseClient:

    def __init__(self, base_url: str = API_BASE):

        self.base_url = base_url.rstrip("/")

        self._client = httpx.Client(

            base_url=self.base_url,

            timeout=TIMEOUT,

            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),

        )



    def close(self) -> None:

        self._client.close()



    def _request(self, method: str, path: str, **kwargs) -> Any:

        timeout = kwargs.pop("timeout", None)

        try:

            resp = self._client.request(method, path, timeout=timeout, **kwargs)

            if resp.status_code >= 400:

                raise ApiError(_detail_from_response(resp), resp.status_code)

            if resp.status_code == 204:

                return None

            return resp.json()

        except httpx.ConnectError as e:

            raise ApiError(

                "Cannot reach API. Start backend: cd backend && uvicorn app.main:app --reload",

            ) from e

        except httpx.TimeoutException as e:

            raise ApiError(

                "Request timed out. The server may still be processing — wait and try again.",

            ) from e



    def _post_multipart(self, path: str, *, timeout: float, **kwargs) -> Any:

        try:

            resp = self._client.post(path, timeout=timeout, **kwargs)

            if resp.status_code >= 400:

                raise ApiError(_detail_from_response(resp), resp.status_code)

            return resp.json()

        except httpx.ConnectError as e:

            raise ApiError(

                "Cannot reach API. Start backend: cd backend && uvicorn app.main:app --reload",

            ) from e

        except httpx.TimeoutException as e:

            raise ApiError(

                "Request timed out. The server may still be processing — wait and try again.",

            ) from e



    def health(self) -> dict:

        return self._request("GET", "/health")



    def dashboard(self, period: str) -> dict:

        return self._request("GET", f"/dashboard/{period}")



    def advisor_report(self, period: str) -> dict:

        return self._request("GET", f"/advisor/{period}")



    def seed(self) -> dict:

        return self._request("POST", "/seed")



    def list_expenses(self, start: date | None = None, end: date | None = None, limit: int = 500) -> list[dict]:

        params: dict[str, Any] = {}

        if start:

            params["start"] = start.isoformat()

        if end:

            params["end"] = end.isoformat()

        rows = self._request("GET", "/expenses", params=params)

        return rows[:limit] if limit else rows



    def create_expense(self, payload: dict) -> dict:

        return self._request("POST", "/expenses", json=payload)



    def delete_expense(self, expense_id: int) -> None:

        self._request("DELETE", f"/expenses/{expense_id}")



    def list_categories(self) -> list[dict]:

        return self._request("GET", "/categories")



    def analytics_summary(self, period: str) -> dict:

        return self._request("GET", f"/analytics/summary/{period}")



    def import_preview(

        self, file_bytes: bytes, filename: str, mode: str = "auto", force_refresh: bool = False

    ) -> dict:

        return self._post_multipart(

            "/imports/preview",

            timeout=120.0,

            files={"file": (filename, file_bytes)},

            data={"mode": mode, "force_refresh": str(force_refresh).lower()},

        )



    def import_preview_batch(

        self,

        files: list[tuple[bytes, str]],

        mode: str = "auto",

        force_refresh: bool = False,

    ) -> dict:

        multipart = [("files", (name, data)) for data, name in files]

        return self._post_multipart(

            "/imports/preview-batch",

            timeout=180.0,

            files=multipart,

            data={"mode": mode, "force_refresh": str(force_refresh).lower()},

        )



    def import_commit(self, payload: dict) -> dict:

        return self._request("POST", "/imports/commit", json=payload)



    def import_excel(self, file_bytes: bytes, filename: str) -> dict:

        return self._post_multipart(

            "/imports/excel",

            timeout=60.0,

            files={"file": (filename, file_bytes)},

        )



    def import_pdf(self, file_bytes: bytes, filename: str) -> dict:

        return self._post_multipart(

            "/imports/pdf",

            timeout=60.0,

            files={"file": (filename, file_bytes)},

        )



    def import_image(self, file_bytes: bytes, filename: str) -> dict:

        return self._post_multipart(

            "/imports/image",

            timeout=90.0,

            files={"file": (filename, file_bytes)},

        )



    def import_api(self, body: dict) -> dict:

        return self._request("POST", "/imports/api", json=body)



    def list_watches(self) -> list[dict]:

        return self._request("GET", "/deals/watches")



    def create_watch(self, payload: dict) -> dict:

        return self._request("POST", "/deals/watches", json=payload)



    def delete_watch(self, watch_id: int) -> None:

        self._request("DELETE", f"/deals/watches/{watch_id}")



    def savings_insight(self, item_name: str) -> dict:

        return self._request("GET", f"/deals/insight/{item_name}")



    def refresh_deals(self) -> list[dict]:

        return self._request("POST", "/deals/refresh")



    def scan_recent_deals(self, limit: int = 10, force_refresh: bool = False) -> dict:

        return self._request(

            "POST",

            "/deals/scan-recent",

            params={"limit": limit, "force_refresh": force_refresh},

            timeout=120.0,

        )



    def get_settings(self) -> dict:

        return self._request("GET", "/settings")



    def update_settings(self, payload: dict) -> dict:

        return self._request("PATCH", "/settings", json=payload)



    def list_countries(self) -> list[dict]:

        return self._request("GET", "/settings/countries")

