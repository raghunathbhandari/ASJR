"""Optional browser regression: pip install playwright pillow; playwright install chromium.
Set ASJR_TEST_CHROMIUM to a compatible local Chromium executable if needed.
No broker, network feeds or real orders are used.
"""
import functools
import http.server
import io
import os
from pathlib import Path
import threading
from collections import Counter

from PIL import Image
from playwright.sync_api import sync_playwright

FIXTURE = r"""
window.chrome=window.chrome||{};
let receive;
window.chrome.webview={addEventListener:(n,fn)=>receive=fn,postMessage:m=>{
 if(m.type==="orderCancel"){document.body.dataset.orderCancel=JSON.stringify(m);return;}
 if(m.type==="exitDrag"){document.body.dataset.exitDrag=JSON.stringify(m);return;}
 if(m.type==="draftMove"){document.body.dataset.draftMove=JSON.stringify(m);return;}
 if(m.type==="error"){document.body.dataset.error=m.message;return;}
 if(m.type==="ready"){
  const bars=Array.from({length:1800},(_,i)=>{
    const open=150+Math.sin(i/10),close=open+(i%3===0?-.45:.45);
    return {time:1798452000+i*60,open,high:Math.max(open,close)+.2,low:Math.min(open,close)-.2,close,volume:3300,period_day:"2026-12-28",source:"historical"};
  });
  const frames={};
  for(const tf of [1,5,15,30,60])for(const r of ["a","r"]){
    const grouped=[];
    for(let i=0;i<bars.length;i+=tf){
      const a=bars.slice(i,i+tf);grouped.push({...a[0],high:Math.max(...a.map(b=>b.high)),low:Math.min(...a.map(b=>b.low)),close:a.at(-1).close,volume:a.reduce((n,b)=>n+b.volume,0)});
    }
    frames[tf+r]={timeframe:tf,bars:grouped,vwap_points:grouped.map(b=>({time:b.time,vwap:150}))};
  }
  setTimeout(()=>receive({data:{type:"snapshot",token:1,symbol:"TEST",day:"2026-12-28",frames,levels:{"2026-12-28":{scanner_levels:[{name:"PDH",price:151,color:"#eecc44",lineStyle:2,lineWidth:1}]}},previous:{bottom:149,step:.5,rows:[100,200,500]},current:{bottom:149,step:.5,rows:[{price:150,volume:300}]},summary:"Fixture"}}),50);
 }
 if(m.type==="rendered"){
  document.body.dataset.rendered="yes";
  receive({data:{type:"quote",token:1,price:151.25}});
 }
}};
window.addEventListener("error",e=>document.body.dataset.error=e.message);
window.sendFixture=m=>receive({data:m});
"""

def main():
    root = Path(__file__).resolve().parent / "MainChartWeb"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("ASJR_TEST_CHROMIUM") or None,
                                                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
            try:
                page = browser.new_page(viewport={"width": 1300, "height": 760}, device_scale_factor=1)
                page.add_init_script(FIXTURE)
                page.goto(f"http://127.0.0.1:{server.server_port}/index.html")
                page.wait_for_function("document.body.dataset.rendered==='yes'")
                page.wait_for_timeout(250)
                assert page.locator("body").get_attribute("data-error") is None
                for plot in page.locator(".plot").all():
                    overlay = plot.locator(".overlay")
                    assert overlay.evaluate("e=>getComputedStyle(e).pointerEvents") == "none"
                    im = Image.open(io.BytesIO(plot.screenshot())).convert("RGB")
                    pixels = Counter(im.getdata())
                    assert pixels[(56,185,120)] + pixels[(169,123,233)] > 100, "Candles hidden behind chart canvas"
                page.evaluate("""()=>window.sendFixture({type:'draft',token:1,lines:[{name:'Entry',price:150,color:'#ffffff',movable:true,orderId:0,canCancel:true,canDragTP:true,canDragSL:true,exitHandleVersion:7},{name:'SL',price:149.5,color:'#f66',movable:true},{name:'TP',price:150.5,color:'#6f6',movable:true}]})""")
                page.wait_for_function("document.querySelectorAll('#main .order-line').length===3")
                assert page.locator("#context1 .order-line,#context2 .order-line").count() == 0
                assert page.evaluate("""()=>Array.from(document.querySelectorAll('#main .order-line')).every(e=>{const p=panels[2],head=e.querySelector('.order-head').getBoundingClientRect(),price=e.querySelector('.order-price').getBoundingClientRect(),plot=p.plot.getBoundingClientRect();const w=e.getBoundingClientRect().width,style=getComputedStyle(e),g=parseFloat(style.getPropertyValue('--order-group-width')),pw=parseFloat(style.getPropertyValue('--order-price-width')),expected=Math.max(0,Math.min(.62*w,.80*w-g,w-pw-g-12));return Math.abs(head.left-plot.left-4-expected)<2&&head.right<price.left&&price.right<=plot.left+p.scale.axis&&getComputedStyle(e.querySelector('.order-price')).fontWeight==='700'&&getComputedStyle(e.querySelector('.order-price')).backgroundColor==='rgba(0, 0, 0, 0)'})""")
                assert page.locator("#main .order-cancel").count()==3
                assert page.locator("#main .order-exit").count()==2
                assert page.locator("#main .order-head.with-exits").count()==1
                for leg,dy in [("tp",-30),("sl",30)]:
                    grip=page.locator("#main .order-exit."+leg)
                    grip.click()
                    assert page.evaluate("document.body.dataset.exitDrag===undefined || JSON.parse(document.body.dataset.exitDrag).name!=="+repr(leg.upper()))
                    box=grip.bounding_box()
                    page.mouse.move(box["x"]+box["width"]/2,box["y"]+box["height"]/2)
                    page.mouse.down()
                    page.mouse.move(box["x"]+box["width"]/2,box["y"]+box["height"]/2+dy,steps=4)
                    page.mouse.up()
                    result=page.evaluate("JSON.parse(document.body.dataset.exitDrag)")
                    assert result["name"]==leg.upper() and result["orderId"]==0 and result["version"]==7 and result["token"]==1
                assert page.evaluate("document.body.dataset.orderCancel===undefined && document.body.dataset.draftMove===undefined")
                page.evaluate("""()=>window.sendFixture({type:'draft',token:1,lines:[{name:'Entry',caption:'Entry filled',price:150,color:'#66cc88',movable:false,canCancel:true,orderId:101,closePosition:true},{name:'SL',price:149.5,color:'#f66',movable:true,canCancel:true,orderId:103,ocaLinked:true},{name:'TP',price:150.5,color:'#6f6',movable:true,canCancel:true,orderId:102,ocaLinked:true}]})""")
                page.wait_for_function("document.querySelector('.order-label[title=\"Entry filled\"]')!==null && document.querySelectorAll('#main .order-cancel').length===3")
                assert page.locator("#context1 .order-cancel,#context2 .order-cancel").count()==0
                assert page.locator("#main .order-line.drag").count()==2
                # Working order lines must never freeze the main candle readout.
                plot_box = page.locator("#main .plot").bounding_box()
                latest_time = page.locator("#main .readout-time").inner_text()
                last_x = page.evaluate("panels[2].lastCandleX")
                page.mouse.move(plot_box["x"]+last_x-60,plot_box["y"]+20)
                page.wait_for_function("(latest)=>document.querySelector('#main .readout-time').textContent!==latest",arg=latest_time)
                first_hover = page.locator("#main .readout-time").inner_text()
                page.mouse.move(plot_box["x"]+last_x-120,plot_box["y"]+20)
                page.wait_for_function("(prior)=>document.querySelector('#main .readout-time').textContent!==prior",arg=first_hover)
                assert page.locator("#main .readout-field").count()==6
                assert page.locator("#main .readout-label").all_text_contents()==["O -","H -","L -","C -","Vol -","Δ -"]
                assert page.locator(".panel:not(#main) .readout-label").all_text_contents()==["O -","H -","L -","C -","Vol -"]*2
                assert page.locator("#main .readout-flow").evaluate("e=>Math.abs(e.getBoundingClientRect().top-e.previousElementSibling.getBoundingClientRect().top)<2")
                assert page.evaluate("document.body.dataset.draftMove===undefined"),"Readout hover sent an order request"

                assert page.locator("#main .order-label").filter(has_text="⛓").count()==2
                assert page.locator("#main .order-label").first.inner_text()=="Entry"
                assert page.locator("#main .order-price").first.inner_text()=="150.00"
                assert page.locator("#main .order-head span").first.evaluate("e=>getComputedStyle(e).fontSize")=="13px"
                page.locator("#main .order-cancel").first.click()
                assert page.evaluate("JSON.parse(document.body.dataset.orderCancel).orderId")==101
                assert page.evaluate("JSON.parse(document.body.dataset.orderCancel).token")==1
                handle=page.locator("#main .order-line.drag .order-label").first
                box=handle.bounding_box()
                page.mouse.move(box["x"]+8,box["y"]+6)
                page.mouse.down()
                page.mouse.move(box["x"]+8,box["y"]-12,steps=4)
                page.mouse.up()
                assert page.evaluate("JSON.parse(document.body.dataset.draftMove).name")=="SL"
                assert page.evaluate("JSON.parse(document.body.dataset.draftMove).orderId")==103
                page.evaluate("""()=>window.sendFixture({type:'draft',token:1,lines:[{name:'Entry',caption:'BUY filled #101',price:150,color:'#66cc88',movable:false,canCancel:true,orderId:101,closePosition:true},{name:'Entry',caption:'BUY filled #201',price:150,color:'#66cc88',movable:false,canCancel:true,orderId:201,closePosition:true},{name:'SL',caption:'SL #201',price:149.5,color:'#f66',movable:true,canCancel:true,orderId:203}]})""")
                page.wait_for_function("document.querySelector('.order-label[title=\"BUY filled #101\"]')!==null")
                second=page.locator("#main .order-line").filter(has=page.locator('.order-label[title="BUY filled #201"]'))
                first=page.locator("#main .order-line").filter(has=page.locator('.order-label[title="BUY filled #101"]'))
                assert abs(second.locator(".order-head").bounding_box()["x"]-first.locator(".order-head").bounding_box()["x"])<1
                assert abs(second.locator(".order-head").bounding_box()["y"]-first.locator(".order-head").bounding_box()["y"])>=23
                second.locator(".order-cancel").first.click()
                assert page.evaluate("JSON.parse(document.body.dataset.orderCancel).orderId")==201
                handle=page.locator("#main .order-line.drag .order-label").first
                box=handle.bounding_box()
                page.mouse.move(box["x"]+8,box["y"]+6)
                page.mouse.down()
                page.mouse.move(box["x"]+8,box["y"]-12,steps=4)
                page.mouse.up()
                assert page.evaluate("JSON.parse(document.body.dataset.draftMove).orderId")==203
                page.evaluate("()=>window.sendFixture({type:'draft',token:1,lines:[]})")
                assert page.locator(".hist-panel").count() == 2
                page.evaluate("""()=>{const t=snapshot.frames['1a'].bars.at(-1).time+60; const row={time:t,open:150,high:152,low:149,close:151.5,volume:120,buy:80,sell:30,unknown:10,period_day:'2026-12-28',rth:true,buckets:{}}; for(const tf of [1,5,15,30,60])row.buckets[tf]=t;window.sendFixture({type:'liveMinutes',token:1,rows:[row],status:'Live trade ticks',generation:1,prints:[{seq:1,time:t+2,price:151.5,size:80,side:1},{seq:2,time:t+3,price:150,size:30,side:-1}]});}""")
                page.wait_for_function("panels.every(p=>p.chart.bars.at(-1).close===151.5)")
                assert page.evaluate("panels[2].chart.bars.at(-1).delta") == 50
                page.evaluate("panels[2].chart.fit()")
                def open_indicators():
                    page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                    page.get_by_role("button",name="Indicators…").click()
                    return page.locator(".indicator-settings")
                menu=open_indicators()
                assert page.locator(".big-trade-button").count()==0
                big=menu.locator("details").filter(has=page.get_by_text("Big Trades",exact=True))
                big.locator("summary").click()
                big.locator("input[type=number]").first.fill("50")
                big.locator("select").select_option("circle")
                menu.get_by_role("button",name="Apply").click()
                page.wait_for_function("document.querySelector('#main .big-trade-canvas').dataset.markers==='1'")
                assert page.locator("#main .big-trade-canvas").evaluate("e=>getComputedStyle(e).pointerEvents") == "none"
                menu=open_indicators()
                big=menu.locator("details").filter(has=page.get_by_text("Big Trades",exact=True))
                big.locator("summary").click()
                assert big.locator("select").input_value()=="circle"
                big.locator("input[type=number]").first.fill("90")
                big.locator("select").select_option("rectangle")
                menu.get_by_role("button",name="Apply").click()
                page.wait_for_function("document.querySelector('#main .big-trade-canvas').dataset.markers==='0'")
                assert page.evaluate("JSON.parse(localStorage.getItem('asjr-mainchart-panels')).bigTrades.TEST.min") == 90
                menu=open_indicators()
                menu.get_by_role("button",name="+ Add").click()
                menu.locator('input[name="period"]').fill("9")
                menu.get_by_role("button",name="Apply").click()
                assert page.locator("#main .study-legend").inner_text().find("EMA 9")>=0
                assert page.locator("#context1 .study-canvas,#context2 .study-canvas").count()==0
                menu=open_indicators()
                menu.locator(".indicator-add select").select_option("bb")
                menu.get_by_role("button",name="+ Add").click()
                menu.get_by_role("button",name="Apply").click()
                assert page.locator("#main .study-legend").inner_text().find("BB 20")>=0
                page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                settings=page.locator(".chart-settings")
                settings.locator('[name="chartTheme"]').select_option("light")
                settings.locator('[name="candleScheme"]').select_option("monk")
                settings.get_by_role("button",name="Apply").click()
                assert page.locator("body").get_attribute("data-theme")=="light"
                page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                settings.locator('[name="chartTheme"]').select_option("dark")
                settings.locator('[name="candleScheme"]').select_option("purple-green")
                settings.get_by_role("button",name="Apply").click()
                assert page.locator("#main .hist-title").nth(1).inner_text().find("classified live") >= 0
                grip = page.locator("#main .grip").first
                volume = page.locator("#main .hist-panel").first
                start = volume.bounding_box()["height"]
                box = grip.bounding_box()
                page.mouse.move(box["x"]+20,box["y"]+3)
                page.mouse.down()
                page.mouse.move(box["x"]+20,box["y"]-35,steps=5)
                page.mouse.up()
                assert volume.bounding_box()["height"] > start, "Volume height did not resize"
                page.locator("#main label").filter(has_text="Vol").first.click()
                assert not volume.is_visible()
                page.locator("#main label").filter(has_text="Vol").first.click()
                assert volume.is_visible()
                plot = page.locator("#main .plot")
                before = plot.screenshot()
                # Use real mouse input, not a programmatic range change.
                box = plot.bounding_box()
                page.mouse.move(box["x"]+box["width"]*.6, box["y"]+box["height"]*.55)
                page.mouse.wheel(0, -500)
                page.wait_for_timeout(250)
                assert before != plot.screenshot(), "Chart did not respond to scroll/zoom"
                # Reproduce the operator's ticker change after manually dragging
                # the price scale (which disables the library's autoscale).
                b = plot.bounding_box()
                page.mouse.move(b["x"]+b["width"]-20,b["y"]+b["height"]*.5)
                page.mouse.down()
                page.mouse.move(b["x"]+b["width"]-20,b["y"]+b["height"]*.7,steps=8)
                page.mouse.up()
                page.wait_for_timeout(200)
                page.evaluate("""()=>{const m=structuredClone(snapshot);m.token=2;m.symbol='TEST2';m.previous=null;m.current=null;m.levels={};for(const f of Object.values(m.frames)){for(const b of f.bars)for(const k of ['open','high','low','close'])b[k]+=100;for(const v of f.vwap_points)v.vwap+=100;}window.sendFixture(m);}""")
                page.wait_for_function("panels[2].chart.bars.at(-1).close > 249")
                page.wait_for_timeout(300)
                assert page.evaluate("()=>{const p=panels[2],y=p.scale.y(p.chart.bars.at(-1).close);return y>=0&&y<=p.scale.floor;}"), "Main chart retained previous ticker's price scale"
                im = Image.open(io.BytesIO(plot.screenshot())).convert("RGB")
                pixels = Counter(im.getdata())
                assert pixels[(56,185,120)] + pixels[(169,123,233)] > 100, "New ticker candles are off-screen"
                assert page.locator("body").get_attribute("data-error") is None
                # Right-click opens chart settings without sending broker messages.
                page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                settings=page.locator(".chart-settings")
                assert settings.is_visible()
                settings.locator('[name="chartType"]').select_option("renko")
                assert settings.locator('[name="brickSize"]').input_value()=="0.5"
                assert settings.locator('[name="reversalBoxes"]').input_value()=="2"
                settings.locator('[name="brickSize"]').fill("0.25")
                settings.locator('[name="reversalBoxes"]').select_option("3")
                settings.get_by_role("button",name="Apply").click()
                assert not settings.count()
                assert page.locator("#main .brick").input_value()=="0.25"
                assert page.evaluate("panels[2].chart.mode")=="renko"
                assert page.evaluate("JSON.parse(localStorage.getItem('asjr-mainchart-panels')).reversal")==3
                page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                assert settings.locator('[name="reversalBoxes"]').input_value()=="3"
                settings.get_by_role("button",name="Reset Renko defaults").click()
                assert settings.locator('[name="reversalBoxes"]').input_value()=="2"
                settings.get_by_role("button",name="Cancel").click()
                assert page.evaluate("JSON.parse(localStorage.getItem('asjr-mainchart-panels')).reversal")==3
                page.locator("#main .plot").click(button="right",position={"x":80,"y":80})
                settings.locator('[name="chartType"]').select_option("normal")
                settings.get_by_role("button",name="Apply").click()
                assert page.evaluate("panels[2].chart.mode")=="normal"
                page.locator("#context1 .plot").click(button="right",position={"x":50,"y":50})
                assert settings.locator('[name="timeframe"]').count()==1
                assert settings.locator('[name="chartType"]').count()==0
                assert settings.get_by_role("button",name="Indicators…").count()==0
                page.keyboard.press("Escape")
                assert not settings.count()
                # Top-level hide/show keeps the same chart objects and expands the main chart.
                width = page.locator("#workspace").bounding_box()["width"]
                page.evaluate("window.originalMain=panels[2].chart; window.sendFixture({type:'subcharts',visible:false})")
                page.wait_for_function("document.querySelector('#context1').hidden && document.querySelector('#context2').hidden")
                assert not page.locator("#context1").is_visible() and not page.locator("#context2").is_visible()
                assert abs(page.locator("#main").bounding_box()["width"]-width)<2
                assert page.evaluate("panels[2].chart===window.originalMain")
                page.evaluate("window.sendFixture({type:'subcharts',visible:true})")
                page.wait_for_function("!document.querySelector('#context1').hidden && !document.querySelector('#context2').hidden")
                assert page.locator("#context1").is_visible() and page.locator("#context2").is_visible()
                assert page.locator("#main").bounding_box()["width"]<width
                assert page.evaluate("panels[2].chart===window.originalMain")
                # Each panel persists its own timeframe in this WebView profile.
                selectors = {"context1":"30", "context2":"5", "main":"15"}
                for panel_id,value in selectors.items():
                    page.locator(f"#{panel_id} .bar select").first.select_option(value)
                page.reload()
                page.wait_for_function("document.body.dataset.rendered==='yes'")
                for panel_id,value in selectors.items():
                    assert page.locator(f"#{panel_id} .bar select").first.input_value()==value
                # MainChart 2 has a separate WebView2 profile; simulate isolated storage.
                second = browser.new_page(viewport={"width":1300,"height":760})
                second.add_init_script(FIXTURE)
                second.goto(f"http://127.0.0.1:{server.server_port}/index.html")
                second.wait_for_function("document.body.dataset.rendered==='yes'")
                for panel_id,value in {"context1":"60","context2":"15","main":"1"}.items():
                    assert second.locator(f"#{panel_id} .bar select").first.input_value()==value
                second.locator("#main .bar select").first.select_option("5")
                second.reload()
                second.wait_for_function("document.body.dataset.rendered==='yes'")
                assert second.locator("#main .bar select").first.input_value()=="5"
                assert page.locator("#main .bar select").first.input_value()=="15"
                second.close()
                print("PASS: real Chromium compositing shows candles in all three charts; scroll/zoom responds")
            finally:
                browser.close()
    finally:
        server.shutdown()

if __name__ == "__main__":
    main()
