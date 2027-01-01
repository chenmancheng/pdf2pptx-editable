import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi import HTTPException, UploadFile
from starlette.requests import Request

from app import conversion_slot, export, local_requests


class LocalReleaseTests(unittest.IsolatedAsyncioTestCase):
    async def blocked(self, status, **headers):
        async def unexpected(request):
            self.fail("Body parser should not run")
        scope = {"type":"http","method":"POST","path":"/convert","scheme":"http",
                 "headers":[(b"host",b"127.0.0.1:8772"),
                            *((k.encode(),v.encode()) for k,v in headers.items())]}
        response = await local_requests(Request(scope), unexpected)
        self.assertEqual(response.status_code,status)
        return response

    async def test_external_origin(self):
        await self.blocked(403, origin="https://example.invalid")

    async def test_body_limit(self):
        await self.blocked(413, **{"content-length":str(101*1024**2)})

    async def test_busy_before_upload(self):
        with conversion_slot():
            response = await self.blocked(503)
            self.assertEqual(response.headers["Retry-After"],"5")

    def test_unlock_on_failure(self):
        with patch("app.convert",side_effect=RuntimeError("private details")):
            with self.assertRaises(HTTPException) as error:
                export(UploadFile(BytesIO(b"x")))
            self.assertEqual(error.exception.status_code,500)
            self.assertNotIn("private",error.exception.detail)
        with conversion_slot():
            with self.assertRaises(HTTPException) as error:
                with conversion_slot():
                    self.fail("second slot")
            self.assertEqual(error.exception.status_code,503)
