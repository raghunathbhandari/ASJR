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
  setTimeout(()=>receive({data:{type:"snapshot",token:1,symbol:"TEST",day:"2026-12-28",frames,levels:{"2026-12-28":{scanner_levels:[{name:"PDH",price:151,color:"#eecc44",lineStyle:2,lineWidth:1}]}},previous:{bottom:149,step:.5,rows:[100,200,500]},current:{rows:[{price:150,volume:300}]},summary:"Fixture"}}),50);
 }
 if(m.type==="rendered"){
  document.body.dataset.rendered="yes";
  receive({data:{type:"quote",token:1,price:151.25}});
 }
}};
window.addEventListener("error",e=>document.body.dataset.error=e.message);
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
                plot = page.locator("#main .plot")
                before = plot.screenshot()
                # Use real mouse input, not a programmatic range change.
                box = plot.bounding_box()
                page.mouse.move(box["x"]+box["width"]*.6, box["y"]+box["height"]*.55)
                page.mouse.wheel(0, -500)
                page.wait_for_timeout(250)
                assert before != plot.screenshot(), "Chart did not respond to scroll/zoom"
                assert page.locator("body").get_attribute("data-error") is None
                print("PASS: real Chromium compositing shows candles in all three charts; scroll/zoom responds")
            finally:
                browser.close()
    finally:
        server.shutdown()

if __name__ == "__main__":
    main()
