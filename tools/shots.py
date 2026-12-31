"""답사 화면 사진 찍기 (실제 지도 그림으로 확인용) → shots/<이름>.png  · 깃허브 자동 작업이 실행"""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, 'tools', 'shots.json')))
async def main():
    srv = subprocess.Popen([sys.executable, '-m', 'http.server', '8800'], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    os.makedirs(os.path.join(ROOT, 'shots'), exist_ok=True)
    async with async_playwright() as p:
        br = await p.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        for job in CFG['jobs']:
            pg = await br.new_page(viewport={'width': job.get('w', 1280), 'height': job.get('h', 800)})
            errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
            await pg.goto('http://localhost:8800/' + job['url'])
            try: await pg.wait_for_function("document.getElementById('status').textContent.includes('도로')", timeout=120000)
            except Exception as e: print('불러오기 시간 초과', job['url'], e)
            try: await pg.wait_for_function("tiles.every(t=>t.tex||t.fail)&&farTiles.filter(t=>t.tex).length>farTiles.length*0.9&&(typeof outTiles==='undefined'||outTiles.filter(t=>t.tex).length>=outTiles.length*0.9)", timeout=90000)
            except Exception as e: print('지도 그림 일부 못 받음', e)
            for v in job['views']:
                await pg.evaluate(v['js']); await pg.wait_for_timeout(v.get('wait', 2500))
                await pg.screenshot(path=os.path.join(ROOT, 'shots', v['name'] + '.png')); print('찍음', v['name'])
            print(job['url'], '오류', errs[:3]); await pg.close()
        await br.close()
    srv.terminate()
asyncio.run(main())
