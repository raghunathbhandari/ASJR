"""Offline browser regression with the real V1 vendor chart library.

All API calls are fixture-only; all real browser network requests are blocked.
Run on an isolated checkout, not the running dashboard.
"""
import os
import base64
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from preview import PreviewHub
from test_preview import FakeCollector, tape

ROOT=Path(__file__).resolve().parent
capture_dir=os.environ.get('ASJR_BROWSER_SCREENSHOTS')
def capture(page,name,review=False):
    if not capture_dir:return
    folder=Path(capture_dir)
    folder.mkdir(parents=True,exist_ok=True)
    page.evaluate("document.fonts.ready")
    page.screenshot(path=str(folder/(name+'.png')),animations='disabled',timeout=15000)
    # Fixture-only JPEG for reviewer inspection via CI log; no live data.
    if review:
        encoded=base64.b64encode(page.screenshot(type='jpeg',quality=70,animations='disabled',timeout=15000)).decode()
        for i in range(0,len(encoded),1200):
            print('ASJR_UI_FIXTURE_JPEG '+encoded[i:i+1200])

V1=ROOT.parent/'ASJR_OrderFlow_v1'
vendor=Path(os.environ.get('ASJR_CHART_VENDOR',str(V1/'web/vendor/lightweight-charts.standalone.production.js')))
if not vendor.is_file():
    raise SystemExit('BLOCKED: exact V1 vendor library required (ASJR_CHART_VENDOR)')
packet=PreviewHub(tape).sample(FakeCollector())
now=int(time.time())
start=now//300*300
for i,b in enumerate(packet['data']['bars']):
    b['time']=start-(309-i)*300
    b['footprint']=[dict(cents=10100,buy=3,sell=1,unknown=0)]
packet['data'].update(age=1,last_ts=now-1,volume_unit='contracts',bin_cents=25,day='2026-12-08',
    reference_levels={'pdh':102,'pdl':99,'poc_est':101,'vah_est':102,'val_est':99},
    reference_target_day='2026-12-08',
    weekly_levels={'2026-12-07':{'current':{'levels':{'high':103,'poc_est':101},'provisional':True},'previous':{'levels':{'low':98},'provisional':True}}},
    current_session_profile={'rows':[dict(price=101,volume=4,delta=2)],'coverage':'fixture'},
    previous_session_profile={'rows':[4,2],'bottom':100,'step':.25,'coverage':'fixture'})
source=(ROOT/'web/index.html').read_text()
scripts=re.findall(r'<script[^>]*src="([^"]+)"[^>]*></script>',source)
markup=re.sub(r'<script[^>]*src=[^>]*></script>|<link rel="stylesheet"[^>]*>', '',source)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1920,'height':1000})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    # Serve the fixture through an intercepted loopback origin. about:blank has
    # opaque origin and denies real localStorage; no network request is sent.
    fixture_url='http://localhost:8765/__browser_fixture__'
    def fixture_route(route):
        if route.request.url==fixture_url and route.request.is_navigation_request():
            route.fulfill(status=200,content_type='text/html',body=markup)
        else:
            route.abort()
    page.route('**/*',fixture_route)
    page.goto(fixture_url)
    page.add_style_tag(content=(ROOT/'web/style.css').read_text())
    page.evaluate('''packet=>{
      window.mockPacket=packet;window.requests=[];window.unexpected=[];
      window.WebSocket=class{constructor(url){window.mockSocket=this;this.params=new URLSearchParams(url.split('?')[1]);this.frames=this.params.get('frames').split(',').map(Number);setTimeout(()=>{for(const tf of this.frames){if(window.fixtureHoldSymbol===window.mockPacket.data.symbol){this.onmessage?.({data:JSON.stringify({type:'waiting',timeframe:tf})});continue;}const p=structuredClone(window.mockPacket);p.timeframe=tf;p.data.timeframe=tf;if(tf>=1440){const b=p.data.bars.at(-1);p.data.bars=[{...b,period_key:tf===1440?'2026-12-08':'2026-12-07',period_day:'2026-12-08',minute_count:30,footprint:[],delta:null,unknown:null}];p.data.vwap_points=[];p.data.bubbles=[];}this.onmessage?.({data:JSON.stringify(p)});}this.onmessage?.({data:JSON.stringify({type:'account',symbol:'MES',epoch:0,revision:1,capability:false,age:0,state:{connected:true,mode:'PAPER',symbol:'MES',contract:'MESZ6',conId:42,position:null,positions:[],orders:[],can_open:true,can_manage:true}})});},20)}close(){this.onclose?.()}};
      window.fetch=async(input,options={})=>{
       const u=new URL(String(input),'http://localhost:8765'),method=options.method||'GET';
       window.requests.push({path:u.pathname,method});
       const json=d=>new Response(JSON.stringify(d),{headers:{'Content-Type':'application/json'}});
       if(u.pathname==='/api/paper-account')return json({mode:'PAPER',filled:[{contract:'MESZ6',side:'BUY',filled:1,price:101,time:'Broker time',status:'Filled'}],fill_status:'Fixture completed orders'});
       if(u.pathname==='/api/transaction-report')return json({start:u.searchParams.get('start'),end:u.searchParams.get('end'),coverage:'Fixture retained history',rows:[{contract:'MESZ6',side:'SELL',quantity:1,time:'2026-12-08T09:30:00Z',price:102,gross:5,currency:'USD',commission:null,realized:null}]});
       if(u.pathname==='/api/visual/settings'&&method==='GET')return json({multiple_trades:true,multiple_pending_orders:true});
       if(u.pathname==='/api/select'&&method==='POST'){
        const {symbol}=JSON.parse(options.body);
        if(!['MES','COHR','AMD'].includes(symbol))throw Error('Invalid fixture symbol');
        window.selectedRequests=(window.selectedRequests||[]).concat(symbol);
        window.mockPacket.data.symbol=symbol;window.mockPacket.data.contract=symbol==='MES'?'MESZ6':symbol;
        return json({selected:symbol,desired:['MES','COHR']});
       }
       if(u.pathname==='/api/v2/tickers'){
        if(method==='GET')return json(window.fixtureMulti||{available:false});
        const body=JSON.parse(options.body);
        if(body.action!=='backfill'||body.symbol!=='AMD')throw Error('Unexpected ticker command');
        window.fixtureMulti.backfill.AMD={status:'QUEUED',windows:2};
        return json(window.fixtureMulti);
       }
       if(u.pathname==='/api/watchlist'&&method==='GET')return json(window.fixtureNavigation||{watchlist:['MES','AMD'],enabled:{MES:true,AMD:false},desired:['MES'],selected:'MES',futures:{MES:true,AMD:false}});
       if(u.pathname==='/api/v2/manual-candles'){
        if(method==='POST'){if(options.body!=='{}')throw Error('Unexpected downloader parameters');window.manualState='RUNNING';return json({state:'RUNNING',available:true,logs:['Fixture downloader started']});}
        return json({state:window.manualState||'IDLE',available:true,logs:window.manualState?['Fixture downloader started']:[]});
       }
       if(u.pathname==='/api/v2/trading-mode')return json({active_mode:'PAPER',paper_enabled:false,live_enabled:false,mes_quantity:1});
       if(u.pathname==='/api/v2/trading-mode/validate'){
        if(method!=='POST'||!['PAPER','LIVE'].includes(JSON.parse(options.body).mode))throw Error('Unexpected mode request');
        return json({active_mode:'PAPER',paper_enabled:false,live_enabled:false,requested_mode:JSON.parse(options.body).mode,valid:false,switch_ready:false,blockers:['LIVE execution adapter not implemented or approved']});
       }
       if(u.pathname==='/api/state'){const d=structuredClone(window.mockPacket.data);d.symbol=u.searchParams.get('symbol');d.timeframe=1;return json(d);}
       if(u.pathname==='/api/visual/activity')return json({events:[{ts:packet.data.last_ts,symbol:'MES',event:'TEST',detail:'fixture event'}],stream:'fixture',cursor:1});
       if(u.pathname==='/api/diagnostics')return json({time:'Fixture UK',overall:'PASS',checks:[{name:'V2 workspace',status:'PASS',evidence:'fixture',action:''}]});
       window.unexpected.push(u.pathname);throw Error('Unapproved fixture route '+u.pathname);
      };
    }''',packet)
    for url in scripts:
        rel=url.split('?')[0]
        if rel.endswith('lightweight-charts.standalone.production.js'):
            file=vendor
        elif rel.startswith('/mckv2-assets/'):
            file=ROOT/'web'/rel.rsplit('/',1)[-1]
        elif rel=='/static/diagnostics.js':
            file=V1/'web/diagnostics.js'
        else:
            raise AssertionError('Unexpected script '+rel)
        page.add_script_tag(content=file.read_text())
    expect(page.locator('#releaseVersion')).to_have_text('V'+(ROOT/'RELEASE_VERSION').read_text().strip())
    expect(page.locator('#instrument')).to_contain_text('MESZ6')
    expect(page.locator('#status')).to_have_text('Receiving')
    expect(page.locator('header > #toggleTrade')).to_have_text('Hide Trade')
    expect(page.locator('#mainMenu #toggleTrade')).to_have_count(0)
    page.click('#toggleTrade')
    expect(page.locator('#toggleTrade')).to_have_text('Show Trade')
    expect(page.locator('#trade')).to_be_hidden()
    expect(page.locator('#toggleTrade')).to_have_attribute('aria-pressed','false')
    page.click('#toggleTrade')
    expect(page.locator('#trade')).to_be_visible()
    expect(page.locator('#toggleTrade')).to_have_text('Hide Trade')
    expect(page.locator('#toggleTrade')).to_have_attribute('aria-pressed','true')
    expect(page.locator('#paperCapability')).to_have_text('Execution disabled by server')
    # Order management was deliberately moved to its own page.
    expect(page.locator('#paperSummary, #paperArm, #runningBlotter, #historyRows')).to_have_count(0)
    expect(page.locator('#paperPnl')).to_have_text('Flat')
    expect(page.locator('#tradeQty')).to_have_value('1')
    expect(page.locator('#tradeQty')).to_be_disabled()
    assert page.evaluate("window.requests.every(r=>r.path!=='/api/visual/state'&&r.path!=='/api/v2/paper/capability')")
    assert page.evaluate("window.mockSocket.params.get('history')==='500'")
    for k in ['candle','vwap','footprint']:
        expect(page.locator('#'+k)).to_be_visible()
        expect(page.locator('#'+k+'Legend')).not_to_be_empty()
    expect(page.locator('#lastPrice')).to_contain_text('101.00')
    for k in ['candle','vwap','footprint']:
        expect(page.locator('[data-panel-tf='+k+'] option')).to_have_count(7)
        expect(page.locator('[data-mode='+k+'] option')).to_have_count(5)
        # An actual painted overlay is required, not just a visible empty canvas.
        page.wait_for_function("""id=>{const c=document.getElementById(id),ctx=c.getContext('2d');if(!c.width||!c.height)return false;const d=ctx.getImageData(0,0,c.width,c.height).data;let opaque=0;for(let i=3;i<d.length;i+=4)if(d[i]>200&&++opaque>1000)return getComputedStyle(c).zIndex==='2';return false;}""",arg=k)
    def assert_chart_headers():
        for k in ['candle','vwap','footprint']:
            assert page.evaluate("""id=>{const section=document.getElementById(id+'Host').closest('.chart'),heading=section.querySelector('.chart-heading'),tools=section.querySelector('.panel-tools'),plot=document.getElementById(id+'Host');const a=heading.getBoundingClientRect(),b=tools.getBoundingClientRect(),c=plot.getBoundingClientRect();return heading.contains(tools)&&b.top>=a.top-1&&b.bottom<=a.bottom+1&&a.bottom<=c.top+1&&b.right<=section.getBoundingClientRect().right+1}""",k)
    assert_chart_headers()
    for k in ['candle','vwap']:
        assert page.evaluate("""id=>{const r=document.getElementById(id+'Readout'),d=r.closest('.chart-detail'),p=document.getElementById(id+'Host');const before=p.getBoundingClientRect().height,info=r.querySelector('.flow-info'),old=info.textContent;try{info.textContent='Long readout '.repeat(50);return d.getBoundingClientRect().height===22&&getComputedStyle(r).flexWrap==='nowrap'&&p.getBoundingClientRect().height===before&&r.scrollWidth>r.clientWidth}finally{info.textContent=old}}""",k)
    expect(page.locator('#quoteRows tr')).to_have_count(25)
    expect(page.locator('#quoteRows .bid-live')).to_have_count(0)
    expect(page.locator('#quoteRows .ask-live')).to_have_count(0)
    capture(page,'01-desktop-dark',review=True)
    # All optional analysis is off by default; the popup only changes local rendering.
    page.click('#openAnalysis')
    expect(page.locator('#analysisDialog')).to_be_visible()
    expect(page.locator('[data-analysis]')).to_have_count(8)
    assert page.locator('[data-analysis]:checked').count()==0
    page.locator('[data-analysis=stats]').check()
    page.locator('[data-analysis=cvd]').check()
    page.click('#closeAnalysis')
    expect(page.locator('#openAnalysis')).to_have_attribute('aria-pressed','true')
    expect(page.locator('#footprintReadout .flow-info')).to_contain_text('Δ%')
    page.click('#openAnalysis')
    for key in ['tickVP','imbalance','nodes','splitVP','candidates','largeTrades']:
        page.locator('[data-analysis='+key+']').check()
    page.locator('#analysisMinTrade').fill('50')
    page.locator('#analysisMinTrade').press('Tab')
    page.click('#closeAnalysis')
    assert page.evaluate("()=>localStorage.getItem('asjr.mckv2.analysis.minTrade')==='50'")
    page.click('#openAnalysis')
    page.click('#analysisReset')
    assert page.locator('[data-analysis]:checked').count()==0
    page.click('#closeAnalysis')
    expect(page.locator('#openAnalysis')).to_have_attribute('aria-pressed','false')
    expect(page.locator('#footprintReadout .flow-info')).not_to_contain_text('Δ%')
    for mode in ['line','balloon','footprint','normal']:
        page.select_option('[data-mode=candle]',mode)
        page.click('[data-fit=candle]')
    page.click('[data-review=footprint]')
    expect(page.locator('#reviewFootprint')).to_contain_text('101.00')
    page.click('#closeReview')
    expect(page.locator('#middleWatch')).to_be_visible()
    expect(page.locator('#watchRows')).to_contain_text('MES')
    expect(page.locator('#middleTrade')).to_be_hidden()
    page.click('#tradeTab')
    expect(page.locator('#middleTrade')).to_be_visible()
    page.click('#buyDraft')
    expect(page.locator('#entry')).to_be_disabled()
    page.click('#limitDraft')
    expect(page.locator('#entry')).to_have_value('101.00')
    expect(page.locator('#tp')).to_have_value('116.00')
    expect(page.locator('#draftRisk')).to_contain_text('50.00')
    page.locator('#entry').fill('7,263.25');page.locator('#entry').press('Tab')
    expect(page.locator('#entry')).to_have_value('7,263.25')
    page.locator('#entry').fill('101');page.locator('#entry').press('Tab')
    expect(page.locator('#entry')).to_have_value('101.00')
    # Put all three prices within the fixture's visible scale, then drag real DOM handles.
    for field,value in [('sl','100'),('tp','102')]:
        page.locator('#'+field).fill(value);page.locator('#'+field).press('Tab')
    def draft_handle(field):
        return page.locator('#draftOrderLayer [data-field='+field+'] button')
    for field in ['entry','sl','tp']:expect(draft_handle(field)).to_be_visible()
    def drag_draft(field,delta):
        before=float(page.locator('#'+field).input_value())
        handle=draft_handle(field)
        expect(handle).to_be_enabled()
        handle.hover()
        box=handle.bounding_box()
        x=box['x']+box['width']/2;y=box['y']+box['height']/2
        assert page.evaluate('p=>document.elementFromPoint(p.x,p.y)?.closest("[data-field]")?.dataset.field',{'x':x,'y':y})==field
        page.mouse.move(x,y);page.mouse.down()
        expect(page.locator('#okDraft')).to_be_disabled()
        page.mouse.move(x,y+delta,steps=5);page.mouse.up()
        after=float(page.locator('#'+field).input_value())
        assert after!=before,(field,before,after,delta)
        assert abs(after*4-round(after*4))<1e-6
    # Move each by one tick using chart-coordinate distance between known levels.
    tp_y=draft_handle('tp').bounding_box()['y'];sl_y=draft_handle('sl').bounding_box()['y']
    tick_px=(sl_y-tp_y)/8
    assert tick_px>0
    drag_draft('entry',-tick_px)
    drag_draft('tp',-tick_px)
    drag_draft('sl',tick_px)
    # Pointer cancellation restores the pre-drag value; no order request.
    original=page.locator('#entry').input_value()
    box=draft_handle('entry').bounding_box();x=box['x']+box['width']/2;y=box['y']+box['height']/2
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x,y+tick_px,steps=4)
    page.locator('#draftOrderLayer [data-field=entry]').dispatch_event('pointercancel',{'pointerId':1})
    page.mouse.up()
    expect(page.locator('#entry')).to_have_value(original)
    capture(page,'02-desktop-trade-draft')
    expect(page.locator('#okDraft')).to_have_text('OK')
    retained=page.locator('#entry').input_value()
    page.click('#okDraft')
    expect(page.locator('#draftStatus')).to_contain_text('Paper execution disabled by server — no order sent. Draft retained.')
    expect(page.locator('#entry')).to_have_value(retained)
    assert page.evaluate("window.requests.every(r=>r.path!=='/api/v2/paper/order')")
    page.click('#cancelDraft')
    page.click('#sellDraft');page.click('#marketDraft')
    expect(page.locator('#entry')).to_be_disabled()
    expect(draft_handle('entry')).to_be_disabled()
    page.click('#cancelDraft')
    expect(page.locator('#entry')).to_have_value('')
    expect(page.locator('#okDraft')).to_be_disabled()
    page.click('[data-candle=footprint][data-step="-1"]')
    expect(page.locator('#footprintReadout .bar-info')).to_contain_text('Selected')
    page.click('[data-candle=footprint][data-step="0"]')
    # Observe actual renderer state, not only the button or a pure helper.
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','5')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-labels','5')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-axis-tags','5')
    # Record real canvas fillText calls on the main overlay, including after redraw.
    page.evaluate("""()=>{const c=document.querySelector('#footprint').getContext('2d'),old=c.fillText.bind(c);window.mainPaintText=[];c.fillText=(t,...args)=>{window.mainPaintText.push(String(t));return old(t,...args);};}""")
    page.locator('[data-panel-labels=footprint]').uncheck()
    expect(page.locator('[data-panel-labels=footprint]')).not_to_be_checked()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','5')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-labels','0')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-axis-tags','0')
    page.evaluate('()=>{window.mainPaintText=[];panels.footprint.schedule();}')
    page.wait_for_function('()=>window.mainPaintText.length>0')
    assert page.evaluate("()=>!window.mainPaintText.some(t=>/^(PDH|PDL|POC|VAH|VAL)/.test(t))")
    page.locator('[data-panel-labels=footprint]').check()
    expect(page.locator('[data-panel-labels=footprint]')).to_be_checked()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-labels','5')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-axis-tags','5')
    page.wait_for_function("()=>window.mainPaintText.some(t=>t==='PDH')")
    page.locator('[data-panel-lines=footprint]').uncheck()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','0')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-labels','0')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-axis-tags','0')
    expect(page.locator('[data-panel-lines=candle]')).to_be_checked()
    expect(page.locator('[data-panel-lines=vwap]')).to_be_checked()
    page.locator('[data-panel-lines=footprint]').check()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','5')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-labels','5')
    page.locator('[data-panel-lines=candle]').uncheck()
    expect(page.locator('#candle')).to_have_attribute('data-reference-lines','0')
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','5')
    page.locator('[data-panel-lines=candle]').check()
    page.locator('[data-panel-weekly=footprint]').check()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','8')
    page.locator('[data-panel-lines=footprint]').uncheck()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','3')
    expect(page.locator('#candle')).to_have_attribute('data-reference-lines','5')
    page.locator('[data-panel-weekly=footprint]').uncheck()
    expect(page.locator('#footprint')).to_have_attribute('data-reference-lines','0')
    page.locator('[data-panel-lines=footprint]').check()
    page.select_option('[data-panel-tf=candle]','1440')
    expect(page.locator('#candleTf')).to_have_text('1D')
    expect(page.locator('[data-mode=candle]')).to_be_disabled()
    page.select_option('[data-panel-tf=vwap]','10080')
    expect(page.locator('#vwapTf')).to_contain_text('1W')
    expect(page.locator('[data-mode=vwap]')).to_be_disabled()
    page.select_option('[data-panel-tf=candle]','5')
    page.select_option('[data-panel-tf=vwap]','5')
    expect(page.locator('#candleTf')).to_have_text('5m')
    expect(page.locator('[data-mode=candle]')).to_be_enabled()
    page.locator('#mainMenu summary').click()
    page.locator('#mainMenu').evaluate("e=>document.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))")
    assert not page.locator('#mainMenu').evaluate('e=>e.open')
    page.locator('#mainMenu summary').click()
    page.select_option('#theme','light')
    page.select_option('#scheme','purple-green')
    assert page.locator('body').get_attribute('data-theme')=='light'
    page.click('#openLogs')
    page.click('[data-log-tab=data]')
    expect(page.locator('#manualCandleDownload')).to_be_enabled()
    page.click('#manualCandleDownload')
    expect(page.locator('#manualCandleStatus')).to_contain_text('RUNNING')
    expect(page.locator('#manualCandleDownload')).to_be_disabled()
    assert page.evaluate("()=>window.requests.filter(r=>r.path==='/api/v2/manual-candles'&&r.method==='POST').length===1")
    page.evaluate("window.manualState='COMPLETE'")
    expect(page.locator('#manualCandleDownload')).to_be_enabled(timeout=10000)
    page.click('[data-log-tab=ibkr]')
    expect(page.locator('#activityLog')).to_contain_text('fixture event')
    page.click('#closeLogs')
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.click('#tradeSettings')
    expect(page.locator('#settingsMessage')).to_contain_text('Shared with V1')
    assert page.locator('#multipleTrades').is_checked()
    page.click('#closeSettings')
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.click('#addTicker')
    expect(page.locator('#primaryTickerEntries')).to_contain_text('MES')
    expect(page.locator('#secondaryTickerEntries')).to_contain_text('AMD')
    expect(page.locator('#primaryTickerEntries')).not_to_contain_text('AMD')
    expect(page.locator('#secondaryTickerEntries')).not_to_contain_text('MES')
    expect(page.locator('#saveTicker')).to_be_disabled()
    expect(page.locator('#secondaryTickerNote')).to_contain_text('Secondary candle service is not active')
    page.click('#cancelTicker')
    page.evaluate("""()=>{window.fixtureMulti={available:true,registry:{revision:1,primary:[{symbol:'MES',enabled:true}],secondary:[{instrument:{symbol:'AMD'},enabled:true}],secondary_capacity:5},watch_rows:[{symbol:'AMD',status:'LIVE'}],add_jobs:{},backfill:{AMD:{status:'NO QUEUED GAPS',windows:0}}}}""")
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.click('#addTicker')
    page.locator('#secondaryTickerEntries button',has_text='Backfill').click()
    expect(page.locator('#tickerMessage')).to_contain_text('AMD · Queued')
    assert page.evaluate("document.querySelector('#tickerMessage').nextElementSibling.id==='tickerEntries'")
    page.evaluate("window.fixtureMulti.backfill.AMD={status:'RUNNING',windows:2}")
    expect(page.locator('#tickerMessage')).to_contain_text('Fetching historical candles',timeout=10000)
    page.evaluate("window.fixtureMulti.backfill.AMD={status:'WORKER STOPPED',windows:2}")
    expect(page.locator('#tickerMessage')).to_contain_text('not running',timeout=10000)
    page.click('#cancelTicker')
    page.evaluate("window.fixtureMulti=null")
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.locator('#mainMenu [data-health-check]').click()
    expect(page.locator('#diagnosticResult')).to_contain_text('V2 workspace')
    page.click('#closeDiagnostic')
    page.locator('#mainMenu').evaluate('e=>e.open=false')
    page.evaluate("window.mockSocket.onmessage({data:JSON.stringify({type:'waiting',timeframe:5})})")
    expect(page.locator('#status')).to_contain_text('waiting')
    expect(page.locator('#buyDraft')).to_be_disabled()
    page.evaluate("""()=>{
     const bar={...window.mockPacket.data.bars.at(-1),close:102};
     window.mockSocket.onmessage({data:JSON.stringify({type:'patch',timeframe:5,base_revision:1,revision:2,set:{age:1,last_ts:Math.floor(Date.now()/1000)},remove:[],bars:{start:309,tail:[bar]}})});
    }""")
    expect(page.locator('#status')).to_have_text('Receiving')
    expect(page.locator('#lastPrice')).to_contain_text('102.00')
    assert not errors,errors
    # Chart-mode and timeframe controls must not clear or refit other panels.
    page.evaluate("""()=>{
      window.scopeCalls=[];
      for(const id of ['candle','vwap','footprint'])for(const method of ['update','clear','fit']){
        const panel=panels[id],original=panel[method];
        panel[method]=function(...args){window.scopeCalls.push(id+':'+method);return original.apply(this,args)};
      }
    }""")
    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    page.evaluate("window.scopeCalls=[]")
    page.select_option('[data-mode=candle]','line')
    assert page.evaluate("window.scopeCalls.every(x=>x.startsWith('candle:'))"),page.evaluate('window.scopeCalls')
    page.select_option('[data-mode=candle]','normal')
    page.evaluate("window.scopeCalls=[]")
    page.select_option('[data-panel-tf=candle]','15')
    assert page.evaluate("window.scopeCalls.filter(x=>x.endsWith(':clear')||x.endsWith(':fit')).every(x=>x.startsWith('candle:'))"),page.evaluate('window.scopeCalls')
    assert not errors,errors
    expect(page.locator('#candleTf')).to_have_text('15m')
    expect(page.locator('#footprintTf')).to_have_text('5m')
    page.select_option('[data-panel-tf=vwap]','60')
    expect(page.locator('#vwapTf')).to_have_text('1H · captured-session estimate')
    expect(page.locator('#candleTf')).to_have_text('15m')
    assert page.evaluate('window.mockSocket.frames')==[5,15,60]
    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    page.evaluate("""()=>{
      window.scopeCalls=[];
      const b={...window.mockPacket.data.bars.at(-1),close:100.75};
      window.mockSocket.onmessage({data:JSON.stringify({type:'patch',timeframe:15,base_revision:1,revision:2,set:{age:1,last_ts:Math.floor(Date.now()/1000)},remove:[],bars:{start:309,tail:[b]}})});
    }""")
    page.wait_for_function("window.scopeCalls.includes('candle:update')")
    assert page.evaluate("window.scopeCalls.every(x=>x.startsWith('candle:'))"),page.evaluate('window.scopeCalls')
    page.evaluate("window.scopeCalls=[]")
    page.evaluate("window.mockSocket.onmessage({data:JSON.stringify({type:'waiting',timeframe:15})})")
    expect(page.locator('#candleTf')).to_contain_text('stale')
    expect(page.locator('#status')).to_have_text('Receiving')
    expect(page.locator('#buyDraft')).to_be_enabled()
    page.click('[data-tf="5"]')
    expect(page.locator('#candleTf')).to_have_text('5m')
    expect(page.locator('#vwapTf')).to_have_text('5m · captured-session estimate')
    assert page.evaluate('window.mockSocket.frames')==[5]
    page.click('[data-maximize=candle]')
    expect(page.locator('#mainChart')).to_be_hidden()
    expect(page.locator('[data-maximize=candle]')).to_have_text('Restore')
    page.click('[data-maximize=candle]')
    expect(page.locator('#mainChart')).to_be_visible()
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.check('#vwapBands')
    page.locator('#mainMenu').evaluate('e=>e.open=false')
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    page.click('#openTradingMode')
    expect(page.locator('#activeTradingMode')).to_contain_text('Active mode: PAPER')
    page.select_option('#requestedTradingMode','LIVE')
    page.click('#validateTradingMode')
    expect(page.locator('#tradingModeResult')).to_contain_text('LIVE execution adapter not implemented')
    expect(page.locator('#activeTradingMode')).to_contain_text('Active mode: PAPER')
    page.click('#closeTradingMode')
    # Dedicated pages remain linked; chart page never fetches account-history panels.
    page.locator('#mainMenu').evaluate('e=>e.open=true')
    for url in ['/static/order-management.html','/static/transaction-report.html']:
        link=page.locator('#mainMenu a[href="'+url+'"]')
        expect(link).to_be_visible()
        expect(link).to_have_attribute('target','_blank')
    page.locator('#mainMenu').evaluate('e=>e.open=false')
    expect(page.locator('[data-blotter]')).to_have_count(0)
    assert page.evaluate("window.requests.every(r=>r.path!=='/api/paper-account'&&r.path!=='/api/transaction-report')")
    for width,height in [(5120,1440),(3840,1080),(1920,1000)]:
        page.set_viewport_size({'width':width,'height':height})
        for ident in ['candleHost','vwapHost','footprintHost','quote']:
            expect(page.locator('#'+ident)).to_be_visible()
        page.wait_for_function("""()=>['candleHost','vwapHost','footprintHost','quote'].every(id=>{
            const r=document.getElementById(id).getBoundingClientRect();
            return r.width>60&&r.height>40&&r.left>=0&&r.right<=innerWidth+1;
        })""")
        assert_chart_headers()
        if width==3840:capture(page,'03-ultrawide-light')
        page.click('[data-maximize=footprint]')
        expect(page.locator('#left')).to_be_hidden()
        page.click('[data-maximize=footprint]')
        expect(page.locator('#left')).to_be_visible()
    # Live watchlist quote updates preserve the pointer target. Test a row not
    # present in the dropdown, then a primary row; all frames must follow.
    page.click('#watchTab')
    page.evaluate("""()=>{
      const rows=[{symbol:'MES',mode:'ticks',price:101,status:'LIVE'},{symbol:'COHR',mode:'ticks',price:100,status:'LIVE'},{symbol:'AMD',mode:'candles',price:99,status:'LIVE'}];
      window.mockPacket.data.watch_rows=rows;
      window.mockPacket.data.watchlist=['MES','COHR'];
      window.mockSocket.onmessage({data:JSON.stringify({type:'patch',timeframe:5,base_revision:1,revision:2,set:{watch_rows:rows,watchlist:['MES','COHR']},remove:[]})});
    }""")
    expect(page.locator('.watch-row[data-symbol="AMD"]')).to_be_visible()
    page.evaluate("""()=>{
      window.scopeCalls=[];window.savedWatchButton=document.querySelector('.watch-row[data-symbol="AMD"]');
      const rows=window.mockPacket.data.watch_rows.map(r=>({...r,price:r.price+1}));
      window.mockPacket.data.watch_rows=rows;
      window.mockSocket.onmessage({data:JSON.stringify({type:'patch',timeframe:5,base_revision:2,revision:3,set:{watch_rows:rows},remove:[]})});
    }""")
    expect(page.locator('.watch-row[data-symbol="AMD"]')).to_contain_text('100.00')
    assert page.evaluate("window.scopeCalls.length===0"),page.evaluate('window.scopeCalls')
    assert page.evaluate("window.savedWatchButton===document.querySelector('.watch-row[data-symbol=AMD]')")
    page.click('.watch-row[data-symbol="AMD"]')
    expect(page.locator('#instrument')).to_contain_text('AMD')
    expect(page.locator('.watch-row[data-symbol="AMD"]')).to_have_attribute('aria-current','true')
    page.click('.watch-row[data-symbol="COHR"]')
    expect(page.locator('#instrument')).to_contain_text('COHR')
    expect(page.locator('.watch-row[data-symbol="COHR"]')).to_have_attribute('aria-current','true')
    assert page.evaluate("window.selectedRequests.join(',')==='AMD,COHR'")
    expect(page.locator('#actionFeedbackText')).to_have_text('COHR · Selection confirmed by server')
    assert page.evaluate("['candle','vwap','footprint'].every(id=>panelState(id)?.symbol==='COHR')")
    # A disabled symbol with no chart snapshot must never trap navigation.
    page.evaluate("""()=>{
      window.fixtureHoldSymbol='AMD';
      window.mockPacket.data.enabled={MES:true,COHR:true,AMD:false};
      window.mockPacket.data.watch_rows=window.mockPacket.data.watch_rows.map(r=>r.symbol==='AMD'?{...r,enabled:false,status:'DISABLED'}:r);
      window.fixtureNavigation={watchlist:['MES','COHR','AMD'],enabled:{MES:true,COHR:true,AMD:false},selected:'AMD',watch_rows:window.mockPacket.data.watch_rows};
      window.mockSocket.onmessage({data:JSON.stringify({type:'patch',timeframe:5,base_revision:1,revision:2,set:{enabled:window.mockPacket.data.enabled,watch_rows:window.mockPacket.data.watch_rows},remove:[]})});
    }""")
    expect(page.locator('#ticker option[value=AMD]')).to_have_text('AMD (disabled)')
    page.select_option('#ticker','AMD')
    expect(page.locator('#status')).to_contain_text('DISABLED')
    expect(page.locator('#ticker')).to_be_enabled()
    expect(page.locator('#buyDraft')).to_be_disabled()
    expect(page.locator('.watch-row[data-symbol="COHR"]')).to_be_enabled()
    assert page.evaluate("state===null")
    page.click('.watch-row[data-symbol="COHR"]')
    expect(page.locator('#instrument')).to_contain_text('COHR')
    # A disabled symbol with stored bars remains viewable but not tradable.
    page.evaluate("""()=>{
      window.fixtureHoldSymbol=null;
      window.mockPacket.data.status='DISABLED';
      window.mockPacket.data.age=null;
    }""")
    page.select_option('#ticker','AMD')
    expect(page.locator('#instrument')).to_contain_text('DISABLED')
    page.wait_for_function("state?.symbol==='AMD' && state.bars.length>0")
    expect(page.locator('#buyDraft')).to_be_disabled()
    expect(page.locator('#ticker')).to_be_enabled()
    page.evaluate("window.mockPacket.data.status='RECEIVING';window.mockPacket.data.age=1;window.mockPacket.data.last_ts=Math.floor(Date.now()/1000)-1")
    page.select_option('#ticker','COHR')
    expect(page.locator('#instrument')).to_contain_text('COHR')
    expect(page.locator('#status')).to_have_text('Receiving')
    page.set_viewport_size({'width':390,'height':844})
    assert_chart_headers()
    page.click('[data-maximize=footprint]')
    expect(page.locator('#left')).to_be_hidden()
    page.click('[data-maximize=footprint]')
    expect(page.locator('#mainChart')).to_be_visible()
    expect(page.locator('#footprint')).to_be_visible()
    assert page.evaluate("window.requests.every(r=>r.path!=='/api/v2/paper/order')")
    # Isolated mocked acknowledgement: no chart reset, no socket reconnect,
    # one pending draft layer which hands off to the same broker overlay.
    page.set_viewport_size({'width':1920,'height':1000})
    page.evaluate("window.mockPacket.data.last_ts=Math.floor(Date.now()/1000)-1;window.mockPacket.data.age=1")
    page.evaluate("selectTicker('MES')")
    expect(page.locator('#instrument')).to_contain_text('MESZ6')
    expect(page.locator('#status')).to_have_text('Receiving')
    page.click('#tradeTab')
    page.evaluate("""()=>{
      window.fixtureBroker={connected:true,mode:'PAPER',symbol:'MES',contract:'MESZ6',conId:42,position:null,positions:[],orders:[],can_open:true,can_manage:true};
      paperView.acceptAccount({type:'account',symbol:'MES',epoch:0,revision:2,capability:true,age:0,state:window.fixtureBroker});
      const original=window.fetch;
      window.fetch=(input,options={})=>{
        const path=new URL(String(input),location.href).pathname;
        if(path!=='/api/v2/paper/order')return original(input,options);
        const request=JSON.parse(options.body);
        if(request.action!=='open'||request.symbol!=='MES'||request.quantity!==1||request.confirmed!==true)throw Error('Invalid simulated order');
        window.requests.push({path,method:'POST',fixture:true});
        return new Promise(resolve=>{
          window.resolveFixtureOrder=()=>{
            const orders=[['ENTRY',request.entry],['TP',request.tp],['SL',request.sl]].map(([role,price],i)=>({id:100+i,conId:42,role,price,kind:role==='SL'?'STP':'LMT',side:role==='ENTRY'?'BUY':'SELL',quantity:1,filled:0,status:'Submitted',owned:true,editable:true,cancellable:true}));
            window.fixtureBroker={...window.fixtureBroker,orders,can_open:false};
            resolve(new Response(JSON.stringify({outcome:'acknowledged',account_epoch:1,state:window.fixtureBroker}),{headers:{'Content-Type':'application/json'}}));
          };
        });
      };
    }""")
    expect(page.locator('#paperCapability')).to_contain_text('Paper route available')
    page.click('#buyDraft');page.click('#limitDraft')
    for field,value in [('sl','100'),('tp','102')]:
        page.locator('#'+field).fill(value);page.locator('#'+field).press('Tab')
    expect(page.locator('#draftOrderLayer .draft-order-line')).to_have_count(3)
    assert page.evaluate("""()=>[...document.querySelectorAll('#draftOrderLayer .draft-order-line')].every(line=>{
        const delta=line.querySelector('button').getBoundingClientRect().left-line.getBoundingClientRect().left;
        return Math.abs(delta-8)<2 && line.getBoundingClientRect().width>100;
    })""")
    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
    page.evaluate("""()=>{
      window.fixtureSocket=window.mockSocket;window.chartChanges=[];
      for(const id of ['candle','vwap','footprint'])for(const method of ['update','clear','fit']){
        const panel=panels[id],original=panel[method];
        panel[method]=function(...args){window.chartChanges.push(id+':'+method);return original.apply(this,args)};
      }
    }""")
    page.click('#okDraft')
    expect(page.locator('#draftOrderLayer [data-submitting=true]')).to_have_count(3)
    expect(page.locator('#okDraft')).to_be_disabled()
    expect(page.locator('#draftOrderLayer [data-field=entry] button')).to_contain_text('PENDING')
    assert page.evaluate("window.fixtureSocket===window.mockSocket&&window.chartChanges.length===0"),page.evaluate('window.chartChanges')
    expect(page.locator('#actionFeedbackText')).to_contain_text('Sending to broker')
    page.evaluate("window.resolveFixtureOrder()")
    expect(page.locator('#paperActionStatus')).to_contain_text('Broker request acknowledged')
    expect(page.locator('#actionFeedbackText')).to_contain_text('Broker request acknowledged — not a fill confirmation')
    page.click('#dismissActionFeedback')
    expect(page.locator('#actionFeedback')).to_be_hidden()
    expect(page.locator('#draftOrderLayer .draft-order-line')).to_have_count(0)
    expect(page.locator('#workingOrderLayer .working-order-line')).to_have_count(3)
    assert page.evaluate("""()=>[...document.querySelectorAll('#workingOrderLayer .working-order-line')].every(line=>{
        const delta=line.querySelector('button').getBoundingClientRect().left-line.getBoundingClientRect().left;
        return Math.abs(delta-8)<2 && line.getBoundingClientRect().width>100;
    })""")
    expect(page.locator('#workingOrderLayer [data-role=ENTRY] button').first).to_contain_text('BUY LIMIT')
    page.evaluate("""()=>{
      window.savedTp=document.querySelector('#workingOrderLayer [data-role=TP]');
      const orders=window.fixtureBroker.orders.map(o=>o.role==='TP'?{...o,price:102.25}:o);
      paperView.acceptAccount({type:'account',symbol:'MES',epoch:1,revision:2,capability:true,age:0,state:{...window.fixtureBroker,orders}});
    }""")
    expect(page.locator('#workingOrderLayer [data-role=TP] button').first).to_contain_text('102.25')
    assert page.evaluate("window.savedTp===document.querySelector('#workingOrderLayer [data-role=TP]')&&window.fixtureSocket===window.mockSocket&&window.chartChanges.length===0"),page.evaluate('window.chartChanges')
    assert page.evaluate("window.requests.filter(r=>r.path==='/api/v2/paper/order').length===1&&window.requests.find(r=>r.path==='/api/v2/paper/order').fixture===true")
    capture(page,'04-order-overlay-handoff')
    # Releasing a TP/SL drag is the confirmation: no dialog, no missing line,
    # same DOM node at the proposed price until broker acknowledgement.
    page.evaluate("""()=>{
      window.confirm=()=>{throw Error('Unexpected amendment confirmation')};
      const before=window.fetch;
      window.fetch=(input,options={})=>{
        const request=options.body?JSON.parse(options.body):{};
        if(new URL(String(input),location.href).pathname!=='/api/v2/paper/order'||request.action!=='modify')return before(input,options);
        if(request.confirmed!==true||request.order_id!==101||request.expected_price!==102.25||request.price!==102.5)throw Error('Bad modify fixture');
        window.requests.push({path:'/api/v2/paper/order',method:'POST',fixture:true});
        return new Promise(resolve=>{window.resolveAmend=()=>resolve(new Response(JSON.stringify({outcome:'acknowledged',account_epoch:2,state:{...window.fixtureBroker,orders:window.fixtureBroker.orders.map(o=>o.id===101?{...o,price:102.5}:o)}}),{headers:{'Content-Type':'application/json'}}))});
      };
      paperView.amendLine(paperView.lines().find(r=>r.role==='TP'),102.5);
    }""")
    expect(page.locator('#workingOrderLayer [data-role=TP] button').first).to_contain_text('PENDING')
    expect(page.locator('#workingOrderLayer [data-role=TP] button').first).to_contain_text('102.50')
    expect(page.locator('#workingOrderLayer .working-order-line')).to_have_count(3)
    assert page.evaluate("window.savedTp===document.querySelector('#workingOrderLayer [data-role=TP]')&&window.chartChanges.length===0")
    page.evaluate("window.resolveAmend()")
    expect(page.locator('#workingOrderLayer [data-role=TP] button').first).not_to_contain_text('PENDING')
    expect(page.locator('#workingOrderLayer [data-role=TP] button').first).to_contain_text('102.50')
    assert page.evaluate("window.savedTp===document.querySelector('#workingOrderLayer [data-role=TP]')&&window.fixtureSocket===window.mockSocket&&window.chartChanges.length===0")
    assert page.evaluate('window.unexpected.length===0'),page.evaluate('window.unexpected')
    assert not errors,errors
    browser.close()
print('PASS: actual vendor browser fixture; charts, data patch, dialogs, test draft, logs, recovery display, mobile, mocked order-overlay handoff; no broker orders')
