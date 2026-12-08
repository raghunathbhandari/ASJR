"""Optional local Chromium smoke using explicit offline fixtures (no broker/network)."""
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
from preview import PreviewHub
from test_preview import FakeCollector, tape

ROOT=Path(__file__).resolve().parent
packet=PreviewHub(tape).sample(FakeCollector())
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1920,'height':700})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content((ROOT/'web/index.html').read_text().replace('<link rel="stylesheet" href="/mckv2-assets/style.css?v=2">','').replace('<script src="/mckv2-assets/app.js?v=2" defer></script>',''))
    page.add_style_tag(content=(ROOT/'web/style.css').read_text())
    page.evaluate('''packet=>{window.mockPacket=packet;window.WebSocket=class {constructor(){window.mockSocket=this;setTimeout(()=>this.onmessage?.({data:JSON.stringify(window.mockPacket)}),20)} close(){this.onclose?.()}}}''',packet)
    page.add_script_tag(content=(ROOT/'web/app.js').read_text())
    page.wait_for_function("document.getElementById('instrument').textContent.includes('MESZ6')")
    assert page.locator('#status').text_content()=='Receiving'
    assert all(page.locator('#'+k).evaluate('(e)=>e.width>0&&e.height>0') for k in ['candle','vwap','footprint'])
    assert page.locator('#quoteState').text_content()=='No quote'
    page.click('#buyDraft')
    assert page.locator('#entry').input_value()=='101' and page.locator('#tp').input_value()=='116'
    page.wait_for_timeout(100)
    box=page.locator('#footprint').bounding_box();y=page.evaluate("chartScale.y(draft.tp)")
    page.mouse.move(box['x']+30,box['y']+y);page.mouse.down();page.mouse.move(box['x']+30,box['y']+y+15);page.mouse.up()
    assert page.locator('#tp').input_value()!='116'
    page.click('#okDraft');assert 'No order sent' in page.locator('#draftStatus').text_content()
    page.click('#sellDraft');page.click('#cancelDraft');assert page.locator('#draftFields').is_hidden()
    assert page.locator('#ticker').input_value()=='MES'
    assert 'Latest' in page.locator('#footprintReadout .bar-info').text_content()
    page.click('[data-candle=footprint][data-step="-1"]');page.wait_for_function("document.querySelector('#footprintReadout .bar-info').textContent.startsWith('Selected')")
    page.click('[data-candle=footprint][data-step="0"]')
    page.locator('#mainMenu summary').click()
    page.select_option('#theme','light')
    assert page.locator('body').get_attribute('data-theme')=='light'
    page.select_option('#scheme','purple-green')
    assert page.locator('body').evaluate("e=>e.style.getPropertyValue('--pos')")=='#38b978'
    page.locator('#mainMenu summary').click()
    box=page.locator('[data-split=trade]').bounding_box()
    page.mouse.move(box['x']+2,box['y']+50);page.mouse.down();page.mouse.move(box['x']+60,box['y']+50);page.mouse.up()
    page.locator('#mainMenu summary').click()
    page.click('#toggleTrade');assert page.locator('#trade').evaluate('e=>e.getBoundingClientRect().width')==0
    page.click('#resetLayout');assert page.locator('#trade').evaluate('e=>e.getBoundingClientRect().width')>0
    assert page.get_by_text('Order Management',exact=True).first.is_visible()
    page.locator('#mainMenu summary').click()
    page.evaluate("window.mockSocket.onmessage({data:JSON.stringify({type:'waiting'})})")
    assert 'waiting' in page.locator('#status').text_content()
    page.evaluate("window.mockSocket.onmessage({data:JSON.stringify(window.mockPacket)})")
    assert page.locator('#status').text_content()=='Receiving'
    page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);assert page.locator('#footprint').is_visible()
    assert not errors,errors
    browser.close()
print('Browser fixture smoke PASS: charts, empty quote, draft drag/OK/cancel, theme, resize, collapse/reset, menu, waiting/recovery, mobile; no JS errors')
