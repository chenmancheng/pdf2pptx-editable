import json
import unittest
from unittest.mock import patch
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import UploadFile, HTTPException, Response
import pilot_app as app
from cloud_progress import report


class PilotTests(unittest.TestCase):
    def test_bounded_queue_and_links(self):
        with patch.object(app, 'jobs', {}), patch.object(app.pool, 'submit'):
            ids = [app.submit(UploadFile(BytesIO(b'data')))['id'] for _ in range(4)]
            with self.assertRaises(HTTPException) as exc:
                app.submit(UploadFile(BytesIO(b'data')))
            self.assertEqual(exc.exception.status_code, 429)
            self.assertEqual(json.loads(app.poll(ids[-1]).body)['ahead'], 3)
            deck = Response(b'PK123', headers={'X-Pages':'45'})
            app.jobs[ids[0]].update(state='done',result=deck)
            state = app.poll(ids[0])
            self.assertEqual(json.loads(state.body), dict(ready=True, bytes=5))
            self.assertEqual(state.headers['X-Pages'],'45')
            self.assertEqual(app.poll(ids[0],True).body, b'PK123')
            self.assertEqual(json.loads(app.poll(ids[1]).body)['ahead'],0)
            app.expire(ids[0])
            with self.assertRaises(HTTPException) as gone:
                app.poll(ids[0])
            self.assertEqual(gone.exception.status_code,410)

    def test_actual_page(self):
        with TemporaryDirectory() as folder:
            f=Path(folder)/'progress'
            with patch.dict(app.os.environ, PILOT_PROGRESS=str(f)), patch.object(app,'jobs',{'k':dict(progress=f,state='running')}):
                report('render', 26, 45)
                self.assertEqual(json.loads(app.poll('k').body)['page'],26)

    def test_public_host_requires_auth(self):
        import asyncio
        from starlette.requests import Request
        from starlette.responses import Response
        async def ok(request):
            return Response(status_code=200)
        async def check():
            with patch.object(app,'public_host','pilot.test'), patch.dict(app.os.environ,PILOT_PASSWORD='test-only'):
                headers=[(b'host',b'pilot.test')]
                scope=dict(type='http',method='GET',path='/',headers=headers)
                self.assertEqual((await app.local_requests(Request(scope),ok)).status_code,401)
                scope['headers'].append((b'authorization', b'Basic '+app.base64.b64encode(b'pilot:test-only')))
                self.assertEqual((await app.local_requests(Request(scope),ok)).status_code,200)
        asyncio.run(check())

