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
    def test_preview_splits_embedded_newlines_before_measuring(self):
        from pptx import Presentation
        from pptx.util import Inches
        from preview040 import preview
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box = slide.shapes.add_textbox(0, 0, Inches(6), Inches(2))
        box.text_frame.paragraphs[0].add_run().text = "Mars\nMap\n"
        data = BytesIO()
        deck.save(data)
        with patch("preview040._font") as font:
            font.return_value.getlength.return_value = 30
            with patch("preview040.ImageDraw.ImageDraw.text"):
                preview(data.getvalue(), 1)
            measured = font.return_value.getlength.call_args_list
            self.assertEqual([c.args[0] for c in measured], ["Mars", "Map"])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(app.os.environ, PILOT_STATE=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_bounded_queue_and_links(self):
        with patch.object(app, 'jobs', {}), patch.object(app.pool, 'submit'):
            ids = [app.submit(UploadFile(BytesIO(b'data')))['id'] for _ in range(4)]
            with self.assertRaises(HTTPException) as exc:
                app.submit(UploadFile(BytesIO(b'data')))
            self.assertEqual(exc.exception.status_code, 429)
            self.assertEqual(json.loads(app.poll(ids[-1]).body)['ahead'], 3)
            deck = Response(b'PK123', headers={'X-Pages':'45'})
            app.spool.finish(ids[0], deck.body, dict(deck.headers))
            app.jobs[ids[0]].update(state='done',headers=dict(deck.headers),size=5)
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

    def test_restart_recovery(self):
        with patch.object(app, 'jobs', {}), patch.object(app.pool, 'submit') as dispatch, patch.object(app, 'schedule_expiry'):
            key = app.submit(UploadFile(BytesIO(b'input')), True)['id']
            with patch.object(app,'build_deck',side_effect=app.RestartInterrupted):
                app.run_job(key)
            app.jobs.clear()
            app.recover_jobs()
            dispatch.assert_called_with(app.run_job, key)
            self.assertTrue(app.jobs[key]['recovered'])
            with patch.object(app,'build_deck',return_value=Response(b'output',headers={'X-Pages':'1'})) as build:
                app.run_job(key)
                self.assertEqual(build.call_args.args[:2], (b'input', True))
            app.jobs.clear()
            app.recover_jobs()
            self.assertEqual(app.poll(key, True).body,b'output')
            self.assertEqual(app.poll(key).headers['X-Preview-Id'],key)
            app.expire(key)
            self.assertEqual(app.spool.restore(), [])

    def test_expired_result(self):
        app.spool.enqueue('x', b'input',False)
        until = app.spool.finish('x', b'result', {'x-pages':'1'})
        with patch.object(app.spool, 'time', return_value=until+1):
            self.assertIsNone(app.spool.read('x'))
            self.assertFalse(app.spool.restore())
